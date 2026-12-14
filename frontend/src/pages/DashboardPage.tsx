import React from "react";
import { ArrowRight, BarChart3, Briefcase, CheckCircle2, FileText, PlusCircle, Sparkles } from "lucide-react";
import type { HistoryResponse, HistoryRunItem } from "../types/market";

interface DashboardPageProps {
  history: HistoryResponse | null;
  onStartNew: () => void;
  onSelectRun: (run: HistoryRunItem) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  history,
  onStartNew,
  onSelectRun,
}) => {
  const runs = history?.runs || [];
  const completedRuns = runs.filter((r) => r.status === "completed");
  const totalJobs = history?.total_jobs_analyzed || 0;

  return (
    <div className="space-y-8">
      {/* Hero header */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 sm:p-8 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="space-y-2 max-w-2xl">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold border border-indigo-100">
            <Sparkles className="w-3.5 h-3.5" />
            Human-in-the-Loop LangGraph Agent
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
            Talent Market Intelligence Workspace
          </h1>
          <p className="text-sm sm:text-base text-slate-600">
            Convert hiring requests into traceable market briefs backed by live Adzuna job postings,
            standardized compensation quartiles, and deduplicated skill frequencies.
          </p>
        </div>
        <button
          onClick={onStartNew}
          className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-sm shadow-sm transition-colors shrink-0"
        >
          <PlusCircle className="w-4 h-4" />
          Start New Analysis
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Total Analysis Runs</span>
            <BarChart3 className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-900">{history?.total_runs ?? 0}</div>
          <p className="mt-1 text-xs text-slate-500">Tracked via LangGraph thread checkpoints</p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Jobs Analyzed</span>
            <Briefcase className="w-4 h-4 text-violet-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-900">{totalJobs.toLocaleString()}</div>
          <p className="mt-1 text-xs text-slate-500">Deduplicated relevant postings processed</p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Completed Briefs</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-900">{completedRuns.length}</div>
          <p className="mt-1 text-xs text-slate-500">Validated Pydantic JSON + Markdown reports</p>
        </div>
      </div>

      {/* Recent Market Reports & Hiring Requests */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <FileText className="w-4 h-4 text-indigo-600" />
              Recent Market Reports
            </h2>
          </div>
          {completedRuns.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No completed market briefs yet. Launch a new analysis to generate your first report.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {completedRuns.slice(0, 5).map((run) => (
                <button
                  key={run.thread_id}
                  onClick={() => onSelectRun(run)}
                  className="w-full px-6 py-4 flex items-center justify-between hover:bg-slate-50 transition-colors text-left"
                >
                  <div>
                    <div className="font-semibold text-slate-900 text-sm">
                      {run.role} — {run.location}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {run.jobs_analyzed} postings analyzed • {new Date(run.updated_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    {run.hiring_outlook && (
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${
                          run.hiring_outlook === "Favourable"
                            ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                            : run.hiring_outlook === "Competitive"
                            ? "bg-amber-50 text-amber-700 border border-amber-200"
                            : "bg-rose-50 text-rose-700 border border-rose-200"
                        }`}
                      >
                        {run.hiring_outlook}
                      </span>
                    )}
                    <ArrowRight className="w-4 h-4 text-slate-400" />
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Recent Hiring Requests</h2>
          </div>
          {runs.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No hiring requests submitted yet.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {runs.slice(0, 5).map((run) => (
                <button
                  key={run.thread_id}
                  onClick={() => onSelectRun(run)}
                  className="w-full px-6 py-4 flex items-center justify-between hover:bg-slate-50 transition-colors text-left"
                >
                  <div>
                    <div className="font-medium text-slate-900 text-sm">
                      {run.role} <span className="text-slate-400">in</span> {run.location}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5 font-mono">{run.thread_id}</div>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${
                      run.status === "completed"
                        ? "bg-emerald-50 text-emerald-700"
                        : run.status === "failed"
                        ? "bg-rose-50 text-rose-700"
                        : "bg-indigo-50 text-indigo-700"
                    }`}
                  >
                    {run.status.replace(/_/g, " ")}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
