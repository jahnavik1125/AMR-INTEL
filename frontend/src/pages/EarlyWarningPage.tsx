import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api } from "../services/api";
import type { AlertListResponse } from "../types/api";
import { AlertDetailModal } from "../components/alerts/AlertDetailModal";
import { AnimatedCounter } from "../components/common/AnimatedCounter";
import { GlassCard } from "../components/common/GlassCard";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { SeverityBadge, TriageBadge } from "../components/common/StatusBadge";
import { PageTransition } from "../components/layout/PageTransition";

const PAGE_SIZE = 15;

function riskBarColor(score: number): string {
  if (score >= 70) return "bg-rose-500";
  if (score >= 50) return "bg-amber-500";
  return "bg-sky-500";
}

export const EarlyWarningPage: React.FC = () => {
  const [severity, setSeverity] = useState("");
  const [triageStatus, setTriageStatus] = useState("");
  const [region, setRegion] = useState("");
  const [offset, setOffset] = useState(0);

  const [data, setData] = useState<AlertListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedAlertId, setSelectedAlertId] = useState<string | null>(null);

  const fetchAlerts = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(
        await api.listAlerts({
          severity: severity || undefined,
          triage_status: triageStatus || undefined,
          who_region_code: region || undefined,
          limit: PAGE_SIZE,
          offset,
        })
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch alerts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAlerts();
  }, [severity, triageStatus, region, offset]);

  const setFilter = (setter: (v: string) => void) => (val: string) => {
    setter(val);
    setOffset(0);
  };

  const critCount = data?.severity_counts.CRITICAL ?? 0;
  const highCount = data?.severity_counts.HIGH ?? 0;
  const elevCount = data?.severity_counts.ELEVATED ?? 0;
  const totalAlerts = critCount + highCount + elevCount;

  const severityChips = [
    { key: "", label: "All", count: totalAlerts },
    { key: "CRITICAL", label: "Critical", count: critCount },
    { key: "HIGH", label: "High", count: highCount },
    { key: "ELEVATED", label: "Elevated", count: elevCount },
  ];

  return (
    <PageTransition>
      {/* Visual Severity Proportion Strip + Inline Filters */}
      <GlassCard className="p-4 space-y-3.5" accentTop="rose">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex flex-wrap items-center gap-1 rounded-xl border border-line bg-elevated/50 p-1">
            {severityChips.map((chip) => {
              const active = severity === chip.key;
              return (
                <button
                  key={chip.key || "ALL"}
                  type="button"
                  onClick={() => setFilter(setSeverity)(chip.key)}
                  className={`relative inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-mono text-xs transition ${
                    active ? "text-slate-950 font-semibold" : "text-muted hover:text-ink"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="ewSeverityPill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-lg bg-accent shadow-sm"
                    />
                  )}
                  <span className="relative z-10">{chip.label}</span>
                  <span className={`relative z-10 ${active ? "opacity-85" : "opacity-70"}`}>
                    <AnimatedCounter value={chip.count} />
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <select
              aria-label="Filter by region"
              value={region}
              onChange={(e) => setFilter(setRegion)(e.target.value)}
              className="rounded-xl border border-line bg-surface px-3 py-1.5 text-xs text-ink transition focus:border-accent focus:outline-none"
            >
              <option value="">All Regions</option>
              {["AFR", "AMR", "EMR", "EUR", "SEAR", "WPR"].map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by triage status"
              value={triageStatus}
              onChange={(e) => setFilter(setTriageStatus)(e.target.value)}
              className="rounded-xl border border-line bg-surface px-3 py-1.5 text-xs text-ink transition focus:border-accent focus:outline-none"
            >
              <option value="">All Status</option>
              <option value="OPEN">OPEN</option>
              <option value="INVESTIGATING">INVESTIGATING</option>
              <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
              <option value="RESOLVED">RESOLVED</option>
            </select>
          </div>
        </div>

        {/* Proportional Severity Distribution Bar */}
        {totalAlerts > 0 && (
          <div className="space-y-1.5">
            <div className="flex h-2 w-full overflow-hidden rounded-full bg-elevated">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${(critCount / totalAlerts) * 100}%` }}
                transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
                className="h-full bg-rose-500"
                title={`Critical: ${critCount}`}
              />
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${(highCount / totalAlerts) * 100}%` }}
                transition={{ duration: 0.65, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
                className="h-full bg-amber-500"
                title={`High: ${highCount}`}
              />
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${(elevCount / totalAlerts) * 100}%` }}
                transition={{ duration: 0.65, delay: 0.16, ease: [0.22, 1, 0.36, 1] }}
                className="h-full bg-sky-500"
                title={`Elevated: ${elevCount}`}
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-muted">
              <div className="flex items-center gap-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-rose-500" />
                  Critical {((critCount / totalAlerts) * 100).toFixed(0)}%
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-amber-500" />
                  High {((highCount / totalAlerts) * 100).toFixed(0)}%
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-sky-500" />
                  Elevated {((elevCount / totalAlerts) * 100).toFixed(0)}%
                </span>
              </div>
              <span>Composite AMR Risk Index (0–100)</span>
            </div>
          </div>
        )}
      </GlassCard>

      {error && <ErrorState message={error} onRetry={fetchAlerts} />}
      {loading && <LoadingSkeleton rows={5} heightClass="h-14" />}

      {!loading && data && (
        <GlassCard className="overflow-hidden" delay={0.05}>
          {data.alerts.length === 0 ? (
            <div className="p-6">
              <EmptyState title="No Alerts Matched" description="Adjust filters to view signals." />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-line bg-elevated/45 font-mono text-[10px] uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Country</th>
                    <th className="px-4 py-3">Pathogen / Drug</th>
                    <th className="px-4 py-3 text-right">Rate</th>
                    <th className="px-4 py-3 text-right">Z-Score</th>
                    <th className="px-4 py-3 text-right">Risk Index</th>
                    <th className="px-4 py-3 text-right">Triage</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {data.alerts.map((a, idx) => (
                    <motion.tr
                      key={a.alert_id}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.22, delay: Math.min(idx * 0.02, 0.25) }}
                      onClick={() => setSelectedAlertId(a.alert_id)}
                      className="group cursor-pointer transition-colors hover:bg-accent/5"
                    >
                      <td className="px-4 py-3">
                        <SeverityBadge severity={a.severity} />
                      </td>
                      <td className="px-4 py-3">
                        <span className="font-semibold text-ink group-hover:text-accent transition-colors">
                          {a.country_name}
                        </span>{" "}
                        <span className="font-mono text-[10px] text-muted">{a.who_region_code}</span>
                      </td>
                      <td className="px-4 py-3">
                        <span className="text-ink">{a.pathogen}</span>{" "}
                        <span className="text-muted">• {a.antibiotic}</span>
                      </td>
                      <td className="px-4 py-3 text-right font-mono font-semibold text-ink">
                        {a.latest_resistance_pct.toFixed(1)}%
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-muted">
                        {a.anomaly_z_score !== null ? a.anomaly_z_score.toFixed(2) : "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center justify-end gap-2">
                          <div className="hidden h-1.5 w-14 overflow-hidden rounded-full bg-elevated sm:block">
                            <div
                              className={`h-full rounded-full ${riskBarColor(a.amr_risk_index)}`}
                              style={{ width: `${Math.min(100, a.amr_risk_index)}%` }}
                            />
                          </div>
                          <span className="font-mono text-sm font-bold text-ink">
                            {a.amr_risk_index.toFixed(1)}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <TriageBadge status={a.triage_status} />
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center justify-between border-t border-line px-4 py-3 font-mono text-[11px] text-muted">
            <span>
              {data.alerts.length === 0 ? 0 : offset + 1}–
              {Math.min(offset + PAGE_SIZE, data.total_matching)} of {data.total_matching} • Click row for dossier
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-elevated px-2.5 py-1 text-ink transition hover:border-accent/50 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= data.total_matching}
                onClick={() => setOffset((o) => o + PAGE_SIZE)}
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-elevated px-2.5 py-1 text-ink transition hover:border-accent/50 disabled:opacity-40"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </GlassCard>
      )}

      {selectedAlertId && (
        <AlertDetailModal
          alertId={selectedAlertId}
          onClose={() => setSelectedAlertId(null)}
          onStatusUpdated={fetchAlerts}
        />
      )}
    </PageTransition>
  );
};
