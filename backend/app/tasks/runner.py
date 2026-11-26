from __future__ import annotations

import logging
import threading
import time

from redis import Redis
from rq import Queue

from app.application.contract_service import ContractService
from app.config import Settings, get_settings
from app.database import build_session_factory, create_database_engine


logger = logging.getLogger(__name__)


def process_job_by_id(job_id: str, settings: Settings | None = None) -> None:
    runtime_settings = settings or get_settings()
    engine = create_database_engine(runtime_settings.database_url)
    session_factory = build_session_factory(engine)
    try:
        with session_factory() as db:
            ContractService(db, runtime_settings).process_job(job_id)
    finally:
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
        connection = Redis.from_url(settings.redis_url)
        queue = Queue(settings.task_queue_name, connection=connection)
        queue.enqueue(
            process_job_by_id,
            job_id,
            settings,
            job_timeout=max(1, int(settings.task_timeout_seconds)),
            result_ttl=3600,
        )
        return "redis"
    thread = threading.Thread(
        target=_thread_worker,
        args=(job_id, settings),
        daemon=True,
        name=f"contract-job-{job_id}",
    )
    thread.start()
    return "thread"
