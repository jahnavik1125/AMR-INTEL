import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Loader2, Sparkles, X } from "lucide-react";
import { api } from "../services/api";
import type {
  AnomaliesResponse,
  ComparisonResponse,
  GroundedAiResponse,
  HeatmapResponse,
  SourceDomain,
  TrendsResponse,
} from "../types/api";
import { AlertDetailModal } from "../components/alerts/AlertDetailModal";
import { AnomalyScatterPlot } from "../components/charts/AnomalyScatterPlot";
import { ResistanceHeatmap } from "../components/charts/ResistanceHeatmap";
import { ResistanceTrendChart } from "../components/charts/ResistanceTrendChart";
import { GlassCard } from "../components/common/GlassCard";
import { MarkdownRenderer } from "../components/common/MarkdownRenderer";
import { ProvenanceBanner } from "../components/common/ProvenanceBanner";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { AiConnectionStatusBadge } from "../components/common/StatusBadge";
import { PageTransition } from "../components/layout/PageTransition";

const WHO_REGIONS = ["", "AFR", "AMR", "EMR", "EUR", "SEAR", "WPR"];
const GASP_ANTIBIOTICS = [
  "Ciprofloxacin",
  "Azithromycin",
  "Ceftriaxone",
  "Cefixime",
  "Extended-spectrum cephalosporins",
];

export const SurveillanceLabPage: React.FC = () => {
  const [domain, setDomain] = useState<SourceDomain>("WHO_GHO_GASP_PAIRED");
  const [indicatorCode, setIndicatorCode] = useState("AMR_INFECT_ECOLI");
  const [antibiotic, setAntibiotic] = useState("Ciprofloxacin");
  const [region, setRegion] = useState("");

  const [trends, setTrends] = useState<TrendsResponse | null>(null);
  const [heatmap, setHeatmap] = useState<HeatmapResponse | null>(null);
  const [comparison, setComparison] = useState<ComparisonResponse | null>(null);
  const [anomalies, setAnomalies] = useState<AnomaliesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [trendAi, setTrendAi] = useState<GroundedAiResponse | null>(null);
  const [trendAiLoading, setTrendAiLoading] = useState(false);
  const [activeAlertId, setActiveAlertId] = useState<string | null>(null);

  const loadAnalytics = async () => {
    setLoading(true);
    setError(null);
    setTrendAi(null);
    try {
      const [tr, hm, cmp, anom] = await Promise.all([
        api.getTrends({
          source_domain: domain,
          indicator_code: domain === "WHO_GHO_INDICATOR" ? indicatorCode : undefined,
          antibiotic: domain === "WHO_GHO_GASP_PAIRED" ? antibiotic : undefined,
          who_region_code: region || undefined,
        }),
        api.getHeatmap({
          source_domain: domain,
          indicator_code: domain === "WHO_GHO_INDICATOR" ? indicatorCode : undefined,
        }),
        api.getComparisons({
          source_domain: domain,
          group_by: domain === "WHO_GHO_GASP_PAIRED" ? "antibiotic" : "region",
          indicator_code: indicatorCode,
          who_region_code: region || undefined,
        }),
        api.getAnomalies({
          source_domain: domain,
          who_region_code: region || undefined,
          limit: 120,
        }),
      ]);
      setTrends(tr);
      setHeatmap(hm);
      setComparison(cmp);
      setAnomalies(anom);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load surveillance analytics");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics();
  }, [domain, indicatorCode, antibiotic, region]);

  const handleExplainTrend = async () => {
    if (domain === "WHO_GLASS_LAB_SURVEILLANCE") return;
    setTrendAiLoading(true);
    try {
      setTrendAi(
        await api.explainTrend({
          source_domain: domain,
          indicator_code: domain === "WHO_GHO_INDICATOR" ? indicatorCode : undefined,
          antibiotic: domain === "WHO_GHO_GASP_PAIRED" ? antibiotic : undefined,
          who_region_code: region || undefined,
        })
      );
    } finally {
      setTrendAiLoading(false);
    }
  };

  return (
    <PageTransition>
      {/* Compact Spring-Animated Filter Toolbar */}
      <div className="clinical-card flex flex-wrap items-center justify-between gap-2.5 rounded-2xl px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-line bg-elevated/60 p-0.5">
            {(
              [
                { id: "WHO_GHO_GASP_PAIRED", label: "WHO-GASP" },
                { id: "WHO_GHO_INDICATOR", label: "SDG 3.d.2" },
              ] as const
            ).map((opt) => {
              const active = domain === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setDomain(opt.id)}
                  className={`relative rounded-lg px-3 py-1 font-mono text-[11px] transition ${
                    active ? "text-slate-950 font-semibold" : "text-muted hover:text-ink"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="labDomainPill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 -z-10 rounded-lg bg-gradient-to-r from-cyan-400 to-emerald-400"
                    />
                  )}
                  {opt.label}
                </button>
              );
            })}
          </div>

          {domain === "WHO_GHO_INDICATOR" ? (
            <select
              aria-label="SDG 3.d.2 indicator"
              value={indicatorCode}
              onChange={(e) => setIndicatorCode(e.target.value)}
              className="rounded-xl border border-line bg-elevated/60 px-3 py-1.5 text-xs text-ink"
            >
              <option value="AMR_INFECT_ECOLI">E. coli 3GCR</option>
              <option value="AMR_INFECT_MRSA">MRSA (BSI)</option>
            </select>
          ) : (
            <select
              aria-label="WHO-GASP antibiotic"
              value={antibiotic}
              onChange={(e) => setAntibiotic(e.target.value)}
              className="rounded-xl border border-line bg-elevated/60 px-3 py-1.5 text-xs text-ink"
            >
              {GASP_ANTIBIOTICS.map((ab) => (
                <option key={ab} value={ab}>
                  {ab}
                </option>
              ))}
            </select>
          )}

          <select
            aria-label="WHO region"
            value={region}
            onChange={(e) => setRegion(e.target.value)}
            className="rounded-xl border border-line bg-elevated/60 px-3 py-1.5 text-xs text-ink"
          >
            {WHO_REGIONS.map((r) => (
              <option key={r || "ALL"} value={r}>
                {r || "Global"}
              </option>
            ))}
          </select>
        </div>

        <motion.button
          type="button"
          whileHover={{ scale: 1.03 }}
          whileTap={{ scale: 0.96 }}
          onClick={handleExplainTrend}
          disabled={trendAiLoading || loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-accent/40 bg-accent/15 px-3 py-1.5 text-xs font-semibold text-accent transition hover:bg-accent/25 disabled:opacity-50"
        >
          {trendAiLoading ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Sparkles className="h-3.5 w-3.5" />
          )}
          AI Explain
        </motion.button>
      </div>

      {error && <ErrorState message={error} onRetry={loadAnalytics} />}
      {loading && <LoadingSkeleton rows={3} heightClass="h-60" />}

      {!loading && trends && (
        <>
          <AnimatePresence>
            {trendAi && (
              <GlassCard accentTop="cyan" className="border-accent/40 bg-accent/5 p-5 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <AiConnectionStatusBadge status={trendAi.ai_connection_status} compact />
                    <span className="font-mono text-[10px] text-muted">{trendAi.model_used}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setTrendAi(null)}
                    aria-label="Dismiss AI explanation"
                    className="rounded-lg p-1 text-muted hover:text-ink"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <MarkdownRenderer content={trendAi.content_markdown} />
              </GlassCard>
            )}
          </AnimatePresence>

          {/* Hero Visual #1: Full-Width Animated Resistance Heatmap */}
          {heatmap && (
            <GlassCard accentTop="cyan" className="p-5 space-y-3" delay={0.04}>
              <div className="flex items-center justify-between">
                <h2 className="font-display text-base font-semibold text-ink">
                  Resistance Matrix ({heatmap.row_dimension} × {heatmap.col_dimension})
                </h2>
                <span className="font-mono text-[10px] text-muted">Hover cell for CI / count</span>
              </div>
              <ResistanceHeatmap data={heatmap} />
            </GlassCard>
          )}

          {/* Hero Visual #2 & #3: Large Trend Chart + Anomaly Radar */}
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <GlassCard accentTop="emerald" className="p-5" delay={0.08}>
              {trends.global_yearly_summary.length > 0 ? (
                <ResistanceTrendChart
                  yearlySummary={trends.global_yearly_summary}
                  hasDenominator={trends.provenance.has_isolate_denominator}
                  title={`Multi-Year Trend (${trends.total_points.toLocaleString()} pts)`}
                  heightClass="h-[340px]"
                />
              ) : (
                <EmptyState
                  title="No Trend Points"
                  description="Widen the region filter to view verified observations."
                />
              )}
            </GlassCard>

            {anomalies && (
              <GlassCard accentTop="rose" className="p-5 space-y-3" delay={0.12}>
                <div className="flex items-center justify-between">
                  <h2 className="font-display text-sm font-semibold text-ink">
                    Anomaly Radar (Velocity vs. Z-Score)
                  </h2>
                  <span className="font-mono text-[10px] text-muted">
                    {anomalies.returned_count} strata • Click dot
                  </span>
                </div>
                <AnomalyScatterPlot
                  anomalies={anomalies.anomalies}
                  onSelect={(rec) => setActiveAlertId(rec.alert_id)}
                />
              </GlassCard>
            )}
          </div>

          {/* Animated Comparison Strip */}
          {comparison && comparison.items.length > 0 && (
            <GlassCard className="p-5 space-y-3" delay={0.14}>
              <div className="flex items-center justify-between">
                <h3 className="font-display text-sm font-semibold text-ink">
                  {domain === "WHO_GHO_GASP_PAIRED" ? "Antibiotic Burden" : "Regional Burden"}
                </h3>
                <span className="font-mono text-[10px] text-muted">
                  {comparison.provenance.has_isolate_denominator ? "Weighted %" : "Median %"}
                </span>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {comparison.items.slice(0, 6).map((item, idx) => {
                  const pct = Number(item.weighted_resistance_pct ?? item.median_resistance_pct ?? 0);
                  return (
                    <motion.div
                      key={String(item.group_key)}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.24, delay: idx * 0.04 }}
                      className="rounded-xl border border-line/70 bg-elevated/40 p-3 space-y-1.5"
                    >
                      <div className="flex items-center justify-between text-xs">
                        <span className="truncate font-medium text-ink">
                          {String(item.label || item.group_key)}
                        </span>
                        <span className="font-mono font-bold text-ink">{pct.toFixed(1)}%</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{ width: `${Math.min(100, pct)}%` }}
                          transition={{ duration: 0.65, delay: idx * 0.04 }}
                          className="h-full rounded-full bg-gradient-to-r from-bio to-accent"
                        />
                      </div>
                    </motion.div>
                  );
                })}
              </div>
            </GlassCard>
          )}

          <ProvenanceBanner provenance={trends.provenance} />
        </>
      )}

      {activeAlertId && (
        <AlertDetailModal alertId={activeAlertId} onClose={() => setActiveAlertId(null)} />
      )}
    </PageTransition>
  );
};
