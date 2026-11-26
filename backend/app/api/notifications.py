from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.application.notifications import notification_dict
from app.models import Notification, utc_now


router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    db: DbSession,
    actor: CurrentUser,
    unread_only: bool = False,
    limit: int = 50,
) -> dict:
    statement = (
        select(Notification)
        .where(Notification.user_id == actor.id)
        .options(selectinload(Notification.contract))
        .order_by(Notification.created_at.desc())
        .limit(min(max(limit, 1), 200))
    )
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    items = list(db.scalars(statement))
    unread_count = len(
        list(
            db.scalars(
                select(Notification.id).where(
                    Notification.user_id == actor.id,
                    Notification.read_at.is_(None),
                )
            )
        )
    )
    return {
        "items": [notification_dict(item) for item in items],
        "unread_count": unread_count,
    }


@router.post("/{notification_id}/read")
def mark_read(notification_id: str, db: DbSession, actor: CurrentUser) -> dict:
    item = db.get(Notification, notification_id)
    if item is None or item.user_id != actor.id:
        raise HTTPException(status_code=404, detail="通知不存在")
    if item.read_at is None:
        item.read_at = utc_now()
        db.commit()
    return notification_dict(item)


@router.post("/read-all")
def mark_all_read(db: DbSession, actor: CurrentUser) -> dict:
    items = list(
        db.scalars(
            select(Notification).where(
                Notification.user_id == actor.id,
                Notification.read_at.is_(None),
            )
        )
    )
    now = utc_now()
    for item in items:
        item.read_at = now
    db.commit()
    return {"ok": True, "count": len(items)}
