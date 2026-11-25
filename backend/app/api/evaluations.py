from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.models import EvaluationRun
from app.schemas import EvaluationRequest
from app.services.evaluation import evaluation_dict, run_evaluation


router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.get("/latest")
def latest_evaluation(db: DbSession, actor: CurrentUser) -> dict | None:
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可查看评测结果")
    run = db.scalar(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(1))
    return evaluation_dict(run) if run else None


@router.post("/run", status_code=201)
def execute_evaluation(
    payload: EvaluationRequest,
    db: DbSession,
    actor: CurrentUser,
) -> dict:
    return run_evaluation(db, actor=actor, dataset=payload.dataset)
