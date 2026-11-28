from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.audit import router as audit_router
from app.api.approval_templates import router as approval_templates_router
from app.api.auth import router as auth_router
from app.api.contracts import router as contracts_router
from app.api.deps import DbSession, RuntimeSettings
from app.api.evaluations import router as evaluations_router
from app.api.metrics import router as metrics_router
from app.api.notifications import router as notifications_router
from app.api.reference import router as reference_router
from app.api.rule_sets import router as rule_sets_router
from app.application.scheduler import process_approval_deadlines
from app.config import Settings, get_settings
from app.database import Base, build_session_factory, create_database_engine
from app.services.seed import seed_demo_contracts, seed_reference_data
from app.services.rule_sets import seed_rule_sets
from app.services.metrics import metrics
from app.tasks.runner import requeue_stale_processing_jobs


logger = logging.getLogger(__name__)


async def _approval_scheduler_loop(session_factory, settings: Settings) -> None:
    while True:
        try:
            await asyncio.to_thread(_run_approval_scheduler_once, session_factory, settings)
        except Exception:
            logger.exception("Approval deadline scheduler iteration failed")
        await asyncio.sleep(settings.scheduler_interval_seconds)


async def _task_maintenance_loop(settings: Settings) -> None:
    while True:
        try:
            await asyncio.to_thread(requeue_stale_processing_jobs, settings)
        except Exception:
            logger.exception("Task maintenance iteration failed")
        await asyncio.sleep(settings.task_requeue_interval_seconds)


def _run_approval_scheduler_once(session_factory, settings: Settings) -> None:
    with session_factory() as db:
        process_approval_deadlines(db, settings)


def create_app(settings: Settings | None = None) -> FastAPI:
    runtime_settings = settings or get_settings()
    if runtime_settings.environment == "production":
        if (
            runtime_settings.app_secret == "change-this-local-v3-secret"
            or len(runtime_settings.app_secret) < 32
        ):
            raise RuntimeError(
                "生产环境必须配置至少 32 位的 APP_SECRET"
            )
        if runtime_settings.metrics_enabled and not runtime_settings.metrics_token:
            raise RuntimeError(
                "生产环境启用指标时必须在 METRICS_TOKEN 配置访问凭据"
            )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        runtime_settings.data_dir.mkdir(parents=True, exist_ok=True)
        (runtime_settings.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        engine = create_database_engine(runtime_settings.database_url)
        session_factory = build_session_factory(engine)
        app.state.settings = runtime_settings
        app.state.engine = engine
        app.state.session_factory = session_factory

        if runtime_settings.auto_create_schema:
            Base.metadata.create_all(engine)
        if runtime_settings.environment != "production":
            with session_factory() as db:
                seed_reference_data(db)
                seed_rule_sets(db)
                if runtime_settings.seed_demo:
                    seed_demo_contracts(db, runtime_settings)
        scheduler_task = None
        if (
            runtime_settings.approval_scheduler_enabled
            and runtime_settings.approval_escalation_enabled
        ):
            scheduler_task = asyncio.create_task(
                _approval_scheduler_loop(session_factory, runtime_settings)
            )
        maintenance_task = None
        if runtime_settings.task_requeue_enabled:
            maintenance_task = asyncio.create_task(
                _task_maintenance_loop(runtime_settings)
            )
        try:
            yield
        finally:
            if scheduler_task is not None:
                scheduler_task.cancel()
                with suppress(asyncio.CancelledError):
                    await scheduler_task
            if maintenance_task is not None:
                maintenance_task.cancel()
                with suppress(asyncio.CancelledError):
                    await maintenance_task
            engine.dispose()

    app = FastAPI(
        title=runtime_settings.app_name,
        version=runtime_settings.app_version,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def metrics_middleware(request, call_next):
        if not runtime_settings.metrics_enabled:
            return await call_next(request)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception:
            metrics.increment(
                "contract_review_errors_total",
                {"component": "http"},
            )
            raise
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000
            route = request.scope.get("route")
            path = getattr(route, "path", request.url.path)
            metrics.increment(
                "contract_review_http_requests_total",
                {
                    "method": request.method,
                    "path": path,
                    "status": status_code,
                },
            )
            metrics.observe(
                "contract_review_http_request_duration_ms",
                elapsed_ms,
                {
                    "method": request.method,
                    "path": path,
                },
            )

    app.include_router(contracts_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(reference_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(approval_templates_router, prefix="/api")
    app.include_router(evaluations_router, prefix="/api")
    app.include_router(metrics_router, prefix="/api")
    app.include_router(notifications_router, prefix="/api")
    app.include_router(rule_sets_router, prefix="/api")

    @app.get("/api/health", tags=["system"])
    def health(db: DbSession, settings: RuntimeSettings) -> dict:
        checks = {
            "database": "ok",
            "redis": "not_required",
            "worker": "not_required",
        }
        try:
            db.execute(text("SELECT 1"))
        except Exception as exc:
            checks["database"] = "failed"
            raise HTTPException(
                status_code=503,
                detail={"status": "degraded", "checks": checks},
            ) from exc
        if settings.task_mode == "redis":
            try:
                from redis import Redis
                from rq import Queue, Worker

                connection = Redis.from_url(
                    settings.redis_url,
                    socket_connect_timeout=2,
                    socket_timeout=2,
                )
                connection.ping()
                checks["redis"] = "ok"
                queue = Queue(settings.task_queue_name, connection=connection)
                workers = Worker.all(connection=connection, queue=queue)
                if not workers:
                    checks["worker"] = "failed"
                    raise RuntimeError("没有可用的任务 worker")
                checks["worker"] = "ok"
            except Exception as exc:
                checks["redis"] = "failed"
                raise HTTPException(
                    status_code=503,
                    detail={"status": "degraded", "checks": checks},
                ) from exc
        return {
            "status": "ok",
            "service": runtime_settings.app_name,
            "version": runtime_settings.app_version,
            "database": runtime_settings.database_url.split("://", 1)[0],
            "checks": checks,
        }

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.exists():
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        def root() -> dict:
            return {
                "message": runtime_settings.app_name,
                "api_docs": "/docs",
                "frontend": "运行 npm run dev 或构建 frontend 后由本服务托管",
            }

    return app


app = create_app()
