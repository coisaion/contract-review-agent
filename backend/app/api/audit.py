from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.auth.permissions import can_view_global_audit
from app.application.serializers import audit_dict
from app.models import AuditEvent


router = APIRouter(prefix="/audit-events", tags=["audit"])


@router.get("")
def list_audit_events(
    db: DbSession,
    actor: CurrentUser,
    contract_id: str | None = None,
    limit: int = 100,
) -> list[dict]:
    if not can_view_global_audit(actor):
        raise HTTPException(status_code=403, detail="仅管理员可查看全局审计日志")
    limit = min(max(limit, 1), 500)
    statement = (
        select(AuditEvent)
        .options(selectinload(AuditEvent.actor))
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
    )
    if contract_id:
        statement = statement.where(AuditEvent.contract_id == contract_id)
    return [audit_dict(event) for event in db.scalars(statement)]
