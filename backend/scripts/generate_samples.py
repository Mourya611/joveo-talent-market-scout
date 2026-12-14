"""Generate the two required live assessment sample runs using real Adzuna + Groq APIs."""

from __future__ import annotations

import json
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agent.graph import build_market_scout_graph


ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLES_DIR = ROOT_DIR / "samples"


def _write_sample(folder_name: str, final_state: dict, run_notes_md: str) -> None:
    out_dir = SAMPLES_DIR / folder_name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "final_brief.json").write_text(
        json.dumps(final_state["final_brief"], indent=2), encoding="utf-8"
    )
    (out_dir / "final_brief.md").write_text(
        final_state["final_brief_markdown"], encoding="utf-8"
    )
    (out_dir / "run_notes.md").write_text(run_notes_md, encoding="utf-8")


def main() -> None:
    # 1. Clear Request: Data Analyst, Bangalore
    graph_clear = build_market_scout_graph(checkpointer=MemorySaver())
    clear_tid = "sample-clear-data-analyst-bangalore"
    clear_state = graph_clear.invoke(
        {
            "thread_id": clear_tid,
            "user_id": "sample_csm_india",
            "role": "Data Analyst",
            "location": "Bangalore",
            "auto_approve_plan": True,
        },
        config={"configurable": {"thread_id": clear_tid}},
    )
    clear_notes = "\n".join(
        [
            "# Sample Run 1: Clear Request (`Data Analyst, Bangalore`)",
            "",
            f"- **Thread ID:** `{clear_tid}`",
            f"- **Clarification Paused:** `False` (request evaluated as clear: `{clear_state.get('clarity_reasoning')}`)",
            f"- **Search Plan:** `{json.dumps(clear_state.get('search_plan'))}`",
            f"- **Pipeline Counts:** `{json.dumps(clear_state.get('dedup_stats'))}`",
            f"- **Search Attempts / Broadening Retries:** `{clear_state.get('search_attempt')}`",
            f"- **Batches Processed (Send API):** `{len(clear_state.get('analysis_batches') or [])}`",
            f"- **Hiring Outlook:** `{clear_state['final_brief']['hiring_outlook']}`",
        ]
    )
    _write_sample("clear_request", clear_state, clear_notes)
    print(f"[CLEAR] Completed: {clear_state['dedup_stats']}")

    # 2. Ambiguous Request: Engineer, Texas
    graph_ambig = build_market_scout_graph(checkpointer=MemorySaver())
    ambig_tid = "sample-ambiguous-engineer-texas"
    ambig_cfg = {"configurable": {"thread_id": ambig_tid}}
    paused = graph_ambig.invoke(
        {
            "thread_id": ambig_tid,
            "user_id": "sample_csm_us",
            "role": "Engineer",
            "location": "Texas",
            "auto_approve_plan": True,
        },
        config=ambig_cfg,
    )
    interrupt_info = paused["__interrupt__"][0].value
    questions = interrupt_info["questions"]
    simulated_answers = {}
    for q in questions:
        ql = q.lower()
        if "texas" in ql or "city" in ql or "metro" in ql or "location" in ql:
            simulated_answers[q] = "Austin, TX"
        elif "discipline" in ql or "specialization" in ql or "engineer" in ql:
            simulated_answers[q] = "Software Engineer"
        else:
            simulated_answers[q] = "Senior level, Hybrid, USD"

    ambig_final = graph_ambig.invoke(
        Command(resume={"answers": simulated_answers}),
        config=ambig_cfg,
    )
    ambig_notes_lines = [
        "# Sample Run 2: Ambiguous Request (`Engineer, Texas`)",
        "",
        f"- **Thread ID:** `{ambig_tid}`",
        "- **Clarification Paused:** `True` (LangGraph `interrupt()` triggered)",
        "- **Questions Asked by Agent:**",
    ]
    for q in questions:
        ambig_notes_lines.append(f"  - **Q:** {q}")
        ambig_notes_lines.append(f"    - **A:** {simulated_answers.get(q, '')}")
    ambig_notes_lines.extend(
        [
            f"- **Resolved Target:** `{ambig_final.get('role')}` in `{ambig_final.get('location')}`",
            f"- **Search Plan:** `{json.dumps(ambig_final.get('search_plan'))}`",
            f"- **Pipeline Counts:** `{json.dumps(ambig_final.get('dedup_stats'))}`",
            f"- **Search Attempts / Broadening Retries:** `{ambig_final.get('search_attempt')}`",
            f"- **Batches Processed (Send API):** `{len(ambig_final.get('analysis_batches') or [])}`",
            f"- **Hiring Outlook:** `{ambig_final['final_brief']['hiring_outlook']}`",
        ]
    )
    _write_sample("ambiguous_request", ambig_final, "\n".join(ambig_notes_lines))
    print(f"[AMBIGUOUS] Completed: {ambig_final['dedup_stats']}")


if __name__ == "__main__":
    main()
