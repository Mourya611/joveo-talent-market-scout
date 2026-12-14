"""Integration tests for LangGraph StateGraph, interrupt/resume, Send batching, retries, and FastAPI."""

from __future__ import annotations

import json
import httpx
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agent.graph import build_market_scout_graph
from app.api.execution_manager import ExecutionManager
from app.config import Settings
from app.main import create_app
from app.schemas.report import MarketBriefReport
from app.storage.sqlite_store import SQLiteHistoryStore
from app.tools.adzuna_tool import set_active_job_service
from tests.conftest import build_mock_job_service, make_adzuna_item


def _make_sample_adzuna_handler(count: int = 12, title: str = "Data Analyst", city: str = "Bangalore"):
    items = [
        make_adzuna_item(
            i,
            title=title if i % 2 == 0 else f"Senior {title}",
            company=f"Company {i}",
            location=city,
            salary_min=900000 + i * 50000,
            salary_max=1300000 + i * 50000,
            salary_currency="INR" if "bangalore" in city.lower() else "USD",
        )
        for i in range(1, count + 1)
    ]

    def handler(request: httpx.Request):
        return httpx.Response(200, json={"count": len(items), "results": items})

    return handler


def test_clear_request_skips_clarification_and_completes(monkeypatch, test_settings: Settings):
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: test_settings)

    set_active_job_service(build_mock_job_service(_make_sample_adzuna_handler(12), test_settings))

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "test-clear-1"}}

    result = graph.invoke(
        {
            "thread_id": "test-clear-1",
            "role": "Data Analyst",
            "location": "Bangalore",
            "auto_approve_plan": True,
        },
        config=config,
    )

    assert result["is_request_clear"] is True
    assert result["clarification_questions"] == []
    assert result["validation_passed"] is True
    report = MarketBriefReport.model_validate(result["final_brief"])
    assert report.demand_metrics.total_relevant == 12
    assert "## Summary" in result["final_brief_markdown"]


def test_ambiguous_request_triggers_interrupt_and_resumes_same_thread(monkeypatch, test_settings: Settings):
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: test_settings)

    set_active_job_service(
        build_mock_job_service(_make_sample_adzuna_handler(10, title="Software Engineer", city="Austin, TX"), test_settings)
    )

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "test-ambig-1"}}

    # Step 1: Invoke with ambiguous request ("Engineer, Texas") -> must pause at interrupt()
    paused = graph.invoke(
        {
            "thread_id": "test-ambig-1",
            "role": "Engineer",
            "location": "Texas",
            "auto_approve_plan": False,
        },
        config=config,
    )
    assert "__interrupt__" in paused
    clarify_payload = paused["__interrupt__"][0].value
    assert clarify_payload["type"] == "clarification"
    assert 1 <= len(clarify_payload["questions"]) <= 3

    # Step 2: Resume with Command(resume=...) -> reaches second HITL plan approval interrupt()
    q_first = clarify_payload["questions"][0]
    paused_plan = graph.invoke(
        Command(resume={"answers": {q_first: "Software Engineer in Austin, Texas, Senior, Hybrid"}}),
        config=config,
    )
    assert "__interrupt__" in paused_plan
    plan_payload = paused_plan["__interrupt__"][0].value
    assert plan_payload["type"] == "plan_approval"

    # Step 3: Approve/edit search plan via Command(resume=...) -> completes same thread
    edited_plan = dict(plan_payload["search_plan"])
    edited_plan["location"] = "Austin, TX"
    final_state = graph.invoke(
        Command(resume={"approved": True, "search_plan": edited_plan}),
        config=config,
    )
    assert final_state["validation_passed"] is True
    assert len(final_state["clarification_answers"]) >= 1
    assert final_state["final_brief"]["run_notes"]["questions_asked"] == clarify_payload["questions"]


def test_insufficient_results_broadens_at_most_twice(monkeypatch, test_settings: Settings):
    strict_settings = test_settings.model_copy(update={"min_postings_threshold": 20, "max_search_retries": 2})
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: strict_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: strict_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: strict_settings)

    # Return only 3 unique postings on every attempt -> must broaden max 2 times, then proceed!
    set_active_job_service(build_mock_job_service(_make_sample_adzuna_handler(3, title="Rust Architect", city="Pune"), strict_settings))

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    final_state = graph.invoke(
        {
            "thread_id": "test-broaden-1",
            "role": "Rust Architect",
            "location": "Pune",
            "auto_approve_plan": True,
        },
        config={"configurable": {"thread_id": "test-broaden-1"}},
    )

    assert final_state["search_attempt"] == 2
    assert final_state["validation_passed"] is True
    assert final_state["demand_analysis"]["total_relevant"] == 3
    assert any("small sample" in m.lower() for m in final_state["run_notes"]["missing_data"])


def test_more_than_200_postings_processed_in_send_batches(monkeypatch, test_settings: Settings):
    batch_settings = test_settings.model_copy(update={"analysis_batch_size": 50, "min_postings_threshold": 10})
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: batch_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: batch_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: batch_settings)

    # 230 unique postings -> split across 5 Send() batches (50, 50, 50, 50, 30)
    set_active_job_service(build_mock_job_service(_make_sample_adzuna_handler(230, title="Backend Engineer", city="Hyderabad"), batch_settings))

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    final_state = graph.invoke(
        {
            "thread_id": "test-230-batches",
            "role": "Backend Engineer",
            "location": "Hyderabad",
            "auto_approve_plan": True,
        },
        config={"configurable": {"thread_id": "test-230-batches"}},
    )

    assert final_state["validation_passed"] is True
    assert final_state["demand_analysis"]["total_relevant"] == 230
    assert len(final_state["analysis_batches"]) == 5
    assert all(b["posting_count"] <= 50 for b in final_state["analysis_batches"])
    assert final_state["run_notes"]["batches_processed"] == 5


def test_zero_postings_handled_gracefully(monkeypatch, test_settings: Settings):
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: test_settings)

    def empty_handler(request):
        return httpx.Response(200, json={"count": 0, "results": []})

    set_active_job_service(build_mock_job_service(empty_handler, test_settings))
    graph = build_market_scout_graph(checkpointer=MemorySaver())
    final_state = graph.invoke(
        {
            "thread_id": "test-zero",
            "role": "Quantum COBOL Pilot",
            "location": "Shimla",
            "auto_approve_plan": True,
        },
        config={"configurable": {"thread_id": "test-zero"}},
    )
    assert final_state["validation_passed"] is True
    assert final_state["demand_analysis"]["total_relevant"] == 0
    assert final_state["final_brief"]["hiring_outlook"]["label"] == "Hard to fill"


def test_fastapi_endpoints_hitl_and_duplicate_resume_guard(monkeypatch, tmp_path, test_settings: Settings):
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    set_active_job_service(build_mock_job_service(_make_sample_adzuna_handler(10, title="Software Engineer", city="Dallas, TX"), test_settings))

    app = create_app()
    store = SQLiteHistoryStore(db_path=str(tmp_path / "api_test.db"))
    manager = ExecutionManager(graph=build_market_scout_graph(checkpointer=MemorySaver()), history_store=store)

    from app.api.dependencies import get_execution_manager, get_history_store
    app.dependency_overrides[get_execution_manager] = lambda: manager
    app.dependency_overrides[get_history_store] = lambda: store

    client = TestClient(app)
    assert client.get("/api/health").status_code == 200

    # Start ambiguous request -> awaits clarification
    start_res = client.post(
        "/api/analysis/start?wait=true",
        json={"role": "Engineer", "location": "Texas", "auto_approve_plan": True},
    )
    assert start_res.status_code == 202
    data = start_res.json()
    tid = data["thread_id"]
    assert data["status"] == "awaiting_clarification"

    # Refresh simulation: GET status preserves interrupt payload
    status_res = client.get(f"/api/analysis/{tid}/status")
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "awaiting_clarification"
    questions = status_res.json()["clarification_questions"]

    # Resume with answers -> completes
    resume_res = client.post(
        f"/api/analysis/{tid}/resume?wait=true",
        json={"answers": {questions[0]: "Software Engineer in Dallas, TX"}},
    )
    assert resume_res.status_code == 200
    assert resume_res.json()["status"] == "completed"

    # Submitting the same clarification twice must return 409 Conflict
    dup_res = client.post(
        f"/api/analysis/{tid}/resume?wait=true",
        json={"answers": {questions[0]: "Duplicate"}},
    )
    assert dup_res.status_code == 409

    # Report JSON, Markdown, Raw Jobs, History
    rep_res = client.get(f"/api/analysis/{tid}/report")
    assert rep_res.status_code == 200
    MarketBriefReport.model_validate(rep_res.json()["report"])

    md_res = client.get(f"/api/analysis/{tid}/report?format=markdown")
    assert md_res.status_code == 200
    assert "# Talent Market Brief" in md_res.text

    jobs_res = client.get(f"/api/analysis/{tid}/jobs")
    assert jobs_res.status_code == 200
    assert jobs_res.json()["count"] == 10

    hist_res = client.get("/api/analysis/history")
    assert hist_res.status_code == 200
    assert hist_res.json()["total_runs"] == 1


def test_llm_structured_output_retry_and_fallback_model(monkeypatch, test_settings: Settings):
    from app.agent.prompts import ClarityAssessmentOutput
    from app.services.llm_factory import invoke_structured_with_fallback
    from langchain_core.messages import HumanMessage

    calls = []

    class FakeStructuredLLM:
        def __init__(self, use_fallback: bool):
            self.use_fallback = use_fallback

        def invoke(self, messages):
            calls.append(self.use_fallback)
            if not self.use_fallback:
                raise ValueError("Simulated malformed structured output from primary model")
            return ClarityAssessmentOutput(is_clear=True, reasoning="Fallback succeeded", questions=[])

    class FakeChatModel:
        def __init__(self, use_fallback: bool):
            self.use_fallback = use_fallback

        def with_structured_output(self, schema, **kwargs):
            return FakeStructuredLLM(self.use_fallback)

    live_settings = test_settings.model_copy(update={"groq_api_key": "fake-key-for-mock"})
    monkeypatch.setattr("app.services.llm_factory.build_chat_model", lambda cfg, use_fallback=False, temperature=0.1: FakeChatModel(use_fallback))

    result, errors = invoke_structured_with_fallback(
        ClarityAssessmentOutput,
        [HumanMessage(content="Data Analyst in Bangalore")],
        settings=live_settings,
    )
    assert result is not None
    assert result.is_clear is True
    assert calls == [False, False, True]  # primary, primary retry, fallback
    assert errors == []  # recovered cleanly via fallback model


def test_vague_clarification_answer_and_store_preference_memory(monkeypatch, test_settings: Settings):
    monkeypatch.setattr("app.agent.nodes.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.agent.routing.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.llm_factory.get_settings", lambda: test_settings)

    set_active_job_service(
        build_mock_job_service(_make_sample_adzuna_handler(8, title="Software Engineer", city="Austin, TX"), test_settings)
    )

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    tid = "test-vague-clarify"
    cfg = {"configurable": {"thread_id": tid}}

    paused = graph.invoke(
        {
            "thread_id": tid,
            "user_id": "pref_user_1",
            "role": "Engineer",
            "location": "Texas",
            "auto_approve_plan": True,
        },
        config=cfg,
    )
    q = paused["__interrupt__"][0].value["questions"][0]

    # Submit vague/unhelpful answer -> must default gracefully & document assumption
    res = graph.invoke(Command(resume={"answers": {q: "anything is fine"}}), config=cfg)
    assert res["validation_passed"] is True
    assert len(res["run_notes"]["assumptions"]) >= 1

    # Second run for same user_id should remember currency preference from InMemoryStore
    tid2 = "test-pref-run-2"
    res2 = graph.invoke(
        {
            "thread_id": tid2,
            "user_id": "pref_user_1",
            "role": "Data Analyst",
            "location": "Austin, TX",
            "auto_approve_plan": True,
        },
        config={"configurable": {"thread_id": tid2}},
    )
    assert any("LangGraph Store" in a for a in res2["run_notes"]["assumptions"])

