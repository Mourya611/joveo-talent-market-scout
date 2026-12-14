import React, { useState } from "react";
import { Loader2, Play, Sparkles } from "lucide-react";
import type { HiringRequestInput } from "../types/market";

interface NewRequestPageProps {
  onSubmit: (payload: HiringRequestInput) => Promise<void>;
}

const PRESETS = [
  { label: "Data Analyst, Bangalore (Clear)", role: "Data Analyst", location: "Bangalore", seniority: "Mid-level", work_mode: "Hybrid", currency: "INR" },
  { label: "Engineer, Texas (Ambiguous HITL)", role: "Engineer", location: "Texas", seniority: "", work_mode: "", currency: "USD" },
  { label: "Python Developer, Hyderabad", role: "Python Developer", location: "Hyderabad", seniority: "Mid-level", work_mode: "", currency: "INR" },
  { label: "Senior AI Engineer, Bengaluru", role: "Senior AI Engineer", location: "Bengaluru", seniority: "Senior", work_mode: "", currency: "INR" },
];

export const NewRequestPage: React.FC<NewRequestPageProps> = ({ onSubmit }) => {
  const [role, setRole] = useState("Data Analyst");
  const [location, setLocation] = useState("Bangalore");
  const [seniority, setSeniority] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [employmentType, setEmploymentType] = useState("Full-time");
  const [currency, setCurrency] = useState("");
  const [additional, setAdditional] = useState("");
  const [requirePlanApproval, setRequirePlanApproval] = useState(true);
  const [useDemoData, setUseDemoData] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const applyPreset = (p: (typeof PRESETS)[number]) => {
    setRole(p.role);
    setLocation(p.location);
    setSeniority(p.seniority);
    setWorkMode(p.work_mode);
    setCurrency(p.currency);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!role.trim() || !location.trim()) {
      setError("Job role and location are required.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await onSubmit({
        role: role.trim(),
        location: location.trim(),
        seniority: seniority || undefined,
        work_mode: workMode || undefined,
        employment_type: employmentType || undefined,
        currency: currency || undefined,
        additional_requirements: additional.trim() || undefined,
        auto_approve_plan: !requirePlanApproval,
        use_demo_data: useDemoData,
      });
    } catch (err: any) {
      setError(err?.message || "Failed to start analysis.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">New Hiring Request</h1>
        <p className="text-sm text-slate-600 mt-1">
          Submit a client hiring request. Ambiguous inputs automatically trigger a LangGraph
          human-in-the-loop clarification pause.
        </p>
      </div>

      {/* Quick Presets */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
        <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3 flex items-center gap-1.5">
          <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
          Quick Sample Presets
        </div>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              onClick={() => applyPreset(p)}
              className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-700 border border-slate-200 transition-colors"
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-5">
        {error && (
          <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Job Role <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              placeholder="e.g., Data Analyst or Engineer"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
              required
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Location <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="e.g., Bangalore or Texas"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
              required
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Seniority</label>
            <select
              value={seniority}
              onChange={(e) => setSeniority(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 outline-none"
            >
              <option value="">Any / Let agent infer</option>
              <option value="Junior">Junior / Entry-level</option>
              <option value="Mid-level">Mid-level</option>
              <option value="Senior">Senior</option>
              <option value="Lead">Lead / Staff</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Work Mode</label>
            <select
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 outline-none"
            >
              <option value="">Any</option>
              <option value="On-site">On-site</option>
              <option value="Hybrid">Hybrid</option>
              <option value="Remote">Remote</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Employment Type</label>
            <select
              value={employmentType}
              onChange={(e) => setEmploymentType(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 outline-none"
            >
              <option value="Full-time">Full-time</option>
              <option value="Contract">Contract</option>
              <option value="Part-time">Part-time</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Currency</label>
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 outline-none"
            >
              <option value="">Auto-detect by location</option>
              <option value="INR">INR</option>
              <option value="USD">USD</option>
              <option value="GBP">GBP</option>
              <option value="EUR">EUR</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Additional Hiring Requirements
          </label>
          <textarea
            rows={3}
            value={additional}
            onChange={(e) => setAdditional(e.target.value)}
            placeholder="Optional context: domain (FinTech, SaaS), must-have stack, urgency..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
          />
        </div>

        <div className="pt-2 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={requirePlanApproval}
                onChange={(e) => setRequirePlanApproval(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Pause for Search Plan Approval before fetching (HITL #2)
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-500 cursor-pointer">
              <input
                type="checkbox"
                checked={useDemoData}
                onChange={(e) => setUseDemoData(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Use labelled synthetic demo mode instead of live Adzuna API
            </label>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-semibold text-sm shadow-sm transition-colors"
          >
            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            Start Analysis
          </button>
        </div>
      </form>
    </div>
  );
};
