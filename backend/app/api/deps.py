from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import Settings
from app.auth.service import AuthService, SESSION_COOKIE
from app.models import AuthSession, User


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_current_session(
    db: Annotated[Session, Depends(get_db)],
    request: Request,
) -> AuthSession:
    settings: Settings = request.app.state.settings
    auth = AuthService(db, settings)
    session = auth.get_session(request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise HTTPException(status_code=401, detail="请先登录")
    if request.method not in SAFE_METHODS and not auth.csrf_valid(
        session,
        request.headers.get("x-csrf-token"),
    ):
        raise HTTPException(status_code=403, detail="CSRF 校验失败，请刷新页面后重试")
    return session


def get_current_user(
    session: Annotated[AuthSession, Depends(get_current_session)],
) -> User:
    if session.user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return session.user


CurrentSession = Annotated[AuthSession, Depends(get_current_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]


def get_runtime_settings(request: Request) -> Settings:
    return request.app.state.settings


RuntimeSettings = Annotated[Settings, Depends(get_runtime_settings)]
