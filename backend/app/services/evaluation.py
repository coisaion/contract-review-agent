from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.audit import record_audit
from app.models import EvaluationRun, Rule, User
from app.parsers.document_parser import parse_plain_text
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
    dataset: str = "pilot-redacted-60.json",
) -> dict:
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可运行离线评测")
    dataset_file = _dataset_path(dataset)
    payload = _load_json(dataset_file)
    cases = payload.get("cases", [])
    if not cases:
        raise HTTPException(status_code=422, detail="评测数据集没有案例")

    rules = list(db.scalars(select(Rule).order_by(Rule.sort_order)))
    agent = ReviewAgent()
    case_results: list[dict] = []
    field_correct = field_total = 0
    finding_tp = finding_fp = finding_fn = 0
    severity_correct = severity_total = 0
    exact_case_matches = 0

    for case in cases:
        document = parse_plain_text(case["text"], f"{case['id']}.txt")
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
        finding_tp += len(expected_codes & actual_codes)
        finding_fp += len(unexpected)
        finding_fn += len(missed)
        exact_case_matches += int(actual_codes == expected_codes)

        expected_severity = expected.get("severity", {})
        actual_severity = {item["rule_code"]: item["severity"] for item in analysis.findings}
        for code, severity in expected_severity.items():
            severity_total += 1
            if actual_severity.get(code) == severity:
                severity_correct += 1

        field_results: list[dict] = []
        expected_fields = expected.get("fields", {})
        actual_fields = {item["key"]: item.get("value") for item in analysis.fields}
        for key, expected_value in expected_fields.items():
            actual_value = actual_fields.get(key)
            matched = _field_matches(expected_value, actual_value)
            field_total += 1
            field_correct += int(matched)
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
    f1 = _ratio(2 * precision * recall, precision + recall) if precision + recall else 0.0
    metrics = {
        "case_count": len(cases),
        "exact_case_matches": exact_case_matches,
        "exact_case_rate": _ratio(exact_case_matches, len(cases)),
        "field_total": field_total,
        "field_correct": field_correct,
        "field_accuracy": _ratio(field_correct, field_total),
        "finding_true_positive": finding_tp,
        "finding_false_positive": finding_fp,
        "finding_false_negative": finding_fn,
        "finding_precision": precision,
        "finding_recall": recall,
        "finding_f1": f1,
        "severity_accuracy": _ratio(severity_correct, severity_total),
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
