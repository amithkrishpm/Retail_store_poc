"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.router import router as v1_router
from backend.app.auth.routes import router as auth_router
from backend.app.config import get_settings
from backend.app.database import close_pool, init_pool
from backend.app.errors import register_exception_handlers
from backend.app.events.sse import router as stream_router
from backend.app.middleware import RequestIdMiddleware


def _prewarm_llm() -> None:
    try:
        import litellm  # noqa: F401  (first import takes ~20s; keep it off the first chat request)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    threading.Thread(target=_prewarm_llm, daemon=True).start()
    threading.Thread(target=_log_bedrock_startup, daemon=True).start()
    yield
    close_pool()


def _log_bedrock_startup() -> None:
    try:
        settings = get_settings()
        if settings.lumix_mode != "real":
            return
        from backend.app.lumix.bedrock_auth import base_aws_identity

        arn = base_aws_identity()
        if arn:
            logging.getLogger(__name__).info(
                "LumiX Bedrock: base identity %s | model %s | role %s",
                arn,
                settings.bedrock_model_id,
                settings.bedrock_role_arn or settings.bedrock_role_arn_ssm_param,
            )
    except Exception:
        logging.getLogger(__name__).exception("LumiX Bedrock startup check failed")


def _setup_logging() -> None:
    """Show LumiX model vs fallback lines in the uvicorn terminal (not only access-log 200 OK)."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    fmt = logging.Formatter("%(levelname)s %(name)s: %(message)s")
    for name in ("backend.app.api.v1.router", "backend.app.lumix.chat", "backend.app.lumix.bedrock"):
        lg = logging.getLogger(name)
        lg.setLevel(level)
        if not any(isinstance(h, logging.StreamHandler) for h in lg.handlers):
            h = logging.StreamHandler()
            h.setFormatter(fmt)
            lg.addHandler(h)


def create_app() -> FastAPI:
    _setup_logging()
    settings = get_settings()
    app = FastAPI(title="G10X Store Operations API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    register_exception_handlers(app)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(v1_router)
    app.include_router(stream_router, prefix="/api/v1")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        from backend.app.database import reset_pool

        try:
            init_pool().check()
            with init_pool().connection() as conn:
                conn.execute("SELECT 1")
            from backend.app.api.v1 import router as v1

            return {
                "status": "ready",
                "lumix_mode": get_settings().lumix_mode,
                "api_features": ["assistant_chat", "assistant_briefing"],
                "app_module": __file__,
                "router_module": v1.__file__,
            }
        except Exception as exc:
            try:
                reset_pool()
                init_pool().check()
                from backend.app.api.v1 import router as v1

                return {
                    "status": "ready",
                    "recovered": True,
                    "lumix_mode": get_settings().lumix_mode,
                    "api_features": ["assistant_chat", "assistant_briefing"],
                    "app_module": __file__,
                    "router_module": v1.__file__,
                }
            except Exception:
                return {"status": "not_ready", "detail": str(exc)}

    return app


app = create_app()