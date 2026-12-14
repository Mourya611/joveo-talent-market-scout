# Talent Market Scout Agent — Technical Write-Up

## 1. Architecture
The system is built as an explicit 13-node **LangGraph `StateGraph`** backed by a typed `MarketScoutState` schema, `MemorySaver` checkpointer, and `InMemoryStore` for cross-run user preferences (such as currency). I separated responsibilities cleanly across three layers:

1. **Control Flow & HITL (`agent/`)**: Explicit graph nodes handle intake, clarity gating, human clarification, search planning, plan approval, tool-driven fetching, deduplication, sufficiency routing (bounded to 2 broadening retries), parallel batch skill extraction via LangGraph's `Send()` API, brief synthesis, and schema validation.
2. **Deterministic Analytics (`services/`)**: Python and Pandas compute every numeric metric—URL/composite deduplication, salary period normalization (`hourly × 2080`, `monthly × 12`), interquartile compensation bands, and once-per-posting canonical skill counting (`Postgres` → `PostgreSQL`). Keeping math out of the LLM eliminates hallucinated counts and ensures every figure traces back to a job ID.
3. **API & UI (`api/`, `frontend/`)**: FastAPI executes `graph.stream(..., stream_mode="values")` on background threads so the React + TypeScript dashboard renders live node transitions, handles `interrupt()` pauses, and recovers state seamlessly on browser refresh.

## 2. Human-in-the-Loop (HITL)
Two native LangGraph `interrupt()` checkpoints sit inside the graph:
- **Clarity Pause (`clarify_with_human`)**: `assess_request_clarity` combines deterministic ambiguity rules (e.g., generic roles like `"Engineer"` or broad regions like `"Texas"`) with structured LLM judgment. When ambiguous, a conditional edge routes to `clarify_with_human`, which calls `interrupt()` with 1–3 targeted questions and suspends the thread in `MemorySaver`. When the user submits answers through the UI or `POST /api/analysis/{thread_id}/resume`, the backend invokes `Command(resume=...)` on the exact same `thread_id`, updating state without restarting earlier nodes. Clear requests like `"Data Analyst, Bangalore"` skip this node completely.
- **Search Plan Approval (`approve_search_plan`)**: Before executing Adzuna queries, a second optional `interrupt()` lets the CSM edit title variants, location, or date windows.

## 3. Failure Modes (Honest Assessment)
1. **Salary Period Ambiguity**: Some postings list numbers without explicit `"per hour"` or `"per month"` text. Magnitude heuristics (`<= 250` USD hourly, `<= 150,000` INR monthly) work well in practice but can misclassify unusual edge bands (e.g., part-time retainers).
2. **Adzuna Location & Sample Bias**: Adzuna aggregates public job boards and under-indexes startups or niche regional markets. Predicted salaries (`salary_is_predicted=1`) can also skew averages if treated as employer-disclosed; we explicitly flag them in `RunNotes`.
3. **LLM Structured Output Drift on Smaller Models**: Under high load or noisy descriptions, models occasionally omit fields or exceed posting counts. We mitigate this via retry + fallback model (`openai/gpt-oss-20b`), deterministic fallback brief generation, and a post-synthesis traceability cap in `validate_final_output`.
4. **In-Memory Thread Volatility**: `MemorySaver` retains paused checkpoints in RAM; a backend server restart mid-pause loses active `interrupt()` state (though completed reports persist in SQLite).

## 4. What's Next
- Swap `MemorySaver` for **`PostgresSaver`** / **`SqliteSaver`** so paused HITL runs survive server restarts and horizontal scaling.
- Add **multi-source aggregation** (e.g., Greenhouse/Lever public boards or USAJobs) and live FX conversion for cross-border remote roles.
- Introduce **semantic embedding clustering** for non-standard role titles and automated **evaluation harnesses** measuring skill-extraction precision against hand-labelled JDs.
