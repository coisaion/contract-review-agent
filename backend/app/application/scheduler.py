from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.audit import record_audit
from app.application.notifications import create_notification
from app.config import Settings
from app.constants import LEAD_ROLES, ROLE_ADMIN, ROLE_LEGAL_LEAD
from app.models import ApprovalStep, Contract, User, utc_now


def process_approval_deadlines(db: Session, settings: Settings) -> int:
    now = utc_now()
    admin = db.scalar(select(User).where(User.role == ROLE_ADMIN).limit(1))
    lead = db.scalar(
        select(User)
        .where(User.role == ROLE_LEGAL_LEAD, User.is_active.is_(True))
        .order_by(User.created_at)
        .limit(1)
    )
    steps = list(
        db.scalars(
            select(ApprovalStep)
            .join(Contract, ApprovalStep.contract_id == Contract.id)
            .where(
                ApprovalStep.status == "PENDING",
                Contract.status == "PENDING_REVIEW",
            )
            .with_for_update(skip_locked=True, of=ApprovalStep)
        )
    )
    changed = 0
    notification_horizon = now + timedelta(hours=24)
    for step in steps:
        due_at = step.due_at
        escalation_target = (
            db.get(User, step.escalation_user_id)
            if step.escalation_user_id
            else lead
        )
        if step.started_at and step.escalation_after_hours is not None:
            configured_due = step.started_at + timedelta(
                hours=step.escalation_after_hours
            )
            due_at = configured_due if due_at is None else min(due_at, configured_due)
        elif due_at is None and step.started_at:
            due_at = step.started_at + timedelta(
                hours=settings.approval_escalation_hours
            )
        if due_at is None:
            continue
        aware_due = due_at if due_at.tzinfo else due_at.replace(tzinfo=now.tzinfo)
        if aware_due <= notification_horizon and step.reminded_at is None and step.assignee_id:
            step.reminded_at = now
            create_notification(
                db,
                user_id=step.assignee_id,
                contract_id=step.contract_id,
                notification_type="APPROVAL_DUE_SOON",
                title="审批即将到期",
                message=f"审批步骤将在 {aware_due.isoformat()} 到期。",
                dedupe_key=f"due-soon:{step.id}",
            )
            changed += 1
        if aware_due > now or step.escalated_at is not None:
            continue
        if (
            escalation_target is None
            or not escalation_target.is_active
            or escalation_target.role not in LEAD_ROLES
        ):
            continue
        old_assignee = step.assignee_id
        step.escalated_from_id = old_assignee
        step.escalated_at = now
        step.role_required = escalation_target.role
        step.assignee_id = escalation_target.id
        step.reminded_at = now
        create_notification(
            db,
            user_id=escalation_target.id,
            contract_id=step.contract_id,
            notification_type="APPROVAL_ESCALATED",
            title="审批已超时升级",
            message=f"超时审批已升级至 {escalation_target.name}。",
            dedupe_key=f"escalated:{step.id}",
        )
        if admin:
            record_audit(
                db,
                actor_id=admin.id,
                contract_id=step.contract_id,
                action="APPROVAL_ESCALATED",
                summary="审批超时，系统自动升级至法务主管",
                detail={
                    "step_id": step.id,
                    "from_user_id": old_assignee,
                    "to_user_id": escalation_target.id,
                    "due_at": aware_due.isoformat(),
                },
            )
        changed += 1
    if changed:
        db.commit()
    return changed
