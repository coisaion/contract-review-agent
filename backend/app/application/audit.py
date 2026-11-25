from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent


def record_audit(
    db: Session,
    *,
    actor_id: str,
    action: str,
    summary: str,
    contract_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        id=f"aud_{uuid.uuid4().hex[:12]}",
        contract_id=contract_id,
        actor_id=actor_id,
        action=action,
        summary=summary[:300],
        detail=detail or {},
    )
    db.add(event)
    return event
