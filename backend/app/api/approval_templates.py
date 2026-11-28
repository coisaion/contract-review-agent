from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession
from app.application.workflow_templates import WorkflowTemplateService
from app.constants import ROLE_ADMIN
from app.schemas import (
    ApprovalTemplateCreate,
    ApprovalTemplatePreviewRequest,
    ApprovalTemplateUpdate,
)


router = APIRouter(prefix="/admin/approval-templates", tags=["approval-templates"])


def _require_admin(actor) -> None:
    if actor.role != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="仅管理员可维护审批模板")


@router.get("")
def list_templates(db: DbSession, actor: CurrentUser) -> list[dict]:
    _require_admin(actor)
    service = WorkflowTemplateService(db)
    return [service.template_dict(item) for item in service.list()]


@router.post("", status_code=201)
def create_template(
    payload: ApprovalTemplateCreate,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    _require_admin(actor)
    service = WorkflowTemplateService(db)
    template = service.create(
        actor=actor,
        values=payload.model_dump(),
    )
    db.commit()
    return service.template_dict(template)


@router.post("/preview")
def preview_template(
    payload: ApprovalTemplatePreviewRequest,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    _require_admin(actor)
    values = payload.model_dump(exclude={"contract_id", "template_id"})
    return WorkflowTemplateService(db).preview(
        actor=actor,
        contract_id=payload.contract_id,
        values=values,
        template_id=payload.template_id,
    )


@router.patch("/{template_id}")
def update_template(
    template_id: str,
    payload: ApprovalTemplateUpdate,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    _require_admin(actor)
    service = WorkflowTemplateService(db)
    template = service.update(
        template_id,
        actor=actor,
        changes=payload.model_dump(exclude_unset=True),
    )
    db.commit()
    return service.template_dict(template)
