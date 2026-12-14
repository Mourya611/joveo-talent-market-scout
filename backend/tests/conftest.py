"""Deterministic pytest fixtures for Adzuna HTTP mocking and isolated graph/API tests."""

from __future__ import annotations

import os
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.services.job_service import AdzunaJobService
from app.tools.adzuna_tool import set_active_job_service


def make_adzuna_item(
    idx: int,
    title: str = "Data Analyst",
    company: str = "Acme Analytics",
    location: str = "Bangalore, Karnataka",
    description: str = "Looking for a Data Analyst with SQL, Python, Postgres, PostgreSQL, Tableau, Power BI, and Communication.",
    salary_min: float | None = 1000000.0,
    salary_max: float | None = 1400000.0,
    salary_currency: str = "INR",
    created: str = "2026-12-12T08:00:00Z",
    url: str | None = None,
) -> dict[str, Any]:
    """Build a realistic Adzuna job result dictionary."""
    item: dict[str, Any] = {
        "id": f"adz-{idx}",
        "title": title,
        "company": {"display_name": company} if company is not None else {},
        "location": {"display_name": location},
        "description": description,
        "created": created,
        "redirect_url": url or f"https://www.adzuna.in/jobs/details/{idx}?utm_source=test",
    }
    if salary_min is not None:
        item["salary_min"] = salary_min
    if salary_max is not None:
        item["salary_max"] = salary_max
    if salary_currency:
        item["salary_currency"] = salary_currency
    return item


@pytest.fixture
def test_settings(tmp_path) -> Settings:
    """Return isolated Settings pointing SQLite to a temp directory and disabling live LLM calls."""
    return Settings(
        llm_provider="groq",
        groq_api_key="",  # Force deterministic fallback in unit tests unless explicitly mocked
        adzuna_app_id="test_app_id",
        adzuna_app_key="test_app_key",
        analysis_batch_size=40,
        min_postings_threshold=5,
        max_search_retries=2,
        sqlite_db_path=str(tmp_path / "test_history.db"),
        demo_mode=False,
    )


@pytest.fixture(autouse=True)
def reset_job_service():
    """Ensure no mocked AdzunaJobService leaks across tests."""
    yield
    set_active_job_service(None)


def build_mock_job_service(handler, settings: Settings) -> AdzunaJobService:
    """Create an AdzunaJobService backed by httpx.MockTransport."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return AdzunaJobService(settings=settings, client=client)
