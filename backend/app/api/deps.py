from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import Settings
from app.models import User


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> User:
    user_id = x_user_id or "user-submitter"
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="未知用户，请选择有效角色")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]


def get_runtime_settings(request: Request) -> Settings:
    return request.app.state.settings


RuntimeSettings = Annotated[Settings, Depends(get_runtime_settings)]
