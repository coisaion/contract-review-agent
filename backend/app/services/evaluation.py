from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.application.audit import record_audit
from app.models import EvaluationRun, User
from app.parsers.document_parser import parse_plain_text
from app.services.rule_sets import RuleSetService
from app.services.redaction import validate_real_dataset_payload
from app.workflow.review_agent import ReviewAgent


def _dataset_path(dataset: str) -> Path:
    root = Path(__file__).resolve().parents[2] / "evaluation"
    path = (root / dataset).resolve()
    if root not in path.parents or path.suffix.lower() != ".json":
        raise HTTPException(status_code=400, detail="无效的评测数据集路径")
    if not path.exists():
        raise HTTPException(status_code=404, detail="评测数据集不存在")
    return path


def _load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(status_code=422, detail=f"评测数据集无法读取：{exc}") from exc


def _field_matches(expected: Any, actual: Any) -> bool:
    if expected is None:
        return actual in (None, "")
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(float(expected) - float(actual)) < 0.01
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() in actual.strip().lower()
    return expected == actual


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 1.0
    return round(numerator / denominator, 4)


def run_evaluation(
    db: Session,
    *,
    actor: User,
    dataset: str = "pilot-redacted-200.json",
) -> dict:
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可运行离线评测")
    dataset_file = _dataset_path(dataset)
    payload = _load_json(dataset_file)
    if payload.get("dataset_kind") == "real_redacted":
        try:
            validate_real_dataset_payload(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    cases = payload.get("cases", [])
    if not cases:
        raise HTTPException(status_code=422, detail="评测数据集没有案例")

    agent = ReviewAgent()
    rule_set_service = RuleSetService(db)
    rule_cache: dict[str, tuple[object, list[object]]] = {}
    rule_sets_used: dict[str, dict] = {}
    case_results: list[dict] = []
    field_correct = field_total = 0
    finding_tp = finding_fp = finding_fn = finding_tn = 0
    severity_correct = severity_total = 0
    evidence_correct = evidence_total = 0
    exact_case_matches = 0
    by_type: dict[str, dict[str, int]] = {}

    for case in cases:
        document = parse_plain_text(case["text"], f"{case['id']}.txt")
        contract_type = str(case.get("contract_type_hint") or "auto").upper()
        if contract_type not in {"NDA", "PROCUREMENT", "SERVICE"}:
            contract_type = agent.analyze(
                document,
                [],
                title=case.get("title", ""),
                contract_type_hint="auto",
            ).contract_type
        if contract_type not in rule_cache:
            rule_version = rule_set_service.published_version(contract_type)
            rule_cache[contract_type] = (
                rule_version,
                rule_set_service.published_rules(contract_type),
            )
            rule_sets_used[contract_type] = {
                "id": rule_version.id,
                "version_no": rule_version.version_no,
                "name": rule_version.name,
            }
        _rule_version, rules = rule_cache[contract_type]
        analysis = agent.analyze(
            document,
            rules,
            title=case.get("title", ""),
            contract_type_hint=case.get("contract_type_hint", "auto"),
        )
        expected = case.get("expected", {})
        actual_codes = {item["rule_code"] for item in analysis.findings}
        expected_codes = set(expected.get("risk_codes", []))
        missed = sorted(expected_codes - actual_codes)
        unexpected = sorted(actual_codes - expected_codes)
        expected_type = expected.get("contract_type") or analysis.contract_type
        bucket = by_type.setdefault(
            expected_type,
            {
                "case_count": 0,
                "field_total": 0,
                "field_correct": 0,
                "finding_tp": 0,
                "finding_fp": 0,
                "finding_fn": 0,
                "finding_tn": 0,
                "severity_total": 0,
                "severity_correct": 0,
                "evidence_total": 0,
                "evidence_correct": 0,
                "exact_case_matches": 0,
            },
        )
        bucket["case_count"] += 1
        rule_space = {
            rule.code for rule in rules if rule.contract_type == expected_type
        } | expected_codes | actual_codes
        for code in rule_space:
            expected_present = code in expected_codes
            actual_present = code in actual_codes
            if expected_present and actual_present:
                finding_tp += 1
                bucket["finding_tp"] += 1
            elif expected_present:
                finding_fn += 1
                bucket["finding_fn"] += 1
            elif actual_present:
                finding_fp += 1
                bucket["finding_fp"] += 1
            else:
                finding_tn += 1
                bucket["finding_tn"] += 1
        exact_case_matches += int(actual_codes == expected_codes)
        bucket["exact_case_matches"] += int(actual_codes == expected_codes)

        expected_severity = expected.get("severity", {})
        actual_severity = {item["rule_code"]: item["severity"] for item in analysis.findings}
        for code, severity in expected_severity.items():
            severity_total += 1
            bucket["severity_total"] += 1
            if actual_severity.get(code) == severity:
                severity_correct += 1
                bucket["severity_correct"] += 1

        expected_evidence = expected.get("evidence_terms", {})
        actual_evidence = {
            item["rule_code"]: " ".join(
                str(item.get(key) or "")
                for key in ("quote", "clause_ref", "summary")
            )
            for item in analysis.findings
        }
        for code, terms in expected_evidence.items():
            candidates = terms if isinstance(terms, list) else [terms]
            candidates = [str(term).strip() for term in candidates if str(term).strip()]
            if not candidates:
                continue
            evidence_total += 1
            bucket["evidence_total"] += 1
            matched = any(
                term.lower() in actual_evidence.get(code, "").lower()
                for term in candidates
            )
            if matched:
                evidence_correct += 1
                bucket["evidence_correct"] += 1

        field_results: list[dict] = []
        expected_fields = expected.get("fields", {})
        actual_fields = {item["key"]: item.get("value") for item in analysis.fields}
        for key, expected_value in expected_fields.items():
            actual_value = actual_fields.get(key)
            matched = _field_matches(expected_value, actual_value)
            field_total += 1
            bucket["field_total"] += 1
            field_correct += int(matched)
            bucket["field_correct"] += int(matched)
            field_results.append(
                {
                    "key": key,
                    "expected": expected_value,
                    "actual": actual_value,
                    "matched": matched,
                }
            )

        type_match = analysis.contract_type == expected.get("contract_type", analysis.contract_type)
        case_results.append(
            {
                "id": case["id"],
                "title": case.get("title"),
                "contract_type_expected": expected.get("contract_type"),
                "contract_type_actual": analysis.contract_type,
                "contract_type_match": type_match,
                "expected_risk_codes": sorted(expected_codes),
                "actual_risk_codes": sorted(actual_codes),
                "missed_risk_codes": missed,
                "unexpected_risk_codes": unexpected,
                "exact_risk_match": actual_codes == expected_codes,
                "fields": field_results,
            }
        )

    precision = _ratio(finding_tp, finding_tp + finding_fp)
    recall = _ratio(finding_tp, finding_tp + finding_fn)
    false_positive_rate = _ratio(finding_fp, finding_fp + finding_tn)
    f1 = _ratio(2 * precision * recall, precision + recall) if precision + recall else 0.0
    grouped_metrics = {}
    for contract_type, bucket in sorted(by_type.items()):
        type_precision = _ratio(
            bucket["finding_tp"],
            bucket["finding_tp"] + bucket["finding_fp"],
        )
        type_recall = _ratio(
            bucket["finding_tp"],
            bucket["finding_tp"] + bucket["finding_fn"],
        )
        grouped_metrics[contract_type] = {
            **bucket,
            "field_accuracy": _ratio(
                bucket["field_correct"],
                bucket["field_total"],
            ),
            "finding_precision": type_precision,
            "finding_recall": type_recall,
            "finding_f1": (
                _ratio(
                    2 * type_precision * type_recall,
                    type_precision + type_recall,
                )
                if type_precision + type_recall
                else 0.0
            ),
            "false_positive_rate": _ratio(
                bucket["finding_fp"],
                bucket["finding_fp"] + bucket["finding_tn"],
            ),
            "severity_accuracy": _ratio(
                bucket["severity_correct"],
                bucket["severity_total"],
            ),
            "evidence_accuracy": _ratio(
                bucket["evidence_correct"],
                bucket["evidence_total"],
            ),
            "exact_case_rate": _ratio(
                bucket["exact_case_matches"],
                bucket["case_count"],
            ),
        }
    metrics = {
        "dataset_kind": payload.get("dataset_kind", "synthetic"),
        "source_authorization_ref": payload.get("source_authorization_ref"),
        "case_count": len(cases),
        "exact_case_matches": exact_case_matches,
        "exact_case_rate": _ratio(exact_case_matches, len(cases)),
        "field_total": field_total,
        "field_correct": field_correct,
        "field_accuracy": _ratio(field_correct, field_total),
        "finding_true_positive": finding_tp,
        "finding_false_positive": finding_fp,
        "finding_false_negative": finding_fn,
        "finding_true_negative": finding_tn,
        "finding_precision": precision,
        "finding_recall": recall,
        "finding_f1": f1,
        "false_positive_rate": false_positive_rate,
        "rule_set_versions": rule_sets_used,
        "evidence_total": evidence_total,
        "evidence_correct": evidence_correct,
        "evidence_accuracy": _ratio(evidence_correct, evidence_total),
        "severity_accuracy": _ratio(severity_correct, severity_total),
        "by_contract_type": grouped_metrics,
    }

    regression_baseline = _load_json(
        Path(__file__).resolve().parents[2] / "evaluation" / "regression-baseline.json"
    )
    checks = {
        "field_accuracy": metrics["field_accuracy"] >= regression_baseline["min_field_accuracy"],
        "finding_precision": metrics["finding_precision"]
        >= regression_baseline["min_finding_precision"],
        "finding_recall": metrics["finding_recall"] >= regression_baseline["min_finding_recall"],
        "finding_f1": metrics["finding_f1"] >= regression_baseline["min_finding_f1"],
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    run = EvaluationRun(
        id=f"eva_{uuid.uuid4().hex[:12]}",
        dataset=dataset,
        status=status,
        metrics={**metrics, "regression_checks": checks},
        results=case_results,
        created_by=actor.id,
    )
    db.add(run)
    record_audit(
        db,
        actor_id=actor.id,
        action="EVALUATION_RUN",
        summary=f"运行离线评测 {dataset}：{status}",
        detail={"run_id": run.id, "metrics": metrics, "regression_checks": checks},
    )
    db.commit()
    db.refresh(run)
    return evaluation_dict(run)


def evaluation_dict(run: EvaluationRun) -> dict:
    return {
        "id": run.id,
        "dataset": run.dataset,
        "status": run.status,
        "metrics": run.metrics,
        "results": run.results,
        "created_by": run.created_by,
        "created_at": run.created_at.isoformat(),
    }
