"""FastAPI routes for starting, monitoring, resuming, and exporting Talent Market Scout analyses."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse

from app.api.dependencies import get_execution_manager, get_history_store
from app.api.execution_manager import ExecutionManager
from app.schemas.request import (
    AnalysisStartResponse,
    AnalysisStatusResponse,
    ClarificationSubmitRequest,
    HiringRequestInput,
    PlanApprovalRequest,
)
from app.storage.sqlite_store import SQLiteHistoryStore


router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.post("/start", response_model=AnalysisStartResponse, status_code=status.HTTP_202_ACCEPTED)
def start_analysis(
    payload: HiringRequestInput,
    wait: bool = Query(default=False, description="Wait synchronously until first interrupt or completion"),
    manager: ExecutionManager = Depends(get_execution_manager),
) -> AnalysisStartResponse:
    """Start a new LangGraph Talent Market Scout execution on a unique thread_id."""
    status_resp = manager.start_run(payload, wait=wait)
    return AnalysisStartResponse(
        thread_id=status_resp.thread_id,
        status=status_resp.status,
        current_node=status_resp.current_node,
        interrupt_payload=status_resp.interrupt_payload,
        demo_mode=status_resp.demo_mode,
    )


@router.get("/history")
def get_analysis_history(
    limit: int = Query(default=30, ge=1, le=100),
    store: SQLiteHistoryStore = Depends(get_history_store),
) -> dict[str, Any]:
    """Return saved analysis run history from SQLite."""
    runs = store.list_history(limit=limit)
    total_jobs = sum(int(r.get("jobs_analyzed") or 0) for r in runs)
    return {
        "total_runs": len(runs),
        "total_jobs_analyzed": total_jobs,
        "runs": runs,
    }


@router.get("/{thread_id}/status", response_model=AnalysisStatusResponse)
def get_analysis_status(
    thread_id: str,
    manager: ExecutionManager = Depends(get_execution_manager),
) -> AnalysisStatusResponse:
    """Return live execution state, active node, counts, and any pending HITL interrupt payload."""
    try:
        return manager.get_status(thread_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{thread_id}/resume", response_model=AnalysisStatusResponse)
def resume_clarification(
    thread_id: str,
    payload: ClarificationSubmitRequest,
    wait: bool = Query(default=False, description="Wait synchronously until next interrupt or completion"),
    manager: ExecutionManager = Depends(get_execution_manager),
) -> AnalysisStatusResponse:
    """Resume a paused clarification interrupt using LangGraph Command(resume=...)."""
    try:
        return manager.resume_clarification(
            thread_id=thread_id,
            answers=payload.answers,
            raw_text=payload.raw_text,
            wait=wait,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/{thread_id}/approve-plan", response_model=AnalysisStatusResponse)
def approve_search_plan(
    thread_id: str,
    payload: PlanApprovalRequest,
    wait: bool = Query(default=False, description="Wait synchronously until completion"),
    manager: ExecutionManager = Depends(get_execution_manager),
) -> AnalysisStatusResponse:
    """Approve or edit a drafted search plan and resume graph execution."""
    try:
        return manager.approve_plan(thread_id=thread_id, approval=payload, wait=wait)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{thread_id}/report")
def get_analysis_report(
    thread_id: str,
    format: str = Query(default="json", pattern="^(json|markdown)$"),
    manager: ExecutionManager = Depends(get_execution_manager),
):
    """Return validated JSON report (plus markdown) or plain Markdown download."""
    try:
        data = manager.get_report(thread_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if format == "markdown":
        return PlainTextResponse(content=data["markdown"], media_type="text/markdown")
    return data


@router.get("/{thread_id}/jobs")
def get_analysis_jobs(
    thread_id: str,
    manager: ExecutionManager = Depends(get_execution_manager),
) -> dict[str, Any]:
    """Return retrieved & deduplicated job postings for traceability inspection."""
    try:
        jobs = manager.get_jobs(thread_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"thread_id": thread_id, "count": len(jobs), "jobs": jobs}
