import type {
  AnalysisStatusResponse,
  HiringRequestInput,
  HistoryResponse,
  JobPosting,
  MarketBriefReport,
  SearchPlan,
} from "../types/market";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || detail;
    } catch {
      // keep default detail
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    requestJson<{
      status: string;
      llm_provider: string;
      llm_configured: boolean;
      adzuna_configured: boolean;
      demo_mode_default: boolean;
    }>("/api/health"),

  startAnalysis: (payload: HiringRequestInput) =>
    requestJson<{
      thread_id: string;
      status: string;
      current_node: string;
      demo_mode: boolean;
    }>("/api/analysis/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getStatus: (threadId: string) =>
    requestJson<AnalysisStatusResponse>(`/api/analysis/${encodeURIComponent(threadId)}/status`),

  resumeClarification: (threadId: string, answers: Record<string, string>, rawText?: string) =>
    requestJson<AnalysisStatusResponse>(`/api/analysis/${encodeURIComponent(threadId)}/resume`, {
      method: "POST",
      body: JSON.stringify({ answers, raw_text: rawText }),
    }),

  approvePlan: (threadId: string, approved: boolean, searchPlan?: SearchPlan) =>
    requestJson<AnalysisStatusResponse>(`/api/analysis/${encodeURIComponent(threadId)}/approve-plan`, {
      method: "POST",
      body: JSON.stringify({ approved, search_plan: searchPlan }),
    }),

  getReport: (threadId: string) =>
    requestJson<{ report: MarketBriefReport; markdown: string }>(
      `/api/analysis/${encodeURIComponent(threadId)}/report`
    ),

  getJobs: (threadId: string) =>
    requestJson<{ thread_id: string; count: number; jobs: JobPosting[] }>(
      `/api/analysis/${encodeURIComponent(threadId)}/jobs`
    ),

  getHistory: () => requestJson<HistoryResponse>("/api/analysis/history"),
};
