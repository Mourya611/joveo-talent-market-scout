"""LangChain @tool wrapper around AdzunaJobService so the LLM can invoke job searches."""

from __future__ import annotations

import json
from typing import Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.services.job_service import AdzunaJobService


class AdzunaSearchArgs(BaseModel):
    """Input schema for the Adzuna job search LangChain tool."""

    what: str = Field(..., description="Job title or role keywords to search, e.g. 'Data Analyst'")
    where: str = Field(default="", description="City, state, or region name, e.g. 'Bangalore' or 'Austin, TX'")
    country: str = Field(default="in", description="Two-letter Adzuna country code: in, us, gb, ca, au, sg, de")
    page: int = Field(default=1, ge=1, le=5, description="1-indexed results page (max 5)")
    results_per_page: int = Field(default=50, ge=10, le=50, description="Results per page (max 50)")
    max_days_old: Optional[int] = Field(default=30, ge=1, le=90, description="Recency filter in days")


# Runtime service registry so tests can inject mocked httpx clients cleanly
_ACTIVE_JOB_SERVICE: Optional[AdzunaJobService] = None


def set_active_job_service(service: Optional[AdzunaJobService]) -> None:
    """Override the active AdzunaJobService (primarily for deterministic unit/integration tests)."""
    global _ACTIVE_JOB_SERVICE
    _ACTIVE_JOB_SERVICE = service


def get_active_job_service() -> AdzunaJobService:
    """Return active AdzunaJobService or construct default one."""
    return _ACTIVE_JOB_SERVICE or AdzunaJobService()


@tool("search_adzuna_jobs", args_schema=AdzunaSearchArgs)
def search_adzuna_jobs(
    what: str,
    where: str = "",
    country: str = "in",
    page: int = 1,
    results_per_page: int = 50,
    max_days_old: Optional[int] = 30,
) -> str:
    """Search real public job postings from the Adzuna Jobs API for a given role and location.

    Returns a JSON summary containing normalized postings, total API count, query string, and any errors.
    """
    service = get_active_job_service()
    result = service.search_jobs(
        what=what,
        where=where,
        country=country,
        page=page,
        results_per_page=results_per_page,
        max_days_old=max_days_old,
    )
    return json.dumps(
        {
            "total_available_api": result.total_available_api,
            "returned_count": len(result.postings),
            "queries_executed": result.queries_executed,
            "errors": result.errors,
            "demo_mode": result.demo_mode,
            "postings": [p.model_dump() for p in result.postings],
        }
    )
