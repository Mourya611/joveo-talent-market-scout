import React from "react";
import { Activity, BarChart3, Clock, Compass, PlusCircle } from "lucide-react";

export type AppView = "dashboard" | "new" | "workspace" | "report" | "history";

interface NavbarProps {
  currentView: AppView;
  onNavigate: (view: AppView) => void;
  activeThreadId: string | null;
  hasReport: boolean;
  backendHealthy: boolean | null;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentView,
  onNavigate,
  activeThreadId,
  hasReport,
  backendHealthy,
}) => {
  const navItems: { id: AppView; label: string; icon: React.ReactNode; disabled?: boolean }[] = [
    { id: "dashboard", label: "Dashboard", icon: <Compass className="w-4 h-4" /> },
    { id: "new", label: "New Request", icon: <PlusCircle className="w-4 h-4" /> },
    {
      id: "workspace",
      label: "Agent Workspace",
      icon: <Activity className="w-4 h-4" />,
      disabled: !activeThreadId,
    },
    {
      id: "report",
      label: "Market Report",
      icon: <BarChart3 className="w-4 h-4" />,
      disabled: !hasReport,
    },
    { id: "history", label: "Run History", icon: <Clock className="w-4 h-4" /> },
  ];

  return (
    <header className="bg-slate-900 text-white border-b border-slate-800 sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        <button
          onClick={() => onNavigate("dashboard")}
          className="flex items-center gap-3 text-left focus:outline-none"
        >
          <div className="w-9 h-9 rounded-lg bg-indigo-600 flex items-center justify-center font-bold text-white shadow-sm">
            J
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">
              Talent Market Scout
            </div>
            <div className="text-xs text-slate-400">LangGraph Intelligence Platform</div>
          </div>
        </button>

        <nav className="flex items-center gap-1 overflow-x-auto">
          {navItems.map((item) => {
            const active = currentView === item.id;
            return (
              <button
                key={item.id}
                disabled={item.disabled}
                onClick={() => onNavigate(item.id)}
                className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap ${
                  active
                    ? "bg-indigo-600 text-white"
                    : item.disabled
                    ? "text-slate-500 cursor-not-allowed"
                    : "text-slate-300 hover:text-white hover:bg-slate-800"
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="hidden md:flex items-center gap-2 text-xs">
          <span
            className={`w-2 h-2 rounded-full ${
              backendHealthy === true
                ? "bg-emerald-400"
                : backendHealthy === false
                ? "bg-rose-400"
                : "bg-amber-400"
            }`}
          />
          <span className="text-slate-300">
            {backendHealthy === true ? "API Connected" : backendHealthy === false ? "API Offline" : "Checking API"}
          </span>
        </div>
      </div>
    </header>
  );
};
