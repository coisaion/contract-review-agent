from __future__ import annotations

from app.models import (
    Approval,
    ApprovalStep,
    AuditEvent,
    Contract,
    ContractVersion,
    ProcessingJob,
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
        "email": user.email,
        "role": user.role,
        "title": user.title,
        "initials": user.initials,
        "color": user.color,
        "is_active": user.is_active,
    }


def user_directory_dict(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "role": user.role,
        "title": user.title,
        "initials": user.initials,
        "color": user.color,
        "is_active": user.is_active,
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
        "evidence_hash": risk.evidence_hash,
        "inherited_from_risk_id": risk.inherited_from_risk_id,
        "inherited_from_version_id": risk.inherited_from_version_id,
        "inherited_at": iso(risk.inherited_at),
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
        "rule_set_version_id": version.rule_set_version_id,
        "ocr_confidence": version.ocr_confidence,
        "ocr_page_count": version.ocr_page_count,
        "parse_warnings": version.parse_warnings or [],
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
        "parse_mode": version.parse_mode,
        "ocr_confidence": version.ocr_confidence,
        "ocr_page_count": version.ocr_page_count,
        "created_at": iso(version.created_at),
        "created_by": version.created_by,
    }


def approval_dict(approval: Approval) -> dict:
    return {
        "id": approval.id,
        "contract_id": approval.contract_id,
        "version_id": approval.version_id,
        "step_id": approval.step_id,
        "round_no": approval.round_no,
        "reviewer": user_dict(approval.reviewer) if approval.reviewer else None,
        "decision": approval.decision,
        "comment": approval.comment,
        "created_at": iso(approval.created_at),
    }


def approval_step_dict(step: ApprovalStep) -> dict:
    return {
        "id": step.id,
        "version_id": step.version_id,
        "round_no": step.round_no,
        "step_no": step.step_no,
        "role_required": step.role_required,
        "assignee": user_dict(step.assignee) if step.assignee else None,
        "delegated_from": (
            user_dict(step.delegated_from) if step.delegated_from else None
        ),
        "escalated_from": (
            user_dict(step.escalated_from) if step.escalated_from else None
        ),
        "escalation_user": (
            user_dict(step.escalation_user) if step.escalation_user else None
        ),
        "escalation_after_hours": step.escalation_after_hours,
        "status": step.status,
        "due_at": iso(step.due_at),
        "started_at": iso(step.started_at),
        "completed_at": iso(step.completed_at),
        "decision": step.decision,
        "comment": step.comment,
        "reminded_at": iso(step.reminded_at),
        "escalated_at": iso(step.escalated_at),
    }


def job_dict(job: ProcessingJob) -> dict:
    return {
        "id": job.id,
        "contract_id": job.contract_id,
        "version_id": job.version_id,
        "kind": job.kind,
        "status": job.status,
        "progress": job.progress,
        "error": job.error,
        "attempts": job.attempts,
        "created_at": iso(job.created_at),
        "started_at": iso(job.started_at),
        "completed_at": iso(job.completed_at),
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
    current_step = next(
        (
            step
            for step in contract.approval_steps
            if step.id == contract.current_approval_step_id
        ),
        None,
    )
    return {
        "id": contract.id,
        "title": contract.title,
        "contract_type": contract.contract_type,
        "counterparty": contract.counterparty,
        "amount": contract.amount,
        "currency": contract.currency,
        "status": contract.status,
        "processing_status": contract.processing_status,
        "risk_level": contract.risk_level,
        "risk_score": current.risk_score if current else 0,
        "open_risk_count": open_risk_count,
        "latest_version_no": contract.latest_version_no,
        "version_count": len(versions),
        "page_count": contract.page_count,
        "owner": user_dict(contract.owner),
        "legal_owner": user_dict(contract.legal_owner) if contract.legal_owner else None,
        "assigned_legal": user_dict(contract.assigned_legal) if contract.assigned_legal else None,
        "due_at": iso(contract.due_at),
        "approval_round": contract.approval_round,
        "approval_template_id": contract.approval_template_id,
        "approval_template_name": (
            contract.approval_template.name if contract.approval_template else None
        ),
        "current_approval_step_id": contract.current_approval_step_id,
        "current_step_role": current_step.role_required if current_step else None,
        "current_step_assignee": (
            user_dict(current_step.assignee) if current_step and current_step.assignee else None
        ),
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
            "approval_steps": [
                approval_step_dict(item)
                for item in sorted(
                    contract.approval_steps,
                    key=lambda step: (step.round_no, step.step_no),
                )
            ],
            "current_approval_step": next(
                (
                    approval_step_dict(item)
                    for item in contract.approval_steps
                    if item.id == contract.current_approval_step_id
                ),
                None,
            ),
            "processing_jobs": [job_dict(item) for item in contract.processing_jobs],
            "audit_events": [audit_dict(item) for item in audits],
        }
    )
    return payload
