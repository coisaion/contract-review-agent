from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

from redis import Redis
from rq import Queue
from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from app.application.contract_service import ContractService
from app.config import Settings, get_settings
from app.database import build_session_factory, create_database_engine
from app.models import Contract, ProcessingJob, utc_now
from app.services.metrics import metrics


logger = logging.getLogger(__name__)
ACTIVE_JOB_STATUSES = ("QUEUED", "PARSING", "EXTRACTING", "OCR", "CHECKING")


class TaskEnqueueError(RuntimeError):
    pass


def process_job_by_id(job_id: str, settings: Settings | None = None) -> None:
    runtime_settings = settings or get_settings()
    engine = create_database_engine(runtime_settings.database_url)
    session_factory = build_session_factory(engine)
    started = time.perf_counter()
    try:
        with session_factory() as db:
            ContractService(db, runtime_settings).process_job(job_id)
        metrics.increment(
            "contract_review_tasks_total",
            {"status": "completed", "mode": runtime_settings.task_mode},
        )
    except Exception:
        metrics.increment(
            "contract_review_tasks_total",
            {"status": "failed", "mode": runtime_settings.task_mode},
        )
        raise
    finally:
        metrics.observe(
            "contract_review_task_duration_ms",
            (time.perf_counter() - started) * 1000,
            {"mode": runtime_settings.task_mode},
        )
        engine.dispose()


def _thread_worker(job_id: str, settings: Settings) -> None:
    try:
        if settings.task_delay_seconds:
            time.sleep(settings.task_delay_seconds)
        process_job_by_id(job_id, settings)
    except Exception:
        logger.exception("Background contract processing failed for job %s", job_id)


def enqueue_processing_job(job_id: str, settings: Settings) -> str:
    if settings.task_mode == "inline":
        process_job_by_id(job_id, settings)
        return "inline"
    if settings.task_mode == "redis":
        try:
            connection = Redis.from_url(settings.redis_url)
            queue = Queue(settings.task_queue_name, connection=connection)
            queue.enqueue(
                process_job_by_id,
                job_id,
                settings,
                job_timeout=max(1, int(settings.task_timeout_seconds)),
                result_ttl=3600,
            )
        except Exception as exc:
            raise TaskEnqueueError(f"无法提交 Redis 处理任务：{exc}") from exc
        return "redis"
    try:
        thread = threading.Thread(
            target=_thread_worker,
            args=(job_id, settings),
            daemon=True,
            name=f"contract-job-{job_id}",
        )
        thread.start()
    except Exception as exc:
        raise TaskEnqueueError(f"无法启动处理线程：{exc}") from exc
    return "thread"


def requeue_stale_processing_jobs(settings: Settings | None = None) -> int:
    runtime_settings = settings or get_settings()
    if not runtime_settings.task_requeue_enabled:
        return 0

    cutoff = utc_now() - timedelta(seconds=runtime_settings.task_requeue_after_seconds)
    now = utc_now()
    claimed_ids: list[str] = []
    engine = create_database_engine(runtime_settings.database_url)
    session_factory = build_session_factory(engine)
    try:
        with session_factory() as db:
            jobs = list(
                db.scalars(
                    select(ProcessingJob)
                    .options(
                        selectinload(ProcessingJob.version),
                        selectinload(ProcessingJob.contract),
                    )
                    .where(
                        ProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
                        func.coalesce(
                            ProcessingJob.started_at,
                            ProcessingJob.created_at,
                        )
                        < cutoff,
                    )
                )
            )
            for job in jobs:
                claimed = db.execute(
                    update(ProcessingJob)
                    .where(
                        ProcessingJob.id == job.id,
                        ProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
                        func.coalesce(
                            ProcessingJob.started_at,
                            ProcessingJob.created_at,
                        )
                        < cutoff,
                    )
                    .values(
                        status="QUEUED",
                        error=None,
                        progress=0,
                        started_at=now,
                        completed_at=None,
                    )
                    .execution_options(synchronize_session=False)
                ).rowcount
                if claimed != 1:
                    continue
                if job.version.version_no == job.contract.latest_version_no:
                    db.execute(
                        update(Contract)
                        .where(Contract.id == job.contract_id)
                        .values(processing_status="QUEUED")
                    )
                claimed_ids.append(job.id)
            db.commit()
    finally:
        engine.dispose()

    for job_id in claimed_ids:
        try:
            enqueue_processing_job(job_id, runtime_settings)
            metrics.increment(
                "contract_review_tasks_total",
                {"status": "requeued", "mode": runtime_settings.task_mode},
            )
        except Exception:
            logger.exception("Failed to requeue stale processing job %s", job_id)
            metrics.increment(
                "contract_review_errors_total",
                {"component": "task_requeue"},
            )
    return len(claimed_ids)
