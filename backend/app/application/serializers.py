from __future__ import annotations

from app.models import (
    Approval,
    AuditEvent,
    Contract,
    ContractVersion,
    RiskFinding,
    Rule,
    User,
)


def iso(value) -> str | None:
    return value.isoformat() if value else None


def user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "role": user.role,
        "title": user.title,
        "initials": user.initials,
        "color": user.color,
    }


def rule_dict(rule: Rule) -> dict:
    return {
        "id": rule.id,
        "code": rule.code,
        "contract_type": rule.contract_type,
        "name": rule.name,
        "category": rule.category,
        "severity": rule.severity,
        "description": rule.description,
        "suggestion": rule.suggestion,
        "approver_role": rule.approver_role,
        "active": rule.active,
        "config": rule.config,
        "sort_order": rule.sort_order,
        "updated_at": iso(rule.updated_at),
    }


def risk_dict(risk: RiskFinding) -> dict:
    return {
        "id": risk.id,
        "rule_code": risk.rule_code,
        "title": risk.title,
        "severity": risk.severity,
        "summary": risk.summary,
        "quote": risk.quote,
        "page": risk.page,
        "clause_ref": risk.clause_ref,
        "suggestion": risk.suggestion,
        "approver_role": risk.approver_role,
        "status": risk.status,
        "status_note": risk.status_note,
        "created_at": iso(risk.created_at),
        "updated_at": iso(risk.updated_at),
    }


def version_dict(version: ContractVersion, *, include_document: bool = True) -> dict:
    payload = {
        "id": version.id,
        "version_no": version.version_no,
        "filename": version.filename,
        "mime_type": version.mime_type,
        "size_bytes": version.size_bytes,
        "sha256": version.sha256,
        "parse_mode": version.parse_mode,
        "page_count": version.page_count,
        "created_by": version.created_by,
        "created_at": iso(version.created_at),
        "risk_score": version.risk_score,
        "extracted_fields": version.extracted_fields,
        "rule_results": version.rule_results,
        "risks": [risk_dict(risk) for risk in sorted(version.risks, key=lambda item: (item.page, item.rule_code))],
    }
    if include_document:
        payload.update(
            {
                "full_text": version.full_text,
                "pages": version.pages,
                "clauses": version.clauses,
            }
        )
    return payload


def version_summary(version: ContractVersion) -> dict:
    return {
        "id": version.id,
        "version_no": version.version_no,
        "filename": version.filename,
        "page_count": version.page_count,
        "risk_score": version.risk_score,
        "created_at": iso(version.created_at),
        "created_by": version.created_by,
    }


def approval_dict(approval: Approval) -> dict:
    return {
        "id": approval.id,
        "contract_id": approval.contract_id,
        "version_id": approval.version_id,
        "reviewer": user_dict(approval.reviewer) if approval.reviewer else None,
        "decision": approval.decision,
        "comment": approval.comment,
        "created_at": iso(approval.created_at),
    }


def audit_dict(event: AuditEvent) -> dict:
    return {
        "id": event.id,
        "contract_id": event.contract_id,
        "actor": user_dict(event.actor) if event.actor else None,
        "action": event.action,
        "summary": event.summary,
        "detail": event.detail,
        "created_at": iso(event.created_at),
    }


def contract_summary(contract: Contract) -> dict:
    versions = sorted(contract.versions, key=lambda item: item.version_no)
    current = versions[-1] if versions else None
    open_risk_count = 0
    if current:
        open_risk_count = sum(1 for risk in current.risks if risk.status == "OPEN")
    return {
        "id": contract.id,
        "title": contract.title,
        "contract_type": contract.contract_type,
        "counterparty": contract.counterparty,
        "amount": contract.amount,
        "currency": contract.currency,
        "status": contract.status,
        "risk_level": contract.risk_level,
        "risk_score": current.risk_score if current else 0,
        "open_risk_count": open_risk_count,
        "latest_version_no": contract.latest_version_no,
        "version_count": len(versions),
        "page_count": contract.page_count,
        "owner": user_dict(contract.owner),
        "legal_owner": user_dict(contract.legal_owner) if contract.legal_owner else None,
        "created_at": iso(contract.created_at),
        "updated_at": iso(contract.updated_at),
    }


def contract_detail(contract: Contract) -> dict:
    versions = sorted(contract.versions, key=lambda item: item.version_no)
    current = versions[-1] if versions else None
    approvals = sorted(contract.approvals, key=lambda item: item.created_at, reverse=True)
    audits = sorted(contract.audit_events, key=lambda item: item.created_at, reverse=True)
    payload = contract_summary(contract)
    payload.update(
        {
            "current_version": version_dict(current) if current else None,
            "versions": [version_summary(version) for version in versions],
            "approvals": [approval_dict(item) for item in approvals],
            "audit_events": [audit_dict(item) for item in audits],
        }
    )
    return payload
