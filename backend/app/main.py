"""FastAPI application entrypoint for the Joveo Talent Market Scout Agent."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.analysis import router as analysis_router
from app.config import get_settings


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Joveo Talent Market Scout Agent API",
        version="1.0.0",
        description="Human-in-the-loop LangGraph talent market intelligence backend.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list + ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(analysis_router)

    @app.get("/api/health", tags=["health"])
    def health_check() -> dict:
        """Report backend health and configured integration readiness (without leaking secrets)."""
        return {
            "status": "ok",
            "llm_provider": settings.llm_provider,
            "llm_configured": settings.has_llm_credentials,
            "adzuna_configured": settings.has_adzuna_credentials,
            "demo_mode_default": settings.demo_mode,
        }

    return app


app = create_app()
