"""Pydantic schemas for normalized job postings."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


SalaryPeriod = Literal["annual", "monthly", "daily", "hourly", "unknown"]


class JobPosting(BaseModel):
    """Normalized representation of a job posting from Adzuna or demo fixtures."""

    id: str = Field(..., description="Internal deterministic posting identifier")
    provider_id: Optional[str] = Field(default=None, description="Upstream provider posting ID")
    source: str = Field(default="adzuna", description="Data source identifier")
    is_synthetic: bool = Field(default=False, description="True only for clearly labelled demo fixtures")

    title: str = Field(..., description="Job title")
    employer: str = Field(default="Undisclosed Employer", description="Company or hiring organization")
    location: str = Field(default="Unspecified", description="Normalized location display string")
    country_code: str = Field(default="in", description="Two-letter Adzuna country code")
    description: str = Field(default="", description="Cleaned job description text")
    url: str = Field(default="", description="Canonical job posting URL")
    posted_at: Optional[str] = Field(default=None, description="ISO-8601 timestamp if disclosed")
    age_days: Optional[int] = Field(default=None, description="Approximate age in days from posting date")

    # Original salary fields
    salary_min: Optional[float] = Field(default=None)
    salary_max: Optional[float] = Field(default=None)
    salary_currency: Optional[str] = Field(default=None)
    salary_period: SalaryPeriod = Field(default="unknown")
    salary_is_predicted: bool = Field(default=False)

    # Normalized annual salary fields
    normalized_annual_min: Optional[float] = Field(default=None)
    normalized_annual_max: Optional[float] = Field(default=None)
    normalized_annual_mid: Optional[float] = Field(default=None)
    normalized_currency: Optional[str] = Field(default=None)
    salary_normalization_note: Optional[str] = Field(default=None)

    # Enrichment metadata
    seniority_detected: Optional[str] = Field(default=None)
    work_mode_detected: Optional[str] = Field(default=None)
    search_query_used: Optional[str] = Field(default=None)
    relevance_score: float = Field(default=1.0)
