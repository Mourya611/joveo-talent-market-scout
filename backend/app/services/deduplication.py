"""Deduplication and relevance filtering for normalized job postings."""

from __future__ import annotations

import re
from typing import Iterable

from app.schemas.job import JobPosting
from app.services.normalization import normalize_url


STOPWORDS = {
    "a", "an", "and", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with",
    "senior", "jr", "junior", "sr", "lead", "staff", "principal", "associate", "mid", "level",
}


def _normalize_key_part(value: str) -> str:
    """Normalize text for secondary composite deduplication."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (value or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def deduplicate_postings(postings: Iterable[JobPosting]) -> list[JobPosting]:
    """Remove duplicate postings using primary (provider ID / normalized URL) and secondary keys.

    Primary key:
      - provider_id (if present)
      - normalized URL (query/fragment stripped)
    Secondary key:
      - normalized (title, employer, location)
    """
    seen_provider_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_composite: set[tuple[str, str, str]] = set()
    unique: list[JobPosting] = []

    for posting in postings:
        pid = (posting.provider_id or "").strip()
        norm_url = normalize_url(posting.url)
        composite = (
            _normalize_key_part(posting.title),
            _normalize_key_part(posting.employer),
            _normalize_key_part(posting.location),
        )

        if pid and pid in seen_provider_ids:
            continue
        if norm_url and norm_url in seen_urls:
            continue
        if composite[0] and composite in seen_composite:
            continue

        if pid:
            seen_provider_ids.add(pid)
        if norm_url:
            seen_urls.add(norm_url)
        if composite[0]:
            seen_composite.add(composite)

        unique.append(posting)

    return unique


def _role_keywords(role: str, title_variants: list[str] | None = None) -> set[str]:
    """Extract meaningful role tokens from the target role and search variants."""
    tokens: set[str] = set()
    sources = [role] + (title_variants or [])
    for text in sources:
        for word in re.findall(r"[a-z0-9\+#\.]+", (text or "").lower()):
            if len(word) >= 2 and word not in STOPWORDS:
                tokens.add(word)
    return tokens


def filter_relevant_postings(
    unique_postings: list[JobPosting],
    role: str,
    title_variants: list[str] | None = None,
    work_mode: str | None = None,
) -> list[JobPosting]:
    """Score and filter unique postings for role relevance without discarding valid matches.

    Every posting receives a deterministic `relevance_score` in [0.0, 1.0].
    Postings whose title OR description matches at least one meaningful role token are retained.
    """
    keywords = _role_keywords(role, title_variants)
    if not keywords:
        return unique_postings

    relevant: list[JobPosting] = []
    for posting in unique_postings:
        title_lower = posting.title.lower()
        desc_lower = posting.description.lower()

        title_hits = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", title_lower))
        desc_hits = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", desc_lower))

        if title_hits > 0:
            score = min(1.0, 0.5 + 0.25 * title_hits + 0.05 * desc_hits)
        elif desc_hits >= 2:
            score = min(0.75, 0.25 * desc_hits)
        elif desc_hits == 1 and len(keywords) == 1:
            score = 0.5
        else:
            continue

        if work_mode and work_mode.lower() in {"remote", "hybrid", "on-site"}:
            if posting.work_mode_detected and posting.work_mode_detected.lower() == work_mode.lower():
                score = min(1.0, score + 0.1)

        relevant.append(posting.model_copy(update={"relevance_score": round(score, 2)}))

    relevant.sort(key=lambda p: p.relevance_score, reverse=True)
    return relevant
