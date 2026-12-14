# 2–3 Minute Demo Walkthrough Script

**Target Duration:** ~2 minutes 45 seconds

---

## 0:00 – 0:30 | Problem & Architecture Overview
- "Hi, this is my submission for the Joveo Talent Market Scout Agent."
- Show `docs/architecture.md` or the codebase structure (`backend/app/agent/graph.py`, `state.py`, `nodes.py`).
- Explain: "Instead of a single prompt or static script, the agent is an explicit LangGraph `StateGraph` with a typed `MarketScoutState`, `MemorySaver` checkpointing, conditional routing for clarity and retry bounds, a `@tool`-wrapped Adzuna REST client bound to the LLM, and `Send()` parallel batching for large datasets."

## 0:30 – 1:15 | Live Run 1: Ambiguous Request + HITL Resume (`Engineer, Texas`)
- Open the React UI (`http://localhost:5173`) -> Click **New Request** -> Select preset **"Engineer, Texas (Ambiguous HITL)"** -> Click **Start Analysis**.
- Show the **Agent Workspace**: point out that `assess_request_clarity` detects both the generic role (`Engineer`) and broad state (`Texas`), and pauses via LangGraph `interrupt()` with 1–3 targeted questions.
- Answer the questions (e.g., *"Software Engineer"*, *"Austin, TX"*, *"Senior, Hybrid"*) and click **Submit Answers & Resume Thread**.
- Point out `Command(resume=...)` resuming the *same* `thread_id` checkpoint into `plan_search` -> optional **Search Plan Approval** HITL #2 -> edit/approve -> `fetch_job_postings`.

## 1:15 – 2:00 | Live Data Processing & Executive Report
- Show the pipeline counters in the Workspace (`Retrieved -> Unique -> Relevant -> With Salary`) and activity timeline.
- Click **Open Market Intelligence Report**.
- Walk through:
  - **Summary & Hiring Outlook** (`Competitive` / `Favourable` / `Hard to fill` with one-line reason).
  - **Confidence-tagged Insights** showing exact supporting posting counts.
  - **Compensation Intelligence** (Median, P25–P75 middle 50%, disclosure rate, period normalization notes).
  - **Skills Demand & Top Employers** (alias-merged, counted once per posting).
  - Click **Download JSON**, **Download Markdown**, and **View Raw Job Data** to show full traceability.

## 2:00 – 2:45 | Clear Request, Retry Loop & Reliability (`Data Analyst, Bangalore`)
- Mention the second sample run (`samples/clear_request/`): `"Data Analyst, Bangalore"` skips the clarification pause automatically and runs straight through.
- Highlight edge-case handling in `backend/tests/` (`pytest` passing): >200 postings batched via LangGraph `Send()`, max 2 broadening retries on sparse results, hourly/monthly salary normalization, HTTP 429/timeout handling, and LLM structured-output fallback.
- Wrap up with one honest limitation (Adzuna salary sparsity + `MemorySaver` in-memory threads) and next step (`PostgresSaver`).
