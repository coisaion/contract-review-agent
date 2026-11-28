from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentSession, CurrentUser, DbSession
from app.application.notifications import notification_dict
from app.models import AuthSession, Notification, utc_now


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


def _session_is_valid(db, session_id: str, user_id: str) -> bool:
    session = db.get(AuthSession, session_id)
    if session is None or session.user_id != user_id or session.revoked_at is not None:
        return False
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utc_now():
        return False
    return session.user is not None and session.user.is_active


def _notification_snapshot(
    session_factory,
    session_id: str,
    user_id: str,
    since: datetime | None,
) -> dict | None:
    with session_factory() as db:
        if not _session_is_valid(db, session_id, user_id):
            return None
        statement = (
            select(Notification)
            .where(Notification.user_id == user_id)
            .options(selectinload(Notification.contract))
            .order_by(Notification.created_at.desc())
            .limit(80)
        )
        if since is not None:
            statement = statement.where(Notification.created_at > since)
        items = list(db.scalars(statement))
        unread_count = len(
            list(
                db.scalars(
                    select(Notification.id).where(
                        Notification.user_id == user_id,
                        Notification.read_at.is_(None),
                    )
                )
            )
        )
        return {
            "items": [notification_dict(item) for item in items],
            "unread_count": unread_count,
        }


@router.get("/stream")
async def stream_notifications(
    request: Request,
    session: CurrentSession,
) -> StreamingResponse:
    session_factory = request.app.state.session_factory
    user_id = session.user_id
    session_id = session.id

    async def events():
        since = None
        last_heartbeat = 0.0
        while True:
            if await request.is_disconnected():
                break
            snapshot = await asyncio.to_thread(
                _notification_snapshot,
                session_factory,
                session_id,
                user_id,
                since,
            )
            if snapshot is None:
                break
            if snapshot["items"]:
                created = [
                    item["created_at"]
                    for item in snapshot["items"]
                    if item.get("created_at")
                ]
                if created:
                    since = datetime.fromisoformat(max(created))
                    if since.tzinfo is None:
                        since = since.replace(tzinfo=timezone.utc)
                yield (
                    "event: notifications\n"
                    f"data: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                )
            elif last_heartbeat == 0:
                yield "event: ready\ndata: {}\n\n"
            last_heartbeat += 1
            if last_heartbeat >= 1:
                yield "event: heartbeat\ndata: {}\n\n"
                last_heartbeat = 0
            await asyncio.sleep(4)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
