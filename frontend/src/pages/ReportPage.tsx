import React, { useState } from "react";
import {
  AlertCircle,
  Building2,
  Database,
  Download,
  ExternalLink,
  FileJson,
  FileText,
  PlusCircle,
  ShieldCheck,
  TrendingUp,
  X,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { JobPosting, MarketBriefReport } from "../types/market";

interface ReportPageProps {
  report: MarketBriefReport;
  markdown: string;
  jobs: JobPosting[];
  onStartNew: () => void;
}

export const ReportPage: React.FC<ReportPageProps> = ({
  report,
  markdown,
  jobs,
  onStartNew,
}) => {
  const [showRawJobs, setShowRawJobs] = useState(false);

  const downloadBlob = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const formatMoney = (val: number | null | undefined, curr: string) => {
    if (val === null || val === undefined) return "N/A";
    if (curr === "INR" && val >= 100000) return `INR ${(val / 100000).toFixed(2)}L`;
    return `${curr} ${val.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
  };

  const outlookStyles =
    report.hiring_outlook.label === "Favourable"
      ? "bg-emerald-50 text-emerald-800 border-emerald-200"
      : report.hiring_outlook.label === "Competitive"
      ? "bg-amber-50 text-amber-800 border-amber-200"
      : "bg-rose-50 text-rose-800 border-rose-200";

  const confidenceBadge = (conf: "High" | "Medium" | "Low") => {
    if (conf === "High") return "bg-emerald-50 text-emerald-700 border-emerald-200";
    if (conf === "Medium") return "bg-amber-50 text-amber-700 border-amber-200";
    return "bg-slate-100 text-slate-700 border-slate-300";
  };

  return (
    <div className="space-y-8">
      {/* Demo Mode Notice */}
      {report.demo_mode && (
        <div className="p-4 rounded-xl bg-violet-50 border border-violet-200 text-violet-900 text-sm flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-violet-700 shrink-0" />
          <div>
            <strong>Synthetic Demo Mode:</strong> This report was generated from clearly labelled demo
            fixtures rather than live Adzuna postings.
          </div>
        </div>
      )}

      {/* Header & Export Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Executive Talent Market Brief
          </div>
          <h1 className="text-2xl font-bold text-slate-900 mt-1">
            {report.role} — {report.location}
          </h1>
          <p className="text-xs text-slate-500 mt-1 font-mono">
            Thread: {report.thread_id} • Generated: {new Date(report.generated_at).toLocaleString()}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() =>
              downloadBlob(
                JSON.stringify(report, null, 2),
                `market_brief_${report.thread_id}.json`,
                "application/json"
              )
            }
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
          >
            <FileJson className="w-4 h-4 text-indigo-600" />
            Download JSON
          </button>
          <button
            onClick={() =>
              downloadBlob(markdown, `market_brief_${report.thread_id}.md`, "text/markdown")
            }
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
          >
            <FileText className="w-4 h-4 text-violet-600" />
            Download Markdown
          </button>
          <button
            onClick={() => setShowRawJobs(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
          >
            <Database className="w-4 h-4 text-slate-600" />
            View Raw Job Data ({jobs.length})
          </button>
          <button
            onClick={onStartNew}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
          >
            <PlusCircle className="w-4 h-4" />
            Start New Analysis
          </button>
        </div>
      </div>

      {/* 1. Market Overview & 6. Hiring Outlook */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900">1. Market Overview</h2>
          <p className="text-sm text-slate-700 leading-relaxed">{report.summary}</p>
          <div className="pt-3 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <span className="text-xs font-semibold text-slate-500 uppercase">Suggested Title</span>
              <div className="font-semibold text-slate-900 mt-0.5">
                {report.recommendations.suggested_job_title}
              </div>
            </div>
            <div>
              <span className="text-xs font-semibold text-slate-500 uppercase">
                Recommended Salary Band
              </span>
              <div className="font-semibold text-slate-900 mt-0.5">
                {report.recommendations.recommended_salary_band || "Insufficient disclosed data"}
              </div>
            </div>
            <div className="sm:col-span-2">
              <span className="text-xs font-semibold text-slate-500 uppercase">
                Top Skills to Lead JD With
              </span>
              <div className="flex flex-wrap gap-1.5 mt-1.5">
                {report.recommendations.top_skills.map((sk) => (
                  <span
                    key={sk}
                    className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-xs font-medium border border-indigo-100"
                  >
                    {sk}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex flex-col justify-between space-y-4">
          <div>
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-indigo-600" />
              6. Hiring Outlook
            </h2>
            <div className={`mt-4 p-4 rounded-xl border ${outlookStyles}`}>
              <div className="text-lg font-bold">{report.hiring_outlook.label}</div>
              <p className="text-xs mt-1 leading-relaxed">{report.hiring_outlook.reason}</p>
            </div>
          </div>
          <div className="space-y-1.5">
            <div className="text-xs font-semibold text-slate-500 uppercase">CSM Action Items</div>
            <ul className="space-y-1 text-xs text-slate-700 list-disc list-inside">
              {report.recommendations.hiring_recommendations.map((rec, i) => (
                <li key={i}>{rec}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      {/* Traceable Insights */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900">Evidence-Backed Insights</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {report.insights.map((ins, idx) => (
            <div key={idx} className="rounded-xl border border-slate-200 p-4 bg-slate-50/50 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-900">{ins.title}</h3>
                <span
                  className={`px-2 py-0.5 rounded-full text-xs font-semibold border shrink-0 ${confidenceBadge(
                    ins.confidence
                  )}`}
                >
                  {ins.confidence} ({ins.supporting_postings} jobs)
                </span>
              </div>
              <p className="text-xs text-slate-700 leading-relaxed">{ins.description}</p>
              <div className="text-xs text-slate-500 pt-1">
                <strong>Evidence:</strong> {ins.supporting_evidence.join(" • ")}
              </div>
              <div className="text-[11px] text-slate-400 font-mono">
                Basis: {ins.calculation_or_reasoning}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 2. Demand & Volume + 3. Compensation Intelligence */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">2. Demand & Volume</h2>
            <span className="text-xs text-slate-500">
              {report.demand_metrics.total_retrieved} fetched → {report.demand_metrics.total_unique} unique →{" "}
              <strong className="text-slate-900">{report.demand_metrics.total_relevant} relevant</strong>
            </span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={report.demand_metrics.recency_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="bucket" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">3. Compensation Intelligence</h2>
            <span className="text-xs text-slate-500">
              Disclosed: {report.compensation_metrics.disclosed_count} (
              {report.compensation_metrics.disclosure_rate_pct}%) in{" "}
              {report.compensation_metrics.currency}
            </span>
          </div>

          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="bg-slate-50 rounded-lg p-3 border border-slate-200">
              <div className="text-xs text-slate-500">Median Annual</div>
              <div className="text-sm font-bold text-slate-900 mt-1">
                {formatMoney(
                  report.compensation_metrics.median_salary,
                  report.compensation_metrics.currency
                )}
              </div>
            </div>
            <div className="bg-slate-50 rounded-lg p-3 border border-slate-200">
              <div className="text-xs text-slate-500">P25 (25th Pct)</div>
              <div className="text-sm font-bold text-slate-900 mt-1">
                {formatMoney(
                  report.compensation_metrics.p25_salary,
                  report.compensation_metrics.currency
                )}
              </div>
            </div>
            <div className="bg-slate-50 rounded-lg p-3 border border-slate-200">
              <div className="text-xs text-slate-500">P75 (75th Pct)</div>
              <div className="text-sm font-bold text-slate-900 mt-1">
                {formatMoney(
                  report.compensation_metrics.p75_salary,
                  report.compensation_metrics.currency
                )}
              </div>
            </div>
          </div>

          {report.compensation_metrics.salary_distribution_buckets.length > 0 ? (
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={report.compensation_metrics.salary_distribution_buckets}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="range" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#7c3aed" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-44 flex items-center justify-center text-xs text-slate-500 bg-slate-50 rounded-lg border border-dashed border-slate-200">
              No disclosed numeric salary records in {report.compensation_metrics.currency}.
            </div>
          )}
        </div>
      </div>

      {/* 4. Skills Demand & 5. Top Hiring Employers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900">4. Skills Demand (Once per Posting)</h2>
          {report.skills_metrics.top_technical_skills.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  layout="vertical"
                  data={report.skills_metrics.top_technical_skills.slice(0, 10)}
                  margin={{ left: 30 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
                  <YAxis dataKey="skill" type="category" width={110} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#312e81" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-xs text-slate-500">No recurring skills extracted.</p>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Building2 className="w-4 h-4 text-indigo-600" />
            5. Top Hiring Employers
          </h2>
          {report.demand_metrics.top_employers.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  layout="vertical"
                  data={report.demand_metrics.top_employers.slice(0, 8)}
                  margin={{ left: 30 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
                  <YAxis dataKey="employer" type="category" width={130} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#4f46e5" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-xs text-slate-500">No employer distribution available.</p>
          )}
        </div>
      </div>

      {/* Tables: Skills Ranking & Salary Records */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200">
            <h3 className="text-sm font-bold text-slate-900">Skills Ranking Table</h3>
          </div>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5">Skill</th>
                  <th className="px-4 py-2.5">Category</th>
                  <th className="px-4 py-2.5 text-right">Postings</th>
                  <th className="px-4 py-2.5 text-right">Share</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {report.skills_metrics.all_skills.slice(0, 15).map((s) => (
                  <tr key={s.skill}>
                    <td className="px-4 py-2 font-medium text-slate-900">{s.skill}</td>
                    <td className="px-4 py-2 text-slate-500">{s.category}</td>
                    <td className="px-4 py-2 text-right font-mono">{s.count}</td>
                    <td className="px-4 py-2 text-right font-mono">{s.percentage}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200">
            <h3 className="text-sm font-bold text-slate-900">Disclosed Salary Records</h3>
          </div>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5">Title</th>
                  <th className="px-4 py-2.5">Employer</th>
                  <th className="px-4 py-2.5 text-right">Annual Mid</th>
                  <th className="px-4 py-2.5">Period</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {report.compensation_metrics.salary_records.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                      No disclosed salary records in target currency.
                    </td>
                  </tr>
                ) : (
                  report.compensation_metrics.salary_records.slice(0, 20).map((sr) => (
                    <tr key={sr.id}>
                      <td className="px-4 py-2 font-medium text-slate-900">{sr.title}</td>
                      <td className="px-4 py-2 text-slate-600">{sr.employer}</td>
                      <td className="px-4 py-2 text-right font-mono">
                        {formatMoney(sr.annual_mid, sr.currency)}
                      </td>
                      <td className="px-4 py-2 text-slate-500">{sr.original_period}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* 7. Methodology, 8. Data Quality & Limitations, 9. Search Execution Notes */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-2">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-indigo-600" />
            7. Agent Methodology
          </h2>
          <p className="text-xs text-slate-600 leading-relaxed">
            Executed as a stateful LangGraph StateGraph with MemorySaver checkpointing, conditional
            clarity routing, LangChain @tool invocation against Adzuna, two-stage URL/composite
            deduplication, LangGraph Send() parallel batch skill extraction, and Python/Pandas
            statistical aggregation.
          </p>
          <p className="text-[11px] text-slate-500 font-mono pt-1">
            {report.run_notes.confidence_thresholds_rationale}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-2">
          <h2 className="text-sm font-bold text-slate-900">8. Data Quality & Limitations</h2>
          <ul className="space-y-1 text-xs text-slate-600 list-disc list-inside">
            {report.run_notes.missing_data.length === 0 &&
            report.run_notes.errors_and_limitations.length === 0 ? (
              <li>No major data anomalies encountered; Adzuna represents a sample of public listings.</li>
            ) : (
              <>
                {report.run_notes.missing_data.map((m, i) => (
                  <li key={`m-${i}`}>{m}</li>
                ))}
                {report.run_notes.errors_and_limitations.map((e, i) => (
                  <li key={`e-${i}`}>{e}</li>
                ))}
              </>
            )}
          </ul>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-2">
          <h2 className="text-sm font-bold text-slate-900">9. Search Execution Notes</h2>
          <div className="text-xs text-slate-600 space-y-1.5">
            <div>
              <strong>Original Request:</strong> {report.run_notes.original_request}
            </div>
            <div>
              <strong>Broadening Retries:</strong> {report.run_notes.search_attempts} •{" "}
              <strong>Batches:</strong> {report.run_notes.batches_processed}
            </div>
            {report.run_notes.questions_asked.length > 0 && (
              <div>
                <strong>Clarifications:</strong>
                <ul className="list-disc list-inside mt-0.5">
                  {report.run_notes.questions_asked.map((q, i) => (
                    <li key={i}>
                      {q} → <em>{report.run_notes.user_answers[q] || "No response"}</em>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {report.run_notes.assumptions.length > 0 && (
              <div>
                <strong>Assumptions:</strong> {report.run_notes.assumptions.join(" | ")}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Raw Job Postings Modal */}
      {showRawJobs && (
        <div className="fixed inset-0 bg-slate-900/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-5xl w-full max-h-[85vh] flex flex-col shadow-xl border border-slate-200">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">
                Traceable Job Postings ({jobs.length})
              </h3>
              <button
                onClick={() => setShowRawJobs(false)}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="overflow-auto p-6">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
                  <tr>
                    <th className="px-3 py-2">Title</th>
                    <th className="px-3 py-2">Employer</th>
                    <th className="px-3 py-2">Location</th>
                    <th className="px-3 py-2">Annual Mid</th>
                    <th className="px-3 py-2">Age</th>
                    <th className="px-3 py-2">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {jobs.map((job) => (
                    <tr key={job.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-medium text-slate-900">{job.title}</td>
                      <td className="px-3 py-2.5 text-slate-700">{job.employer}</td>
                      <td className="px-3 py-2.5 text-slate-600">{job.location}</td>
                      <td className="px-3 py-2.5 font-mono">
                        {formatMoney(job.normalized_annual_mid, job.normalized_currency || "USD")}
                      </td>
                      <td className="px-3 py-2.5 text-slate-500">
                        {job.age_days !== null && job.age_days !== undefined ? `${job.age_days}d` : "—"}
                      </td>
                      <td className="px-3 py-2.5">
                        {job.url ? (
                          <a
                            href={job.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-indigo-600 hover:underline"
                          >
                            Link <ExternalLink className="w-3 h-3" />
                          </a>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
