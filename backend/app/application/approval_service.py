from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.audit import record_audit
from app.application.notifications import create_notification
from app.application.workflow_templates import WorkflowTemplateService
from app.constants import (
    APPROVAL_ROLE_LABELS,
    LEAD_ROLES,
    ROLE_ADMIN,
    ROLE_LEGAL,
)
from app.models import Approval, ApprovalStep, Contract, User, utc_now


ROLE_LABELS = APPROVAL_ROLE_LABELS


def _user_for_role(db: Session, role: str, preferred_id: str | None = None) -> User:
    if preferred_id is not None:
        preferred = db.get(User, preferred_id)
        if preferred is None:
            raise HTTPException(status_code=422, detail=f"指定的{ROLE_LABELS.get(role, role)}用户不存在")
        if preferred.role != role:
            raise HTTPException(
                status_code=422,
                detail=f"指定用户角色不是{ROLE_LABELS.get(role, role)}",
            )
        if not preferred.is_active:
            raise HTTPException(
                status_code=422,
                detail=f"指定的{ROLE_LABELS.get(role, role)}用户已停用",
            )
        return preferred
    user = db.scalar(
        select(User)
        .where(User.role == role, User.is_active.is_(True))
        .order_by(User.created_at)
        .limit(1)
    )
    if user is None:
        raise HTTPException(status_code=409, detail=f"系统没有可用的{ROLE_LABELS.get(role, role)}用户")
    return user


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class ApprovalService:
    def __init__(self, db: Session):
        self.db = db

    def submit(
        self,
        *,
        contract: Contract,
        actor: User,
        comment: str,
        assigned_legal_id: str | None = None,
        due_at: datetime | None = None,
    ) -> Contract:
        if contract.owner_id != actor.id and actor.role != ROLE_ADMIN:
            raise HTTPException(status_code=403, detail="仅提交人或管理员可提交审批")
        if contract.status in {"PENDING_REVIEW", "APPROVED"}:
            raise HTTPException(status_code=409, detail="当前合同不能重复提交审批")
        if contract.processing_status != "COMPLETED":
            raise HTTPException(status_code=409, detail="合同仍在处理中，请完成后再提交")
        current_version = max(contract.versions, key=lambda item: item.version_no)
        preferred_legal_id = (
            assigned_legal_id if assigned_legal_id is not None else contract.assigned_legal_id
        )
        legal_user = _user_for_role(self.db, ROLE_LEGAL, preferred_legal_id)
        contract.assigned_legal_id = legal_user.id
        contract.legal_owner_id = legal_user.id
        contract.due_at = due_at
        contract.approval_round += 1
        contract.status = "PENDING_REVIEW"

        template = WorkflowTemplateService(self.db).match(contract)
        if template is None:
            raise HTTPException(
                status_code=409,
                detail="当前合同没有匹配的审批模板，请先在审批流程中完成配置",
            )
        configured_steps = list(template.steps)
        contract.approval_template_id = template.id

        for index, configured in enumerate(configured_steps, start=1):
            role = configured["role"]
            preferred_user = configured.get("user_id")
            if role == ROLE_LEGAL and not preferred_user:
                assignee = legal_user
            else:
                assignee = _user_for_role(self.db, role, preferred_user)
            escalation_user_id = configured.get("escalate_to_user_id")
            if escalation_user_id is not None:
                escalation_user = self.db.get(User, escalation_user_id)
                if (
                    escalation_user is None
                    or not escalation_user.is_active
                    or escalation_user.role not in LEAD_ROLES
                ):
                    raise HTTPException(
                        status_code=422,
                        detail="审批模板中的升级审批人无效",
                    )
            step = ApprovalStep(
                id=f"stp_{uuid.uuid4().hex[:12]}",
                contract_id=contract.id,
                version_id=current_version.id,
                round_no=contract.approval_round,
                step_no=index,
                role_required=role,
                assignee_id=assignee.id,
                escalation_user_id=escalation_user_id,
                escalation_after_hours=configured.get("timeout_hours"),
                status="PENDING" if index == 1 else "WAITING",
                due_at=due_at,
                started_at=utc_now() if index == 1 else None,
            )
            contract.approval_steps.append(step)
            if index == 1:
                contract.current_approval_step_id = step.id
        self.db.flush()
        first = next(item for item in contract.approval_steps if item.step_no == 1)
        create_notification(
            self.db,
            user_id=first.assignee_id,
            contract_id=contract.id,
            notification_type="APPROVAL_ASSIGNED",
            title="新的合同审批待办",
            message=f"合同《{contract.title}》已提交，等待你完成审批。",
            dedupe_key=f"assigned:{first.id}",
        )
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="APPROVAL_SUBMITTED",
            summary=f"提交第 {contract.approval_round} 轮审批：{comment}",
            detail={
                "round_no": contract.approval_round,
                "steps": [
                    {
                        "step_no": item.step_no,
                        "role": item.role_required,
                        "assignee_id": item.assignee_id,
                    }
                    for item in contract.approval_steps
                    if item.round_no == contract.approval_round
                ],
            },
        )
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(
                status_code=409,
                detail="合同已被其他请求提交审批，请刷新后查看",
            ) from exc
        return contract

    def transfer(
        self,
        *,
        contract: Contract,
        actor: User,
        step_id: str,
        target_user_id: str,
        note: str,
    ) -> Contract:
        step = next(
            (item for item in contract.approval_steps if item.id == step_id),
            None,
        )
        if step is None:
            raise HTTPException(status_code=404, detail="审批步骤不存在")
        if step.status != "PENDING" or contract.status != "PENDING_REVIEW":
            raise HTTPException(status_code=409, detail="只有处理中的审批步骤可以转交")
        if actor.role != ROLE_ADMIN and actor.id != step.assignee_id:
            raise HTTPException(status_code=403, detail="只有当前审批人或管理员可转交")
        target = self.db.get(User, target_user_id)
        if target is None or not target.is_active or target.role != step.role_required:
            raise HTTPException(status_code=422, detail="转交对象必须是同角色的有效用户")
        old_assignee = step.assignee_id
        step.delegated_from_id = old_assignee
        step.assignee_id = target.id
        if step.role_required == ROLE_LEGAL:
            contract.assigned_legal_id = target.id
            contract.legal_owner_id = target.id
        create_notification(
            self.db,
            user_id=target.id,
            contract_id=contract.id,
            notification_type="APPROVAL_DELEGATED",
            title="合同审批已转交给你",
            message=f"合同《{contract.title}》的审批已转交：{note}",
            dedupe_key=f"delegated:{step.id}:{target.id}",
        )
        if old_assignee and old_assignee != target.id:
            create_notification(
                self.db,
                user_id=old_assignee,
                contract_id=contract.id,
                notification_type="APPROVAL_DELEGATED_OUT",
                title="审批已转交",
                message=f"合同《{contract.title}》审批已转交给 {target.name}。",
            )
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="APPROVAL_STEP_TRANSFERRED",
            summary=f"审批步骤转交给 {target.name}",
            detail={
                "step_id": step.id,
                "from_user_id": old_assignee,
                "to_user_id": target.id,
                "note": note,
            },
        )
        self.db.commit()
        return contract

    def assign(
        self,
        *,
        contract: Contract,
        actor: User,
        assigned_legal_id: str,
        due_at: datetime | None,
    ) -> Contract:
        if actor.role not in LEAD_ROLES:
            raise HTTPException(status_code=403, detail="仅法务主管或管理员可指派法务")
        legal = self.db.get(User, assigned_legal_id)
        if legal is None or legal.role != ROLE_LEGAL or not legal.is_active:
            raise HTTPException(status_code=422, detail="指派的用户不是有效法务")
        contract.assigned_legal_id = legal.id
        contract.legal_owner_id = legal.id
        if due_at is not None:
            contract.due_at = due_at
        current = next(
            (
                step
                for step in contract.approval_steps
                if step.id == contract.current_approval_step_id
            ),
            None,
        )
        if current and current.role_required == ROLE_LEGAL and current.status in {"PENDING", "WAITING"}:
            current.assignee_id = legal.id
            if due_at is not None:
                current.due_at = due_at
            create_notification(
                self.db,
                user_id=legal.id,
                contract_id=contract.id,
                notification_type="APPROVAL_ASSIGNED",
                title="合同审批已指派给你",
                message=f"合同《{contract.title}》已指派给你处理。",
                dedupe_key=f"reassigned:{current.id}:{legal.id}",
            )
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="LEGAL_ASSIGNED",
            summary=f"将合同法务负责人指派给 {legal.name}",
            detail={"assigned_legal_id": legal.id, "due_at": due_at.isoformat() if due_at else None},
        )
        self.db.commit()
        return contract

    def decide(
        self,
        *,
        contract: Contract,
        actor: User,
        decision: str,
        comment: str,
    ) -> Contract:
        if contract.status != "PENDING_REVIEW":
            raise HTTPException(status_code=409, detail="当前合同不在待审批状态")
        if actor.id == contract.owner_id:
            raise HTTPException(status_code=403, detail="提交人不能审批自己提交的合同")
        current = next(
            (
                step
                for step in contract.approval_steps
                if step.id == contract.current_approval_step_id
            ),
            None,
        )
        if current is None or current.status != "PENDING":
            raise HTTPException(status_code=409, detail="当前没有可处理的审批步骤")
        if actor.role != ROLE_ADMIN:
            if actor.role != current.role_required:
                raise HTTPException(status_code=403, detail="当前审批步骤不属于你的角色")
            if current.assignee_id and current.assignee_id != actor.id:
                raise HTTPException(status_code=403, detail="当前审批步骤未指派给你")

        current.status = "COMPLETED"
        current.decision = decision
        current.comment = comment
        current.completed_at = utc_now()
        approval = Approval(
            id=f"apr_{uuid.uuid4().hex[:12]}",
            contract_id=contract.id,
            version_id=current.version_id,
            reviewer_id=actor.id,
            step_id=current.id,
            round_no=current.round_no,
            decision=decision,
            comment=comment,
        )
        contract.approvals.append(approval)
        self.db.add(approval)

        if decision == "RETURNED":
            contract.status = "CHANGES_REQUESTED"
            for step in contract.approval_steps:
                if step.round_no == current.round_no and step.status in {"WAITING", "PENDING"}:
                    step.status = "CANCELLED"
            contract.current_approval_step_id = None
            create_notification(
                self.db,
                user_id=contract.owner_id,
                contract_id=contract.id,
                notification_type="CONTRACT_RETURNED",
                title="合同被退回修订",
                message=f"合同《{contract.title}》被退回：{comment}",
            )
        elif decision == "REJECTED":
            contract.status = "REJECTED"
            for step in contract.approval_steps:
                if step.round_no == current.round_no and step.status in {"WAITING", "PENDING"}:
                    step.status = "CANCELLED"
            contract.current_approval_step_id = None
            create_notification(
                self.db,
                user_id=contract.owner_id,
                contract_id=contract.id,
                notification_type="CONTRACT_REJECTED",
                title="合同审批被拒绝",
                message=f"合同《{contract.title}》被拒绝：{comment}",
            )
        else:
            next_step = next(
                (
                    step
                    for step in contract.approval_steps
                    if step.round_no == current.round_no
                    and step.step_no > current.step_no
                    and step.status == "WAITING"
                ),
                None,
            )
            if next_step:
                next_step.status = "PENDING"
                next_step.started_at = utc_now()
                contract.current_approval_step_id = next_step.id
                create_notification(
                    self.db,
                    user_id=next_step.assignee_id,
                    contract_id=contract.id,
                    notification_type="APPROVAL_ASSIGNED",
                    title="合同审批已流转给你",
                    message=f"合同《{contract.title}》已进入{ROLE_LABELS.get(next_step.role_required, '下一')}审批。",
                    dedupe_key=f"assigned:{next_step.id}",
                )
            else:
                contract.status = "APPROVED"
                contract.current_approval_step_id = None
                create_notification(
                    self.db,
                    user_id=contract.owner_id,
                    contract_id=contract.id,
                    notification_type="CONTRACT_APPROVED",
                    title="合同审批完成",
                    message=f"合同《{contract.title}》已完成全部审批。",
                )
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action=f"APPROVAL_{decision}",
            summary=f"{actor.name} 在{ROLE_LABELS.get(current.role_required, current.role_required)}步骤{ {'APPROVED': '批准', 'RETURNED': '退回', 'REJECTED': '拒绝'}[decision] }合同",
            detail={
                "step_id": current.id,
                "round_no": current.round_no,
                "decision": decision,
                "comment": comment,
            },
        )
        self.db.commit()
        return contract

    def remind(self, *, contract: Contract, actor: User, message: str) -> Contract:
        if actor.role not in LEAD_ROLES:
            raise HTTPException(status_code=403, detail="仅法务主管或管理员可催办")
        if contract.status != "PENDING_REVIEW":
            raise HTTPException(status_code=409, detail="当前合同不在审批中")
        step = next(
            (
                item
                for item in contract.approval_steps
                if item.id == contract.current_approval_step_id
            ),
            None,
        )
        if step is None or not step.assignee_id:
            raise HTTPException(status_code=409, detail="当前审批步骤没有可催办的负责人")
        step.reminded_at = utc_now()
        create_notification(
            self.db,
            user_id=step.assignee_id,
            contract_id=contract.id,
            notification_type="APPROVAL_REMINDER",
            title="审批催办",
            message=f"合同《{contract.title}》等待处理：{message}",
            dedupe_key=f"reminder:{step.id}:{utc_now().strftime('%Y%m%d%H%M')}",
        )
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="APPROVAL_REMINDED",
            summary=f"催办合同审批：{message}",
            detail={"step_id": step.id, "assignee_id": step.assignee_id},
        )
        self.db.commit()
        return contract
