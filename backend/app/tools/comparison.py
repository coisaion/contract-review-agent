from __future__ import annotations

import difflib
import re
from typing import Any

from app.models import ContractVersion


def _field_map(version: ContractVersion) -> dict[str, dict]:
    return {item.get("key", ""): item for item in version.extracted_fields or []}


def _value(field: dict | None) -> Any:
    if not field:
        return None
    return field.get("value")


def _display(value: Any) -> str:
    if value in (None, ""):
        return "未识别"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _clause_key(clause: dict) -> str:
    title = re.sub(r"\s+", "", str(clause.get("title", ""))).lower()
    if not title:
        title = re.sub(r"\s+", "", str(clause.get("text", "")))[:40].lower()
    return title


def _risk_map(version: ContractVersion) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for risk in version.risks:
        result[risk.rule_code] = {
            "rule_code": risk.rule_code,
            "title": risk.title,
            "severity": risk.severity,
            "status": risk.status,
            "summary": risk.summary,
            "page": risk.page,
        }
    return result


def compare_versions(old: ContractVersion, new: ContractVersion) -> dict:
    old_fields = _field_map(old)
    new_fields = _field_map(new)
    field_changes: list[dict] = []
    for key in sorted(set(old_fields) | set(new_fields)):
        old_field = old_fields.get(key)
        new_field = new_fields.get(key)
        old_value = _value(old_field)
        new_value = _value(new_field)
        if old_value != new_value:
            label = (new_field or old_field or {}).get("label", key)
            field_changes.append(
                {
                    "key": key,
                    "label": label,
                    "from": _display(old_value),
                    "to": _display(new_value),
                    "changed": True,
                }
            )

    old_clauses = {_clause_key(item): item for item in old.clauses or []}
    new_clauses = {_clause_key(item): item for item in new.clauses or []}
    added_clauses: list[dict] = []
    removed_clauses: list[dict] = []
    modified_clauses: list[dict] = []
    for key in sorted(set(old_clauses) | set(new_clauses)):
        old_clause = old_clauses.get(key)
        new_clause = new_clauses.get(key)
        if old_clause is None:
            added_clauses.append(
                {
                    "id": new_clause.get("id"),
                    "title": new_clause.get("title"),
                    "page": new_clause.get("page", 1),
                    "preview": str(new_clause.get("text", ""))[:240],
                }
            )
        elif new_clause is None:
            removed_clauses.append(
                {
                    "id": old_clause.get("id"),
                    "title": old_clause.get("title"),
                    "page": old_clause.get("page", 1),
                    "preview": str(old_clause.get("text", ""))[:240],
                }
            )
        elif old_clause.get("text") != new_clause.get("text"):
            modified_clauses.append(
                {
                    "id": new_clause.get("id"),
                    "old_id": old_clause.get("id"),
                    "title": new_clause.get("title"),
                    "page": new_clause.get("page", 1),
                    "old_preview": str(old_clause.get("text", ""))[:240],
                    "new_preview": str(new_clause.get("text", ""))[:240],
                }
            )

    old_risks = _risk_map(old)
    new_risks = _risk_map(new)
    added_risks: list[dict] = []
    resolved_risks: list[dict] = []
    changed_risks: list[dict] = []
    for code in sorted(set(old_risks) | set(new_risks)):
        old_risk = old_risks.get(code)
        new_risk = new_risks.get(code)
        if old_risk is None:
            added_risks.append(new_risk)
        elif new_risk is None:
            resolved_risks.append(old_risk)
        elif (
            old_risk["severity"] != new_risk["severity"]
            or old_risk["status"] != new_risk["status"]
            or old_risk["summary"] != new_risk["summary"]
        ):
            changed_risks.append(
                {
                    "rule_code": code,
                    "title": new_risk["title"],
                    "from_severity": old_risk["severity"],
                    "to_severity": new_risk["severity"],
                    "from_status": old_risk["status"],
                    "to_status": new_risk["status"],
                }
            )

    diff_lines = list(
        difflib.unified_diff(
            old.full_text.splitlines(),
            new.full_text.splitlines(),
            fromfile=f"v{old.version_no}",
            tofile=f"v{new.version_no}",
            n=1,
            lineterm="",
        )
    )
    full_diff = "\n".join(diff_lines[:500])
    if len(diff_lines) > 500:
        full_diff += "\n… 差异过长，已截断"

    return {
        "from_version": old.version_no,
        "to_version": new.version_no,
        "from_created_at": old.created_at.isoformat(),
        "to_created_at": new.created_at.isoformat(),
        "summary": {
            "field_changes": len(field_changes),
            "clause_added": len(added_clauses),
            "clause_removed": len(removed_clauses),
            "clause_modified": len(modified_clauses),
            "risk_added": len(added_risks),
            "risk_resolved": len(resolved_risks),
            "risk_changed": len(changed_risks),
        },
        "fields": field_changes,
        "clauses": {
            "added": added_clauses,
            "removed": removed_clauses,
            "modified": modified_clauses,
        },
        "risks": {
            "added": added_risks,
            "resolved": resolved_risks,
            "changed": changed_risks,
        },
        "full_diff": full_diff,
    }
