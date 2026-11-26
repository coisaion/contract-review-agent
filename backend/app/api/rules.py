from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession
from app.application.audit import record_audit
from app.application.serializers import rule_dict
from app.models import Rule
from app.schemas import RuleUpdate


router = APIRouter(prefix="/admin/rules", tags=["rules"])
VALID_CHECKERS = {
    "contains_any",
    "contains_all_groups",
    "excludes_any",
    "payment_days",
    "liability_cap",
    "renewal_notice",
    "governing_law",
    "confidentiality_term",
}


@router.patch("/{rule_id}")
def update_rule(
    rule_id: str,
    payload: RuleUpdate,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可维护规则")
    rule = db.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="规则不存在")
    changes = payload.model_dump(exclude_unset=True)
    null_fields = [key for key, value in changes.items() if value is None]
    if null_fields:
        raise HTTPException(
            status_code=422,
            detail=f"以下字段不能为 null：{', '.join(sorted(null_fields))}",
        )
    if not changes:
        raise HTTPException(status_code=400, detail="没有需要更新的字段")
    if "config" in changes:
        checker = str(changes["config"].get("checker", ""))
        if checker not in VALID_CHECKERS:
            raise HTTPException(
                status_code=422,
                detail=f"config.checker 必须是以下值之一：{', '.join(sorted(VALID_CHECKERS))}",
            )
    before = {key: getattr(rule, key) for key in changes}
    for key, value in changes.items():
        setattr(rule, key, value)
    record_audit(
        db,
        actor_id=actor.id,
        action="RULE_UPDATED",
        summary=f"更新规则「{rule.name}」",
        detail={"rule_id": rule.id, "rule_code": rule.code, "before": before, "after": changes},
    )
    db.commit()
    db.refresh(rule)
    return rule_dict(rule)
