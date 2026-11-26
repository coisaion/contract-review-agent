from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, utc_now


def create_notification(
    db: Session,
    *,
    user_id: str,
    contract_id: str | None,
    notification_type: str,
    title: str,
    message: str,
    dedupe_key: str | None = None,
) -> Notification | None:
    if dedupe_key:
        existing = db.scalar(
            select(Notification).where(Notification.dedupe_key == dedupe_key)
        )
        if existing:
            return existing
    item = Notification(
        id=f"ntf_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        contract_id=contract_id,
        type=notification_type,
        title=title[:160],
        message=message,
        dedupe_key=dedupe_key,
        created_at=utc_now(),
    )
    db.add(item)
    return item


def notification_dict(item: Notification) -> dict:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "contract_id": item.contract_id,
        "type": item.type,
        "title": item.title,
        "message": item.message,
        "read": item.read_at is not None,
        "read_at": item.read_at.isoformat() if item.read_at else None,
        "created_at": item.created_at.isoformat(),
    }
