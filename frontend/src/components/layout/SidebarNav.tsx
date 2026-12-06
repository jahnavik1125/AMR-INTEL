import React from "react";
import { motion } from "framer-motion";
import {
  Activity,
  AlertOctagon,
  ArrowLeft,
  Cpu,
  Globe2,
  Microscope,
  Sparkles,
} from "lucide-react";
import type { SystemHealthResponse } from "../../types/api";

export type NavTab = "overview" | "surveillance" | "alerts" | "pipeline" | "ai";

const NAV_ITEMS: Array<{
  id: NavTab;
  label: string;
  icon: React.ReactNode;
}> = [
  { id: "overview", label: "Overview", icon: <Globe2 className="h-4 w-4" /> },
  { id: "surveillance", label: "Surveillance", icon: <Microscope className="h-4 w-4" /> },
  { id: "alerts", label: "Early Warnings", icon: <AlertOctagon className="h-4 w-4" /> },
  { id: "pipeline", label: "Architecture", icon: <Cpu className="h-4 w-4" /> },
  { id: "ai", label: "AI Copilot", icon: <Sparkles className="h-4 w-4" /> },
];

export const SidebarNav: React.FC<{
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  onBackHome: () => void;
  health: SystemHealthResponse | null;
}> = ({ activeTab, onSelectTab, onBackHome, health }) => {
  const isAllLive = health?.overall_status === "HEALTHY";

  return (
    <aside className="flex w-full flex-col border-b border-line bg-surface/85 backdrop-blur-xl lg:sticky lg:top-0 lg:h-screen lg:w-56 lg:shrink-0 lg:border-b-0 lg:border-r">
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-4">
        <button
          type="button"
          onClick={onBackHome}
          title="Return to AMR-INTEL Home"
          className="group flex items-center gap-2.5 text-left transition hover:opacity-90"
        >
          <div className="relative flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-400/25 to-emerald-400/20 text-accent ring-1 ring-accent/30 shadow-glow">
            <Activity className="h-4 w-4" />
          </div>
          <div>
            <span className="block font-display text-sm font-bold tracking-tight text-ink group-hover:text-accent transition-colors">
              AMR-INTEL
            </span>
            <span className="block font-mono text-[9px] uppercase tracking-widest text-accent/80">
              Clinical Intel
            </span>
          </div>
        </button>

        {/* Compact Mobile Back to Home button */}
        <button
          type="button"
          onClick={onBackHome}
          className="inline-flex items-center gap-1 rounded-lg border border-line bg-elevated/50 px-2.5 py-1 font-mono text-[10px] text-muted transition hover:border-accent/40 hover:text-ink lg:hidden"
        >
          <ArrowLeft className="h-3 w-3" />
          Home
        </button>
      </div>

      <nav
        aria-label="Primary navigation"
        className="flex gap-1 overflow-x-auto px-2.5 py-2.5 lg:flex-1 lg:flex-col lg:gap-1 lg:overflow-visible lg:p-3"
      >
        {NAV_ITEMS.map((item) => {
          const isActive = item.id === activeTab;
          return (
            <motion.button
              key={item.id}
              type="button"
              whileHover={{ x: 2 }}
              whileTap={{ scale: 0.98 }}
              onClick={() => onSelectTab(item.id)}
              className={`relative flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium transition-colors ${
                isActive ? "text-accent" : "text-muted hover:text-ink"
              }`}
            >
              {isActive && (
                <motion.span
                  layoutId="sidebarActivePill"
                  transition={{ type: "spring", stiffness: 380, damping: 32 }}
                  className="absolute inset-0 -z-10 rounded-xl border border-accent/35 bg-accent/12 shadow-glow"
                />
              )}
              {item.icon}
              <span className="font-display">{item.label}</span>
            </motion.button>
          );
        })}
      </nav>

      {/* Desktop Subtle Back to Home + Honest Cluster Summary Footer */}
      <div className="hidden border-t border-line p-3 space-y-2 lg:block">
        <button
          type="button"
          onClick={onBackHome}
          className="flex w-full items-center gap-2 rounded-xl border border-transparent px-3 py-2 font-mono text-[11px] text-muted transition hover:border-line hover:bg-elevated/45 hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Home</span>
        </button>

        {health && (
          <motion.button
            type="button"
            whileHover={{ scale: 1.01 }}
            whileTap={{ scale: 0.99 }}
            onClick={() => onSelectTab("pipeline")}
            className="flex w-full items-center justify-between rounded-xl border border-line bg-elevated/45 px-3 py-2 text-left transition hover:border-accent/40"
          >
            <div className="flex items-center gap-2">
              <span
                className={`h-2 w-2 rounded-full ${
                  isAllLive ? "bg-emerald-500 animate-pulse" : "bg-amber-500"
                }`}
              />
              <span className="font-mono text-[10px] font-medium text-ink">
                {isAllLive ? "LIVE CLUSTER" : "LOCAL FALLBACK"}
              </span>
            </div>
            <span className="font-mono text-[10px] text-muted">
              {health.live_services_count}/{health.total_services_count}
            </span>
          </motion.button>
        )}
      </div>
    </aside>
  );
};
