"""LangGraph node implementations for the Talent Market Scout Agent."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt

from app.agent.checkpoint import get_user_preferences, save_user_preferences
from app.agent.prompts import (
    BATCH_SKILLS_SYSTEM_PROMPT,
    BRIEF_SYNTHESIS_SYSTEM_PROMPT,
    BROADEN_SEARCH_SYSTEM_PROMPT,
    CLARIFICATION_RESOLUTION_PROMPT,
    CLARITY_SYSTEM_PROMPT,
    SEARCH_PLAN_SYSTEM_PROMPT,
    BatchSkillExtractionOutput,
    BroadenSearchLLMOutput,
    ClarificationResolutionOutput,
    ClarityAssessmentOutput,
    SearchPlanLLMOutput,
)
from app.agent.state import BatchAnalysisState, MarketScoutState
from app.config import get_settings
from app.schemas.job import JobPosting
from app.schemas.report import (
    ConfidenceLevel,
    HiringOutlook,
    LLMGeneratedBriefContent,
    MarketBriefReport,
    MarketInsight,
    Recommendations,
    RunNotes,
)
from app.services.deduplication import deduplicate_postings, filter_relevant_postings
from app.services.llm_factory import build_chat_model, invoke_structured_with_fallback
from app.services.normalization import default_currency_for_country, infer_country_code
from app.services.salary_analysis import compute_compensation_metrics, compute_demand_metrics
from app.services.skills_analysis import aggregate_skills_metrics
from app.tools.adzuna_tool import get_active_job_service, search_adzuna_jobs


GENERIC_AMBIGUOUS_ROLES = {
    "engineer",
    "developer",
    "programmer",
    "analyst",
    "manager",
    "consultant",
    "designer",
    "architect",
    "intern",
    "lead",
    "specialist",
    "associate",
    "technician",
}

BROAD_AMBIGUOUS_LOCATIONS = {
    "texas",
    "california",
    "florida",
    "new york",
    "india",
    "usa",
    "us",
    "united states",
    "uk",
    "united kingdom",
    "canada",
    "australia",
    "germany",
    "europe",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log_event(
    state: MarketScoutState,
    node: str,
    status: str,
    summary: str,
) -> list[dict[str, Any]]:
    logs = list(state.get("activity_log") or [])
    logs.append(
        {
            "timestamp": _now_iso(),
            "node": node,
            "status": status,
            "summary": summary,
        }
    )
    return logs


def _sanitize_query_term(term: str) -> str:
    """Strip parentheses, slashes, and boolean clauses that break Adzuna keyword matching."""
    cleaned = re.sub(r"\([^)]*\)", " ", term or "")
    cleaned = cleaned.replace("/", " ")
    cleaned = re.split(r"\bOR\b", cleaned, maxsplit=1)[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or (term or "").strip()


def _sanitize_location(loc: str) -> str:
    """Keep location concise for Adzuna `where` parameter."""
    cleaned = re.sub(r"\([^)]*\)", " ", loc or "")
    cleaned = re.split(r"\band\b|\bopen to\b", cleaned, maxsplit=1, flags=re.I)[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,")
    return cleaned or (loc or "").strip()


def intake_request(state: MarketScoutState) -> dict[str, Any]:
    """Step 1: Normalize initial request fields and hydrate long-term user preferences."""
    settings = get_settings()
    role = (state.get("role") or "").strip()
    location = (state.get("location") or "").strip()
    user_id = state.get("user_id") or "default_user"

    # Load long-term memory preferences from LangGraph Store
    prefs = get_user_preferences(user_id)
    currency = state.get("currency")
    assumptions = list(state.get("assumptions") or [])

    country_code, is_supported = infer_country_code(location)
    country_default_curr = default_currency_for_country(country_code)

    if not currency and prefs.get("currency"):
        # Apply stored preference when location has no stronger local currency or matches it
        if not is_supported or prefs["currency"] == country_default_curr:
            currency = prefs["currency"]
            assumptions.append(f"Applied saved preferred currency '{currency}' from cross-run LangGraph Store.")

    work_mode = state.get("work_mode") or prefs.get("work_mode")

    parts = [f"Role: {role or 'Unspecified'}", f"Location: {location or 'Unspecified'}"]
    if state.get("seniority"):
        parts.append(f"Seniority: {state['seniority']}")
    if work_mode:
        parts.append(f"Work Mode: {work_mode}")
    if state.get("employment_type"):
        parts.append(f"Employment Type: {state['employment_type']}")
    if currency:
        parts.append(f"Currency: {currency}")
    if state.get("additional_requirements"):
        parts.append(f"Notes: {state['additional_requirements']}")

    hiring_request = state.get("hiring_request") or " | ".join(parts)

    return {
        "current_node": "intake_request",
        "role": role,
        "location": location,
        "currency": currency,
        "work_mode": work_mode,
        "hiring_request": hiring_request,
        "search_attempt": 0,
        "maximum_retries": state.get("maximum_retries", settings.max_search_retries),
        "min_postings_threshold": state.get("min_postings_threshold", settings.min_postings_threshold),
        "job_postings": [],
        "unique_postings": [],
        "relevant_postings": [],
        "total_postings": 0,
        "search_queries_executed": [],
        "fetch_errors": [],
        "errors": list(state.get("errors") or []),
        "assumptions": assumptions,
        "missing_data": list(state.get("missing_data") or []),
        "clarification_answers": dict(state.get("clarification_answers") or {}),
        "clarification_attempts": 0,
        "dedup_stats": {"retrieved": 0, "unique": 0, "relevant": 0, "with_salary": 0},
        "activity_log": _log_event(state, "intake_request", "completed", f"Captured hiring request: {role} in {location}"),
    }


def assess_request_clarity(state: MarketScoutState) -> dict[str, Any]:
    """Step 2a: Determine whether the request is clear or requires 1-3 clarifying questions."""
    role = (state.get("role") or "").strip()
    location = (state.get("location") or "").strip()
    role_lower = role.lower()
    loc_lower = location.lower()

    deterministic_questions: list[str] = []
    deterministic_reasons: list[str] = []

    if not role or role_lower in GENERIC_AMBIGUOUS_ROLES:
        deterministic_reasons.append(f"Role '{role or 'empty'}' is too broad across specialties.")
        deterministic_questions.append(
            f"What specific discipline or specialization of '{role or 'role'}' are you hiring for "
            "(e.g., Software Engineer, Data Engineer, Civil Engineer, Mechanical Engineer)?"
        )

    is_remote_qualified = "remote" in loc_lower
    if not location or (loc_lower in BROAD_AMBIGUOUS_LOCATIONS and not is_remote_qualified):
        deterministic_reasons.append(f"Location '{location or 'empty'}' spans a large region without a target metro.")
        deterministic_questions.append(
            f"For '{location or 'location'}', should we target a specific city/metro (e.g., Austin, Dallas, Houston) "
            "or search across the entire region / remote roles?"
        )

    # Also consult LLM for subtle ambiguities or better-tailored questions
    llm_result, llm_errors = invoke_structured_with_fallback(
        ClarityAssessmentOutput,
        [
            SystemMessage(content=CLARITY_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Hiring request:\n{state.get('hiring_request', '')}\n"
                    f"Role: {role}\nLocation: {location}\n"
                    f"Seniority: {state.get('seniority')}\nWork Mode: {state.get('work_mode')}"
                )
            ),
        ],
    )

    errors = list(state.get("errors") or []) + llm_errors

    if deterministic_questions:
        questions = list(deterministic_questions)
        if llm_result and llm_result.questions:
            for q in llm_result.questions:
                if len(questions) < 3 and q not in questions:
                    # Add seniority/work_mode question if helpful and still <=3
                    if any(k in q.lower() for k in ("seniority", "remote", "level", "experience", "hybrid")):
                        questions.append(q)
        if len(questions) < 3 and not state.get("seniority") and not state.get("work_mode"):
            questions.append("What seniority level (Junior, Mid, Senior) and work mode (On-site, Hybrid, Remote) are preferred?")
        is_clear = False
        reasoning = " ".join(deterministic_reasons)
    elif llm_result is not None:
        is_clear = llm_result.is_clear
        reasoning = llm_result.reasoning
        questions = llm_result.questions[:3] if not is_clear else []
        if not is_clear and not questions:
            questions = [f"Please clarify the target specialization and exact location for '{role}' in '{location}'."]
    else:
        # Deterministic fallback when LLM unavailable
        is_clear = bool(role and location and len(role.split()) >= 1)
        reasoning = "Evaluated via deterministic clarity rules (LLM unavailable)."
        questions = []

    summary = (
        f"Request is clear — skipping clarification pause ({reasoning})"
        if is_clear
        else f"Ambiguity detected — pausing for {len(questions)} clarification question(s)"
    )

    return {
        "current_node": "assess_request_clarity",
        "is_request_clear": is_clear,
        "clarity_reasoning": reasoning,
        "clarification_questions": questions[:3],
        "errors": errors,
        "activity_log": _log_event(state, "assess_request_clarity", "completed", summary),
    }


def clarify_with_human(state: MarketScoutState) -> dict[str, Any]:
    """Step 2b (HITL): Pause execution with LangGraph interrupt() and resume with Command(resume=...)."""
    questions = state.get("clarification_questions") or [
        "Please specify the exact job role specialization and target city/work mode."
    ]

    # Native LangGraph interrupt() — suspends execution at this checkpoint until Command(resume=...)
    resume_payload = interrupt(
        {
            "type": "clarification",
            "thread_id": state.get("thread_id"),
            "role": state.get("role"),
            "location": state.get("location"),
            "reasoning": state.get("clarity_reasoning", ""),
            "questions": questions,
        }
    )

    # Normalize resume payload (dict of answers, raw_text, or plain string)
    answers: dict[str, str] = {}
    if isinstance(resume_payload, dict):
        if isinstance(resume_payload.get("answers"), dict):
            answers = {str(k): str(v).strip() for k, v in resume_payload["answers"].items() if str(v).strip()}
        elif resume_payload.get("raw_text"):
            answers = {questions[0]: str(resume_payload["raw_text"]).strip()}
        else:
            answers = {str(k): str(v).strip() for k, v in resume_payload.items() if str(v).strip()}
    elif isinstance(resume_payload, str) and resume_payload.strip():
        answers = {questions[0]: resume_payload.strip()}

    merged_answers = dict(state.get("clarification_answers") or {})
    merged_answers.update(answers)

    assumptions = list(state.get("assumptions") or [])
    orig_role = state.get("role", "")
    orig_loc = state.get("location", "")
    updated_role = orig_role
    updated_location = orig_loc
    updated_seniority = state.get("seniority")
    updated_work_mode = state.get("work_mode")
    updated_currency = state.get("currency")

    answer_blob = " | ".join(f"{q}: {a}" for q, a in answers.items())

    if not answers:
        assumptions.append(
            "User submitted empty clarification answers; defaulted generic role/location interpretation."
        )
        if updated_role.lower() in GENERIC_AMBIGUOUS_ROLES:
            updated_role = f"Software {updated_role}" if updated_role.lower() == "engineer" else updated_role
            assumptions.append(f"Defaulted ambiguous role '{orig_role}' to '{updated_role}'.")
    else:
        resolved, llm_errors = invoke_structured_with_fallback(
            ClarificationResolutionOutput,
            [
                SystemMessage(content=CLARIFICATION_RESOLUTION_PROMPT),
                HumanMessage(
                    content=(
                        f"Original role: {orig_role}\nOriginal location: {orig_loc}\n"
                        f"Existing seniority: {updated_seniority}\nExisting work_mode: {updated_work_mode}\n"
                        f"Clarification answers:\n{answer_blob}"
                    )
                ),
            ],
        )
        if resolved is not None:
            updated_role = resolved.updated_role.strip() or orig_role
            updated_location = resolved.updated_location.strip() or orig_loc
            updated_seniority = resolved.updated_seniority or updated_seniority
            updated_work_mode = resolved.updated_work_mode or updated_work_mode
            updated_currency = resolved.updated_currency or updated_currency
            assumptions.extend(resolved.assumptions_made)
        else:
            # Deterministic fallback parsing when LLM fails/unavailable
            combined_text = " ".join(answers.values())
            if orig_role.lower() in GENERIC_AMBIGUOUS_ROLES and combined_text:
                first_ans = next(iter(answers.values()))
                if len(first_ans.split()) <= 5:
                    updated_role = first_ans
                else:
                    for cand in ("Software Engineer", "Data Engineer", "Mechanical Engineer", "Civil Engineer", "Backend Engineer"):
                        if cand.lower() in combined_text.lower():
                            updated_role = cand
                            break
            if re.search(r"\bremote\b", combined_text, re.I):
                updated_work_mode = "Remote"
            if re.search(r"\bhybrid\b", combined_text, re.I):
                updated_work_mode = "Hybrid"
            for sen in ("Senior", "Mid", "Junior", "Lead", "Staff"):
                if re.search(rf"\b{sen}\b", combined_text, re.I):
                    updated_seniority = sen
                    break
            assumptions.append("Parsed clarification response deterministically (LLM unavailable).")
            if llm_errors:
                assumptions.append("LLM clarification parser encountered fallback errors.")

    # Guard against still-generic single word after vague/irrelevant answer (Edge case #3 & #21)
    if updated_role.lower().strip() in GENERIC_AMBIGUOUS_ROLES:
        if updated_role.lower().strip() == "engineer":
            updated_role = "Software Engineer"
        assumptions.append(
            f"Clarification answer did not disambiguate '{orig_role}'; assumed '{updated_role}'."
        )

    return {
        "current_node": "clarify_with_human",
        "role": updated_role,
        "location": updated_location,
        "seniority": updated_seniority,
        "work_mode": updated_work_mode,
        "currency": updated_currency,
        "clarification_answers": merged_answers,
        "clarification_attempts": int(state.get("clarification_attempts", 0)) + 1,
        "is_request_clear": True,
        "assumptions": assumptions,
        "activity_log": _log_event(
            state,
            "clarify_with_human",
            "completed",
            f"Resumed with user answers -> updated target: '{updated_role}' in '{updated_location}'",
        ),
    }


def plan_search(state: MarketScoutState) -> dict[str, Any]:
    """Step 3a: Draft a structured search plan (title variants, country, date window, target postings)."""
    role = state.get("role", "")
    location = state.get("location", "")
    seniority = state.get("seniority")
    work_mode = state.get("work_mode")

    country_code, is_supported = infer_country_code(location)
    assumptions = list(state.get("assumptions") or [])
    missing_data = list(state.get("missing_data") or [])

    if not is_supported:
        assumptions.append(
            f"Location '{location}' did not match a standard Adzuna region; defaulted country code to '{country_code}'."
        )
        missing_data.append(f"Geographic coverage for '{location}' may be limited in Adzuna ({country_code}).")

    currency = state.get("currency") or default_currency_for_country(country_code)
    effective_role = f"{seniority} {role}".strip() if seniority and seniority.lower() not in role.lower() else role

    llm_plan, llm_errors = invoke_structured_with_fallback(
        SearchPlanLLMOutput,
        [
            SystemMessage(content=SEARCH_PLAN_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Target role: {effective_role}\nLocation: {location}\n"
                    f"Country code: {country_code}\nWork mode: {work_mode}\n"
                    f"Additional requirements: {state.get('additional_requirements') or 'None'}"
                )
            ),
        ],
    )

    if llm_plan is not None:
        title_variants = [_sanitize_query_term(v) for v in llm_plan.title_variants if _sanitize_query_term(v)][:4]
        clean_role = _sanitize_query_term(role)
        if clean_role and clean_role not in title_variants:
            title_variants.insert(0, clean_role)
        clean_loc = _sanitize_location(llm_plan.location or location)
        plan = {
            "title_variants": title_variants[:4],
            "location": clean_loc,
            "country_code": country_code,
            "date_days": llm_plan.date_days,
            "target_postings": llm_plan.target_postings,
            "work_mode_filter": work_mode,
            "rationale": llm_plan.rationale,
        }
    else:
        clean_role = _sanitize_query_term(role)
        clean_eff = _sanitize_query_term(effective_role)
        variants = [clean_eff]
        if clean_role and clean_role != clean_eff:
            variants.append(clean_role)
        plan = {
            "title_variants": variants,
            "location": _sanitize_location(location),
            "country_code": country_code,
            "date_days": 30,
            "target_postings": 60,
            "work_mode_filter": work_mode,
            "rationale": "Deterministic search plan using primary role and seniority variant.",
        }

    return {
        "current_node": "plan_search",
        "currency": currency,
        "search_plan": plan,
        "assumptions": assumptions,
        "missing_data": missing_data,
        "errors": list(state.get("errors") or []) + llm_errors,
        "activity_log": _log_event(
            state,
            "plan_search",
            "completed",
            f"Drafted search plan: variants={plan['title_variants']} in {plan['location']} ({country_code})",
        ),
    }


def approve_search_plan(state: MarketScoutState) -> dict[str, Any]:
    """Step 3b (Optional HITL #2): Pause so user can review/edit the search plan before API calls."""
    if state.get("auto_approve_plan", False):
        return {
            "current_node": "approve_search_plan",
            "plan_approved": True,
            "activity_log": _log_event(
                state,
                "approve_search_plan",
                "completed",
                "Search plan auto-approved for unattended run.",
            ),
        }

    plan = state.get("search_plan") or {}
    resume_payload = interrupt(
        {
            "type": "plan_approval",
            "thread_id": state.get("thread_id"),
            "search_plan": plan,
        }
    )

    updated_plan = dict(plan)
    approved = True
    if isinstance(resume_payload, dict):
        approved = bool(resume_payload.get("approved", True))
        if isinstance(resume_payload.get("search_plan"), dict):
            updated_plan.update(resume_payload["search_plan"])

    return {
        "current_node": "approve_search_plan",
        "search_plan": updated_plan,
        "plan_approved": approved,
        "activity_log": _log_event(
            state,
            "approve_search_plan",
            "completed",
            f"User approved search plan for {updated_plan.get('title_variants', [])}",
        ),
    }


def fetch_job_postings(state: MarketScoutState) -> dict[str, Any]:
    """Step 3c: Fetch real postings via LangChain @tool bound to the LLM (with deterministic execution guard)."""
    settings = get_settings()
    plan = state.get("search_plan") or {}
    variants: list[str] = list(plan.get("title_variants") or [state.get("role", "")])
    location = plan.get("location") or state.get("location", "")
    country = plan.get("country_code") or "in"
    date_days = int(plan.get("date_days") or 30)
    target_postings = int(plan.get("target_postings") or 60)
    use_demo = bool(state.get("use_demo_data", False)) or settings.demo_mode

    service = get_active_job_service()
    existing_postings = list(state.get("job_postings") or [])
    new_postings: list[dict[str, Any]] = []
    queries_executed = list(state.get("search_queries_executed") or [])
    fetch_errors = list(state.get("fetch_errors") or [])
    demo_mode_used = bool(state.get("demo_mode", False))

    tool_calls_to_run: list[dict[str, Any]] = []

    # Have the LLM choose tool calls via bind_tools([search_adzuna_jobs]) when not in forced demo mode
    if not use_demo and settings.has_llm_credentials and settings.has_adzuna_credentials:
        try:
            llm = build_chat_model(settings, temperature=0.0).bind_tools([search_adzuna_jobs])
            pages_needed = max(1, min(3, (target_postings + 49) // 50))
            prompt_msg = (
                f"Call `search_adzuna_jobs` to gather postings for this search plan:\n"
                f"- Title variants: {variants[:3]}\n"
                f"- Location: {location}\n"
                f"- Country code: {country}\n"
                f"- max_days_old: {date_days}\n"
                f"- Suggested pages per primary variant: up to {pages_needed}, results_per_page=50.\n"
                f"Issue between 1 and 4 tool calls covering the title variants."
            )
            ai_msg = llm.invoke(
                [
                    SystemMessage(content="You decide how to query the Adzuna jobs tool within the given constraints."),
                    HumanMessage(content=prompt_msg),
                ]
            )
            if getattr(ai_msg, "tool_calls", None):
                for tc in ai_msg.tool_calls[:4]:
                    if tc.get("name") == "search_adzuna_jobs":
                        args = dict(tc.get("args") or {})
                        args.setdefault("country", country)
                        args.setdefault("where", location)
                        args.setdefault("results_per_page", 50)
                        args.setdefault("max_days_old", date_days)
                        tool_calls_to_run.append(args)
        except Exception as exc:
            fetch_errors.append(f"LLM tool-planning fallback triggered: {type(exc).__name__}")

    # Deterministic fallback if LLM emitted no tool calls or demo mode / no LLM key
    if not tool_calls_to_run:
        pages_for_primary = 2 if target_postings > 50 else 1
        for idx, variant in enumerate(variants[:3]):
            max_p = pages_for_primary if idx == 0 else 1
            for p in range(1, max_p + 1):
                tool_calls_to_run.append(
                    {
                        "what": variant,
                        "where": location,
                        "country": country,
                        "page": p,
                        "results_per_page": min(50, settings.default_results_per_page),
                        "max_days_old": date_days,
                    }
                )

    # Execute the selected tool calls
    for args in tool_calls_to_run[:5]:
        args["what"] = _sanitize_query_term(str(args.get("what") or state.get("role", "")))
        args["where"] = _sanitize_location(str(args.get("where") or ""))
        if use_demo:
            res = service.search_jobs(
                what=args["what"],
                where=args.get("where", ""),
                country=args.get("country", country),
                page=int(args.get("page", 1)),
                results_per_page=int(args.get("results_per_page", 50)),
                max_days_old=args.get("max_days_old", date_days),
                use_demo_mode=True,
            )
            queries_executed.extend(res.queries_executed)
            fetch_errors.extend(res.errors)
            demo_mode_used = demo_mode_used or res.demo_mode
            new_postings.extend([p.model_dump() for p in res.postings])
        else:
            raw_json = search_adzuna_jobs.invoke(args)
            parsed = json.loads(raw_json)
            queries_executed.extend(parsed.get("queries_executed", []))
            fetch_errors.extend(parsed.get("errors", []))
            demo_mode_used = demo_mode_used or bool(parsed.get("demo_mode", False))
            new_postings.extend(parsed.get("postings", []))

    all_postings = existing_postings + new_postings
    attempt_num = int(state.get("search_attempt", 0))

    return {
        "current_node": "fetch_job_postings",
        "job_postings": all_postings,
        "total_postings": len(all_postings),
        "search_queries_executed": queries_executed,
        "fetch_errors": fetch_errors,
        "demo_mode": demo_mode_used,
        "activity_log": _log_event(
            state,
            "fetch_job_postings",
            "warning" if fetch_errors else "completed",
            f"Attempt {attempt_num + 1}: fetched {len(new_postings)} postings (cumulative raw={len(all_postings)})",
        ),
    }


def deduplicate_postings_node(state: MarketScoutState) -> dict[str, Any]:
    """Step 3d: Deduplicate accumulated postings and filter to role-relevant matches."""
    raw_dicts = state.get("job_postings") or []
    postings = [JobPosting.model_validate(item) for item in raw_dicts]

    unique = deduplicate_postings(postings)
    plan = state.get("search_plan") or {}
    relevant = filter_relevant_postings(
        unique,
        role=state.get("role", ""),
        title_variants=plan.get("title_variants"),
        work_mode=state.get("work_mode"),
    )

    with_salary = sum(1 for p in relevant if p.normalized_annual_mid is not None)
    stats = {
        "retrieved": len(postings),
        "unique": len(unique),
        "relevant": len(relevant),
        "with_salary": with_salary,
    }

    return {
        "current_node": "deduplicate_postings",
        "unique_postings": [p.model_dump() for p in unique],
        "relevant_postings": [p.model_dump() for p in relevant],
        "dedup_stats": stats,
        "activity_log": _log_event(
            state,
            "deduplicate_postings",
            "completed",
            f"Retrieved={stats['retrieved']}, Unique={stats['unique']}, Relevant={stats['relevant']}, WithSalary={stats['with_salary']}",
        ),
    }


def evaluate_posting_sufficiency(state: MarketScoutState) -> dict[str, Any]:
    """Step 3e: Decide if enough relevant postings were gathered or if search should broaden."""
    threshold = int(state.get("min_postings_threshold") or get_settings().min_postings_threshold)
    relevant_count = len(state.get("relevant_postings") or [])
    insufficient = relevant_count < threshold

    attempt = int(state.get("search_attempt", 0))
    max_retries = int(state.get("maximum_retries", 2))

    if insufficient and attempt < max_retries:
        msg = f"Only {relevant_count} relevant postings (< {threshold}); triggering search broadening retry {attempt + 1}/{max_retries}."
    elif insufficient:
        msg = f"Only {relevant_count} relevant postings (< {threshold}) and max retries ({max_retries}) reached; proceeding with available evidence."
    else:
        msg = f"Sufficient evidence: {relevant_count} relevant postings (>= {threshold})."

    return {
        "current_node": "evaluate_posting_sufficiency",
        "insufficient_results": insufficient,
        "activity_log": _log_event(state, "evaluate_posting_sufficiency", "completed", msg),
    }


def broaden_search(state: MarketScoutState) -> dict[str, Any]:
    """Step 3f: Broaden title variants, date window, or location scope (max 2 retries)."""
    next_attempt = int(state.get("search_attempt", 0)) + 1
    plan = dict(state.get("search_plan") or {})
    role = state.get("role", "")
    location = plan.get("location") or state.get("location", "")
    country = plan.get("country_code") or "in"
    current_days = int(plan.get("date_days") or 30)

    llm_broad, llm_errors = invoke_structured_with_fallback(
        BroadenSearchLLMOutput,
        [
            SystemMessage(content=BROADEN_SEARCH_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Retry #{next_attempt}/2.\nRole: {role}\nCurrent location: {location}\n"
                    f"Current title variants: {plan.get('title_variants')}\n"
                    f"Relevant postings found so far: {len(state.get('relevant_postings') or [])}"
                )
            ),
        ],
    )

    if llm_broad is not None:
        new_variants = [_sanitize_query_term(v) for v in llm_broad.title_variants if _sanitize_query_term(v)][:4]
        new_loc = _sanitize_location(llm_broad.broadened_location) or location
        new_days = max(current_days + 30, llm_broad.date_days)
        rationale = llm_broad.rationale
    else:
        # Deterministic broadening: strip seniority modifiers on retry 1, widen location on retry 2
        simplified = re.sub(r"\b(senior|sr\.?|junior|jr\.?|lead|principal|staff)\b", "", role, flags=re.I).strip()
        new_variants = [simplified or role]
        if "engineer" in role.lower() and "developer" not in role.lower():
            new_variants.append(re.sub(r"engineer", "Developer", simplified or role, flags=re.I))
        new_loc = "" if next_attempt >= 2 else location
        new_days = min(90, current_days + 30)
        rationale = f"Deterministic broadening retry {next_attempt}: widened query terms and date window."

    # On retry 2, if location was a specific city, allow country-wide search if still sparse
    if next_attempt >= 2 and "," in new_loc:
        new_loc = new_loc.split(",")[-1].strip()

    plan["title_variants"] = new_variants
    plan["location"] = new_loc
    plan["country_code"] = country
    plan["date_days"] = min(90, new_days)
    plan["rationale"] = rationale

    assumptions = list(state.get("assumptions") or [])
    assumptions.append(f"Broadening retry #{next_attempt}: queried variants={new_variants}, location='{new_loc or country.upper()}', window={plan['date_days']}d.")

    return {
        "current_node": "broaden_search",
        "search_attempt": next_attempt,
        "search_plan": plan,
        "assumptions": assumptions,
        "errors": list(state.get("errors") or []) + llm_errors,
        "activity_log": _log_event(
            state,
            "broaden_search",
            "completed",
            f"Broadening retry {next_attempt}: variants={new_variants}, location='{new_loc or country.upper()}'",
        ),
    }


def analyze_batch(state: BatchAnalysisState) -> dict[str, Any]:
    """Step 4a (Parallel Send worker): Extract skills from one bounded batch (<= 200 postings)."""
    batch_postings = state["batch_postings"]
    batch_idx = state["batch_index"]
    total_batches = state["total_batches"]

    # Guard: strictly cap any single LLM prompt payload well under 200 postings and TPM limits
    compact_items = [
        {
            "posting_id": p.get("id", ""),
            "title": p.get("title", ""),
            "description": (p.get("description") or "")[:180],
        }
        for p in batch_postings[:20]
    ]

    extracted_map: dict[str, list[str]] = {}
    batch_errors: list[str] = []

    if compact_items and get_settings().has_llm_credentials:
        llm_out, llm_errs = invoke_structured_with_fallback(
            BatchSkillExtractionOutput,
            [
                SystemMessage(content=BATCH_SKILLS_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        f"Batch {batch_idx + 1}/{total_batches} for {state['role']} in {state['location']}.\n"
                        f"Postings JSON:\n{json.dumps(compact_items)}"
                    )
                ),
            ],
            temperature=0.0,
            prefer_fallback=True,
        )
        batch_errors.extend(llm_errs)
        if llm_out is not None:
            for item in llm_out.items:
                if item.posting_id:
                    extracted_map[item.posting_id] = item.skills

    return {
        "analysis_batches": [
            {
                "batch_index": batch_idx,
                "total_batches": total_batches,
                "posting_count": len(batch_postings),
                "llm_skills": extracted_map,
                "errors": batch_errors,
            }
        ]
    }


def analyze_market(state: MarketScoutState) -> dict[str, Any]:
    """Step 4b: Aggregate parallel batch skill results and compute Pandas demand & salary metrics."""
    settings = get_settings()
    relevant = [JobPosting.model_validate(p) for p in (state.get("relevant_postings") or [])]
    unique = [JobPosting.model_validate(p) for p in (state.get("unique_postings") or [])]
    total_retrieved = int(state.get("total_postings") or 0)

    # Merge LLM batch skills by posting ID
    merged_llm_skills: dict[str, list[str]] = {}
    batch_errors: list[str] = []
    batches = state.get("analysis_batches") or []
    for batch in batches:
        for pid, sk_list in (batch.get("llm_skills") or {}).items():
            merged_llm_skills.setdefault(pid, []).extend(sk_list)
        batch_errors.extend(batch.get("errors") or [])

    demand = compute_demand_metrics(total_retrieved, unique, relevant)
    compensation = compute_compensation_metrics(relevant, target_currency=state.get("currency"))
    skills = aggregate_skills_metrics(relevant, llm_batch_skills=merged_llm_skills)

    # Transparent confidence scoring
    def _score_confidence(n_postings: int, min_high: int, min_med: int) -> ConfidenceLevel:
        if n_postings >= min_high:
            return "High"
        if n_postings >= min_med:
            return "Medium"
        return "Low"

    demand_conf = _score_confidence(
        demand.total_relevant,
        settings.confidence_high_min_postings,
        settings.confidence_medium_min_postings,
    )
    comp_conf = _score_confidence(
        compensation.disclosed_count,
        max(settings.confidence_high_min_salary_records, 10),
        3,
    )
    skills_conf = _score_confidence(
        skills.total_postings_with_skills,
        settings.confidence_high_min_postings,
        settings.confidence_medium_min_postings,
    )

    confidence_scores = {
        "demand": demand_conf,
        "compensation": comp_conf,
        "skills": skills_conf,
    }

    missing_data = list(state.get("missing_data") or [])
    if demand.total_relevant == 0:
        missing_data.append("0 relevant job postings returned from Adzuna for this search.")
    elif demand.total_relevant < settings.min_postings_threshold:
        missing_data.append(
            f"Small sample size: only {demand.total_relevant} relevant postings found even after {state.get('search_attempt', 0)} broadening retries."
        )
    if compensation.disclosed_count == 0:
        missing_data.append("0 postings disclosed numeric salary values.")
    elif compensation.disclosure_rate_pct < 25.0:
        missing_data.append(f"Low salary transparency ({compensation.disclosure_rate_pct}% disclosure rate).")
    if demand.posts_missing_date > 0:
        missing_data.append(f"{demand.posts_missing_date} posting(s) lacked creation timestamps.")

    return {
        "current_node": "analyze_market",
        "demand_analysis": demand.model_dump(),
        "compensation_analysis": compensation.model_dump(),
        "skills_analysis": skills.model_dump(),
        "confidence_scores": confidence_scores,
        "missing_data": missing_data,
        "errors": list(state.get("errors") or []) + batch_errors,
        "activity_log": _log_event(
            state,
            "analyze_market",
            "completed",
            f"Analyzed {demand.total_relevant} postings across {max(1, len(batches))} batch(es); "
            f"salary disclosed={compensation.disclosed_count}, top skills={len(skills.top_technical_skills)}",
        ),
    }


def _deterministic_brief_fallback(
    role: str,
    location: str,
    demand: dict[str, Any],
    comp: dict[str, Any],
    skills: dict[str, Any],
    confidence_scores: dict[str, str],
) -> LLMGeneratedBriefContent:
    """Deterministic fallback brief built purely from computed Pandas metrics when LLM fails."""
    n_rel = int(demand.get("total_relevant", 0))
    top_emp = (demand.get("top_employers") or [])[:3]
    emp_names = [e["employer"] for e in top_emp]
    top_tech = [s["skill"] for s in (skills.get("top_technical_skills") or [])[:5]]
    disclosed = int(comp.get("disclosed_count", 0))
    curr = comp.get("currency", "USD")
    mid50 = comp.get("middle_50_range")

    if n_rel == 0:
        outlook = HiringOutlook(
            label="Hard to fill",
            reason="Zero active relevant postings were returned, indicating either hyper-niche demand or limited API coverage.",
        )
        summary = (
            f"No active relevant postings were returned for {role} in {location} across the executed search attempts. "
            "Treat this result as a signal to broaden title taxonomy or target adjacent hubs before launching campaigns."
        )
    else:
        if n_rel >= 35 and len(emp_names) >= 3:
            outlook = HiringOutlook(
                label="Competitive",
                reason=f"{n_rel} active postings across multiple hiring employers indicate sustained competition for qualified talent.",
            )
        elif n_rel < 8:
            outlook = HiringOutlook(
                label="Hard to fill",
                reason=f"Only {n_rel} relevant postings were found, suggesting thin local market liquidity or specialized sourcing needs.",
            )
        else:
            outlook = HiringOutlook(
                label="Favourable",
                reason=f"{n_rel} relevant postings show steady addressable demand without extreme employer concentration.",
            )

        sal_sentence = (
            f"Salary transparency stands at {comp.get('disclosure_rate_pct', 0)}% ({disclosed} postings), with a middle 50% annual band of {mid50}."
            if disclosed > 0 and mid50
            else "No verified numeric salary ranges were disclosed in the retrieved postings."
        )
        summary = (
            f"Across {n_rel} relevant unique postings for {role} in {location}, hiring activity includes "
            f"{', '.join(emp_names) if emp_names else 'multiple employers'}. {sal_sentence}"
        )

    insights = [
        MarketInsight(
            title="Active Hiring Volume & Employer Concentration",
            description=(
                f"Identified {n_rel} relevant unique postings (out of {demand.get('total_retrieved', 0)} retrieved). "
                f"Top employers include {', '.join(emp_names) if emp_names else 'undisclosed organizations'}."
            ),
            confidence=confidence_scores.get("demand", "Low"),  # type: ignore[arg-type]
            supporting_postings=n_rel,
            supporting_evidence=[f"{e['employer']}: {e['count']} posting(s)" for e in top_emp] or ["No employers found"],
            calculation_or_reasoning="Counted unique deduplicated postings matching role keywords.",
        ),
        MarketInsight(
            title="Compensation Transparency & Benchmarks",
            description=(
                f"{disclosed} of {n_rel} postings ({comp.get('disclosure_rate_pct', 0)}%) disclosed salary in {curr}."
                + (f" Median annual pay is {curr} {comp.get('median_salary'):,.0f} (IQR: {mid50})." if disclosed > 0 and comp.get("median_salary") else "")
            ),
            confidence=confidence_scores.get("compensation", "Low"),  # type: ignore[arg-type]
            supporting_postings=disclosed,
            supporting_evidence=[f"Middle 50%: {mid50}"] if mid50 else ["No disclosed numeric salaries"],
            calculation_or_reasoning="Normalized non-annual pay periods before computing median and quartiles.",
        ),
        MarketInsight(
            title="Leading Technical Skills Demand",
            description=(
                f"Top requested capabilities are {', '.join(top_tech) if top_tech else 'not explicitly specified in descriptions'}."
            ),
            confidence=confidence_scores.get("skills", "Low"),  # type: ignore[arg-type]
            supporting_postings=int(skills.get("total_postings_with_skills", 0)),
            supporting_evidence=[
                f"{s['skill']}: {s['count']} ({s['percentage']}%)"
                for s in (skills.get("top_technical_skills") or [])[:5]
            ] or ["Insufficient skill text"],
            calculation_or_reasoning="Normalized skill aliases and counted each skill at most once per posting.",
        ),
    ]

    return LLMGeneratedBriefContent(
        summary=summary,
        insights=insights,
        recommendations=Recommendations(
            suggested_job_title=role,
            recommended_salary_band=mid50 if disclosed >= 3 else None,
            top_skills=top_tech,
            hiring_recommendations=[
                f"Lead the job description with {', '.join(top_tech[:3])}." if top_tech else "Specify core technical stack clearly in the opening summary.",
                "Include transparent salary bands to improve applicant conversion." if comp.get("disclosure_rate_pct", 0) < 50 else "Benchmark offer against the middle 50% market range.",
            ],
        ),
        hiring_outlook=outlook,
    )


def generate_market_brief(state: MarketScoutState) -> dict[str, Any]:
    """Step 5a: Synthesize the structured executive brief from verified statistics."""
    role = state.get("role", "")
    location = state.get("location", "")
    demand = state.get("demand_analysis") or {}
    comp = state.get("compensation_analysis") or {}
    skills = state.get("skills_analysis") or {}
    confidence_scores = state.get("confidence_scores") or {}

    # Strip raw per-record table from LLM prompt context to save tokens and keep prompt focused
    comp_summary = {k: v for k, v in comp.items() if k != "salary_records"}
    stats_payload = {
        "role": role,
        "location": location,
        "demo_mode": bool(state.get("demo_mode", False)),
        "confidence_rubric": confidence_scores,
        "demand_metrics": demand,
        "compensation_metrics": comp_summary,
        "skills_metrics": {
            "total_postings_analyzed": skills.get("total_postings_analyzed", 0),
            "total_postings_with_skills": skills.get("total_postings_with_skills", 0),
            "top_technical_skills": (skills.get("top_technical_skills") or [])[:10],
            "top_soft_skills": (skills.get("top_soft_skills") or [])[:5],
        },
        "missing_data": state.get("missing_data") or [],
    }

    llm_brief, llm_errors = invoke_structured_with_fallback(
        LLMGeneratedBriefContent,
        [
            SystemMessage(content=BRIEF_SYNTHESIS_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "Produce the structured Market Brief using ONLY the verified metrics below:\n"
                    f"{json.dumps(stats_payload, indent=2)}"
                )
            ),
        ],
        temperature=0.1,
    )

    errors = list(state.get("errors") or []) + llm_errors
    if llm_brief is None:
        llm_brief = _deterministic_brief_fallback(role, location, demand, comp, skills, confidence_scores)
        errors.append("Used deterministic brief generator after LLM structured-output fallback.")

    return {
        "current_node": "generate_market_brief",
        "final_brief": llm_brief.model_dump(),
        "errors": errors,
        "activity_log": _log_event(
            state,
            "generate_market_brief",
            "completed",
            f"Generated market brief with outlook '{llm_brief.hiring_outlook.label}' and {len(llm_brief.insights)} insights.",
        ),
    }


def _render_markdown(report: MarketBriefReport) -> str:
    """Render a clean, client-ready Markdown brief from the validated MarketBriefReport."""
    lines: list[str] = []
    if report.demo_mode:
        lines.append("> **DEMO MODE NOTICE:** Generated using clearly labelled synthetic fixture postings, not live market data.\n")

    lines.append(f"# Talent Market Brief: {report.role} — {report.location}")
    lines.append(f"*Generated: {report.generated_at} | Thread ID: `{report.thread_id}`*\n")

    lines.append("## Summary")
    lines.append(f"{report.summary}\n")

    lines.append("## Hiring Outlook")
    lines.append(f"**{report.hiring_outlook.label}** — {report.hiring_outlook.reason}\n")

    lines.append("## Key Market Insights")
    for idx, ins in enumerate(report.insights, start=1):
        lines.append(f"### {idx}. {ins.title} (`Confidence: {ins.confidence}` | `Evidence: {ins.supporting_postings} postings`)")
        lines.append(f"{ins.description}")
        if ins.supporting_evidence:
            lines.append(f"- **Evidence:** {', '.join(ins.supporting_evidence)}")
        lines.append(f"- **Basis:** {ins.calculation_or_reasoning}\n")

    lines.append("## Demand & Volume Snapshot")
    dm = report.demand_metrics
    lines.append(f"- **Postings Pipeline:** {dm.total_retrieved} retrieved -> {dm.total_unique} unique -> **{dm.total_relevant} relevant analyzed**")
    lines.append(f"- **Recency:** {dm.posts_last_24h} (<=24h), {dm.posts_last_7d} (2-7d), {dm.posts_last_14d} (8-14d), {dm.posts_last_30d_plus} (15+d), {dm.posts_missing_date} (missing date)")
    if dm.top_employers:
        emp_str = ", ".join(f"{e['employer']} ({e['count']})" for e in dm.top_employers[:5])
        lines.append(f"- **Top Hiring Employers:** {emp_str}\n")

    lines.append("## Compensation Intelligence")
    cm = report.compensation_metrics
    lines.append(f"- **Disclosure Rate:** {cm.disclosed_count} postings ({cm.disclosure_rate_pct}%) in `{cm.currency}` ({cm.period})")
    if cm.disclosed_count > 0 and cm.median_salary is not None:
        lines.append(f"- **Median Salary:** {cm.currency} {cm.median_salary:,.0f}")
        lines.append(f"- **Middle 50% Range (P25-P75):** {cm.middle_50_range}")
        lines.append(f"- **Min - Max:** {cm.currency} {cm.min_salary:,.0f} - {cm.currency} {cm.max_salary:,.0f}\n")
    else:
        lines.append("- **Salary Range:** Insufficient disclosed salary data to compute benchmark.\n")

    lines.append("## Top Requested Skills")
    sm = report.skills_metrics
    if sm.top_technical_skills:
        lines.append("| Skill | Category | Postings | Share |")
        lines.append("|---|---|---:|---:|")
        for sk in sm.top_technical_skills[:10]:
            lines.append(f"| {sk.skill} | {sk.category} | {sk.count} | {sk.percentage}% |")
        lines.append("")
    else:
        lines.append("- No recurring technical skills extracted.\n")

    lines.append("## Recommendations")
    rec = report.recommendations
    lines.append(f"- **Suggested Job Title:** {rec.suggested_job_title}")
    lines.append(f"- **Recommended Salary Band:** {rec.recommended_salary_band or 'Insufficient disclosed pay data'}")
    lines.append(f"- **Lead JD Skills:** {', '.join(rec.top_skills) if rec.top_skills else 'N/A'}")
    for item in rec.hiring_recommendations:
        lines.append(f"- {item}")
    lines.append("")

    rn = report.run_notes
    lines.append("## Run Notes & Limitations")
    lines.append(f"- **Original Request:** {rn.original_request}")
    lines.append(f"- **Search Attempts:** {rn.search_attempts + 1} (broadening retries used: {rn.search_attempts})")
    lines.append(f"- **Queries Executed:** {'; '.join(rn.search_queries) if rn.search_queries else 'None'}")
    if rn.questions_asked:
        lines.append("- **Clarifications:**")
        for q in rn.questions_asked:
            lines.append(f"  - Q: {q} -> A: {rn.user_answers.get(q, 'No response')}")
    else:
        lines.append("- **Clarifications:** None required (request was clear).")
    if rn.assumptions:
        lines.append(f"- **Assumptions:** {'; '.join(rn.assumptions)}")
    if rn.missing_data:
        lines.append(f"- **Missing Data / Limitations:** {'; '.join(rn.missing_data)}")
    if rn.errors_and_limitations:
        lines.append(f"- **Errors Encountered:** {'; '.join(rn.errors_and_limitations)}")
    lines.append(f"- **Confidence Thresholds:** {rn.confidence_thresholds_rationale}")

    return "\n".join(lines)


def validate_final_output(state: MarketScoutState) -> dict[str, Any]:
    """Step 5b: Assemble and Pydantic-validate MarketBriefReport, enforce traceability, export Markdown."""
    settings = get_settings()
    demand = state.get("demand_analysis") or {}
    comp = state.get("compensation_analysis") or {}
    skills = state.get("skills_analysis") or {}
    brief_raw = dict(state.get("final_brief") or {})

    total_relevant = int(demand.get("total_relevant", 0))
    assumptions = list(state.get("assumptions") or []) + list(comp.get("normalization_assumptions") or [])

    # Traceability guard: ensure no insight claims more supporting postings than actually exist
    adjusted_insights = []
    for ins in brief_raw.get("insights", []):
        ins_copy = dict(ins)
        if int(ins_copy.get("supporting_postings", 0)) > total_relevant:
            ins_copy["supporting_postings"] = total_relevant
            assumptions.append(
                f"Capped insight '{ins_copy.get('title')}' supporting_postings to {total_relevant} for strict traceability."
            )
        adjusted_insights.append(ins_copy)
    brief_raw["insights"] = adjusted_insights

    run_notes = RunNotes(
        original_request=state.get("hiring_request", ""),
        questions_asked=list(state.get("clarification_questions") or []),
        user_answers=dict(state.get("clarification_answers") or {}),
        search_queries=list(state.get("search_queries_executed") or []),
        search_attempts=int(state.get("search_attempt", 0)),
        total_jobs_fetched=int(state.get("total_postings", 0)),
        unique_jobs_analyzed=len(state.get("unique_postings") or []),
        relevant_jobs_analyzed=total_relevant,
        batches_processed=len(state.get("analysis_batches") or []),
        missing_data=list(dict.fromkeys(state.get("missing_data") or [])),
        assumptions=list(dict.fromkeys(assumptions)),
        errors_and_limitations=list(dict.fromkeys((state.get("fetch_errors") or []) + (state.get("errors") or []))),
        confidence_thresholds_rationale=(
            f"High >= {settings.confidence_high_min_postings} postings (salary >= {max(settings.confidence_high_min_salary_records, 10)}); "
            f"Medium >= {settings.confidence_medium_min_postings} postings (salary >= 3); "
            f"Low < {settings.confidence_medium_min_postings} postings (directional only)."
        ),
    )

    report = MarketBriefReport.model_validate(
        {
            "thread_id": state.get("thread_id", "unknown"),
            "generated_at": _now_iso(),
            "role": state.get("role", ""),
            "location": state.get("location", ""),
            "demo_mode": bool(state.get("demo_mode", False)),
            "summary": brief_raw["summary"],
            "insights": brief_raw["insights"],
            "recommendations": brief_raw["recommendations"],
            "hiring_outlook": brief_raw["hiring_outlook"],
            "demand_metrics": demand,
            "compensation_metrics": comp,
            "skills_metrics": skills,
            "run_notes": run_notes.model_dump(),
        }
    )

    markdown_text = _render_markdown(report)

    # Persist user currency preference in LangGraph Store (long-term memory bonus)
    save_user_preferences(
        state.get("user_id", "default_user"),
        currency=comp.get("currency"),
        work_mode=state.get("work_mode"),
    )

    return {
        "current_node": "validate_final_output",
        "final_brief": report.model_dump(),
        "final_brief_markdown": markdown_text,
        "run_notes": run_notes.model_dump(),
        "validation_passed": True,
        "activity_log": _log_event(
            state,
            "validate_final_output",
            "completed",
            "Validated MarketBriefReport against Pydantic schema and rendered Markdown brief.",
        ),
    }
