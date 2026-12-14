"""Thread-safe LangGraph execution manager supporting live streaming, HITL pause/resume, and SQLite sync."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from langgraph.types import Command

from app.agent.graph import MARKET_SCOUT_GRAPH
from app.config import get_settings
from app.schemas.request import (
    AnalysisStatusResponse,
    DedupStats,
    HiringRequestInput,
    PlanApprovalRequest,
    SearchPlan,
)
from app.storage.sqlite_store import SQLiteHistoryStore


RunStatus = Literal["running", "awaiting_clarification", "awaiting_plan_approval", "completed", "failed"]


class ExecutionManager:
    """Manages concurrent LangGraph executions keyed by thread_id."""

    def __init__(self, graph=MARKET_SCOUT_GRAPH, history_store: Optional[SQLiteHistoryStore] = None):
        self.graph = graph
        self.history_store = history_store or SQLiteHistoryStore()
        self._executor = ThreadPoolExecutor(max_workers=6)
        self._lock = threading.Lock()
        self._runs: dict[str, dict[str, Any]] = {}
        self._futures: dict[str, Future] = {}

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def start_run(self, req: HiringRequestInput, wait: bool = False) -> AnalysisStatusResponse:
        """Create a new thread_id and invoke the LangGraph workflow."""
        thread_id = f"scout-{uuid.uuid4().hex[:10]}"
        settings = get_settings()

        initial_state = {
            "thread_id": thread_id,
            "user_id": req.user_id,
            "role": req.role.strip(),
            "location": req.location.strip(),
            "seniority": req.seniority,
            "work_mode": req.work_mode,
            "employment_type": req.employment_type,
            "currency": req.currency,
            "additional_requirements": req.additional_requirements,
            "auto_approve_plan": req.auto_approve_plan,
            "use_demo_data": req.use_demo_data or settings.demo_mode,
            "demo_mode": req.use_demo_data or settings.demo_mode,
            "current_node": "queued",
            "activity_log": [
                {
                    "timestamp": self._now_iso(),
                    "node": "system",
                    "status": "started",
                    "summary": f"Queued analysis for '{req.role.strip()}' in '{req.location.strip()}'",
                }
            ],
        }

        with self._lock:
            self._runs[thread_id] = {
                "thread_id": thread_id,
                "status": "running",
                "state": dict(initial_state),
                "interrupt_payload": None,
                "errors": [],
            }

        self.history_store.upsert_run(
            thread_id=thread_id,
            role=req.role.strip(),
            location=req.location.strip(),
            status="running",
            timestamp=self._now_iso(),
            demo_mode=bool(initial_state["demo_mode"]),
        )

        future = self._executor.submit(self._run_graph_stream, thread_id, initial_state)
        with self._lock:
            self._futures[thread_id] = future

        if wait:
            future.result(timeout=180)

        return self.get_status(thread_id)

    def resume_clarification(
        self,
        thread_id: str,
        answers: dict[str, str],
        raw_text: Optional[str] = None,
        wait: bool = False,
    ) -> AnalysisStatusResponse:
        """Resume a thread paused on clarification interrupt() using Command(resume=...)."""
        current = self.get_status(thread_id)
        if current.status != "awaiting_clarification":
            raise ValueError(
                f"Thread '{thread_id}' is not awaiting clarification (current status: {current.status})."
            )

        payload: dict[str, Any] = {"answers": answers}
        if raw_text:
            payload["raw_text"] = raw_text

        with self._lock:
            self._runs[thread_id]["status"] = "running"
            self._runs[thread_id]["interrupt_payload"] = None

        cmd = Command(resume=payload)
        future = self._executor.submit(self._run_graph_stream, thread_id, cmd)
        with self._lock:
            self._futures[thread_id] = future

        if wait:
            future.result(timeout=180)

        return self.get_status(thread_id)

    def approve_plan(
        self,
        thread_id: str,
        approval: PlanApprovalRequest,
        wait: bool = False,
    ) -> AnalysisStatusResponse:
        """Resume a thread paused on search-plan approval interrupt() using Command(resume=...)."""
        current = self.get_status(thread_id)
        if current.status != "awaiting_plan_approval":
            raise ValueError(
                f"Thread '{thread_id}' is not awaiting search plan approval (current status: {current.status})."
            )

        resume_data: dict[str, Any] = {"approved": approval.approved}
        if approval.search_plan is not None:
            resume_data["search_plan"] = approval.search_plan.model_dump()

        with self._lock:
            self._runs[thread_id]["status"] = "running"
            self._runs[thread_id]["interrupt_payload"] = None

        cmd = Command(resume=resume_data)
        future = self._executor.submit(self._run_graph_stream, thread_id, cmd)
        with self._lock:
            self._futures[thread_id] = future

        if wait:
            future.result(timeout=180)

        return self.get_status(thread_id)

    def _run_graph_stream(self, thread_id: str, graph_input: Any) -> None:
        """Execute or resume the LangGraph workflow with stream_mode='values' for live progress."""
        config = {"configurable": {"thread_id": thread_id}}
        try:
            for state_snapshot in self.graph.stream(graph_input, config=config, stream_mode="values"):
                if isinstance(state_snapshot, dict):
                    with self._lock:
                        self._runs[thread_id]["state"] = state_snapshot

            # Inspect checkpoint state to check for interrupt() or completion
            snapshot = self.graph.get_state(config)
            values = snapshot.values if isinstance(snapshot.values, dict) else {}

            interrupt_payload: Optional[dict[str, Any]] = None
            if snapshot.tasks:
                for task in snapshot.tasks:
                    if getattr(task, "interrupts", None):
                        interrupt_payload = task.interrupts[0].value
                        break

            if interrupt_payload is not None:
                itype = interrupt_payload.get("type")
                new_status: RunStatus = (
                    "awaiting_plan_approval" if itype == "plan_approval" else "awaiting_clarification"
                )
            elif values.get("validation_passed"):
                new_status = "completed"
            else:
                new_status = "completed"

            with self._lock:
                self._runs[thread_id]["state"] = values
                self._runs[thread_id]["status"] = new_status
                self._runs[thread_id]["interrupt_payload"] = interrupt_payload

            final_brief = values.get("final_brief") or {}
            outlook = (final_brief.get("hiring_outlook") or {}).get("label") if isinstance(final_brief, dict) else None
            relevant_jobs = values.get("relevant_postings") or []

            self.history_store.upsert_run(
                thread_id=thread_id,
                role=values.get("role", ""),
                location=values.get("location", ""),
                status=new_status,
                timestamp=self._now_iso(),
                jobs_analyzed=len(relevant_jobs),
                hiring_outlook=outlook,
                demo_mode=bool(values.get("demo_mode", False)),
                report_json=final_brief if new_status == "completed" else None,
                report_markdown=values.get("final_brief_markdown") if new_status == "completed" else None,
                jobs_list=relevant_jobs if new_status == "completed" else None,
            )

        except Exception as exc:
            err_msg = f"Graph execution failed: {type(exc).__name__}: {exc}"
            with self._lock:
                self._runs[thread_id]["status"] = "failed"
                self._runs[thread_id]["errors"].append(err_msg)
                state_vals = self._runs[thread_id].get("state") or {}
            self.history_store.upsert_run(
                thread_id=thread_id,
                role=state_vals.get("role", "Unknown"),
                location=state_vals.get("location", "Unknown"),
                status="failed",
                timestamp=self._now_iso(),
            )

    def get_status(self, thread_id: str) -> AnalysisStatusResponse:
        """Return live execution status from in-memory snapshot/checkpointer or SQLite fallback."""
        with self._lock:
            run = self._runs.get(thread_id)

        if run is None:
            # Check LangGraph checkpointer directly or SQLite if restarted
            config = {"configurable": {"thread_id": thread_id}}
            snapshot = self.graph.get_state(config)
            if snapshot and snapshot.values:
                vals = dict(snapshot.values)
                interrupt_payload = None
                if snapshot.tasks:
                    for task in snapshot.tasks:
                        if getattr(task, "interrupts", None):
                            interrupt_payload = task.interrupts[0].value
                            break
                status: RunStatus = "completed"
                if interrupt_payload:
                    status = (
                        "awaiting_plan_approval"
                        if interrupt_payload.get("type") == "plan_approval"
                        else "awaiting_clarification"
                    )
                return self._build_status_response(thread_id, status, vals, interrupt_payload, [])

            db_run = self.history_store.get_run(thread_id)
            if db_run:
                return AnalysisStatusResponse(
                    thread_id=thread_id,
                    status=db_run["status"],  # type: ignore[arg-type]
                    current_node="validate_final_output" if db_run["status"] == "completed" else "unknown",
                    role=db_run["role"],
                    location=db_run["location"],
                    demo_mode=db_run["demo_mode"],
                )
            raise KeyError(f"Unknown thread_id: {thread_id}")

        return self._build_status_response(
            thread_id,
            run["status"],
            run.get("state") or {},
            run.get("interrupt_payload"),
            run.get("errors") or [],
        )

    def _build_status_response(
        self,
        thread_id: str,
        status: RunStatus,
        state: dict[str, Any],
        interrupt_payload: Optional[dict[str, Any]],
        runtime_errors: list[str],
    ) -> AnalysisStatusResponse:
        plan_raw = state.get("search_plan")
        plan_obj = None
        if isinstance(plan_raw, dict) and plan_raw.get("title_variants"):
            try:
                plan_obj = SearchPlan.model_validate(plan_raw)
            except Exception:
                plan_obj = None

        dedup_raw = state.get("dedup_stats") or {}
        dedup_obj = DedupStats(
            retrieved=int(dedup_raw.get("retrieved", 0)),
            unique=int(dedup_raw.get("unique", 0)),
            relevant=int(dedup_raw.get("relevant", 0)),
            with_salary=int(dedup_raw.get("with_salary", 0)),
        )

        combined_errors = list(dict.fromkeys((state.get("errors") or []) + (state.get("fetch_errors") or []) + runtime_errors))

        return AnalysisStatusResponse(
            thread_id=thread_id,
            status=status,
            current_node=state.get("current_node", "queued"),
            role=state.get("role", ""),
            location=state.get("location", ""),
            is_request_clear=state.get("is_request_clear"),
            clarification_questions=list(state.get("clarification_questions") or []),
            clarification_answers=dict(state.get("clarification_answers") or {}),
            search_plan=plan_obj,
            search_attempt=int(state.get("search_attempt", 0)),
            maximum_retries=int(state.get("maximum_retries", 2)),
            search_queries_executed=list(state.get("search_queries_executed") or []),
            dedup_stats=dedup_obj,
            insufficient_results=bool(state.get("insufficient_results", False)),
            batches_processed=len(state.get("analysis_batches") or []),
            interrupt_payload=interrupt_payload,
            activity_log=list(state.get("activity_log") or []),
            errors=combined_errors,
            demo_mode=bool(state.get("demo_mode", False)),
        )

    def get_report(self, thread_id: str) -> dict[str, Any]:
        """Return validated structured report + markdown for a completed thread."""
        with self._lock:
            run = self._runs.get(thread_id)
        if run and isinstance(run.get("state"), dict) and run["state"].get("final_brief"):
            return {
                "report": run["state"]["final_brief"],
                "markdown": run["state"].get("final_brief_markdown", ""),
            }

        db_run = self.history_store.get_run(thread_id)
        if db_run and db_run.get("report"):
            return {
                "report": db_run["report"],
                "markdown": db_run.get("report_markdown", ""),
            }
        raise KeyError(f"Report not available for thread_id: {thread_id}")

    def get_jobs(self, thread_id: str) -> list[dict[str, Any]]:
        """Return deduplicated relevant job postings for a thread."""
        with self._lock:
            run = self._runs.get(thread_id)
        if run and isinstance(run.get("state"), dict):
            postings = run["state"].get("relevant_postings") or run["state"].get("unique_postings") or []
            return list(postings)

        db_run = self.history_store.get_run(thread_id)
        if db_run:
            return list(db_run.get("jobs") or [])
        raise KeyError(f"Jobs not available for thread_id: {thread_id}")
