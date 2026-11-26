from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import Settings
from app.auth.service import AuthService, SESSION_COOKIE
from app.models import User


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    request: Request,
) -> User:
    settings: Settings = request.app.state.settings
    user = AuthService(db, settings).resolve_session(request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]


def get_runtime_settings(request: Request) -> Settings:
    return request.app.state.settings


RuntimeSettings = Annotated[Settings, Depends(get_runtime_settings)]
