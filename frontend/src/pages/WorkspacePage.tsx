import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  HelpCircle,
  Loader2,
  RefreshCw,
  Send,
  Sliders,
} from "lucide-react";
import type { AnalysisStatusResponse, SearchPlan } from "../types/market";

interface WorkspacePageProps {
  status: AnalysisStatusResponse;
  onSubmitClarification: (answers: Record<string, string>) => Promise<void>;
  onApprovePlan: (approved: boolean, updatedPlan?: SearchPlan) => Promise<void>;
  onViewReport: () => void;
}

const PIPELINE_STEPS = [
  { id: "intake_request", label: "Intake" },
  { id: "assess_request_clarity", label: "Clarity Check" },
  { id: "clarify_with_human", label: "Human Clarify" },
  { id: "plan_search", label: "Search Plan" },
  { id: "approve_search_plan", label: "Plan Approval" },
  { id: "fetch_job_postings", label: "Fetch Adzuna" },
  { id: "deduplicate_postings", label: "Deduplicate" },
  { id: "evaluate_posting_sufficiency", label: "Sufficiency" },
  { id: "analyze_market", label: "Batch Analysis" },
  { id: "generate_market_brief", label: "Synthesize Brief" },
  { id: "validate_final_output", label: "Validate" },
];

export const WorkspacePage: React.FC<WorkspacePageProps> = ({
  status,
  onSubmitClarification,
  onApprovePlan,
  onViewReport,
}) => {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [submittingAnswers, setSubmittingAnswers] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Editable search plan state for HITL #2
  const [titleVariantsText, setTitleVariantsText] = useState("");
  const [planLocation, setPlanLocation] = useState("");
  const [planDateDays, setPlanDateDays] = useState(30);
  const [planTargetPostings, setPlanTargetPostings] = useState(60);
  const [approvingPlan, setApprovingPlan] = useState(false);

  useEffect(() => {
    const plan = (status.interrupt_payload?.search_plan as SearchPlan) || status.search_plan;
    if (plan) {
      setTitleVariantsText((plan.title_variants || []).join(", "));
      setPlanLocation(plan.location || "");
      setPlanDateDays(plan.date_days || 30);
      setPlanTargetPostings(plan.target_postings || 60);
    }
  }, [status.interrupt_payload, status.search_plan]);

  useEffect(() => {
    setActionError(null);
  }, [status.status, status.thread_id]);

  const handleClarifySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionError(null);
    setSubmittingAnswers(true);
    try {
      await onSubmitClarification(answers);
      setAnswers({});
    } catch (err: any) {
      setActionError(err?.message || "Failed to resume execution.");
    } finally {
      setSubmittingAnswers(false);
    }
  };

  const handlePlanSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const basePlan = (status.interrupt_payload?.search_plan as SearchPlan) || status.search_plan;
    if (!basePlan) return;

    setActionError(null);
    setApprovingPlan(true);
    try {
      const parsedVariants = titleVariantsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const updatedPlan: SearchPlan = {
        ...basePlan,
        title_variants: parsedVariants.length > 0 ? parsedVariants.slice(0, 6) : basePlan.title_variants,
        location: planLocation.trim() || basePlan.location,
        date_days: Number(planDateDays) || 30,
        target_postings: Number(planTargetPostings) || 60,
      };
      await onApprovePlan(true, updatedPlan);
    } catch (err: any) {
      setActionError(err?.message || "Failed to approve search plan.");
    } finally {
      setApprovingPlan(false);
    }
  };

  const visitedNodes = new Set(status.activity_log.map((a) => a.node));

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl font-bold text-slate-900">
              Agent Workspace: {status.role} — {status.location}
            </h1>
            <span
              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                status.status === "completed"
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                  : status.status === "failed"
                  ? "bg-rose-50 text-rose-700 border border-rose-200"
                  : status.status.startsWith("awaiting")
                  ? "bg-amber-50 text-amber-800 border border-amber-200"
                  : "bg-indigo-50 text-indigo-700 border border-indigo-200"
              }`}
            >
              {status.status.replace(/_/g, " ").toUpperCase()}
            </span>
            {status.demo_mode && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-violet-100 text-violet-800">
                DEMO SYNTHETIC MODE
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-1 font-mono">
            Thread ID: {status.thread_id} • Current Node: {status.current_node}
          </p>
        </div>

        {status.status === "completed" && (
          <button
            onClick={onViewReport}
            className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm transition-colors"
          >
            Open Market Intelligence Report
          </button>
        )}
      </div>

      {/* Pipeline Stepper */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm overflow-x-auto">
        <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
          LangGraph Execution Pipeline
        </div>
        <div className="flex items-center gap-2 min-w-max">
          {PIPELINE_STEPS.map((step) => {
            const isCurrent = status.current_node === step.id;
            const isDone = visitedNodes.has(step.id) && !isCurrent;
            return (
              <div
                key={step.id}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border flex items-center gap-1.5 ${
                  isCurrent
                    ? "bg-indigo-600 text-white border-indigo-600"
                    : isDone
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-slate-50 text-slate-400 border-slate-200"
                }`}
              >
                {isCurrent && status.status === "running" && (
                  <Loader2 className="w-3 h-3 animate-spin" />
                )}
                {isDone && <CheckCircle2 className="w-3 h-3" />}
                <span>{step.label}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* HITL #1: Clarification Interrupt */}
      {status.status === "awaiting_clarification" && (
        <form
          onSubmit={handleClarifySubmit}
          className="bg-amber-50/70 rounded-xl border-2 border-amber-300 p-6 shadow-sm space-y-4"
        >
          <div className="flex items-start gap-3">
            <HelpCircle className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Clarification Needed (LangGraph interrupt() Pause)
              </h2>
              <p className="text-sm text-slate-700 mt-0.5">
                {status.interrupt_payload?.reasoning ||
                  "The agent paused execution on this checkpoint thread because the hiring request needs disambiguation."}
              </p>
            </div>
          </div>

          {actionError && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              {actionError}
            </div>
          )}

          <div className="space-y-4">
            {(status.interrupt_payload?.questions || status.clarification_questions || []).map(
              (q: string, idx: number) => (
                <div key={idx} className="bg-white rounded-lg border border-amber-200 p-4">
                  <label className="block text-sm font-medium text-slate-800 mb-2">
                    {idx + 1}. {q}
                  </label>
                  <input
                    type="text"
                    value={answers[q] || ""}
                    onChange={(e) => setAnswers((prev) => ({ ...prev, [q]: e.target.value }))}
                    placeholder="Enter your clarification..."
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
                  />
                </div>
              )
            )}
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submittingAnswers}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm"
            >
              {submittingAnswers ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
              Submit Answers & Resume Thread
            </button>
          </div>
        </form>
      )}

      {/* HITL #2: Search Plan Approval Interrupt */}
      {status.status === "awaiting_plan_approval" && (
        <form
          onSubmit={handlePlanSubmit}
          className="bg-indigo-50/70 rounded-xl border-2 border-indigo-300 p-6 shadow-sm space-y-4"
        >
          <div className="flex items-start gap-3">
            <Sliders className="w-6 h-6 text-indigo-600 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Review & Approve Search Plan (HITL Checkpoint #2)
              </h2>
              <p className="text-sm text-slate-700 mt-0.5">
                {status.search_plan?.rationale ||
                  "Review or edit the Adzuna search parameters before the agent fetches live postings."}
              </p>
            </div>
          </div>

          {actionError && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              {actionError}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 bg-white p-4 rounded-lg border border-indigo-200">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-600 uppercase mb-1">
                Search Title Variants (comma-separated)
              </label>
              <input
                type="text"
                value={titleVariantsText}
                onChange={(e) => setTitleVariantsText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 uppercase mb-1">
                Location
              </label>
              <input
                type="text"
                value={planLocation}
                onChange={(e) => setPlanLocation(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 outline-none"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 uppercase mb-1">
                  Date Range (days)
                </label>
                <input
                  type="number"
                  min={1}
                  max={90}
                  value={planDateDays}
                  onChange={(e) => setPlanDateDays(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 uppercase mb-1">
                  Target Postings
                </label>
                <input
                  type="number"
                  min={10}
                  max={300}
                  value={planTargetPostings}
                  onChange={(e) => setPlanTargetPostings(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 outline-none"
                />
              </div>
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={approvingPlan}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm"
            >
              {approvingPlan ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <ClipboardCheck className="w-4 h-4" />
              )}
              Approve & Fetch Postings
            </button>
          </div>
        </form>
      )}

      {/* Metrics & Search Status */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Search Attempts</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">
            {status.search_attempt + 1}
            <span className="text-xs font-normal text-slate-400">
              {" "}
              (retries {status.search_attempt}/{status.maximum_retries})
            </span>
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Jobs Retrieved</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{status.dedup_stats.retrieved}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Unique Postings</div>
          <div className="text-2xl font-bold text-indigo-700 mt-1">{status.dedup_stats.unique}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Relevant Analyzed</div>
          <div className="text-2xl font-bold text-emerald-700 mt-1">{status.dedup_stats.relevant}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">With Salary</div>
          <div className="text-2xl font-bold text-violet-700 mt-1">{status.dedup_stats.with_salary}</div>
        </div>
      </div>

      {/* Activity Timeline & Active Search Plan */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900">Agent Activity Timeline</h3>
            {status.status === "running" && (
              <span className="inline-flex items-center gap-1.5 text-xs text-indigo-600 font-medium">
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                Live polling
              </span>
            )}
          </div>
          <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
            {status.activity_log.map((ev, idx) => (
              <div key={idx} className="flex items-start gap-3 text-sm border-l-2 border-indigo-200 pl-3 py-0.5">
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-indigo-700 bg-indigo-50 px-1.5 py-0.5 rounded">
                      {ev.node}
                    </span>
                    <span className="text-xs text-slate-400">
                      {new Date(ev.timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  <p className="text-slate-700 text-xs mt-1">{ev.summary}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <h3 className="text-sm font-semibold text-slate-900">Active Search Plan</h3>
          {status.search_plan ? (
            <div className="space-y-2.5 text-xs">
              <div>
                <span className="text-slate-500 block">Title Variants</span>
                <div className="flex flex-wrap gap-1.5 mt-1">
                  {status.search_plan.title_variants.map((v) => (
                    <span key={v} className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-medium">
                      {v}
                    </span>
                  ))}
                </div>
              </div>
              <div>
                <span className="text-slate-500">Location:</span>{" "}
                <span className="font-medium text-slate-900">
                  {status.search_plan.location} ({status.search_plan.country_code.toUpperCase()})
                </span>
              </div>
              <div>
                <span className="text-slate-500">Window:</span>{" "}
                <span className="font-medium text-slate-900">Last {status.search_plan.date_days} days</span>
              </div>
              <div>
                <span className="text-slate-500">Target Postings:</span>{" "}
                <span className="font-medium text-slate-900">{status.search_plan.target_postings}</span>
              </div>
              {status.batches_processed > 0 && (
                <div>
                  <span className="text-slate-500">Parallel Send Batches:</span>{" "}
                  <span className="font-medium text-indigo-700">{status.batches_processed}</span>
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-slate-500">Waiting for search plan node...</p>
          )}

          {status.errors.length > 0 && (
            <div className="pt-3 border-t border-slate-100">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-700 mb-1">
                <AlertTriangle className="w-3.5 h-3.5" />
                Warnings / Notes ({status.errors.length})
              </div>
              <ul className="space-y-1 text-xs text-slate-600 list-disc list-inside">
                {status.errors.slice(0, 4).map((e, i) => (
                  <li key={i} className="break-words">{e}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
