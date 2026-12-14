"""Adzuna Jobs API service with pagination, exponential backoff, error handling, and labelled demo mode."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from app.config import Settings, get_settings
from app.schemas.job import JobPosting
from app.services.normalization import normalize_adzuna_result


logger = logging.getLogger(__name__)


class AdzunaError(Exception):
    """Structured error raised when Adzuna API encounters auth, rate-limit, or network failures."""

    def __init__(self, message: str, status_code: Optional[int] = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


@dataclass
class FetchResult:
    """Result container returned by AdzunaJobService."""

    postings: list[JobPosting] = field(default_factory=list)
    total_available_api: Optional[int] = None
    errors: list[str] = field(default_factory=list)
    queries_executed: list[str] = field(default_factory=list)
    demo_mode: bool = False


DEMO_SYNTHETIC_POSTINGS: list[dict[str, Any]] = [
    {
        "id": "demo-1",
        "title": "Data Analyst",
        "company": {"display_name": "Demo Analytics Corp (Synthetic)"},
        "location": {"display_name": "Bangalore, Karnataka"},
        "description": "Synthetic demo posting: Seeking Data Analyst skilled in SQL, Python, Tableau, Power BI, Excel, A/B testing, and stakeholder communication.",
        "created": "2026-12-12T10:00:00Z",
        "salary_min": 800000,
        "salary_max": 1200000,
        "salary_currency": "INR",
        "redirect_url": "https://example.com/demo-jobs/1",
    },
    {
        "id": "demo-2",
        "title": "Senior Data Analyst",
        "company": {"display_name": "Demo FinTech Ltd (Synthetic)"},
        "location": {"display_name": "Bengaluru, India"},
        "description": "Synthetic demo posting: Build ETL pipelines using PostgreSQL, Python, Pandas, Looker, and Airflow.",
        "created": "2026-12-10T09:00:00Z",
        "salary_min": 1400000,
        "salary_max": 2000000,
        "salary_currency": "INR",
        "redirect_url": "https://example.com/demo-jobs/2",
    },
    {
        "id": "demo-3",
        "title": "Business Data Analyst",
        "company": {"display_name": "Demo Retail Tech (Synthetic)"},
        "location": {"display_name": "Bangalore"},
        "description": "Synthetic demo posting: Analyze growth funnels with SQL, Excel, Power BI, and statistical analysis.",
        "created": "2026-12-07T09:00:00Z",
        "redirect_url": "https://example.com/demo-jobs/3",
    },
]


class AdzunaJobService:
    """Client for the official Adzuna Jobs Search REST API."""

    def __init__(self, settings: Optional[Settings] = None, client: Optional[httpx.Client] = None):
        self.settings = settings or get_settings()
        self._external_client = client

    def search_jobs(
        self,
        what: str,
        where: str = "",
        country: str = "in",
        page: int = 1,
        results_per_page: Optional[int] = None,
        max_days_old: Optional[int] = None,
        use_demo_mode: bool = False,
    ) -> FetchResult:
        """Execute a single paginated Adzuna search with exponential backoff on transient failures."""
        rpp = min(50, max(1, results_per_page or self.settings.default_results_per_page))
        country_code = (country or "in").lower().strip()
        if country_code == "uk":
            country_code = "gb"

        query_desc = f"[{country_code}] what='{what}' where='{where}' page={page} days={max_days_old or 'any'}"

        if use_demo_mode or self.settings.demo_mode:
            return self._demo_result(what, where, country_code, query_desc)

        if not self.settings.has_adzuna_credentials:
            return FetchResult(
                errors=[
                    "Adzuna API credentials (ADZUNA_APP_ID / ADZUNA_APP_KEY) are missing or invalid. "
                    "Set them in .env or explicitly enable demo mode."
                ],
                queries_executed=[query_desc],
            )

        url = f"{self.settings.adzuna_base_url}/{country_code}/search/{max(1, page)}"
        params: dict[str, Any] = {
            "app_id": self.settings.adzuna_app_id,
            "app_key": self.settings.adzuna_app_key,
            "what": what,
            "results_per_page": rpp,
            "content-type": "application/json",
        }
        country_names = {"remote", "anywhere", "india", "in", "us", "usa", "united states", "uk", "gb", "united kingdom", "canada", "australia"}
        if where and where.strip().lower() not in country_names:
            params["where"] = where
        if max_days_old and max_days_old > 0:
            params["max_days_old"] = max_days_old

        max_attempts = max(1, self.settings.http_max_retries)
        last_error: Optional[str] = None

        for attempt in range(max_attempts):
            try:
                response = self._do_get(url, params)
                if response.status_code == 200:
                    return self._parse_success_response(response, country_code, query_desc)

                if response.status_code in {401, 403}:
                    return FetchResult(
                        errors=[
                            f"Adzuna authentication failed (HTTP {response.status_code}). "
                            "Verify ADZUNA_APP_ID and ADZUNA_APP_KEY."
                        ],
                        queries_executed=[query_desc],
                    )

                if response.status_code == 429:
                    last_error = f"Adzuna rate limit hit (HTTP 429) on {query_desc}"
                    if attempt < max_attempts - 1:
                        time.sleep(min(8.0, 1.5 * (2 ** attempt)))
                        continue
                    return FetchResult(errors=[last_error], queries_executed=[query_desc])

                if response.status_code >= 500:
                    last_error = f"Adzuna server error (HTTP {response.status_code}) on {query_desc}"
                    if attempt < max_attempts - 1:
                        time.sleep(min(6.0, 1.0 * (2 ** attempt)))
                        continue
                    return FetchResult(errors=[last_error], queries_executed=[query_desc])

                return FetchResult(
                    errors=[f"Adzuna returned HTTP {response.status_code}: {response.text[:200]}"],
                    queries_executed=[query_desc],
                )

            except httpx.TimeoutException:
                last_error = f"Adzuna request timed out after {self.settings.http_timeout_seconds}s ({query_desc})"
                if attempt < max_attempts - 1:
                    time.sleep(min(4.0, 0.8 * (2 ** attempt)))
                    continue
            except httpx.RequestError as exc:
                last_error = f"Adzuna network error ({type(exc).__name__}): {exc}"
                if attempt < max_attempts - 1:
                    time.sleep(min(4.0, 0.8 * (2 ** attempt)))
                    continue
            except Exception as exc:
                last_error = f"Unexpected Adzuna client error: {exc}"
                break

        return FetchResult(
            errors=[last_error or "Unknown Adzuna fetch failure"],
            queries_executed=[query_desc],
        )

    def _do_get(self, url: str, params: dict[str, Any]) -> httpx.Response:
        """Perform HTTP GET using injected test client or a short-lived httpx.Client."""
        if self._external_client is not None:
            return self._external_client.get(url, params=params, timeout=self.settings.http_timeout_seconds)
        with httpx.Client(timeout=self.settings.http_timeout_seconds) as client:
            return client.get(url, params=params)

    def _parse_success_response(
        self,
        response: httpx.Response,
        country_code: str,
        query_desc: str,
    ) -> FetchResult:
        """Safely parse and normalize JSON from a 200 Adzuna response."""
        try:
            payload = response.json()
        except Exception as exc:
            return FetchResult(
                errors=[f"Malformed JSON from Adzuna API: {exc}"],
                queries_executed=[query_desc],
            )

        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            return FetchResult(
                errors=["Unexpected Adzuna response shape: missing 'results' list."],
                queries_executed=[query_desc],
            )

        postings: list[JobPosting] = []
        for raw_item in payload["results"]:
            normalized = normalize_adzuna_result(
                raw_item,
                country_code=country_code,
                search_query_used=query_desc,
            )
            if normalized is not None:
                postings.append(normalized)

        return FetchResult(
            postings=postings,
            total_available_api=payload.get("count"),
            queries_executed=[query_desc],
            demo_mode=False,
        )

    def _demo_result(self, what: str, where: str, country_code: str, query_desc: str) -> FetchResult:
        """Return clearly labelled synthetic demo postings when demo mode is enabled."""
        postings: list[JobPosting] = []
        for item in DEMO_SYNTHETIC_POSTINGS:
            item_copy = dict(item)
            item_copy["title"] = f"{what} ({item['title']})"
            if where:
                item_copy["location"] = {"display_name": where}
            norm = normalize_adzuna_result(item_copy, country_code=country_code, search_query_used=query_desc)
            if norm:
                norm.source = "demo_synthetic"
                norm.is_synthetic = True
                postings.append(norm)
        return FetchResult(
            postings=postings,
            total_available_api=len(postings),
            queries_executed=[f"DEMO_SYNTHETIC {query_desc}"],
            demo_mode=True,
        )
