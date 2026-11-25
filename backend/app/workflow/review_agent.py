from __future__ import annotations

from dataclasses import dataclass

from app.models import Rule
from app.parsers.document_parser import ParsedDocument
from app.retrieval.extraction import extract_fields
from app.rules.engine import evaluate_rules


@dataclass
class ReviewAnalysis:
    contract_type: str
    contract_type_confidence: float
    fields: list[dict]
    meta: dict
    rule_results: list[dict]
    findings: list[dict]
    risk_score: int
    risk_level: str


class ReviewAgent:
    """Deterministic review agent: extraction and rules with traceable evidence."""

    def analyze(
        self,
        document: ParsedDocument,
        rules: list[Rule],
        *,
        title: str = "",
        contract_type_hint: str = "auto",
    ) -> ReviewAnalysis:
        meta, fields = extract_fields(
            document,
            title=title,
            contract_type_hint=contract_type_hint,
        )
        contract_type = str(meta["contract_type"])
        rule_results, findings, risk_score, risk_level = evaluate_rules(
            document,
            rules,
            contract_type,
        )
        return ReviewAnalysis(
            contract_type=contract_type,
            contract_type_confidence=float(meta["contract_type_confidence"]),
            fields=fields,
            meta=meta,
            rule_results=rule_results,
            findings=findings,
            risk_score=risk_score,
            risk_level=risk_level,
        )
