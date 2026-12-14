"""Structured prompt templates and LLM intermediate Pydantic schemas."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ClarityAssessmentOutput(BaseModel):
    """Structured LLM judgment on whether the hiring request needs user clarification."""

    is_clear: bool = Field(
        ...,
        description="True only if both the job role specialization and geographic scope are unambiguous.",
    )
    reasoning: str = Field(..., description="Brief explanation of why the request is clear or ambiguous.")
    questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 targeted clarifying questions if is_clear is False; empty if clear.",
    )


class ClarificationResolutionOutput(BaseModel):
    """Structured update to hiring fields after reading the user's clarification answers."""

    updated_role: str = Field(..., min_length=2)
    updated_location: str = Field(..., min_length=2)
    updated_seniority: Optional[str] = Field(default=None)
    updated_work_mode: Optional[str] = Field(default=None)
    updated_currency: Optional[str] = Field(default=None)
    assumptions_made: list[str] = Field(default_factory=list)


class SearchPlanLLMOutput(BaseModel):
    """Search plan drafted by the LLM before Adzuna execution."""

    title_variants: list[str] = Field(
        ...,
        min_length=1,
        max_length=4,
        description="2 to 4 realistic job title variations to query in Adzuna.",
    )
    location: str = Field(..., min_length=1)
    date_days: int = Field(default=30, ge=7, le=90)
    target_postings: int = Field(default=60, ge=15, le=250)
    rationale: str = Field(..., min_length=5)


class BroadenSearchLLMOutput(BaseModel):
    """Broadened query terms when initial search returned insufficient postings."""

    title_variants: list[str] = Field(..., min_length=1, max_length=4)
    broadened_location: str = Field(..., min_length=1)
    date_days: int = Field(default=60, ge=30, le=90)
    rationale: str = Field(..., min_length=5)


class PostingSkillItem(BaseModel):
    """Skills extracted for a single job posting ID."""

    posting_id: str
    skills: list[str] = Field(default_factory=list)


class BatchSkillExtractionOutput(BaseModel):
    """Batch skill extraction result returned by an LLM worker."""

    items: list[PostingSkillItem] = Field(default_factory=list)


CLARITY_SYSTEM_PROMPT = """You are a senior Technical Recruiter and Talent Market Scout at Joveo.
Evaluate whether a hiring request is specific enough to query a jobs API accurately.

A request is UNCLEAR if ANY of the following apply:
1. The role is overly generic or multi-discipline (e.g., "Engineer", "Developer", "Analyst", "Manager", "Designer", "Consultant") without a domain/specialty.
2. The location is a large state or whole country (e.g., "Texas", "California", "India", "USA", "UK") without specifying either a target city/metro or whether statewide/countrywide/remote results are wanted.
3. Critical hiring constraints are contradictory or missing when the request is very sparse.

A request is CLEAR if:
- The role names a specific job function (e.g., "Data Analyst", "Python Developer", "Senior AI Engineer", "Backend Engineer", "Machine Learning Engineer") AND
- The location names a specific city/metro (e.g., "Bangalore", "Hyderabad", "Austin, TX") OR explicitly states "Remote India" / "Remote US".

If unclear, produce 1 to 3 concise, high-value clarifying questions. Never exceed 3 questions."""


CLARIFICATION_RESOLUTION_PROMPT = """You are resolving user clarification answers for a Talent Market Scout hiring request.
Given the original request, the questions asked, and the user's answers:
- Update the role and location accurately based on the user's answers.
- Extract any mentioned seniority, work mode (Remote/Hybrid/On-site), or currency.
- If the user's answer is vague, partial, or irrelevant, pick a sensible industry-standard interpretation and explicitly list it in `assumptions_made`."""


SEARCH_PLAN_SYSTEM_PROMPT = """You are planning a job market search against the Adzuna Jobs API.
Generate 2 to 4 realistic, high-signal job title variations commonly used by employers for the target role.
RULES:
- Keep each title_variant concise (1 to 3 words, e.g., "Software Engineer", "Backend Engineer").
- NEVER include parentheses (), slashes /, or boolean operators like OR inside a title_variant.
- Keep `location` as a clean city/state string (e.g., "Austin, TX" or "Bangalore")."""


BROADEN_SEARCH_SYSTEM_PROMPT = """The initial Adzuna search returned too few relevant postings.
Propose 2 to 4 broader or adjacent job title variations and optionally widen the geographic scope.
RULES:
- Each title_variant MUST be a simple 1 to 3 word title with NO parentheses, slashes, or OR operators.
- `broadened_location` MUST be a clean city, state (e.g., "Texas"), or country name (e.g., "US" or "India") — never a long descriptive phrase."""


BATCH_SKILLS_SYSTEM_PROMPT = """Extract explicit technical and soft skills mentioned in each job posting below.
Return ONLY skills clearly evidenced in the title or description for each posting_id.
Normalize obvious variants (e.g., use PostgreSQL instead of Postgres, Kubernetes instead of K8s)."""


BRIEF_SYNTHESIS_SYSTEM_PROMPT = """You are a Senior Talent Market Intelligence Analyst preparing an executive brief for a Joveo Customer Success Manager to share with a client.

STRICT GROUNDING RULES:
1. Every number in your summary, insights, recommendations, and hiring outlook MUST come directly from the verified statistics JSON provided to you. NEVER invent job counts, employer counts, percentages, or salaries.
2. Each MarketInsight must include:
   - `supporting_postings`: exact integer count from the verified metrics (never exceeding `total_relevant`).
   - `confidence`: MUST follow the provided confidence rubric ("High", "Medium", or "Low").
   - `supporting_evidence`: concrete employer names, salary metrics, or skill frequencies from the verified data.
   - `calculation_or_reasoning`: short transparent explanation of how the metric was derived.
3. If salary disclosure is 0 or low, set `recommended_salary_band` to null or explicitly state insufficient disclosed data—never guess a salary band.
4. `hiring_outlook.label` MUST be exactly one of: "Favourable", "Competitive", or "Hard to fill", with a sharp one-line reason grounded in posting volume, employer competition, and salary/skill scarcity."""
