"""Conditional routing functions for the LangGraph Talent Market Scout StateGraph."""

from __future__ import annotations

from typing import Union
from langgraph.types import Send

from app.agent.state import MarketScoutState
from app.config import get_settings


def route_after_clarity(state: MarketScoutState) -> str:
    """Route to human clarification interrupt when unclear, otherwise proceed directly to search planning."""
    if state.get("is_request_clear", False):
        return "plan_search"
    return "clarify_with_human"


def route_after_sufficiency(state: MarketScoutState) -> Union[str, list[Send]]:
    """Route to broaden_search (max retries) or fan-out parallel analysis batches via Send API."""
    insufficient = state.get("insufficient_results", False)
    attempt = int(state.get("search_attempt", 0))
    max_retries = int(state.get("maximum_retries", 2))

    if insufficient and attempt < max_retries:
        return "broaden_search"

    # Fan-out via LangGraph Send API for batched analysis (always <= 200 postings per batch)
    relevant = state.get("relevant_postings") or []
    if not relevant:
        return "analyze_market"

    batch_size = min(200, max(5, get_settings().analysis_batch_size))
    batches = [relevant[i : i + batch_size] for i in range(0, len(relevant), batch_size)]
    total_batches = len(batches)

    return [
        Send(
            "analyze_batch",
            {
                "batch_index": idx,
                "total_batches": total_batches,
                "batch_postings": batch,
                "role": state.get("role", ""),
                "location": state.get("location", ""),
            },
        )
        for idx, batch in enumerate(batches)
    ]
