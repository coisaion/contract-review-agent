from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.contracts import router as contracts_router
from app.api.evaluations import router as evaluations_router
from app.api.notifications import router as notifications_router
from app.api.reference import router as reference_router
from app.api.rule_sets import router as rule_sets_router
from app.api.rules import router as rules_router
from app.config import Settings, get_settings
from app.database import Base, build_session_factory, create_database_engine
from app.services.seed import seed_demo_contracts, seed_reference_data
from app.services.rule_sets import seed_rule_sets


def create_app(settings: Settings | None = None) -> FastAPI:
    runtime_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        runtime_settings.data_dir.mkdir(parents=True, exist_ok=True)
        (runtime_settings.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        engine = create_database_engine(runtime_settings.database_url)
        session_factory = build_session_factory(engine)
        app.state.settings = runtime_settings
        app.state.engine = engine
        app.state.session_factory = session_factory

        Base.metadata.create_all(engine)
        with session_factory() as db:
            seed_reference_data(db)
            seed_rule_sets(db)
            if runtime_settings.seed_demo:
                seed_demo_contracts(db, runtime_settings)
        yield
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

    app.include_router(contracts_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(reference_router, prefix="/api")
    app.include_router(rules_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(evaluations_router, prefix="/api")
    app.include_router(notifications_router, prefix="/api")
    app.include_router(rule_sets_router, prefix="/api")

    @app.get("/api/health", tags=["system"])
    def health() -> dict:
        return {
            "status": "ok",
            "service": runtime_settings.app_name,
            "version": runtime_settings.app_version,
            "database": runtime_settings.database_url.split("://", 1)[0],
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
