from __future__ import annotations

import re
from typing import Any


PII_PATTERNS = {
    "mobile_phone": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "national_id": re.compile(
        r"(?<![0-9A-Za-z])[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])"
        r"(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![0-9A-Za-z])"
    ),
    "bank_card": re.compile(r"(?<!\d)(?:\d[ -]?){16,19}(?!\d)"),
    "tax_id": re.compile(
        r"(?<![0-9A-Za-z])(?:[0-9A-Z]{15}|[0-9A-Z]{18}|[0-9A-Z]{20})(?![0-9A-Za-z])"
    ),
    "free_mail": re.compile(
        r"(?i)\b[A-Z0-9._%+-]+@(?:gmail|qq|163|126|outlook|hotmail|yahoo)\.[A-Z]{2,}\b"
    ),
    "raw_email": re.compile(
        r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
    ),
}

REDACTION_PLACEHOLDER = re.compile(r"\[(?:已脱敏|REDACTED|MASKED)[^\]]*\]", re.I)


def find_unredacted_pii(text: str) -> list[str]:
    findings: list[str] = []
    scrubbed = REDACTION_PLACEHOLDER.sub(" ", text or "")
    for name, pattern in PII_PATTERNS.items():
        if pattern.search(scrubbed):
            findings.append(name)
    return findings


def validate_real_dataset_payload(payload: dict[str, Any]) -> None:
    if payload.get("dataset_kind") != "real_redacted":
        raise ValueError("dataset_kind 必须为 real_redacted")
    if not str(payload.get("dataset_id") or "").strip():
        raise ValueError("缺少 dataset_id")
    if not str(payload.get("source_authorization_ref") or "").strip():
        raise ValueError("缺少合法数据源授权编号")
    if payload.get("consent_confirmed") is not True:
        raise ValueError("必须确认已取得合同使用与评测授权")
    if payload.get("redaction_verified") is not True:
        raise ValueError("必须确认已完成脱敏复核")
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("真实脱敏数据集必须包含案例")
    if len(cases) > 500:
        raise ValueError("单个真实脱敏数据集最多 500 份合同")
    seen_ids: set[str] = set()
    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"第 {index} 个案例必须是对象")
        case_id = str(case.get("id") or "").strip()
        if not case_id or case_id in seen_ids:
            raise ValueError(f"第 {index} 个案例 ID 缺失或重复")
        seen_ids.add(case_id)
        if case.get("contract_type") not in {"NDA", "PROCUREMENT", "SERVICE"}:
            raise ValueError(f"案例 {case_id} 的合同类型无效")
        text = str(case.get("text") or "").strip()
        if len(text) < 20:
            raise ValueError(f"案例 {case_id} 的脱敏文本过短")
        findings = find_unredacted_pii(text)
        if findings:
            raise ValueError(
                f"案例 {case_id} 仍包含未脱敏信息：{', '.join(findings)}"
            )
        expected = case.get("expected")
        if not isinstance(expected, dict):
            raise ValueError(f"案例 {case_id} 缺少 expected")
        if not isinstance(expected.get("fields", {}), dict):
            raise ValueError(f"案例 {case_id} 的 fields 必须是对象")
        risk_codes = expected.get("risk_codes", [])
        if not isinstance(risk_codes, list) or any(
            not isinstance(code, str) for code in risk_codes
        ):
            raise ValueError(f"案例 {case_id} 的 risk_codes 必须是字符串数组")
        evidence_terms = expected.get("evidence_terms", {})
        if not isinstance(evidence_terms, dict):
            raise ValueError(f"案例 {case_id} 的 evidence_terms 必须是对象")
