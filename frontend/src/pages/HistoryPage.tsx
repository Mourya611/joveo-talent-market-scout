import React from "react";
import { ArrowRight, Clock } from "lucide-react";
import type { HistoryResponse, HistoryRunItem } from "../types/market";

interface HistoryPageProps {
  history: HistoryResponse | null;
  onSelectRun: (run: HistoryRunItem) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ history, onSelectRun }) => {
  const runs = history?.runs || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <Clock className="w-6 h-6 text-indigo-600" />
          Run History
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Saved Talent Market Scout executions stored in SQLite. Select any run to inspect its
          workspace or executive brief.
        </p>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 text-slate-600 text-xs uppercase border-b border-slate-200">
            <tr>
              <th className="px-6 py-3">Role</th>
              <th className="px-6 py-3">Location</th>
              <th className="px-6 py-3">Date</th>
              <th className="px-6 py-3 text-right">Jobs Analyzed</th>
              <th className="px-6 py-3">Hiring Outlook</th>
              <th className="px-6 py-3">Status</th>
              <th className="px-6 py-3"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {runs.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-10 text-center text-slate-500">
                  No saved analysis runs found.
                </td>
              </tr>
            ) : (
              runs.map((run) => (
                <tr key={run.thread_id} className="hover:bg-slate-50">
                  <td className="px-6 py-4 font-semibold text-slate-900">{run.role}</td>
                  <td className="px-6 py-4 text-slate-700">{run.location}</td>
                  <td className="px-6 py-4 text-slate-500 text-xs">
                    {new Date(run.updated_at).toLocaleString()}
                  </td>
                  <td className="px-6 py-4 text-right font-mono text-slate-800">
                    {run.jobs_analyzed}
                  </td>
                  <td className="px-6 py-4">
                    {run.hiring_outlook ? (
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${
                          run.hiring_outlook === "Favourable"
                            ? "bg-emerald-50 text-emerald-700"
                            : run.hiring_outlook === "Competitive"
                            ? "bg-amber-50 text-amber-700"
                            : "bg-rose-50 text-rose-700"
                        }`}
                      >
                        {run.hiring_outlook}
                      </span>
                    ) : (
                      <span className="text-slate-400 text-xs">—</span>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700">
                      {run.status.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-right">
                    <button
                      onClick={() => onSelectRun(run)}
                      className="inline-flex items-center gap-1 text-indigo-600 hover:text-indigo-800 font-medium text-xs"
                    >
                      Open <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
