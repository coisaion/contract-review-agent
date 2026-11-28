from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException

from app.api.deps import CurrentUser, DbSession
from app.auth.permissions import can_manage_rules
from app.constants import LEAD_ROLES, ROLE_LEGAL
from app.schemas import (
    RuleSetDraftCreate,
    RuleSetPublishRequest,
    RuleSetSimulationRequest,
)
from app.services.rule_sets import RuleSetService


router = APIRouter(prefix="/rule-sets", tags=["rule-sets"])


@router.get("")
def list_rule_sets(db: DbSession, actor: CurrentUser) -> list[dict]:
    if actor.role not in {*LEAD_ROLES, ROLE_LEGAL}:
        raise HTTPException(status_code=403, detail="无权查看规则集")
    return RuleSetService(db).list_rule_sets()


@router.post("/{contract_type}/drafts", status_code=201)
def create_draft(
    contract_type: str,
    payload: RuleSetDraftCreate,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    if not can_manage_rules(actor):
        raise HTTPException(status_code=403, detail="仅管理员可创建规则集草稿")
    return RuleSetService(db).create_draft(
        contract_type=contract_type.upper(),
        actor=actor,
        name=payload.name,
        notes=payload.notes,
        rules=payload.rules,
        base_version_id=payload.base_version_id,
    )


@router.patch("/versions/{version_id}")
def update_draft(
    version_id: str,
    db: DbSession,
    actor: CurrentUser,
    changes: dict = Body(...),
) -> dict:
    if not can_manage_rules(actor):
        raise HTTPException(status_code=403, detail="仅管理员可修改规则集草稿")
    return RuleSetService(db).update_draft(version_id, actor=actor, changes=changes)


@router.post("/versions/{version_id}/simulate")
def simulate_version(
    version_id: str,
    payload: RuleSetSimulationRequest,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    if not can_manage_rules(actor):
        raise HTTPException(status_code=403, detail="仅管理员可模拟规则集")
    return RuleSetService(db).simulate(
        version_id,
        actor=actor,
        contract_ids=payload.contract_ids,
    )


@router.post("/versions/{version_id}/publish")
def publish_version(
    version_id: str,
    payload: RuleSetPublishRequest,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    if not can_manage_rules(actor):
        raise HTTPException(status_code=403, detail="仅管理员可发布规则集")
    return RuleSetService(db).publish(
        version_id,
        actor=actor,
        notes=payload.notes,
    )
