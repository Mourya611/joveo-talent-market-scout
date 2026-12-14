"""Typed LangGraph state schemas for the Talent Market Scout Agent."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Optional, TypedDict


class MarketScoutState(TypedDict, total=False):
    """Strongly typed graph state shared across all LangGraph nodes."""

    # Execution identity & runtime flags
    thread_id: str
    user_id: str
    auto_approve_plan: bool
    use_demo_data: bool
    demo_mode: bool
    current_node: str

    # Step 1: Intake fields
    hiring_request: str
    role: str
    location: str
    seniority: Optional[str]
    employment_type: Optional[str]
    work_mode: Optional[str]
    currency: Optional[str]
    additional_requirements: Optional[str]

    # Step 2: Clarity & Human-in-the-Loop
    is_request_clear: bool
    clarity_reasoning: str
    clarification_questions: list[str]
    clarification_answers: dict[str, str]
    clarification_attempts: int

    # Step 3: Search planning & fetching
    search_plan: Optional[dict[str, Any]]
    plan_approved: bool
    search_attempt: int
    maximum_retries: int
    search_queries_executed: list[str]
    job_postings: list[dict[str, Any]]
    unique_postings: list[dict[str, Any]]
    relevant_postings: list[dict[str, Any]]
    total_postings: int
    dedup_stats: dict[str, int]
    fetch_errors: list[str]
    insufficient_results: bool
    min_postings_threshold: int

    # Step 4: Parallel batch analysis (LangGraph Send API reducer)
    analysis_batches: Annotated[list[dict[str, Any]], operator.add]
    batches_expected: int
    demand_analysis: dict[str, Any]
    compensation_analysis: dict[str, Any]
    skills_analysis: dict[str, Any]
    confidence_scores: dict[str, str]

    # Step 5: Structured brief & audit trail
    final_brief: Optional[dict[str, Any]]
    final_brief_markdown: Optional[str]
    run_notes: dict[str, Any]
    assumptions: list[str]
    missing_data: list[str]
    validation_passed: bool
    validation_retries: int
    errors: list[str]
    activity_log: list[dict[str, Any]]


class BatchAnalysisState(TypedDict):
    """Payload dispatched to each parallel analyze_batch worker via LangGraph Send."""

    batch_index: int
    total_batches: int
    batch_postings: list[dict[str, Any]]
    role: str
    location: str
