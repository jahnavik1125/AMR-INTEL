import React, { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, Play } from "lucide-react";
import { api } from "../services/api";
import type {
  DatasetProvenanceResponse,
  PipelineMetricsResponse,
  SparkSqlQueryResponse,
  SparkSqlViewInfo,
  SystemHealthResponse,
} from "../types/api";
import { InteractivePipelineMap } from "../components/architecture/InteractivePipelineMap";
import { AnimatedCounter } from "../components/common/AnimatedCounter";
import { GlassCard } from "../components/common/GlassCard";
import { ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { ServiceStatusBadge } from "../components/common/StatusBadge";
import { PageTransition } from "../components/layout/PageTransition";

type OpsSubTab = "health" | "spark_sql" | "manifest";

export const PipelineArchitecturePage: React.FC<{
  health: SystemHealthResponse | null;
}> = ({ health }) => {
  const [subTab, setSubTab] = useState<OpsSubTab>("health");
  const [metrics, setMetrics] = useState<PipelineMetricsResponse | null>(null);
  const [datasets, setDatasets] = useState<DatasetProvenanceResponse | null>(null);
  const [views, setViews] = useState<SparkSqlViewInfo[]>([]);
  const [selectedView, setSelectedView] = useState("gho_sdg3d2_window_trends");
  const [regionFilter, setRegionFilter] = useState("");
  const [sqlResult, setSqlResult] = useState<SparkSqlQueryResponse | null>(null);
  const [sqlLoading, setSqlLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, ds, vw] = await Promise.all([
        api.getPipelineMetrics(),
        api.getDatasets(),
        api.listSparkSqlViews(),
      ]);
      setMetrics(m);
      setDatasets(ds);
      setViews(vw);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load pipeline telemetry");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRunSql = async () => {
    setSqlLoading(true);
    try {
      setSqlResult(
        await api.runSparkSqlQuery({
          view_id: selectedView,
          who_region_code: regionFilter || undefined,
          limit: 10,
        })
      );
    } finally {
      setSqlLoading(false);
    }
  };

  useEffect(() => {
    if (!loading && subTab === "spark_sql" && !sqlResult) {
      handleRunSql();
    }
  }, [loading, subTab]);

  const stageEntries = useMemo(() => {
    if (!metrics?.available) return [];
    const entries = Object.entries(metrics.stages).map(([key, st]) => ({
      key,
      label: key.replace(/^\d+_/, "").replace(/_/g, " "),
      ms: Number(st.duration_ms ?? st.total_duration_ms ?? 0),
    }));
    const maxMs = Math.max(1, ...entries.map((e) => e.ms));
    return entries.map((e) => ({ ...e, pct: Math.max(6, (e.ms / maxMs) * 100) }));
  }, [metrics]);

  if (loading) return <LoadingSkeleton rows={3} heightClass="h-44" />;
  if (error) return <ErrorState message={error} onRetry={loadAll} />;

  return (
    <PageTransition>
      {/* Hero Element: Interactive State-Aware Animated Architecture Canvas */}
      <GlassCard className="p-5 sm:p-6" accentTop="cyan">
        <InteractivePipelineMap health={health} metrics={metrics} />
      </GlassCard>

      {/* Tabbed Operational Drawer */}
      <GlassCard className="p-5 space-y-5" accentTop="emerald" delay={0.05}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
          <div className="inline-flex rounded-xl border border-line bg-elevated/50 p-1">
            {(
              [
                { id: "health", label: "Service Health & Metrics" },
                { id: "spark_sql", label: "Spark SQL Explorer" },
                { id: "manifest", label: `WHO Manifest (${datasets?.total_datasets ?? 0})` },
              ] as const
            ).map((t) => {
              const active = subTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSubTab(t.id)}
                  className={`relative rounded-lg px-3 py-1.5 font-mono text-xs transition ${
                    active ? "text-slate-950 font-semibold" : "text-muted hover:text-ink"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="opsSubTabPill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-lg bg-accent shadow-sm"
                    />
                  )}
                  <span className="relative z-10">{t.label}</span>
                </button>
              );
            })}
          </div>

          {metrics?.available && (
            <span className="font-mono text-[11px] text-muted">
              Last pipeline run:{" "}
              <span className="font-semibold text-ink">
                <AnimatedCounter value={metrics.total_duration_ms ?? 0} suffix=" ms" />
              </span>
            </span>
          )}
        </div>

        {/* Sub-tab 1: Service Health & Visual Stage Timings */}
        {subTab === "health" && (
          <div className="space-y-5">
            {health && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {Object.values(health.services).map((svc, idx) => {
                  const displayNames: Record<string, string> = {
                    mongodb: "MongoDB",
                    cassandra: "Cassandra",
                    hdfs: "HDFS",
                    spark: "Spark",
                    gemini: "Gemini",
                  };
                  const topBar =
                    svc.status === "HEALTHY"
                      ? "bg-emerald-500/80"
                      : svc.status === "STARTING"
                      ? "bg-sky-500/75"
                      : svc.status === "LOCAL_FALLBACK"
                      ? "bg-amber-500/65"
                      : svc.status === "NOT_CONFIGURED"
                      ? "bg-slate-400/50"
                      : "bg-rose-500/75";
                  return (
                    <motion.div
                      key={svc.service}
                      initial={{ opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.25, delay: idx * 0.04 }}
                      className="relative overflow-hidden rounded-xl border border-line/80 bg-elevated/35 p-4 space-y-3"
                      title={svc.detail}
                    >
                      <div className={`absolute inset-x-0 top-0 h-[2px] ${topBar}`} />
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-display text-base font-semibold text-ink">
                          {displayNames[svc.service] ?? svc.service}
                        </span>
                        <span className="font-mono text-[11px] text-muted">
                          {svc.latency_ms ?? "—"} ms
                        </span>
                      </div>
                      <ServiceStatusBadge
                        status={svc.status}
                        size="md"
                        labelOverride={
                          svc.service === "gemini" && svc.ai_connection_status === "GEMINI_CONNECTED"
                            ? "CONNECTED"
                            : undefined
                        }
                      />
                    </motion.div>
                  );
                })}
              </div>
            )}

            {stageEntries.length > 0 && (
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
                {stageEntries.map((st, idx) => (
                  <motion.div
                    key={st.key}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.25, delay: idx * 0.04 }}
                    className="rounded-xl border border-line/70 bg-elevated/30 p-3 font-mono"
                  >
                    <div className="truncate text-[10px] uppercase text-muted" title={st.label}>
                      {st.label}
                    </div>
                    <div className="mt-1 text-base font-bold text-ink">
                      <AnimatedCounter value={st.ms} suffix=" ms" />
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surface">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${st.pct}%` }}
                        transition={{ duration: 0.65, delay: 0.1 + idx * 0.04, ease: [0.22, 1, 0.36, 1] }}
                        className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400"
                      />
                    </div>
                  </motion.div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Sub-tab 2: Spark SQL Explorer */}
        {subTab === "spark_sql" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={selectedView}
                onChange={(e) => setSelectedView(e.target.value)}
                className="rounded-xl border border-line bg-elevated/60 px-3 py-1.5 text-xs text-ink"
              >
                {views.map((v) => (
                  <option key={v.view_id} value={v.view_id}>
                    {v.title}
                  </option>
                ))}
              </select>

              <select
                value={regionFilter}
                onChange={(e) => setRegionFilter(e.target.value)}
                className="rounded-xl border border-line bg-elevated/60 px-3 py-1.5 text-xs text-ink"
              >
                <option value="">Global</option>
                {["AFR", "AMR", "EMR", "EUR", "SEAR", "WPR"].map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={handleRunSql}
                disabled={sqlLoading}
                className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:opacity-90 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {sqlLoading ? "Running..." : "Run"}
              </button>

              {sqlResult && (
                <span className="ml-auto font-mono text-[10px] text-muted">
                  {sqlResult.returned_rows}/{sqlResult.total_matching_rows.toLocaleString()} rows •{" "}
                  {sqlResult.execution_ms} ms
                </span>
              )}
            </div>

            {sqlResult && (
              <div className="overflow-x-auto rounded-xl border border-line">
                <table className="w-full text-left font-mono text-[11px]">
                  <thead className="border-b border-line bg-elevated/50 text-muted">
                    <tr>
                      {sqlResult.columns.slice(0, 7).map((col) => (
                        <th key={col} className="whitespace-nowrap px-3 py-2">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/60">
                    {sqlResult.rows.map((row, idx) => (
                      <tr key={idx} className="hover:bg-accent/5 transition-colors">
                        {sqlResult.columns.slice(0, 7).map((col) => (
                          <td key={col} className="whitespace-nowrap px-3 py-2 text-ink">
                            {row[col] === null || row[col] === undefined ? "—" : String(row[col])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Sub-tab 3: Verified WHO Dataset Manifest */}
        {subTab === "manifest" && datasets && (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-[11px]">
              <thead className="border-b border-line bg-elevated/40 text-[10px] uppercase text-muted">
                <tr>
                  <th className="px-3 py-2">Dataset</th>
                  <th className="px-3 py-2">Domain</th>
                  <th className="px-3 py-2 text-right">Rows</th>
                  <th className="px-3 py-2">WHO Date</th>
                  <th className="px-3 py-2">SHA-256</th>
                  <th className="px-3 py-2">Verified</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {datasets.datasets.map((d) => (
                  <tr key={d.dataset_id} className="hover:bg-accent/5 transition-colors">
                    <td className="px-3 py-2 font-semibold text-ink">{d.dataset_id}</td>
                    <td className="px-3 py-2 text-accent">{d.source_domain}</td>
                    <td className="px-3 py-2 text-right text-ink">{d.record_count.toLocaleString()}</td>
                    <td className="px-3 py-2 text-muted">{d.source_publication_date.slice(0, 10)}</td>
                    <td className="px-3 py-2 text-muted">{d.sha256.slice(0, 12)}…</td>
                    <td className="px-3 py-2 text-emerald-500">
                      <span className="inline-flex items-center gap-1">
                        <CheckCircle2 className="h-3.5 w-3.5" /> OK
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>
    </PageTransition>
  );
};
