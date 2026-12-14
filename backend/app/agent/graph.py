"""Explicit LangGraph StateGraph assembly with checkpointer, Store, Send fan-out, and HITL interrupts."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agent.checkpoint import MEMORY_SAVER, PREFERENCE_STORE
from app.agent.nodes import (
    analyze_batch,
    analyze_market,
    approve_search_plan,
    assess_request_clarity,
    broaden_search,
    clarify_with_human,
    deduplicate_postings_node,
    evaluate_posting_sufficiency,
    fetch_job_postings,
    generate_market_brief,
    intake_request,
    plan_search,
    validate_final_output,
)
from app.agent.routing import route_after_clarity, route_after_sufficiency
from app.agent.state import MarketScoutState


def build_market_scout_graph(checkpointer=MEMORY_SAVER, store=PREFERENCE_STORE):
    """Compile and return the explicit Talent Market Scout LangGraph StateGraph."""
    builder = StateGraph(MarketScoutState)

    # Register all explicit nodes
    builder.add_node("intake_request", intake_request)
    builder.add_node("assess_request_clarity", assess_request_clarity)
    builder.add_node("clarify_with_human", clarify_with_human)
    builder.add_node("plan_search", plan_search)
    builder.add_node("approve_search_plan", approve_search_plan)
    builder.add_node("fetch_job_postings", fetch_job_postings)
    builder.add_node("deduplicate_postings", deduplicate_postings_node)
    builder.add_node("evaluate_posting_sufficiency", evaluate_posting_sufficiency)
    builder.add_node("broaden_search", broaden_search)
    builder.add_node("analyze_batch", analyze_batch)
    builder.add_node("analyze_market", analyze_market)
    builder.add_node("generate_market_brief", generate_market_brief)
    builder.add_node("validate_final_output", validate_final_output)

    # Linear & conditional graph edges
    builder.add_edge(START, "intake_request")
    builder.add_edge("intake_request", "assess_request_clarity")

    builder.add_conditional_edges(
        "assess_request_clarity",
        route_after_clarity,
        {
            "clarify_with_human": "clarify_with_human",
            "plan_search": "plan_search",
        },
    )
    builder.add_edge("clarify_with_human", "plan_search")
    builder.add_edge("plan_search", "approve_search_plan")
    builder.add_edge("approve_search_plan", "fetch_job_postings")
    builder.add_edge("fetch_job_postings", "deduplicate_postings")
    builder.add_edge("deduplicate_postings", "evaluate_posting_sufficiency")

    # Sufficiency routing: broaden_search (<=2 retries), Send() parallel batches, or direct analyze_market if 0 postings
    builder.add_conditional_edges(
        "evaluate_posting_sufficiency",
        route_after_sufficiency,
        ["broaden_search", "analyze_batch", "analyze_market"],
    )
    builder.add_edge("broaden_search", "fetch_job_postings")
    builder.add_edge("analyze_batch", "analyze_market")
    builder.add_edge("analyze_market", "generate_market_brief")
    builder.add_edge("generate_market_brief", "validate_final_output")
    builder.add_edge("validate_final_output", END)

    return builder.compile(checkpointer=checkpointer, store=store)


MARKET_SCOUT_GRAPH = build_market_scout_graph()
