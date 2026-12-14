"""Pydantic schemas for API requests, HITL payloads, search plans, and execution state."""

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class HiringRequestInput(BaseModel):
    """Input payload to start a Talent Market Scout analysis run."""

    role: str = Field(..., min_length=1, description="Target job role, e.g., 'Data Analyst' or 'Engineer'")
    location: str = Field(..., min_length=1, description="Target city, region, or country")
    seniority: Optional[str] = Field(default=None, description="e.g., Junior, Mid, Senior, Lead")
    work_mode: Optional[str] = Field(default=None, description="e.g., Remote, Hybrid, On-site")
    employment_type: Optional[str] = Field(default=None, description="e.g., Full-time, Contract")
    currency: Optional[str] = Field(default=None, description="Preferred reporting currency, e.g., INR, USD")
    additional_requirements: Optional[str] = Field(default=None, description="Extra hiring context")
    auto_approve_plan: bool = Field(
        default=False,
        description="If True, skips the second HITL search-plan approval pause (useful for CLI/batch runs).",
    )
    use_demo_data: bool = Field(
        default=False,
        description="Explicitly opt into labelled synthetic demo mode when API credentials are unavailable.",
    )
    user_id: str = Field(default="default_user", description="User identifier for cross-run preference memory")


class ClarificationSubmitRequest(BaseModel):
    """Human answers submitted to resume a paused clarification interrupt."""

    answers: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping from question text (or index) to the user's answer",
    )
    raw_text: Optional[str] = Field(
        default=None,
        description="Optional free-form clarification response if answers dict is empty",
    )


class SearchPlan(BaseModel):
    """Structured search plan drafted by the agent and optionally approved/edited by the user."""

    title_variants: list[str] = Field(..., min_length=1, max_length=6)
    location: str = Field(..., min_length=1)
    country_code: str = Field(default="in", min_length=2, max_length=2)
    date_days: int = Field(default=30, ge=1, le=90)
    target_postings: int = Field(default=50, ge=10, le=300)
    work_mode_filter: Optional[str] = Field(default=None)
    rationale: str = Field(default="")


class PlanApprovalRequest(BaseModel):
    """Human approval or modification of the drafted search plan."""

    approved: bool = Field(default=True)
    search_plan: Optional[SearchPlan] = Field(default=None)


class ActivityEvent(BaseModel):
    """Timestamped execution event for live agent workspace visibility."""

    timestamp: str
    node: str
    status: Literal["started", "completed", "paused", "warning", "error"]
    summary: str


class DedupStats(BaseModel):
    """Pipeline counts distinguishing retrieved, unique, relevant, and salary-disclosing postings."""

    retrieved: int = 0
    unique: int = 0
    relevant: int = 0
    with_salary: int = 0


class AnalysisStartResponse(BaseModel):
    """Response returned when starting an analysis thread."""

    thread_id: str
    status: Literal["running", "awaiting_clarification", "awaiting_plan_approval", "completed", "failed"]
    current_node: str
    interrupt_payload: Optional[dict[str, Any]] = None
    demo_mode: bool = False


class AnalysisStatusResponse(BaseModel):
    """Detailed execution snapshot of a LangGraph thread."""

    thread_id: str
    status: Literal["running", "awaiting_clarification", "awaiting_plan_approval", "completed", "failed"]
    current_node: str
    role: str
    location: str
    is_request_clear: Optional[bool] = None
    clarification_questions: list[str] = Field(default_factory=list)
    clarification_answers: dict[str, str] = Field(default_factory=dict)
    search_plan: Optional[SearchPlan] = None
    search_attempt: int = 0
    maximum_retries: int = 2
    search_queries_executed: list[str] = Field(default_factory=list)
    dedup_stats: DedupStats = Field(default_factory=DedupStats)
    insufficient_results: bool = False
    batches_processed: int = 0
    interrupt_payload: Optional[dict[str, Any]] = None
    activity_log: list[ActivityEvent] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    demo_mode: bool = False
