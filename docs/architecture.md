# Technical Architecture — Talent Market Scout Agent

## Graph Topology

```mermaid
flowchart TD
    START([START]) --> intake_request
    intake_request --> assess_request_clarity
    assess_request_clarity -->|is_request_clear = false| clarify_with_human["clarify_with_human (interrupt)"]
    assess_request_clarity -->|is_request_clear = true| plan_search
    clarify_with_human -->|Command resume| plan_search
    plan_search --> approve_search_plan["approve_search_plan (optional interrupt)"]
    approve_search_plan --> fetch_job_postings
    fetch_job_postings --> deduplicate_postings
    deduplicate_postings --> evaluate_posting_sufficiency
    evaluate_posting_sufficiency -->|insufficient & attempt < 2| broaden_search
    broaden_search --> fetch_job_postings
    evaluate_posting_sufficiency -->|sufficient or attempt >= 2| SendBatch["Send() -> analyze_batch (parallel)"]
    evaluate_posting_sufficiency -->|0 postings| analyze_market
    SendBatch --> analyze_market
    analyze_market --> generate_market_brief
    generate_market_brief --> validate_final_output
    validate_final_output --> END([END])
```

## State Schema (`MarketScoutState`)

| Field | Type | Responsibility |
|---|---|---|
| `thread_id`, `user_id` | `str` | Thread checkpoint identity & cross-run Store key |
| `role`, `location`, `seniority`, `work_mode`, `employment_type`, `currency` | `str \| Optional[str]` | Normalized hiring parameters |
| `is_request_clear`, `clarification_questions`, `clarification_answers` | `bool`, `list[str]`, `dict` | Clarity decision and HITL Q&A audit |
| `search_plan`, `plan_approved` | `dict`, `bool` | Active Adzuna query plan & approval status |
| `search_attempt`, `maximum_retries` | `int` | Broadening retry counter (capped at 2) |
| `job_postings`, `unique_postings`, `relevant_postings`, `dedup_stats` | `list[dict]`, `dict` | Pipeline stages separating raw vs unique vs relevant |
| `analysis_batches` | `Annotated[list[dict], operator.add]` | LangGraph `Send()` map-reduce accumulator |
| `demand_analysis`, `compensation_analysis`, `skills_analysis` | `dict` | Deterministic Python/Pandas statistics |
| `final_brief`, `final_brief_markdown`, `run_notes` | `dict`, `str` | Pydantic-validated JSON and Markdown brief |

## Why Separation of LLM vs. Deterministic Compute Matters

- **LLMs decide & synthesize**: ambiguity detection, search variant planning, tool argument selection (`bind_tools`), batch skill discovery, and narrative synthesis.
- **Python/Pandas computes numbers**: deduplication, hourly/monthly/annual pay normalization, quartiles (`P25`, `Median`, `P75`), per-posting unique skill counts, and insight count traceability checks.
