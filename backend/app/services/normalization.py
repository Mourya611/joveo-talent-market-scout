"""Normalization utilities for locations, countries, descriptions, salaries, and raw Adzuna payloads."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse, urlunparse

from app.schemas.job import JobPosting, SalaryPeriod


COUNTRY_CURRENCY_MAP: dict[str, str] = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "uk": "GBP",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "sg": "SGD",
    "ae": "AED",
}

CITY_COUNTRY_HINTS: dict[str, str] = {
    "bangalore": "in",
    "bengaluru": "in",
    "hyderabad": "in",
    "chennai": "in",
    "mumbai": "in",
    "pune": "in",
    "delhi": "in",
    "ncr": "in",
    "gurgaon": "in",
    "gurugram": "in",
    "noida": "in",
    "kolkata": "in",
    "india": "in",
    "remote india": "in",
    "austin": "us",
    "dallas": "us",
    "houston": "us",
    "san antonio": "us",
    "texas": "us",
    "new york": "us",
    "san francisco": "us",
    "seattle": "us",
    "boston": "us",
    "chicago": "us",
    "california": "us",
    "usa": "us",
    "united states": "us",
    "us": "us",
    "london": "gb",
    "manchester": "gb",
    "birmingham": "gb",
    "uk": "gb",
    "united kingdom": "gb",
    "toronto": "ca",
    "vancouver": "ca",
    "canada": "ca",
    "sydney": "au",
    "melbourne": "au",
    "australia": "au",
    "singapore": "sg",
    "berlin": "de",
    "munich": "de",
    "germany": "de",
    "amsterdam": "nl",
    "netherlands": "nl",
    "paris": "fr",
    "france": "fr",
}

ADZUNA_SUPPORTED_COUNTRIES = {"in", "us", "gb", "ca", "au", "sg", "de", "fr", "nl", "at", "be", "br", "ch", "es", "it", "mx", "nz", "pl", "ru", "za"}


def infer_country_code(location: str) -> tuple[str, bool]:
    """Infer Adzuna two-letter country code from a location string.

    Returns (country_code, is_supported_match). Defaults to 'in' if ambiguous/unknown,
    while flagging unsupported locations cleanly.
    """
    loc_lower = (location or "").strip().lower()
    if not loc_lower:
        return "in", False

    # Direct hint match
    for hint, code in CITY_COUNTRY_HINTS.items():
        if re.search(rf"\b{re.escape(hint)}\b", loc_lower):
            return code, True

    # Two-letter US state suffixes (e.g., "Austin, TX")
    if re.search(r",\s*(tx|ca|ny|wa|ma|il|ga|nc|fl|co|va)\b", loc_lower):
        return "us", True

    if loc_lower in ADZUNA_SUPPORTED_COUNTRIES:
        return ("gb" if loc_lower == "uk" else loc_lower), True

    return "us" if "remote" in loc_lower else "in", False


def default_currency_for_country(country_code: str) -> str:
    """Return the standard ISO currency code for an Adzuna country code."""
    return COUNTRY_CURRENCY_MAP.get(country_code.lower(), "USD")


def clean_text(raw: Any) -> str:
    """Clean HTML tags, entities, and noisy whitespace from text fields."""
    if raw is None:
        return ""
    text = str(raw)
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_url(url: str) -> str:
    """Strip tracking query parameters and normalize URL for primary deduplication."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        # Keep scheme, netloc, path; drop query/fragment tracking noise
        cleaned = parsed._replace(query="", fragment="")
        return urlunparse(cleaned).rstrip("/").lower()
    except Exception:
        return url.strip().lower()


def compute_age_days(posted_at: Optional[str]) -> Optional[int]:
    """Parse ISO-8601 timestamp and return non-negative age in days."""
    if not posted_at:
        return None
    try:
        iso_str = posted_at.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(0, delta.days)
    except Exception:
        return None


def detect_seniority(title: str, description: str = "") -> str:
    """Infer posting seniority level from title first, then description."""
    t = (title or "").lower()
    if re.search(r"\b(principal|staff|distinguished|architect|director|vp|head of)\b", t):
        return "Principal / Lead"
    if re.search(r"\b(lead|tech lead|team lead)\b", t):
        return "Lead"
    if re.search(r"\b(sr\.?|senior|iii|iv)\b", t):
        return "Senior"
    if re.search(r"\b(jr\.?|junior|entry[- ]level|intern|trainee|fresher|associate|graduate|i)\b", t):
        return "Junior / Entry"
    if re.search(r"\b(mid[- ]level|ii|intermediate)\b", t):
        return "Mid-level"

    d = (description or "")[:600].lower()
    if re.search(r"\b([5-9]|1\d)\+?\s*years\b", d):
        return "Senior"
    if re.search(r"\b([2-4])\s*[-–]\s*([4-6])\s*years\b", d):
        return "Mid-level"
    if re.search(r"\b(0\s*[-–]\s*[12]|1\+?)\s*years?\b", d):
        return "Junior / Entry"
    return "Unspecified"


def detect_work_mode(title: str, location: str, description: str = "") -> str:
    """Infer Remote / Hybrid / On-site work mode."""
    combined = f"{title} {location} {description[:500]}".lower()
    if re.search(r"\b(hybrid|flexible work)\b", combined):
        return "Hybrid"
    if re.search(r"\b(remote|work from home|wfh|telecommute)\b", combined):
        return "Remote"
    if re.search(r"\b(on[- ]?site|in[- ]?office|in[- ]?person)\b", combined):
        return "On-site"
    return "Unspecified"


def infer_salary_period(
    salary_min: Optional[float],
    salary_max: Optional[float],
    currency: str,
    description: str = "",
) -> SalaryPeriod:
    """Infer whether numeric salary values represent hourly, daily, monthly, or annual pay."""
    values = [v for v in (salary_min, salary_max) if v is not None and v > 0]
    if not values:
        return "unknown"
    avg = sum(values) / len(values)
    desc_lower = (description or "").lower()

    if re.search(r"\b(per hour|/\s*hr|/hour|hourly)\b", desc_lower) and avg < 500:
        return "hourly"
    if re.search(r"\b(per day|/\s*day|daily rate)\b", desc_lower) and avg < 2500:
        return "daily"
    if re.search(r"\b(per month|/\s*month|monthly|p\.m\.)\b", desc_lower):
        if currency == "INR" and avg < 500000:
            return "monthly"
        if currency != "INR" and avg < 25000:
            return "monthly"

    # Magnitude heuristics when text is silent
    if currency in {"USD", "GBP", "EUR", "CAD", "AUD", "SGD"}:
        if avg <= 250:
            return "hourly"
        if avg <= 1500:
            return "daily"
        if avg <= 12000:
            return "monthly"
        return "annual"

    if currency == "INR":
        if avg <= 2500:
            return "hourly"
        if avg <= 150000:
            return "monthly"
        return "annual"

    return "annual"


def normalize_salary_to_annual(
    salary_min: Optional[float],
    salary_max: Optional[float],
    currency: Optional[str],
    description: str = "",
    fallback_currency: str = "USD",
) -> tuple[Optional[float], Optional[float], Optional[float], SalaryPeriod, str, Optional[str]]:
    """Normalize disclosed salary range into annual figures in original currency.

    Returns:
        (annual_min, annual_max, annual_mid, period, resolved_currency, normalization_note)
    """
    resolved_currency = (currency or fallback_currency or "USD").upper()

    # Validate numbers
    s_min = float(salary_min) if isinstance(salary_min, (int, float)) and salary_min > 0 else None
    s_max = float(salary_max) if isinstance(salary_max, (int, float)) and salary_max > 0 else None
    if s_min is None and s_max is None:
        return None, None, None, "unknown", resolved_currency, None

    if s_min is not None and s_max is not None and s_min > s_max:
        s_min, s_max = s_max, s_min

    period = infer_salary_period(s_min, s_max, resolved_currency, description)
    multiplier = {
        "hourly": 2080.0,
        "daily": 260.0,
        "monthly": 12.0,
        "annual": 1.0,
        "unknown": 1.0,
    }[period]

    ann_min = round(s_min * multiplier, 2) if s_min is not None else None
    ann_max = round(s_max * multiplier, 2) if s_max is not None else None

    if ann_min is not None and ann_max is not None:
        ann_mid = round((ann_min + ann_max) / 2.0, 2)
    else:
        ann_mid = ann_min if ann_min is not None else ann_max

    note = None
    if period != "annual":
        note = f"Converted from {period} rate (x{int(multiplier)}) to annual {resolved_currency}"

    return ann_min, ann_max, ann_mid, period, resolved_currency, note


def normalize_adzuna_result(
    raw: dict[str, Any],
    country_code: str,
    search_query_used: str = "",
) -> Optional[JobPosting]:
    """Safely normalize a raw Adzuna job dict into a validated JobPosting schema.

    Returns None if the payload is fundamentally malformed (e.g., not a dict or missing title).
    """
    if not isinstance(raw, dict):
        return None

    title = clean_text(raw.get("title"))
    if not title:
        return None

    company_obj = raw.get("company")
    if isinstance(company_obj, dict):
        employer = clean_text(company_obj.get("display_name")) or "Undisclosed Employer"
    elif isinstance(company_obj, str):
        employer = clean_text(company_obj) or "Undisclosed Employer"
    else:
        employer = "Undisclosed Employer"

    loc_obj = raw.get("location")
    if isinstance(loc_obj, dict):
        area = loc_obj.get("area")
        if isinstance(area, list) and area:
            location = clean_text(loc_obj.get("display_name") or ", ".join(str(x) for x in area[-2:]))
        else:
            location = clean_text(loc_obj.get("display_name")) or "Unspecified"
    elif isinstance(loc_obj, str):
        location = clean_text(loc_obj) or "Unspecified"
    else:
        location = "Unspecified"

    description = clean_text(raw.get("description"))
    url = str(raw.get("redirect_url") or raw.get("url") or "").strip()
    provider_id = str(raw.get("id")) if raw.get("id") is not None else None
    posted_at = str(raw.get("created")) if raw.get("created") else None
    age_days = compute_age_days(posted_at)

    # Salary extraction
    fallback_curr = default_currency_for_country(country_code)
    raw_currency = raw.get("salary_currency") or fallback_curr
    s_min = raw.get("salary_min")
    s_max = raw.get("salary_max")
    try:
        s_min_num = float(s_min) if s_min is not None else None
    except (TypeError, ValueError):
        s_min_num = None
    try:
        s_max_num = float(s_max) if s_max is not None else None
    except (TypeError, ValueError):
        s_max_num = None

    ann_min, ann_max, ann_mid, period, resolved_curr, norm_note = normalize_salary_to_annual(
        s_min_num,
        s_max_num,
        str(raw_currency),
        description=description,
        fallback_currency=fallback_curr,
    )

    stable_seed = f"{provider_id or ''}|{normalize_url(url)}|{title.lower()}|{employer.lower()}"
    internal_id = hashlib.sha256(stable_seed.encode("utf-8")).hexdigest()[:16]

    return JobPosting(
        id=internal_id,
        provider_id=provider_id,
        source="adzuna",
        is_synthetic=False,
        title=title,
        employer=employer,
        location=location,
        country_code=country_code.lower(),
        description=description,
        url=url,
        posted_at=posted_at,
        age_days=age_days,
        salary_min=s_min_num if (s_min_num and s_min_num > 0) else None,
        salary_max=s_max_num if (s_max_num and s_max_num > 0) else None,
        salary_currency=resolved_curr if (ann_mid is not None) else None,
        salary_period=period,
        salary_is_predicted=str(raw.get("salary_is_predicted", "0")) in {"1", "true", "True"},
        normalized_annual_min=ann_min,
        normalized_annual_max=ann_max,
        normalized_annual_mid=ann_mid,
        normalized_currency=resolved_curr if (ann_mid is not None) else None,
        salary_normalization_note=norm_note,
        seniority_detected=detect_seniority(title, description),
        work_mode_detected=detect_work_mode(title, location, description),
        search_query_used=search_query_used,
    )
