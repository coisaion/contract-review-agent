from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, RuntimeSettings
from app.application.serializers import user_dict
from app.auth.service import AuthService, SESSION_COOKIE
from app.models import AuthSession
from app.schemas import ChangePasswordRequest, LoginRequest
from fastapi import Request


router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str, settings) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=settings.session_hours * 3600,
        path="/",
    )


@router.post("/login")
def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
) -> dict:
    user, token = AuthService(db, settings).authenticate(
        email=payload.email,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_session_cookie(response, token, settings)
    return {"user": user_dict(user)}


@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
) -> dict:
    AuthService(db, settings).logout(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(actor: CurrentUser) -> dict:
    return {"user": user_dict(actor)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    AuthService(db, settings).change_password(
        actor,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True, "message": "密码已修改，请重新登录"}


@router.get("/sessions")
def list_sessions(db: DbSession, actor: CurrentUser) -> list[dict]:
    sessions = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == actor.id, AuthSession.revoked_at.is_(None))
        .order_by(AuthSession.created_at.desc())
    )
    return [
        {
            "id": item.id,
            "created_at": item.created_at.isoformat(),
            "expires_at": item.expires_at.isoformat(),
            "user_agent": item.user_agent,
            "ip_address": item.ip_address,
        }
        for item in sessions
    ]
