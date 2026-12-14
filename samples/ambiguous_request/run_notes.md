# Sample Run 2: Ambiguous Request (`Engineer, Texas`)

- **Thread ID:** `sample-ambiguous-engineer-texas`
- **Clarification Paused:** `True` (LangGraph `interrupt()` triggered)
- **Questions Asked by Agent:**
  - **Q:** What specific discipline or specialization of 'Engineer' are you hiring for (e.g., Software Engineer, Data Engineer, Civil Engineer, Mechanical Engineer)?
    - **A:** Software Engineer
  - **Q:** For 'Texas', should we target a specific city/metro (e.g., Austin, Dallas, Houston) or search across the entire region / remote roles?
    - **A:** Austin, TX
  - **Q:** Which city or metro area in Texas should candidates be based in, or are you open to remote across Texas?
    - **A:** Austin, TX
- **Resolved Target:** `Software Engineer` in `Austin, TX`
- **Search Plan:** `{"title_variants": ["Software Engineer", "Backend Engineer", "Full Stack Engineer", "Application Engineer"], "location": "Austin, TX", "country_code": "us", "date_days": 30, "target_postings": 60, "work_mode_filter": null, "rationale": "These four titles cover the most common naming conventions employers use for general software development roles in Austin, capturing both broad (Software Engineer) and specialized (Backend, Full Stack, Application) positions to maximize relevant postings."}`
- **Pipeline Counts:** `{"retrieved": 50, "unique": 49, "relevant": 49, "with_salary": 49}`
- **Search Attempts / Broadening Retries:** `0`
- **Batches Processed (Send API):** `2`
- **Hiring Outlook:** `{'label': 'Competitive', 'reason': 'Strong posting volume (49 relevant) but demand is concentrated among a few employers and senior roles, creating moderate competition.'}`