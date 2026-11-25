from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.parsers.document_parser import ParsedDocument


TYPE_LABELS = {
    "NDA": "保密协议",
    "PROCUREMENT": "采购合同",
    "SERVICE": "服务合同",
}

DATE_RE = re.compile(
    r"(?P<year>20\d{2})\s*[年./-]\s*(?P<month>\d{1,2})\s*[月./-]\s*(?P<day>\d{1,2})\s*日?"
)
AMOUNT_RE = re.compile(
    r"(?:(?P<currency>人民币|RMB|CNY|USD|美元|EUR|欧元|HKD|港币|¥|￥|\$)\s*)?"
    r"(?P<amount>\d[\d,]*(?:\.\d{1,2})?)\s*(?P<unit>万元|千元|元|美元)?",
    re.IGNORECASE,
)
PARTY_RE = re.compile(
    r"(?P<role>甲方|乙方|丙方|买方|卖方|供应商|采购方|客户|服务方|委托方|受托方)"
    r"\s*(?:（[^）\n]{1,20}）)?\s*[:：]\s*(?P<name>[^\n；;，,]{2,80})"
)


def _field(
    key: str,
    label: str,
    value: Any,
    *,
    confidence: float,
    page: int = 1,
    evidence: str = "",
    clause_ref: str | None = None,
) -> dict:
    return {
        "key": key,
        "label": label,
        "value": value,
        "confidence": round(confidence, 2),
        "page": page,
        "evidence": evidence[:500],
        "clause_ref": clause_ref,
        "status": "FOUND" if value not in (None, "", []) else "MISSING",
    }


def _sentence_at(text: str, start: int, end: int, padding: int = 100) -> str:
    left_candidates = [text.rfind(mark, 0, start) for mark in "。；;\n"]
    left = max(left_candidates, default=-1) + 1
    right_candidates = [text.find(mark, end) for mark in "。；;\n"]
    right_candidates = [index for index in right_candidates if index >= 0]
    right = min(right_candidates, default=len(text))
    snippet = text[left:right].strip()
    if len(snippet) > padding * 2:
        snippet = snippet[: padding * 2]
    return snippet


def _find_clause(document: ParsedDocument, start: int) -> dict | None:
    for clause in document.clauses:
        if int(clause["start_char"]) <= start <= int(clause["end_char"]):
            return clause
    return None


def locate_evidence(document: ParsedDocument, term: str) -> tuple[int, dict | None, str]:
    position = document.full_text.find(term)
    if position < 0:
        return 1, None, term
    page = 1
    for item in document.pages:
        page_text = re.sub(r"\s+", "", item["text"])
        search_term = re.sub(r"\s+", "", term)[:60]
        if search_term and search_term in page_text:
            page = int(item["page"])
            break
    return page, _find_clause(document, position), _sentence_at(document.full_text, position, position + len(term))


def _find_labeled_date(text: str, labels: list[str]) -> tuple[date | None, int, str]:
    label_pattern = "|".join(re.escape(label) for label in labels)
    for match in re.finditer(label_pattern, text):
        segment = text[match.end() : match.end() + 80]
        date_match = DATE_RE.search(segment)
        if date_match:
            try:
                parsed = date(
                    int(date_match.group("year")),
                    int(date_match.group("month")),
                    int(date_match.group("day")),
                )
            except ValueError:
                continue
            start = match.start()
            return parsed, start, _sentence_at(text, start, date_match.end() + match.end())
    return None, -1, ""


def _parse_amount(match: re.Match) -> tuple[float, str]:
    raw = float(match.group("amount").replace(",", ""))
    unit = match.group("unit") or ""
    currency = (match.group("currency") or "").upper()
    if unit == "万元":
        raw *= 10_000
    elif unit == "千元":
        raw *= 1_000
    if currency in {"¥", "￥", "人民币", "RMB", "CNY"}:
        currency = "CNY"
    elif currency in {"$", "USD", "美元"}:
        currency = "USD"
    elif currency in {"EUR", "欧元"}:
        currency = "EUR"
    elif currency in {"HKD", "港币"}:
        currency = "HKD"
    return raw, currency or "CNY"


def _extract_amount(text: str) -> tuple[float | None, str | None, int, str]:
    for match in AMOUNT_RE.finditer(text):
        prefix = text[max(0, match.start() - 16) : match.start()]
        suffix = text[match.end() : match.end() + 12]
        nearby = f"{prefix}{match.group(0)}{suffix}"
        if not re.search(r"金额|价款|总价|报酬|费用|价款|USD|CNY|¥|￥|\$", nearby, re.I):
            continue
        value, currency = _parse_amount(match)
        return value, currency, match.start(), _sentence_at(text, match.start(), match.end())
    return None, None, -1, ""


def _extract_payment_cycle(text: str) -> tuple[str | None, int, str]:
    patterns = [
        r"(?:付款|支付)[^。\n；;]{0,60}?(?:收到发票|验收合格|交付|签署)[^。\n；;]{0,20}?"
        r"\d{1,3}\s*(?:个)?(?:工作日|日|天|月)(?:内|之内)?",
        r"(?:月结|账期)\s*\d{1,3}\s*(?:天|日)",
        r"\d{1,3}\s*(?:个)?(?:工作日|日|天)(?:内|之内)?\s*(?:付款|支付)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0), match.start(), _sentence_at(text, match.start(), match.end())
    return None, -1, ""


def _extract_auto_renewal(text: str) -> tuple[bool, int, str]:
    match = re.search(r"自动续约|自动续期|自动延长", text)
    if not match:
        return False, -1, ""
    return True, match.start(), _sentence_at(text, match.start(), match.end())


def _extract_notice_period(text: str) -> tuple[str | None, int, str]:
    patterns = [
        r"(?:提前|通知期|书面通知)[^。\n；;]{0,30}?\d{1,3}\s*(?:个)?(?:工作日|日|天|个月|月)",
        r"\d{1,3}\s*(?:个)?(?:工作日|日|天|个月|月)[^。\n；;]{0,16}?(?:通知|提出不续约|终止)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0), match.start(), _sentence_at(text, match.start(), match.end())
    return None, -1, ""


def _extract_liability_cap(text: str) -> tuple[str | None, int, str]:
    pattern = re.compile(
        r"(?:责任上限|累计责任|赔偿责任)[^。\n；;]{0,120}"
        r"(?:不超过|以.{0,30}为限|最高|上限)|"
        r"(?:不承担任何责任|承担无限责任|责任不受限制)"
    )
    match = pattern.search(text)
    if not match:
        return None, -1, ""
    return match.group(0), match.start(), _sentence_at(text, match.start(), match.end(), 140)


def _extract_governing_law(text: str) -> tuple[str | None, int, str]:
    match = re.search(r"(?:适用法律|准据法|受.{0,12}法律管辖)[^。\n；;]{0,80}", text)
    if not match:
        return None, -1, ""
    return match.group(0), match.start(), _sentence_at(text, match.start(), match.end())


def _extract_confidentiality_term(text: str) -> tuple[str | None, int, str]:
    match = re.search(
        r"(?:保密期限|保密义务)[^。\n；;]{0,50}?(?:\d+|[一二三四五六七八九十]+)\s*年",
        text,
    )
    if not match:
        return None, -1, ""
    return match.group(0), match.start(), _sentence_at(text, match.start(), match.end())


def detect_contract_type(text: str, title: str = "", hint: str = "auto") -> tuple[str, float]:
    normalised_hint = (hint or "auto").upper()
    if normalised_hint in TYPE_LABELS:
        return normalised_hint, 1.0

    sample = f"{title}\n{text[:8000]}".lower()
    if any(term in sample for term in ["保密协议", "保密合同", "nda", "非披露", "保密信息"]):
        return "NDA", 0.94
    if any(term in sample for term in ["服务合同", "服务协议", "技术服务", "咨询服务", "运维服务", "sla"]):
        return "SERVICE", 0.9
    if any(term in sample for term in ["采购合同", "采购协议", "供货合同", "买卖合同", "订单", "供应商"]):
        return "PROCUREMENT", 0.88
    return "PROCUREMENT", 0.55


def _field_with_location(
    document: ParsedDocument,
    key: str,
    label: str,
    value: Any,
    start: int,
    confidence: float,
    evidence: str,
) -> dict:
    if start >= 0:
        needle = (evidence or str(value))[:60]
        page, clause, located = locate_evidence(document, needle)
        evidence = evidence or located
    else:
        page, clause = 1, None
    return _field(
        key,
        label,
        value,
        confidence=confidence,
        page=page,
        evidence=evidence,
        clause_ref=clause["id"] if clause else None,
    )


def _extract_parties(text: str) -> tuple[str | None, str | None, int, str]:
    matches: list[tuple[str, str, int]] = []
    for match in PARTY_RE.finditer(text):
        name = re.sub(r"\s+", " ", match.group("name")).strip(" ：:")
        if name and not name.startswith("以下简称"):
            matches.append((match.group("role"), name, match.start()))
    if not matches:
        return None, None, -1, ""
    unique: list[str] = []
    seen: set[str] = set()
    for role, name, _ in matches:
        item = f"{role}：{name}"
        if item not in seen:
            seen.add(item)
            unique.append(item)
    counterparty = None
    for role, name, _ in matches:
        if role in {"乙方", "供应商", "卖方", "服务方", "受托方"}:
            counterparty = name
            break
    if counterparty is None and len(matches) >= 2:
        counterparty = matches[1][1]
    start = matches[0][2]
    evidence = "\n".join(unique[:4])
    return "；".join(unique), counterparty, start, evidence


def extract_fields(
    document: ParsedDocument,
    *,
    title: str = "",
    contract_type_hint: str = "auto",
) -> tuple[dict, list[dict]]:
    text = document.full_text
    contract_type, type_confidence = detect_contract_type(text, title, contract_type_hint)
    fields: list[dict] = [
        _field(
            "contract_type",
            "合同类型",
            TYPE_LABELS[contract_type],
            confidence=type_confidence,
            evidence=f"合同类型识别：{TYPE_LABELS[contract_type]}",
        )
    ]

    parties, counterparty, parties_start, parties_evidence = _extract_parties(text)
    fields.append(
        _field_with_location(
            document,
            "parties",
            "合同方",
            parties,
            parties_start,
            0.9 if parties else 0.0,
            parties_evidence,
        )
    )

    amount, currency, amount_start, amount_evidence = _extract_amount(text)
    fields.append(
        _field_with_location(
            document,
            "amount",
            "合同金额",
            amount,
            amount_start,
            0.87 if amount is not None else 0.0,
            amount_evidence,
        )
    )
    fields.append(
        _field(
            "currency",
            "币种",
            currency,
            confidence=0.9 if currency else 0.0,
            evidence=amount_evidence,
        )
    )

    effective_date, effective_start, effective_evidence = _find_labeled_date(
        text, ["生效日期", "生效日", "合同有效期自", "自"]
    )
    expiry_date, expiry_start, expiry_evidence = _find_labeled_date(
        text, ["到期日期", "到期日", "有效期至", "截止日期", "至"]
    )
    fields.append(
        _field_with_location(
            document,
            "effective_date",
            "生效日期",
            effective_date.isoformat() if effective_date else None,
            effective_start,
            0.88 if effective_date else 0.0,
            effective_evidence,
        )
    )
    fields.append(
        _field_with_location(
            document,
            "expiry_date",
            "到期日期",
            expiry_date.isoformat() if expiry_date else None,
            expiry_start,
            0.84 if expiry_date else 0.0,
            expiry_evidence,
        )
    )

    payment_cycle, payment_start, payment_evidence = _extract_payment_cycle(text)
    fields.append(
        _field_with_location(
            document,
            "payment_cycle",
            "付款周期",
            payment_cycle,
            payment_start,
            0.84 if payment_cycle else 0.0,
            payment_evidence,
        )
    )

    auto_renewal, renewal_start, renewal_evidence = _extract_auto_renewal(text)
    fields.append(
        _field_with_location(
            document,
            "auto_renewal",
            "自动续约",
            "是" if auto_renewal else "否",
            renewal_start,
            0.92 if auto_renewal else 0.7,
            renewal_evidence,
        )
    )

    notice_period, notice_start, notice_evidence = _extract_notice_period(text)
    fields.append(
        _field_with_location(
            document,
            "notice_period",
            "通知期",
            notice_period,
            notice_start,
            0.83 if notice_period else 0.0,
            notice_evidence,
        )
    )

    liability_cap, liability_start, liability_evidence = _extract_liability_cap(text)
    fields.append(
        _field_with_location(
            document,
            "liability_cap",
            "责任上限",
            liability_cap,
            liability_start,
            0.85 if liability_cap else 0.0,
            liability_evidence,
        )
    )

    governing_law, law_start, law_evidence = _extract_governing_law(text)
    fields.append(
        _field_with_location(
            document,
            "governing_law",
            "适用法律",
            governing_law,
            law_start,
            0.88 if governing_law else 0.0,
            law_evidence,
        )
    )

    confidentiality_term, term_start, term_evidence = _extract_confidentiality_term(text)
    fields.append(
        _field_with_location(
            document,
            "confidentiality_term",
            "保密期限",
            confidentiality_term,
            term_start,
            0.86 if confidentiality_term else 0.0,
            term_evidence,
        )
    )

    meta = {
        "contract_type": contract_type,
        "contract_type_confidence": type_confidence,
        "counterparty": counterparty,
        "amount": amount,
        "currency": currency,
        "effective_date": effective_date.isoformat() if effective_date else None,
        "expiry_date": expiry_date.isoformat() if expiry_date else None,
        "auto_renewal": auto_renewal,
    }
    return meta, fields
