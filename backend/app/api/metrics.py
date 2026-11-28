from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, select

from app.api.deps import DbSession, RuntimeSettings
from app.models import ApprovalStep, ProcessingJob
from app.services.metrics import metrics


router = APIRouter(prefix="/metrics", tags=["metrics"])


def _authorized(request: Request, settings) -> bool:
    if not settings.metrics_token:
        return True
    header = request.headers.get("authorization", "")
    bearer = header[7:] if header.lower().startswith("bearer ") else ""
    return bearer == settings.metrics_token


@router.get("")
def prometheus_metrics(
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
) -> Response:
    if not settings.metrics_enabled:
        raise HTTPException(status_code=404, detail="指标接口未启用")
    if not _authorized(request, settings):
        raise HTTPException(status_code=401, detail="指标访问凭据无效")
    pending = int(
        db.scalar(
            select(func.count(ApprovalStep.id)).where(
                ApprovalStep.status.in_(("PENDING", "WAITING"))
            )
        )
        or 0
    )
    queued = int(
        db.scalar(
            select(func.count(ProcessingJob.id)).where(
                ProcessingJob.status.in_(
                    ("QUEUED", "PARSING", "EXTRACTING", "OCR", "CHECKING")
                )
            )
        )
        or 0
    )
    metrics.set_gauge("contract_review_approvals_pending", pending)
    metrics.set_gauge("contract_review_queue_length", queued, {"queue": "processing"})
    if settings.task_mode == "redis":
        try:
            from redis import Redis

            redis = Redis.from_url(settings.redis_url)
            queue_len = int(redis.llen(f"rq:queue:{settings.task_queue_name}"))
            metrics.set_gauge(
                "contract_review_queue_length",
                queue_len,
                {"queue": "rq"},
            )
        except Exception:
            metrics.increment(
                "contract_review_errors_total",
                {"component": "redis_metrics"},
            )
    return Response(
        metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
