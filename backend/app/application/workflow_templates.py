from __future__ import annotations

import uuid
from datetime import timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import (
    LEAD_ROLES,
    RISK_LEVELS,
    ROLE_ADMIN,
    WORKFLOW_STEP_ROLES,
)
from app.models import ApprovalTemplate, Contract, User, utc_now


VALID_STEP_ROLES = WORKFLOW_STEP_ROLES
VALID_RISK_LEVELS = RISK_LEVELS


def _matches(conditions: dict, contract: Contract) -> bool:
    risk_levels = conditions.get("risk_levels")
    if risk_levels and contract.risk_level not in risk_levels:
        return False
    amount = contract.amount or 0
    if "amount_gte" in conditions and amount < float(conditions["amount_gte"]):
        return False
    if "amount_lt" in conditions and amount >= float(conditions["amount_lt"]):
        return False
    return True


def _conditions_summary(conditions: dict) -> str:
    parts: list[str] = []
    risk_levels = conditions.get("risk_levels") or []
    if risk_levels:
        labels = {
            "HIGH": "高风险",
            "MEDIUM": "中风险",
            "LOW": "低风险",
            "CLEAR": "无风险",
        }
        parts.append("风险等级为" + "、".join(labels.get(item, item) for item in risk_levels))
    if "amount_gte" in conditions:
        parts.append(f"金额不低于 {conditions['amount_gte']:,.0f} 元")
    if "amount_lt" in conditions:
        parts.append(f"金额低于 {conditions['amount_lt']:,.0f} 元")
    return "，".join(parts) if parts else "适用于全部合同"


def _sortable_datetime(value) -> float:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


class WorkflowTemplateService:
    def __init__(self, db: Session):
        self.db = db

    def match(self, contract: Contract) -> ApprovalTemplate | None:
        templates = self.db.scalars(
            select(ApprovalTemplate)
            .where(
                ApprovalTemplate.contract_type == contract.contract_type,
                ApprovalTemplate.active.is_(True),
            )
            .order_by(
                ApprovalTemplate.priority,
                ApprovalTemplate.created_at,
                ApprovalTemplate.id,
            )
        )
        for template in templates:
            if _matches(template.conditions or {}, contract):
                return template
        return None

    def list(self) -> list[ApprovalTemplate]:
        return list(
            self.db.scalars(
                select(ApprovalTemplate).order_by(
                    ApprovalTemplate.contract_type,
                    ApprovalTemplate.priority,
                    ApprovalTemplate.created_at,
                )
            )
        )

    def create(
        self,
        *,
        actor: User,
        values: dict,
    ) -> ApprovalTemplate:
        if actor.role != ROLE_ADMIN:
            raise HTTPException(status_code=403, detail="仅管理员可维护审批模板")
        self.validate_conditions(values.get("conditions", {}))
        self.validate_steps(values["steps"])
        template = ApprovalTemplate(
            id=f"tpl_{uuid.uuid4().hex[:12]}",
            created_by=actor.id,
            **values,
        )
        self.db.add(template)
        self.db.flush()
        return template

    def update(
        self,
        template_id: str,
        *,
        actor: User,
        changes: dict,
    ) -> ApprovalTemplate:
        if actor.role != ROLE_ADMIN:
            raise HTTPException(status_code=403, detail="仅管理员可维护审批模板")
        template = self.db.get(ApprovalTemplate, template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="审批模板不存在")
        if "steps" in changes:
            self.validate_steps(changes["steps"])
        if "conditions" in changes:
            self.validate_conditions(changes["conditions"])
        for key in ("name", "priority", "active", "conditions", "steps"):
            if key in changes:
                if changes[key] is None:
                    raise HTTPException(status_code=422, detail=f"{key} 不能为 null")
                setattr(template, key, changes[key])
        return template

    def preview(
        self,
        *,
        actor: User,
        contract_id: str,
        values: dict,
        template_id: str | None = None,
    ) -> dict:
        if actor.role != ROLE_ADMIN:
            raise HTTPException(status_code=403, detail="仅管理员可测试审批模板")
        contract = self.db.get(Contract, contract_id)
        if contract is None:
            raise HTTPException(status_code=404, detail="合同不存在")
        self.validate_conditions(values.get("conditions", {}))
        self.validate_steps(values["steps"])

        existing_template = self.db.get(ApprovalTemplate, template_id) if template_id else None
        candidate = {
            "id": template_id or "~preview",
            "name": values["name"],
            "contract_type": values["contract_type"],
            "priority": values["priority"],
            "active": values["active"],
            "conditions": values.get("conditions", {}),
            "steps": values["steps"],
            "created_at": existing_template.created_at if existing_template else utc_now(),
        }
        existing = list(
            self.db.scalars(
                select(ApprovalTemplate).where(
                    ApprovalTemplate.contract_type == candidate["contract_type"],
                    ApprovalTemplate.active.is_(True),
                    ApprovalTemplate.id != template_id if template_id else True,
                )
            )
        )
        candidates = [
            (
                item.priority,
                item.created_at,
                {
                    "id": item.id,
                    "name": item.name,
                    "priority": item.priority,
                    "conditions": item.conditions,
                    "steps": item.steps,
                    "source": "existing",
                },
            )
            for item in existing
        ]
        if candidate["active"] and candidate["contract_type"] == contract.contract_type:
            candidates.append(
                (
                    candidate["priority"],
                    candidate["created_at"],
                    {**candidate, "source": "candidate"},
                )
            )
        winner = None
        for _priority, _created_at, item in sorted(
            candidates,
            key=lambda entry: (
                entry[0],
                _sortable_datetime(entry[1]),
                entry[2]["id"],
            ),
        ):
            if _matches(item["conditions"], contract):
                winner = item
                break

        candidate_matches = (
            candidate["contract_type"] == contract.contract_type
            and _matches(candidate["conditions"], contract)
        )
        selected_by_candidate = bool(
            winner
            and winner["source"] == "candidate"
            and winner.get("id") == candidate["id"]
        )
        blocked_by = None
        if candidate_matches and winner and not selected_by_candidate:
            blocked_by = {
                key: winner.get(key)
                for key in ("id", "name", "priority")
            }
        reason = _conditions_summary(candidate["conditions"])
        if candidate["contract_type"] != contract.contract_type:
            reason = "候选模板的合同类型与测试合同不一致"
        elif not candidate["active"]:
            reason = "候选模板未启用，不会参与匹配"
        elif blocked_by:
            if blocked_by["priority"] < candidate["priority"]:
                reason = f"条件匹配，但被更高优先级的「{blocked_by['name']}」覆盖"
            else:
                reason = f"条件匹配，但与「{blocked_by['name']}」优先级相同，当前排序会先使用后者"
        elif selected_by_candidate:
            reason = "条件匹配，当前没有更高优先级的冲突模板"
        elif not candidate_matches:
            reason = "合同不满足当前模板条件"

        return {
            "contract": {
                "id": contract.id,
                "title": contract.title,
                "contract_type": contract.contract_type,
                "counterparty": contract.counterparty,
                "amount": contract.amount,
                "risk_level": contract.risk_level,
            },
            "candidate_matches": candidate_matches,
            "would_be_selected": selected_by_candidate,
            "blocked_by": blocked_by,
            "selected_template": (
                {
                    key: winner.get(key)
                    for key in ("id", "name", "priority", "steps", "source")
                }
                if winner
                else None
            ),
            "conditions_summary": _conditions_summary(candidate["conditions"]),
            "reason": reason,
        }

    @staticmethod
    def validate_conditions(conditions: dict) -> None:
        if not isinstance(conditions, dict):
            raise HTTPException(status_code=422, detail="审批条件必须是对象")
        allowed = {"risk_levels", "amount_gte", "amount_lt"}
        unknown = set(conditions) - allowed
        if unknown:
            raise HTTPException(
                status_code=422,
                detail=f"不支持的审批条件：{', '.join(sorted(unknown))}",
            )
        risk_levels = conditions.get("risk_levels")
        if risk_levels is not None:
            if not isinstance(risk_levels, list) or not risk_levels:
                raise HTTPException(status_code=422, detail="risk_levels 必须是非空数组")
            if any(level not in VALID_RISK_LEVELS for level in risk_levels):
                raise HTTPException(status_code=422, detail="risk_levels 包含无效值")
        for key in ("amount_gte", "amount_lt"):
            if key not in conditions:
                continue
            value = conditions[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise HTTPException(status_code=422, detail=f"{key} 必须是非负数字")
        if (
            "amount_gte" in conditions
            and "amount_lt" in conditions
            and conditions["amount_gte"] >= conditions["amount_lt"]
        ):
            raise HTTPException(status_code=422, detail="金额区间无效")

    def validate_steps(self, steps: list[dict]) -> None:
        if not isinstance(steps, list) or not steps:
            raise HTTPException(status_code=422, detail="审批模板至少需要一个步骤")
        seen_roles: set[str] = set()
        for step in steps:
            if not isinstance(step, dict):
                raise HTTPException(status_code=422, detail="审批步骤必须是对象")
            role = step.get("role")
            if role not in VALID_STEP_ROLES:
                raise HTTPException(status_code=422, detail="审批步骤角色无效")
            if role in seen_roles:
                raise HTTPException(status_code=422, detail="同一审批模板不能重复同一角色组")
            seen_roles.add(role)
            user_id = step.get("user_id")
            if user_id is not None:
                user = self.db.get(User, user_id)
                if user is None or not user.is_active or user.role != role:
                    raise HTTPException(
                        status_code=422,
                        detail="步骤指定审批人必须是该角色组中的有效用户",
                    )
            escalation_user_id = step.get("escalate_to_user_id")
            if escalation_user_id is not None:
                escalation_user = self.db.get(User, escalation_user_id)
                if (
                    escalation_user is None
                    or not escalation_user.is_active
                    or escalation_user.role not in LEAD_ROLES
                ):
                    raise HTTPException(
                        status_code=422,
                        detail="升级审批人必须是有效的法务主管或管理员",
                    )
            timeout_hours = step.get("timeout_hours")
            if timeout_hours is not None and (
                isinstance(timeout_hours, bool)
                or not isinstance(timeout_hours, (int, float))
                or timeout_hours <= 0
                or timeout_hours > 2160
            ):
                raise HTTPException(
                    status_code=422,
                    detail="timeout_hours 必须在 0 到 2160 小时之间",
                )

    @staticmethod
    def template_dict(template: ApprovalTemplate) -> dict:
        return {
            "id": template.id,
            "name": template.name,
            "contract_type": template.contract_type,
            "priority": template.priority,
            "active": template.active,
            "conditions": template.conditions,
            "steps": template.steps,
            "created_at": template.created_at.isoformat(),
            "updated_at": template.updated_at.isoformat(),
        }
