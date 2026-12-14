"""Deterministic compensation and demand analysis built on Python and Pandas."""

from __future__ import annotations

from typing import Optional
import pandas as pd

from app.schemas.job import JobPosting
from app.schemas.report import CompensationMetrics, DemandMetrics


# Static approximate reference rates ONLY used when explicitly reporting multi-currency caveats;
# by default we isolate the primary target currency and never mix currencies silently.
STATIC_FX_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "INR": 0.0118,
    "GBP": 1.27,
    "EUR": 1.08,
    "CAD": 0.72,
    "AUD": 0.65,
    "SGD": 0.74,
    "AED": 0.272,
}


def compute_demand_metrics(
    total_retrieved: int,
    unique_postings: list[JobPosting],
    relevant_postings: list[JobPosting],
) -> DemandMetrics:
    """Compute posting volume, recency distribution, top employers, seniority, and locations."""
    if not relevant_postings:
        return DemandMetrics(
            total_retrieved=total_retrieved,
            total_unique=len(unique_postings),
            total_relevant=0,
        )

    df = pd.DataFrame([p.model_dump() for p in relevant_postings])

    # Recency buckets
    age_series = df["age_days"]
    last_24h = int((age_series <= 1).sum())
    last_7d = int(((age_series > 1) & (age_series <= 7)).sum())
    last_14d = int(((age_series > 7) & (age_series <= 14)).sum())
    last_30d_plus = int((age_series > 14).sum())
    missing_date = int(age_series.isna().sum())

    recency_dist = [
        {"bucket": "Last 24h", "count": last_24h},
        {"bucket": "2-7 days", "count": last_7d},
        {"bucket": "8-14 days", "count": last_14d},
        {"bucket": "15+ days", "count": last_30d_plus},
        {"bucket": "Date missing", "count": missing_date},
    ]

    # Top hiring employers (excluding Undisclosed from top named employers list, but counting it separately)
    emp_counts = df["employer"].fillna("Undisclosed Employer").value_counts()
    top_employers = [
        {
            "employer": str(emp),
            "count": int(cnt),
            "share_pct": round((int(cnt) / len(df)) * 100, 1),
        }
        for emp, cnt in emp_counts.head(10).items()
    ]

    sen_counts = df["seniority_detected"].fillna("Unspecified").value_counts()
    seniority_dist = [
        {"seniority": str(sen), "count": int(cnt), "share_pct": round((int(cnt) / len(df)) * 100, 1)}
        for sen, cnt in sen_counts.items()
    ]

    loc_counts = df["location"].fillna("Unspecified").value_counts()
    location_dist = [
        {"location": str(loc), "count": int(cnt), "share_pct": round((int(cnt) / len(df)) * 100, 1)}
        for loc, cnt in loc_counts.head(10).items()
    ]

    return DemandMetrics(
        total_retrieved=total_retrieved,
        total_unique=len(unique_postings),
        total_relevant=len(relevant_postings),
        posts_last_24h=last_24h,
        posts_last_7d=last_7d,
        posts_last_14d=last_14d,
        posts_last_30d_plus=last_30d_plus,
        posts_missing_date=missing_date,
        recency_distribution=recency_dist,
        top_employers=top_employers,
        seniority_distribution=seniority_dist,
        location_distribution=location_dist,
    )


def _format_currency(amount: Optional[float], currency: str) -> str:
    """Format annual salary cleanly for readable middle-50% bands."""
    if amount is None:
        return "N/A"
    if currency == "INR":
        if amount >= 100000:
            return f"INR {amount / 100000:.2f}L"
        return f"INR {amount:,.0f}"
    return f"{currency} {amount:,.0f}"


def compute_compensation_metrics(
    relevant_postings: list[JobPosting],
    target_currency: Optional[str] = None,
) -> CompensationMetrics:
    """Compute annual salary statistics strictly within one consistent currency.

    Excludes missing/invalid salaries and records normalization assumptions.
    """
    if not relevant_postings:
        return CompensationMetrics(currency=(target_currency or "USD").upper())

    all_salary_posts = [
        p for p in relevant_postings
        if p.normalized_annual_mid is not None and p.normalized_annual_mid > 0 and p.normalized_currency
    ]

    # Determine dominant or requested currency
    currency_counts: dict[str, int] = {}
    for p in all_salary_posts:
        c = (p.normalized_currency or "USD").upper()
        currency_counts[c] = currency_counts.get(c, 0) + 1

    resolved_currency = (target_currency or "").upper().strip()
    if not resolved_currency:
        if currency_counts:
            resolved_currency = max(currency_counts.items(), key=lambda item: item[1])[0]
        else:
            resolved_currency = "INR" if relevant_postings[0].country_code == "in" else "USD"

    assumptions: list[str] = []
    other_currencies = {c: cnt for c, cnt in currency_counts.items() if c != resolved_currency}

    same_currency_posts = [
        p for p in all_salary_posts if (p.normalized_currency or "").upper() == resolved_currency
    ]

    # Track conversion notes from hourly/daily/monthly postings
    period_notes = {
        p.salary_normalization_note
        for p in same_currency_posts
        if p.salary_normalization_note
    }
    assumptions.extend(sorted(period_notes))

    if other_currencies:
        assumptions.append(
            f"Excluded {sum(other_currencies.values())} salary record(s) in non-target currencies "
            f"({other_currencies}) to avoid mixing currencies without live FX rates."
        )

    predicted_count = sum(1 for p in same_currency_posts if p.salary_is_predicted)
    if predicted_count > 0:
        assumptions.append(
            f"{predicted_count} of {len(same_currency_posts)} disclosed salary record(s) were flagged by Adzuna as estimated/predicted."
        )

    excluded_invalid = sum(
        1 for p in relevant_postings
        if (p.salary_min is not None or p.salary_max is not None) and p.normalized_annual_mid is None
    )

    if not same_currency_posts:
        return CompensationMetrics(
            currency=resolved_currency,
            disclosed_count=0,
            disclosure_rate_pct=0.0,
            excluded_invalid_count=excluded_invalid,
            other_currencies_detected=other_currencies,
            normalization_assumptions=assumptions
            or ["No valid numeric salary ranges disclosed in target currency; no salary estimates fabricated."],
        )

    mids = pd.Series([p.normalized_annual_mid for p in same_currency_posts], dtype=float)
    mins = pd.Series(
        [p.normalized_annual_min or p.normalized_annual_mid for p in same_currency_posts],
        dtype=float,
    )
    maxs = pd.Series(
        [p.normalized_annual_max or p.normalized_annual_mid for p in same_currency_posts],
        dtype=float,
    )

    min_sal = round(float(mins.min()), 2)
    max_sal = round(float(maxs.max()), 2)
    median_sal = round(float(mids.median()), 2)
    p25_sal = round(float(mids.quantile(0.25)), 2)
    p75_sal = round(float(mids.quantile(0.75)), 2)
    disclosure_rate = round((len(same_currency_posts) / len(relevant_postings)) * 100, 1)

    middle_50_str = f"{_format_currency(p25_sal, resolved_currency)} - {_format_currency(p75_sal, resolved_currency)}"

    # Build histogram buckets (up to 5 evenly spaced bins)
    buckets: list[dict] = []
    if len(mids) >= 2 and mids.max() > mids.min():
        bin_count = min(5, len(mids))
        binned = pd.cut(mids, bins=bin_count)
        for interval, cnt in binned.value_counts(sort=False).items():
            label = f"{_format_currency(float(interval.left), resolved_currency)} - {_format_currency(float(interval.right), resolved_currency)}"
            buckets.append({"range": label, "count": int(cnt)})
    else:
        buckets.append({"range": _format_currency(median_sal, resolved_currency), "count": len(mids)})

    salary_records = [
        {
            "id": p.id,
            "title": p.title,
            "employer": p.employer,
            "original_min": p.salary_min,
            "original_max": p.salary_max,
            "original_period": p.salary_period,
            "annual_min": p.normalized_annual_min,
            "annual_max": p.normalized_annual_max,
            "annual_mid": p.normalized_annual_mid,
            "currency": p.normalized_currency,
            "is_predicted": p.salary_is_predicted,
            "url": p.url,
        }
        for p in sorted(same_currency_posts, key=lambda x: x.normalized_annual_mid or 0, reverse=True)
    ]

    return CompensationMetrics(
        currency=resolved_currency,
        period="annual",
        disclosed_count=len(same_currency_posts),
        disclosure_rate_pct=disclosure_rate,
        excluded_invalid_count=excluded_invalid,
        other_currencies_detected=other_currencies,
        min_salary=min_sal,
        max_salary=max_sal,
        median_salary=median_sal,
        p25_salary=p25_sal,
        p75_salary=p75_sal,
        middle_50_range=middle_50_str,
        normalization_assumptions=assumptions,
        salary_distribution_buckets=buckets,
        salary_records=salary_records,
    )
