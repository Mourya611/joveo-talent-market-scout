# Talent Market Scout Agent

An end-to-end **Human-in-the-Loop (HITL) AI Agent** built with LangGraph, FastAPI, and React that transforms a hiring request (such as `"Data Analyst, Bangalore"` or `"Engineer, Texas"`) into an evidence-backed **Talent Market Brief** containing hiring volume, compensation benchmarks, top skills, hiring employer concentration, and an actionable hiring outlook.

---

## What This System Does

Hiring teams and Customer Success Managers (CSMs) routinely spend hours manually researching job boards to answer three core client questions before launching a recruitment campaign:
1. **How competitive is this role in this location?**
2. **What compensation band should we offer?**
3. **Which job title and skills should the job description lead with?**

The **Talent Market Scout Agent** automates this research workflow while keeping a human in control at critical decision points. Every statistic in the final brief is computed deterministically from real retrieved job postings and linked back to traceable source records—no numbers are guessed or fabricated.

---

## End-to-End Workflow (How It Works)

```text
  Hiring Request (Role, Location, Seniority, Work Mode, Currency)
        │
        ▼
  [1] Request Intake & Preference Hydration
        │
        ▼
  [2] Clarity Assessment ──(Ambiguous?)──▶ [HITL #1] Pause & Ask 1–3 Questions
        │                                         │
        │ (Clear)                                 │ User submits answers (resumes same thread)
        ▼                                         ▼
  [3] Search Plan Generation ◀────────────────────┘
        │
        ▼
  [4] [HITL #2] Search Plan Review / Approval (Optional interactive checkpoint)
        │
        ▼
  [5] Live Job Retrieval (Paginated queries against public Adzuna listings)
        │
        ▼
  [6] Two-Stage Deduplication & Relevance Filtering
        │
        ▼
  [7] Posting Sufficiency Check
        ├──(Too few results & retries < 2)──▶ Broaden Search Terms / Scope ──┐
        │                                                                      │
        │◀─────────────────────────────────────────────────────────────────────┘
        │
        ▼ (Sufficient postings OR max 2 broadening retries reached)
  [8] Parallel Batched Market Analysis (Demand, Compensation, Skills)
        │
        ▼
  [9] Market Brief Synthesis & Schema Validation
        │
        ▼
  Executive Report (Web Dashboard + JSON + Markdown + Traceable Raw Postings)
```

### Step-by-Step Walkthrough of the Workflow

1. **Request Intake**:
   A user submits a hiring request from the web UI (or API) with a **Role**, **Location**, and optional metadata (**Seniority**, **Work Mode**, **Employment Type**, **Currency**, and **Additional Requirements**). Each run gets a unique `thread_id`, and any saved user preferences (such as preferred reporting currency) are loaded across runs.

2. **Clarity Assessment & Human-in-the-Loop Clarification (Pause #1)**:
   - The agent evaluates whether the role and location are specific enough to gather high-signal market data.
   - **Clear request** (e.g., `"Data Analyst"` in `"Bangalore"`): Skips clarification automatically and proceeds straight to planning.
   - **Ambiguous request** (e.g., `"Engineer"` in `"Texas"`): Pauses execution in place at a persistent checkpoint, surfaces **1–3 targeted clarifying questions** in the UI (such as engineering discipline and target city/metro), and waits for user input. Once answered, the workflow resumes on the **exact same `thread_id`** rather than restarting from scratch.

3. **Search Plan Generation & Optional Approval (Pause #2)**:
   - Using the clarified role and location, the agent drafts a structured search plan: **2–4 job title variations**, target **location/country**, **recency window (days)**, and **target posting count**.
   - When interactive plan approval is enabled, the workflow pauses again so the user can review or edit the title variants, location, date window, or target count before any external job searches execute.

4. **Job Retrieval, Deduplication & Relevance Filtering**:
   - The agent queries live public job postings across the planned title variations and pages, handling rate limits, timeouts, and missing fields gracefully.
   - **Primary deduplication** removes duplicates sharing the same provider ID or canonical URL (ignoring tracking query parameters).
   - **Secondary deduplication** collapses cross-posted duplicates sharing the same normalized `(title, employer, location)`.
   - **Relevance filtering** scores and retains postings aligned with the requested role, distinguishing **Jobs Retrieved → Unique Jobs → Relevant Jobs → Jobs With Salary**.

5. **Sufficiency Check & Bounded Broadening Loop (Max 2 Retries)**:
   - If the count of relevant unique postings is below the configured threshold (default `8`), the agent automatically broadens the search—simplifying title modifiers, expanding the date window (e.g., 30 → 60 → 90 days), or widening city scope—and re-fetches.
   - Broadening is strictly capped at **2 retries**. If results remain sparse afterward, the agent continues with the available evidence and documents the sample-size limitation in the final report.

6. **Batched Market Analysis**:
   - Datasets (including large runs of **200+ postings**) are split into bounded batches processed in parallel, ensuring prompts stay well within model context limits.
   - **Demand & Volume**: Computes posting totals, recency distribution (`<=24h`, `2–7d`, `8–14d`, `15+d`), top hiring employers, seniority mix, and location breakdown.
   - **Compensation Intelligence**: Normalizes disclosed hourly (`× 2080`), daily (`× 260`), and monthly (`× 12`) salaries into annual pay within a single target currency (never mixing currencies silently), and computes **Min**, **Max**, **Median**, **25th/75th percentiles**, **Middle 50% range**, and **Salary Disclosure Rate**.
   - **Skills Demand**: Merges spelling variants and aliases (e.g., `Postgres` / `PostgreSQL` / `psql` → `PostgreSQL`, `k8s` → `Kubernetes`) and counts each skill **at most once per posting**.

7. **Brief Synthesis, Validation & Export**:
   - The agent synthesizes a structured executive brief containing a **2–3 sentence Market Summary**, **Evidence-Backed Insights** (each tagged `High` / `Medium` / `Low` confidence with exact supporting posting counts), **Recommendations** (suggested title, salary band, top JD skills), **Hiring Outlook** (`Favourable` / `Competitive` / `Hard to fill` + one-line reason), and **Run Notes** (questions asked, user answers, queries run, assumptions, and limitations).
   - The final output is validated against strict Pydantic schemas, persisted to run history, and made available in the dashboard for **JSON download**, **Markdown download**, and **raw posting inspection**.

---

## How to Execute the Project End-to-End

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 18+ & npm**
- API keys in `backend/.env` (copy from `.env.example`):
  - **Adzuna Jobs API**: `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` ([developer.adzuna.com](https://developer.adzuna.com/))
  - **LLM Provider**: `LLM_PROVIDER=groq` with `GROQ_API_KEY` (or `gemini` / `openai`)

### Step 1: Configure & Start the Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate      # On macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # Add your API keys to backend/.env
uvicorn app.main:app --reload --port 8000
```
Verify backend readiness at `http://127.0.0.1:8000/api/health`.

### Step 2: Install & Start the Frontend
Open a second terminal:
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser. Confirm the navbar displays **API Connected**.

### Step 3: Run Through the UI
1. **Test an Ambiguous Request (Full HITL Flow)**:
   - Go to **New Request** → select **`Engineer, Texas (Ambiguous HITL)`** → click **Start Analysis**.
   - In the **Agent Workspace**, watch the pipeline pause at **Human Clarify**, answer the 1–3 questions (e.g., `Software Engineer`, `Austin, TX`), and click **Submit Answers & Resume Thread**.
   - Review or edit the generated plan at **Plan Approval** and click **Approve & Fetch Postings**.
   - Inspect the live counters, activity timeline, and click **Open Market Intelligence Report** once complete.
2. **Test a Clear Request (Straight-Through Flow)**:
   - Go to **New Request** → select **`Data Analyst, Bangalore (Clear)`** → click **Start Analysis** (uncheck Plan Approval if you want an uninterrupted run).
   - Observe the clarification step being skipped automatically.
3. **Export & Inspect Traceability**:
   - Use **Download JSON**, **Download Markdown**, and **View Raw Job Data** on the Report screen, or revisit previous executions under **Run History**.

### Step 4: Run Automated Tests & Regenerate Sample Briefs
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m scripts.generate_samples
```

---

## Repository Structure

```text
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI app & health endpoint
│   │   ├── config.py              # Settings & confidence thresholds
│   │   ├── agent/                 # LangGraph StateGraph, nodes, routing, prompts, checkpoints
│   │   ├── api/                   # Execution manager & REST endpoints
│   │   ├── schemas/               # Pydantic v2 job, request & report models
│   │   ├── services/              # Adzuna client, normalization, dedup, salary & skills engines
│   │   ├── storage/               # SQLite run history store
│   │   └── tools/                 # LangChain @tool wrapper for Adzuna search
│   ├── scripts/generate_samples.py
│   ├── tests/                     # Pytest suite (unit, graph, HITL & FastAPI integration)
│   ├── requirements.txt
│   └── .env.example
├── frontend/                      # React + TypeScript + Vite + Tailwind + Recharts dashboard
├── samples/
│   ├── clear_request/             # Data Analyst, Bangalore (JSON, Markdown, run notes)
│   └── ambiguous_request/         # Engineer, Texas -> Austin, TX (JSON, Markdown, run notes)
├── docs/
│   ├── architecture.md            # Mermaid graph & state field breakdown
│   ├── technical_writeup.md       # 1-page architecture, HITL, failure modes & roadmap
│   └── demo_script.md             # 2–3 minute walkthrough script
├── .env.example
└── .gitignore
```

---

## Confidence Thresholds & Limitations

- **Confidence Thresholds**:
  - **High**: `>= 25` relevant postings (`>= 10` salary disclosures for pay insights).
  - **Medium**: `8–24` relevant postings (`3–9` salary disclosures); shared with caveats.
  - **Low**: `< 8` relevant postings (`< 3` salary disclosures); directional only.
- **Known Limitations**:
  - Public Adzuna listings represent a sample of active market postings and frequently omit employer-disclosed salaries (or mark them as Adzuna-predicted).
  - Paused HITL checkpoints live in `MemorySaver` in-process memory (while completed briefs and run history persist in SQLite).
  - Cross-currency postings are isolated rather than converted with live FX rates so compensation statistics remain mathematically consistent.
