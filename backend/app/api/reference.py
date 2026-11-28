from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, RuntimeSettings
from app.application.serializers import rule_dict, user_directory_dict
from app.models import Rule, User


router = APIRouter(tags=["reference"])


@router.get("/users")
def list_users(db: DbSession, _actor: CurrentUser) -> list[dict]:
    users = list(
        db.scalars(
            select(User)
            .where(User.is_active.is_(True))
            .order_by(User.created_at)
        )
    )
    return [user_directory_dict(user) for user in users]


@router.get("/system/config")
def system_config(
    _actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    return {
        "max_upload_mb": settings.max_upload_mb,
    }


@router.get("/rules")
def list_rules(
    db: DbSession,
    _actor: CurrentUser,
    contract_type: str | None = None,
) -> list[dict]:
    statement = select(Rule).order_by(Rule.contract_type, Rule.sort_order)
    if contract_type:
        statement = statement.where(Rule.contract_type == contract_type)
    return [rule_dict(rule) for rule in db.scalars(statement)]
