"""Pydantic schemas for the structured Talent Market Brief and Markdown/JSON export."""

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


ConfidenceLevel = Literal["High", "Medium", "Low"]
HiringOutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]


class MarketInsight(BaseModel):
    """Single evidence-backed finding with confidence tag and traceable posting count."""

    title: str = Field(..., min_length=3)
    description: str = Field(..., min_length=10)
    confidence: ConfidenceLevel
    supporting_postings: int = Field(..., ge=0)
    supporting_evidence: list[str] = Field(default_factory=list)
    calculation_or_reasoning: str = Field(..., min_length=5)


class Recommendations(BaseModel):
    """Actionable hiring guidance for the CSM and client."""

    suggested_job_title: str = Field(..., min_length=2)
    recommended_salary_band: Optional[str] = Field(default=None)
    top_skills: list[str] = Field(default_factory=list)
    hiring_recommendations: list[str] = Field(default_factory=list)


class HiringOutlook(BaseModel):
    """Exactly one hiring outlook rating per brief with a one-line explanation."""

    label: HiringOutlookLabel
    reason: str = Field(..., min_length=5)


class LLMGeneratedBriefContent(BaseModel):
    """Portion of the brief synthesized by the LLM directly from computed statistics."""

    summary: str = Field(..., min_length=20, description="2-3 sentences summarizing the market")
    insights: list[MarketInsight] = Field(..., min_length=2, max_length=6)
    recommendations: Recommendations
    hiring_outlook: HiringOutlook


class DemandMetrics(BaseModel):
    """Deterministic demand and volume metrics computed with Python/Pandas."""

    total_retrieved: int = 0
    total_unique: int = 0
    total_relevant: int = 0
    posts_last_24h: int = 0
    posts_last_7d: int = 0
    posts_last_14d: int = 0
    posts_last_30d_plus: int = 0
    posts_missing_date: int = 0
    recency_distribution: list[dict[str, Any]] = Field(default_factory=list)
    top_employers: list[dict[str, Any]] = Field(default_factory=list)
    seniority_distribution: list[dict[str, Any]] = Field(default_factory=list)
    location_distribution: list[dict[str, Any]] = Field(default_factory=list)


class CompensationMetrics(BaseModel):
    """Deterministic salary statistics in one normalized annual currency."""

    currency: str = "INR"
    period: str = "annual"
    disclosed_count: int = 0
    disclosure_rate_pct: float = 0.0
    excluded_invalid_count: int = 0
    other_currencies_detected: dict[str, int] = Field(default_factory=dict)
    min_salary: Optional[float] = None
    max_salary: Optional[float] = None
    median_salary: Optional[float] = None
    p25_salary: Optional[float] = None
    p75_salary: Optional[float] = None
    middle_50_range: Optional[str] = None
    normalization_assumptions: list[str] = Field(default_factory=list)
    salary_distribution_buckets: list[dict[str, Any]] = Field(default_factory=list)
    salary_records: list[dict[str, Any]] = Field(default_factory=list)


class SkillFrequency(BaseModel):
    """Single normalized skill frequency record (counted at most once per posting)."""

    skill: str
    category: Literal["technical", "soft"]
    count: int
    percentage: float


class SkillsMetrics(BaseModel):
    """Aggregated skill demand across relevant unique postings."""

    total_postings_analyzed: int = 0
    total_postings_with_skills: int = 0
    top_technical_skills: list[SkillFrequency] = Field(default_factory=list)
    top_soft_skills: list[SkillFrequency] = Field(default_factory=list)
    all_skills: list[SkillFrequency] = Field(default_factory=list)


class RunNotes(BaseModel):
    """Audit trail of the agent run, clarifications, queries, and data caveats."""

    original_request: str
    questions_asked: list[str] = Field(default_factory=list)
    user_answers: dict[str, str] = Field(default_factory=dict)
    search_queries: list[str] = Field(default_factory=list)
    search_attempts: int = 0
    total_jobs_fetched: int = 0
    unique_jobs_analyzed: int = 0
    relevant_jobs_analyzed: int = 0
    batches_processed: int = 0
    missing_data: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    errors_and_limitations: list[str] = Field(default_factory=list)
    confidence_thresholds_rationale: str = ""


class MarketBriefReport(BaseModel):
    """Complete validated Talent Market Scout output report."""

    thread_id: str
    generated_at: str
    role: str
    location: str
    demo_mode: bool = False
    summary: str
    insights: list[MarketInsight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    demand_metrics: DemandMetrics
    compensation_metrics: CompensationMetrics
    skills_metrics: SkillsMetrics
    run_notes: RunNotes
