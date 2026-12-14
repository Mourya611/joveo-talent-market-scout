import React, { useCallback, useEffect, useState } from "react";
import { Navbar, type AppView } from "./components/Navbar";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { NewRequestPage } from "./pages/NewRequestPage";
import { ReportPage } from "./pages/ReportPage";
import { WorkspacePage } from "./pages/WorkspacePage";
import { api } from "./services/api";
import type {
  AnalysisStatusResponse,
  HiringRequestInput,
  HistoryResponse,
  HistoryRunItem,
  JobPosting,
  MarketBriefReport,
  SearchPlan,
} from "./types/market";

const STORAGE_THREAD_KEY = "joveo_active_thread_id";

export function App() {
  const [view, setView] = useState<AppView>("dashboard");
  const [backendHealthy, setBackendHealthy] = useState<boolean | null>(null);
  const [history, setHistory] = useState<HistoryResponse | null>(null);

  const [activeThreadId, setActiveThreadId] = useState<string | null>(() => {
    const params = new URLSearchParams(window.location.search);
    return params.get("thread_id") || localStorage.getItem(STORAGE_THREAD_KEY);
  });
  const [status, setStatus] = useState<AnalysisStatusResponse | null>(null);
  const [reportData, setReportData] = useState<{
    report: MarketBriefReport;
    markdown: string;
    jobs: JobPosting[];
  } | null>(null);

  const loadHistory = useCallback(async () => {
    try {
      const data = await api.getHistory();
      setHistory(data);
    } catch {
      // ignore on transient load
    }
  }, []);

  // Health & initial history fetch + restore paused thread on page refresh
  useEffect(() => {
    api
      .health()
      .then(() => setBackendHealthy(true))
      .catch(() => setBackendHealthy(false));
    loadHistory();

    if (activeThreadId) {
      api
        .getStatus(activeThreadId)
        .then(async (st) => {
          setStatus(st);
          if (st.status === "completed") {
            const [rep, jobsRes] = await Promise.all([
              api.getReport(activeThreadId),
              api.getJobs(activeThreadId),
            ]);
            setReportData({ report: rep.report, markdown: rep.markdown, jobs: jobsRes.jobs });
          } else {
            setView("workspace");
          }
        })
        .catch(() => {
          localStorage.removeItem(STORAGE_THREAD_KEY);
          setActiveThreadId(null);
        });
    }
  }, []);

  // Poll status while running
  useEffect(() => {
    if (!activeThreadId || !status || status.status !== "running") return;

    const timer = setInterval(async () => {
      try {
        const nextStatus = await api.getStatus(activeThreadId);
        setStatus(nextStatus);
        if (nextStatus.status === "completed") {
          const [rep, jobsRes] = await Promise.all([
            api.getReport(activeThreadId),
            api.getJobs(activeThreadId),
          ]);
          setReportData({ report: rep.report, markdown: rep.markdown, jobs: jobsRes.jobs });
          loadHistory();
        } else if (nextStatus.status !== "running") {
          loadHistory();
        }
      } catch {
        // continue polling
      }
    }, 900);

    return () => clearInterval(timer);
  }, [activeThreadId, status?.status, loadHistory]);

  const setThreadContext = (threadId: string) => {
    setActiveThreadId(threadId);
    localStorage.setItem(STORAGE_THREAD_KEY, threadId);
    const url = new URL(window.location.href);
    url.searchParams.set("thread_id", threadId);
    window.history.replaceState({}, "", url.toString());
  };

  const handleStartAnalysis = async (payload: HiringRequestInput) => {
    setReportData(null);
    const started = await api.startAnalysis(payload);
    setThreadContext(started.thread_id);
    const initialStatus = await api.getStatus(started.thread_id);
    setStatus(initialStatus);
    setView("workspace");
    loadHistory();
  };

  const handleSubmitClarification = async (answers: Record<string, string>) => {
    if (!activeThreadId) return;
    const updated = await api.resumeClarification(activeThreadId, answers);
    setStatus(updated);
  };

  const handleApprovePlan = async (approved: boolean, updatedPlan?: SearchPlan) => {
    if (!activeThreadId) return;
    const updated = await api.approvePlan(activeThreadId, approved, updatedPlan);
    setStatus(updated);
  };

  const handleSelectHistoryRun = async (run: HistoryRunItem) => {
    setThreadContext(run.thread_id);
    const st = await api.getStatus(run.thread_id);
    setStatus(st);
    if (st.status === "completed") {
      const [rep, jobsRes] = await Promise.all([
        api.getReport(run.thread_id),
        api.getJobs(run.thread_id),
      ]);
      setReportData({ report: rep.report, markdown: rep.markdown, jobs: jobsRes.jobs });
      setView("report");
    } else {
      setReportData(null);
      setView("workspace");
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar
        currentView={view}
        onNavigate={setView}
        activeThreadId={activeThreadId}
        hasReport={Boolean(reportData)}
        backendHealthy={backendHealthy}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {view === "dashboard" && (
          <DashboardPage
            history={history}
            onStartNew={() => setView("new")}
            onSelectRun={handleSelectHistoryRun}
          />
        )}

        {view === "new" && <NewRequestPage onSubmit={handleStartAnalysis} />}

        {view === "workspace" && status && (
          <WorkspacePage
            status={status}
            onSubmitClarification={handleSubmitClarification}
            onApprovePlan={handleApprovePlan}
            onViewReport={() => setView("report")}
          />
        )}

        {view === "report" && reportData && (
          <ReportPage
            report={reportData.report}
            markdown={reportData.markdown}
            jobs={reportData.jobs}
            onStartNew={() => setView("new")}
          />
        )}

        {view === "history" && (
          <HistoryPage history={history} onSelectRun={handleSelectHistoryRun} />
        )}
      </main>
    </div>
  );
}

export default App;
