from __future__ import annotations

import re
from typing import Any

from app.models import Rule
from app.parsers.document_parser import ParsedDocument
from app.retrieval.extraction import locate_evidence


CHINESE_NUMBERS = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


def _number(value: str) -> int | None:
    if value.isdigit():
        return int(value)
    return CHINESE_NUMBERS.get(value)


def _result(
    rule: Rule,
    *,
    flagged: bool,
    summary: str,
    quote: str = "",
    page: int = 1,
    clause_ref: str | None = None,
    extracted_value: Any = None,
) -> dict:
    return {
        "rule_code": rule.code,
        "title": rule.name,
        "category": rule.category,
        "severity": rule.severity,
        "status": "FLAG" if flagged else "PASS",
        "summary": summary,
        "quote": quote[:1200],
        "page": page,
        "clause_ref": clause_ref,
        "suggestion": rule.suggestion,
        "description": rule.description,
        "approver_role": rule.approver_role,
        "extracted_value": extracted_value,
    }


def _evidence(document: ParsedDocument, term: str) -> tuple[str, int, str | None]:
    if not term:
        return "", 1, None
    page, clause, quote = locate_evidence(document, term)
    return quote or term, page, clause["id"] if clause else None


def _contains_any(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    terms = [str(term) for term in config.get("terms", []) if term]
    for term in terms:
        if term.lower() in document.full_text.lower():
            quote, page, clause = _evidence(document, term)
            return _result(
                rule,
                flagged=False,
                summary="已识别相关条款或表述。",
                quote=quote,
                page=page,
                clause_ref=clause,
                extracted_value=term,
            )
    return _result(
        rule,
        flagged=True,
        summary=f"未识别到必要表述：{'、'.join(terms)}。",
        extracted_value=None,
    )


def _contains_all_groups(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    groups: list[list[str]] = config.get("groups", [])
    missing: list[str] = []
    quotes: list[str] = []
    page = 1
    clause_ref = None
    for group in groups:
        matched = next((term for term in group if term.lower() in document.full_text.lower()), None)
        if not matched:
            missing.extend(group)
            continue
        quote, page, clause_ref = _evidence(document, matched)
        quotes.append(quote)
    if missing:
        return _result(
            rule,
            flagged=True,
            summary=f"条款结构不完整，缺少：{'、'.join(missing)}。",
            quote=quotes[0] if quotes else "",
            page=page,
            clause_ref=clause_ref,
        )
    return _result(
        rule,
        flagged=False,
        summary="已识别定义及范围表述。",
        quote=" ".join(quotes),
        page=page,
        clause_ref=clause_ref,
    )


def _excludes_any(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    terms = [str(term) for term in config.get("terms", []) if term]
    for term in terms:
        if term in document.full_text:
            quote, page, clause = _evidence(document, term)
            return _result(
                rule,
                flagged=True,
                summary=f"检测到可能失衡的表述：{term}。",
                quote=quote,
                page=page,
                clause_ref=clause,
                extracted_value=term,
            )
    return _result(
        rule,
        flagged=False,
        summary="未发现明显失衡的单方义务表述。",
    )


def _payment_days(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    max_days = int(config.get("max_days", 60))
    patterns = [
        r"(?:付款|支付)[^。\n；;]{0,70}?(\d{1,3})\s*(?:个)?(?:工作日|日|天)(?:内|之内)?",
        r"(?:月结|账期)\s*(\d{1,3})\s*(?:天|日)",
        r"(\d{1,3})\s*(?:个)?(?:工作日|日|天)(?:内|之内)?\s*(?:付款|支付)",
    ]
    match = None
    for pattern in patterns:
        match = re.search(pattern, document.full_text)
        if match:
            break
    if not match:
        return _result(
            rule,
            flagged=True,
            summary="未识别到清晰的付款周期或账期。",
        )
    days = int(match.group(1))
    quote, page, clause = _evidence(document, match.group(0))
    if days > max_days:
        return _result(
            rule,
            flagged=True,
            summary=f"付款周期为 {days} 日，超过建议上限 {max_days} 日。",
            quote=quote,
            page=page,
            clause_ref=clause,
            extracted_value=days,
        )
    return _result(
        rule,
        flagged=False,
        summary=f"付款周期为 {days} 日，处于建议范围内。",
        quote=quote,
        page=page,
        clause_ref=clause,
        extracted_value=days,
    )


def _liability_cap(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    unlimited_match = re.search(
        r"承担无限责任[^。\n；;]{0,80}|责任不受限制[^。\n；;]{0,80}",
        document.full_text,
    )
    if unlimited_match:
        quote, page, clause = _evidence(document, unlimited_match.group(0))
        return _result(
            rule,
            flagged=True,
            summary="检测到无上限或不受限制的责任表述。",
            quote=quote,
            page=page,
            clause_ref=clause,
        )
    cap_match = re.search(
        r"(?:责任上限|累计责任|赔偿责任|赔偿总额)[^。\n；;]{0,140}"
        r"(?:不超过|以.{0,30}为限|最高|上限)",
        document.full_text,
    )
    if not cap_match:
        return _result(
            rule,
            flagged=True,
            summary="未识别到明确的累计赔偿责任上限。",
        )
    quote, page, clause = _evidence(document, cap_match.group(0))
    return _result(
        rule,
        flagged=False,
        summary="已识别到责任上限约定，请结合金额与除外责任人工确认。",
        quote=quote,
        page=page,
        clause_ref=clause,
    )


def _renewal_notice(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    max_notice = int(config.get("max_notice_days", 30))
    renewal_match = re.search(r"自动续约|自动续期|自动延长", document.full_text)
    if not renewal_match:
        return _result(
            rule,
            flagged=False,
            summary="未发现自动续约安排。",
        )
    quote, page, clause = _evidence(document, renewal_match.group(0))
    notice_matches = list(
        re.finditer(
            r"(?:提前|通知期|书面通知)[^。\n；;]{0,35}?(\d{1,3})\s*(个)?(工作日|日|天|个月|月)",
            document.full_text,
        )
    )
    if not notice_matches:
        return _result(
            rule,
            flagged=True,
            summary="合同包含自动续约，但未识别到明确的不续约通知期。",
            quote=quote,
            page=page,
            clause_ref=clause,
        )
    notice_match = notice_matches[0]
    amount = int(notice_match.group(1))
    unit = notice_match.group(3)
    days = amount * 30 if unit in {"个月", "月"} else amount
    quote, page, clause = _evidence(document, notice_match.group(0))
    if days > max_notice:
        return _result(
            rule,
            flagged=True,
            summary=f"自动续约的不续约通知期为 {days} 日，超过建议上限 {max_notice} 日。",
            quote=quote,
            page=page,
            clause_ref=clause,
            extracted_value=days,
        )
    return _result(
        rule,
        flagged=False,
        summary=f"不续约通知期为 {days} 日，处于建议范围内。",
        quote=quote,
        page=page,
        clause_ref=clause,
        extracted_value=days,
    )


def _governing_law(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    match = re.search(
        r"(?:适用法律|准据法|受.{0,15}法律管辖)[^。\n；;]{0,100}",
        document.full_text,
    )
    if not match:
        return _result(
            rule,
            flagged=True,
            summary="未识别到适用法律或准据法约定。",
        )
    quote, page, clause = _evidence(document, match.group(0))
    return _result(
        rule,
        flagged=False,
        summary="已识别适用法律约定，请确认争议解决机构与管辖地一致。",
        quote=quote,
        page=page,
        clause_ref=clause,
        extracted_value=match.group(0),
    )


def _confidentiality_term(document: ParsedDocument, rule: Rule, config: dict) -> dict:
    max_years = int(config.get("max_years", 5))
    match = re.search(
        r"(?:保密期限|保密义务)[^。\n；;]{0,60}?(\d+|[一二两三四五六七八九十]+)\s*年",
        document.full_text,
    )
    if not match:
        permanent_match = re.search(r"永久保密|保密义务永久存续|无限期保密", document.full_text)
        if permanent_match:
            quote, page, clause = _evidence(document, permanent_match.group(0))
            return _result(
                rule,
                flagged=True,
                summary="检测到永久或无限期保密义务。",
                quote=quote,
                page=page,
                clause_ref=clause,
            )
        return _result(
            rule,
            flagged=True,
            summary="未识别到明确的保密期限。",
        )
    years = _number(match.group(1))
    quote, page, clause = _evidence(document, match.group(0))
    if years is None:
        return _result(
            rule,
            flagged=True,
            summary="保密期限无法结构化确认。",
            quote=quote,
            page=page,
            clause_ref=clause,
        )
    if years > max_years:
        return _result(
            rule,
            flagged=True,
            summary=f"保密期限为 {years} 年，超过建议上限 {max_years} 年。",
            quote=quote,
            page=page,
            clause_ref=clause,
            extracted_value=years,
        )
    return _result(
        rule,
        flagged=False,
        summary=f"保密期限为 {years} 年，处于建议范围内。",
        quote=quote,
        page=page,
        clause_ref=clause,
        extracted_value=years,
    )


def _evaluate_single(document: ParsedDocument, rule: Rule) -> dict:
    checker = str(rule.config.get("checker", ""))
    if checker == "contains_any":
        return _contains_any(document, rule, rule.config)
    if checker == "contains_all_groups":
        return _contains_all_groups(document, rule, rule.config)
    if checker == "excludes_any":
        return _excludes_any(document, rule, rule.config)
    if checker == "payment_days":
        return _payment_days(document, rule, rule.config)
    if checker == "liability_cap":
        return _liability_cap(document, rule, rule.config)
    if checker == "renewal_notice":
        return _renewal_notice(document, rule, rule.config)
    if checker == "governing_law":
        return _governing_law(document, rule, rule.config)
    if checker == "confidentiality_term":
        return _confidentiality_term(document, rule, rule.config)
    return _result(
        rule,
        flagged=True,
        summary=f"未知规则检查器：{checker or '未配置'}。",
    )


def evaluate_rules(
    document: ParsedDocument,
    rules: list[Rule],
    contract_type: str,
) -> tuple[list[dict], list[dict], int, str]:
    active_rules = sorted(
        (
            rule
            for rule in rules
            if rule.active and rule.contract_type == contract_type
        ),
        key=lambda item: item.sort_order,
    )
    results = [_evaluate_single(document, rule) for rule in active_rules]
    findings = [item for item in results if item["status"] == "FLAG"]
    weights = {"HIGH": 30, "MEDIUM": 15, "LOW": 5}
    score = min(100, sum(weights.get(item["severity"], 5) for item in findings))
    if any(item["severity"] == "HIGH" for item in findings):
        level = "HIGH"
    elif any(item["severity"] == "MEDIUM" for item in findings):
        level = "MEDIUM"
    elif findings:
        level = "LOW"
    else:
        level = "CLEAR"
    return results, findings, score, level
