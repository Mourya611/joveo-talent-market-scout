"""Unit tests for normalization, deduplication, compensation math, skill aliases, and Adzuna errors."""

from __future__ import annotations

import json
import httpx

from app.config import Settings
from app.schemas.job import JobPosting
from app.services.deduplication import deduplicate_postings, filter_relevant_postings
from app.services.job_service import AdzunaJobService
from app.services.normalization import normalize_adzuna_result, normalize_salary_to_annual
from app.services.salary_analysis import compute_compensation_metrics, compute_demand_metrics
from app.services.skills_analysis import aggregate_skills_metrics
from tests.conftest import build_mock_job_service, make_adzuna_item


def test_salary_normalization_periods_and_edge_cases():
    # Hourly USD -> annual (* 2080)
    ann_min, ann_max, ann_mid, period, curr, note = normalize_salary_to_annual(
        50, 60, "USD", "Contract role paying $50-$60 per hour"
    )
    assert period == "hourly"
    assert curr == "USD"
    assert ann_min == 50 * 2080
    assert ann_max == 60 * 2080
    assert ann_mid == 55 * 2080
    assert "hourly" in (note or "").lower()

    # Monthly INR -> annual (* 12)
    ann_min_m, _, ann_mid_m, period_m, curr_m, _ = normalize_salary_to_annual(
        80000, 100000, "INR", "Salary 80,000 - 1,00,000 per month"
    )
    assert period_m == "monthly"
    assert curr_m == "INR"
    assert ann_min_m == 80000 * 12
    assert ann_mid_m == 90000 * 12

    # Swapped min > max and invalid negative
    sw_min, sw_max, _, _, _, _ = normalize_salary_to_annual(1500000, 1200000, "INR")
    assert sw_min == 1200000.0
    assert sw_max == 1500000.0

    inv_min, inv_max, inv_mid, _, _, _ = normalize_salary_to_annual(-100, 0, "USD")
    assert inv_min is None and inv_max is None and inv_mid is None


def test_compensation_percentiles_and_currency_isolation():
    postings = [
        normalize_adzuna_result(make_adzuna_item(1, salary_min=100000, salary_max=100000, salary_currency="USD"), "us"),
        normalize_adzuna_result(make_adzuna_item(2, salary_min=120000, salary_max=120000, salary_currency="USD"), "us"),
        normalize_adzuna_result(make_adzuna_item(3, salary_min=140000, salary_max=140000, salary_currency="USD"), "us"),
        normalize_adzuna_result(make_adzuna_item(4, salary_min=160000, salary_max=160000, salary_currency="USD"), "us"),
        # Different currency should be excluded rather than mixed silently
        normalize_adzuna_result(make_adzuna_item(5, salary_min=1200000, salary_max=1200000, salary_currency="INR"), "in"),
        # Missing salary
        normalize_adzuna_result(make_adzuna_item(6, salary_min=None, salary_max=None, salary_currency="USD"), "us"),
    ]
    clean = [p for p in postings if p is not None]
    metrics = compute_compensation_metrics(clean, target_currency="USD")

    assert metrics.currency == "USD"
    assert metrics.disclosed_count == 4
    assert metrics.other_currencies_detected == {"INR": 1}
    assert metrics.median_salary == 130000.0
    assert metrics.min_salary == 100000.0
    assert metrics.max_salary == 160000.0
    assert metrics.p25_salary == 115000.0
    assert metrics.p75_salary == 145000.0


def test_skill_alias_merging_and_once_per_posting():
    p1 = normalize_adzuna_result(
        make_adzuna_item(
            1,
            description="Postgres, PostgreSQL, psql, SQL, SQL, SQL, Python, k8s, Kubernetes",
        ),
        "in",
    )
    p2 = normalize_adzuna_result(
        make_adzuna_item(
            2,
            description="PostgreSQL and PowerBI and Power BI and Communication",
        ),
        "in",
    )
    assert p1 and p2
    metrics = aggregate_skills_metrics(
        [p1, p2],
        llm_batch_skills={p1.id: ["Postgres", "Python"], p2.id: ["power bi"]},
    )
    counts = {s.skill: s.count for s in metrics.all_skills}
    assert counts["PostgreSQL"] == 2
    assert counts["SQL"] == 1
    assert counts["Kubernetes"] == 1
    assert counts["Power BI"] == 1
    assert counts["Python"] == 1


def test_deduplication_primary_and_secondary_and_messy_fields():
    raw_items = [
        make_adzuna_item(1, title="Data Analyst", company="Acme", location="Bangalore", url="https://adzuna.in/job/1?a=1"),
        # Same URL different tracking params
        make_adzuna_item(99, title="Data Analyst", company="Acme", location="Bangalore", url="https://adzuna.in/job/1?a=2"),
        # Different ID & URL, same composite title+company+location
        make_adzuna_item(2, title="Data Analyst!", company="Acme", location="Bangalore", url="https://adzuna.in/job/2"),
        # Distinct posting with missing employer, missing description, missing date
        {
            "id": "adz-3",
            "title": "Senior Data Analyst",
            "company": None,
            "location": {"display_name": "Bangalore"},
            "description": "",
            "created": None,
            "redirect_url": "https://adzuna.in/job/3",
        },
        # Malformed item (missing title) should be ignored safely
        {"id": "bad", "description": "no title"},
    ]
    normalized = [normalize_adzuna_result(r, "in") for r in raw_items]
    valid = [p for p in normalized if p is not None]
    assert len(valid) == 4

    unique = deduplicate_postings(valid)
    assert len(unique) == 2
    assert any(p.employer == "Undisclosed Employer" for p in unique)

    relevant = filter_relevant_postings(unique, role="Data Analyst")
    assert len(relevant) == 2

    demand = compute_demand_metrics(len(valid), unique, relevant)
    assert demand.posts_missing_date == 1


def test_adzuna_http_error_handling_and_demo_mode(test_settings: Settings):
    # 1. Rate limit 429
    def handler_429(request):
        return httpx.Response(429, json={"error": "rate limited"})

    svc_429 = build_mock_job_service(handler_429, test_settings.model_copy(update={"http_max_retries": 1}))
    res_429 = svc_429.search_jobs("Data Analyst", "Bangalore", country="in")
    assert res_429.postings == []
    assert any("429" in e for e in res_429.errors)

    # 2. Auth error 401
    def handler_401(request):
        return httpx.Response(401, json={"error": "unauthorized"})

    svc_401 = build_mock_job_service(handler_401, test_settings)
    res_401 = svc_401.search_jobs("Data Analyst", "Bangalore", country="in")
    assert any("401" in e for e in res_401.errors)

    # 3. Timeout
    def handler_timeout(request):
        raise httpx.ReadTimeout("timed out")

    svc_to = build_mock_job_service(handler_timeout, test_settings.model_copy(update={"http_max_retries": 1}))
    res_to = svc_to.search_jobs("Data Analyst", "Bangalore", country="in")
    assert any("timed out" in e.lower() for e in res_to.errors)

    # 4. Missing credentials -> error, and explicit demo mode -> clearly labelled synthetic
    no_creds = test_settings.model_copy(update={"adzuna_app_id": "", "adzuna_app_key": ""})
    svc_missing = AdzunaJobService(settings=no_creds)
    res_missing = svc_missing.search_jobs("Data Analyst", "Bangalore")
    assert any("missing" in e.lower() for e in res_missing.errors)

    res_demo = svc_missing.search_jobs("Data Analyst", "Bangalore", use_demo_mode=True)
    assert res_demo.demo_mode is True
    assert all(p.is_synthetic for p in res_demo.postings)
