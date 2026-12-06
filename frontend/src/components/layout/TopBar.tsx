import React, { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ChevronDown,
  Cpu,
  Database,
  HardDrive,
  Moon,
  RefreshCw,
  Server,
  Sparkles,
  Sun,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import type { ServiceHealthItem, SystemHealthResponse } from "../../types/api";
import { ServiceStatusBadge } from "../common/StatusBadge";

const SERVICE_META: Record<
  string,
  { label: string; role: string; icon: React.ReactNode }
> = {
  mongodb: {
    label: "MongoDB",
    role: "Document Catalogs & Triage",
    icon: <Database className="h-4 w-4 text-emerald-400" />,
  },
  cassandra: {
    label: "Cassandra",
    role: "Wide-Column Time-Series",
    icon: <Server className="h-4 w-4 text-sky-400" />,
  },
  hdfs: {
    label: "HDFS",
    role: "WHO Data Lake Storage",
    icon: <HardDrive className="h-4 w-4 text-cyan-400" />,
  },
  spark: {
    label: "Spark",
    role: "Distributed SQL & Analytics",
    icon: <Cpu className="h-4 w-4 text-amber-400" />,
  },
  gemini: {
    label: "Gemini",
    role: "Grounded AI Intelligence",
    icon: <Sparkles className="h-4 w-4 text-accent" />,
  },
};

function geminiDisplayLabel(svc: ServiceHealthItem): string | undefined {
  if (svc.service !== "gemini") return undefined;
  switch (svc.ai_connection_status) {
    case "GEMINI_CONNECTED":
      return "CONNECTED";
    case "GEMINI_NOT_CONFIGURED":
      return "NOT CONFIGURED";
    case "GEMINI_AUTH_FAILED":
      return "AUTH ERROR";
    case "GEMINI_API_ERROR":
      return "CONNECTION ERROR";
    case "LOCAL_FALLBACK":
      return "LOCAL FALLBACK";
    default:
      return undefined;
  }
}

export const TopBar: React.FC<{
  title: string;
  health: SystemHealthResponse | null;
  onRefreshHealth: () => void;
  onOpenCopilot: () => void;
}> = ({ title, health, onRefreshHealth, onOpenCopilot }) => {
  const { theme, toggleTheme } = useTheme();
  const [showHealthPopover, setShowHealthPopover] = useState(false);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!showHealthPopover) return;
    const onPointerDown = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setShowHealthPopover(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setShowHealthPopover(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [showHealthPopover]);

  const orderedServices = health
    ? ["mongodb", "cassandra", "hdfs", "spark", "gemini"]
        .map((k) => health.services[k])
        .filter((v): v is ServiceHealthItem => Boolean(v))
    : [];

  const isAllLive = health?.overall_status === "HEALTHY";
  const hasAnyLive = (health?.live_services_count ?? 0) > 0;

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-2 border-b border-line bg-surface/85 px-4 backdrop-blur-xl sm:gap-3 sm:px-6">
      <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
        <h1 className="truncate font-display text-sm font-semibold tracking-tight text-ink sm:text-base">
          {title}
        </h1>

        {health && (
          <div ref={popoverRef} className="relative flex items-center">
            <button
              type="button"
              onClick={() => setShowHealthPopover((v) => !v)}
              aria-expanded={showHealthPopover}
              aria-haspopup="dialog"
              aria-label="Toggle Live Service Probes panel"
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 font-mono text-[11px] font-semibold transition sm:text-xs ${
                showHealthPopover
                  ? "border-accent/60 bg-accent/10 text-ink shadow-glow"
                  : "border-line bg-elevated/65 text-ink hover:border-accent/45"
              }`}
              title="Inspect live service probes"
            >
              <span
                className={`h-2 w-2 shrink-0 rounded-full ${
                  isAllLive
                    ? "bg-emerald-400 animate-pulse"
                    : hasAnyLive
                    ? "bg-cyan-400 animate-pulse"
                    : "bg-amber-400"
                }`}
              />
              <span className="hidden sm:inline">{health.overall_status}</span>
              <span className="sm:hidden">
                {health.live_services_count}/{health.total_services_count} LIVE
              </span>
              <ChevronDown
                className={`h-3.5 w-3.5 text-muted transition-transform duration-200 ${
                  showHealthPopover ? "rotate-180 text-accent" : ""
                }`}
              />
            </button>

            <AnimatePresence>
              {showHealthPopover && (
                <motion.div
                  role="dialog"
                  aria-label="Live Service Probes"
                  initial={{ opacity: 0, y: 8, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: 6, scale: 0.98 }}
                  transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                  className="fixed left-3 right-3 top-16 z-50 mx-auto max-w-[440px] overflow-hidden rounded-2xl border border-line/90 bg-surface/95 shadow-[0_24px_64px_-16px_rgba(2,6,23,0.78)] backdrop-blur-2xl sm:absolute sm:left-0 sm:right-auto sm:top-11 sm:mx-0 sm:w-[432px]"
                >
                  {/* Top Specular Accent Edge */}
                  <div
                    aria-hidden="true"
                    className="h-[2px] w-full bg-gradient-to-r from-cyan-400/80 via-sky-400/50 to-emerald-400/70"
                  />

                  {/* Prominent Header */}
                  <div className="flex items-center justify-between gap-3 border-b border-line/80 bg-elevated/40 px-4 py-3.5 sm:px-5">
                    <div className="flex items-center gap-2">
                      <Activity className="h-4 w-4 text-accent" />
                      <span className="font-mono text-xs font-bold uppercase tracking-[0.14em] text-ink sm:text-[13px]">
                        LIVE SERVICE PROBES
                      </span>
                    </div>

                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-xs font-bold tracking-wide sm:text-[13px] ${
                        isAllLive
                          ? "border-emerald-500/45 bg-emerald-500/15 text-emerald-500 dark:text-emerald-300"
                          : hasAnyLive
                          ? "border-cyan-500/45 bg-cyan-500/15 text-cyan-600 dark:text-cyan-300"
                          : "border-amber-500/45 bg-amber-500/15 text-amber-700 dark:text-amber-300"
                      }`}
                    >
                      <span
                        className={`h-2 w-2 rounded-full ${
                          isAllLive
                            ? "bg-emerald-400 animate-pulse"
                            : hasAnyLive
                            ? "bg-cyan-400 animate-pulse"
                            : "bg-amber-400"
                        }`}
                      />
                      {health.live_services_count}/{health.total_services_count} LIVE
                    </span>
                  </div>

                  {/* Service Rows — High-Readability Hierarchy */}
                  <div className="divide-y divide-line/60 px-3 py-1.5 sm:px-4">
                    {orderedServices.map((svc) => {
                      const meta = SERVICE_META[svc.service] ?? {
                        label: svc.service,
                        role: "Service",
                        icon: <Server className="h-4 w-4 text-muted" />,
                      };
                      const override = geminiDisplayLabel(svc);
                      return (
                        <div
                          key={svc.service}
                          title={svc.detail}
                          className="flex items-center justify-between gap-3 rounded-xl px-2 py-3 transition-colors hover:bg-elevated/45 sm:gap-4"
                        >
                          <div className="flex min-w-0 items-center gap-3">
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-line/80 bg-elevated/60">
                              {meta.icon}
                            </div>
                            <div className="min-w-0">
                              <div className="truncate font-display text-[15px] font-semibold leading-tight text-ink sm:text-[18px]">
                                {meta.label}
                              </div>
                              <div className="mt-0.5 truncate font-mono text-[11px] text-muted">
                                {svc.service === "gemini" && svc.endpoint
                                  ? svc.endpoint.replace("google-genai/", "")
                                  : meta.role}
                                {svc.latency_ms !== null && svc.live_connected
                                  ? ` • ${svc.latency_ms} ms`
                                  : ""}
                              </div>
                            </div>
                          </div>

                          <ServiceStatusBadge
                            status={svc.status}
                            size="lg"
                            labelOverride={override}
                          />
                        </div>
                      );
                    })}
                  </div>

                  {/* Compact Honest Footer */}
                  <div className="flex items-center justify-between gap-2 border-t border-line/80 bg-elevated/30 px-4 py-2.5 font-mono text-[11px] text-muted sm:px-5">
                    <span className="truncate">
                      Mode: <strong className="text-ink">{health.execution_mode}</strong> •
                      Storage: <strong className="text-ink">{health.storage_mode}</strong>
                    </span>
                    <button
                      type="button"
                      onClick={onRefreshHealth}
                      className="inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-0.5 text-accent transition hover:bg-accent/10"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Re-probe
                    </button>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <motion.button
          type="button"
          whileHover={{ rotate: 90 }}
          whileTap={{ scale: 0.92 }}
          onClick={onRefreshHealth}
          aria-label="Refresh service health"
          title="Re-probe services"
          className="rounded-lg border border-line bg-elevated/55 p-2 text-muted transition hover:border-accent/45 hover:text-ink"
        >
          <RefreshCw className="h-3.5 w-3.5" />
        </motion.button>

        <motion.button
          type="button"
          whileHover={{ scale: 1.03 }}
          whileTap={{ scale: 0.96 }}
          onClick={toggleTheme}
          aria-label={`Switch to ${
            theme === "dark" ? "Light Clinical Mode" : "Dark Clinical Command Center"
          }`}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-elevated/55 px-2.5 py-1.5 text-xs font-medium text-ink transition hover:border-accent/45"
        >
          {theme === "dark" ? (
            <>
              <Sun className="h-3.5 w-3.5 text-amber-400" />
              <span className="hidden sm:inline">Light</span>
            </>
          ) : (
            <>
              <Moon className="h-3.5 w-3.5 text-sky-600" />
              <span className="hidden sm:inline">Dark</span>
            </>
          )}
        </motion.button>

        <motion.button
          type="button"
          whileHover={{ scale: 1.03 }}
          whileTap={{ scale: 0.96 }}
          onClick={onOpenCopilot}
          className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-400 to-emerald-400 px-3 py-1.5 text-xs font-semibold text-slate-950 shadow-glow transition hover:brightness-105"
        >
          <Sparkles className="h-3.5 w-3.5" />
          <span>Copilot</span>
        </motion.button>
      </div>
    </header>
  );
};
