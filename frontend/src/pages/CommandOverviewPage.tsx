import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowUpRight, Database, Globe2, ShieldAlert, TrendingUp } from "lucide-react";
import { api } from "../services/api";
import type { GeoResponse, OverviewResponse, SourceDomain, TrendsResponse } from "../types/api";
import { AlertDetailModal } from "../components/alerts/AlertDetailModal";
import { AwareDonutChart } from "../components/charts/AwareDonutChart";
import { ResistanceTrendChart } from "../components/charts/ResistanceTrendChart";
import { WorldAmrMap } from "../components/charts/WorldAmrMap";
import { AnimatedCounter } from "../components/common/AnimatedCounter";
import { GlassCard } from "../components/common/GlassCard";
import { ProvenanceBanner } from "../components/common/ProvenanceBanner";
import { ErrorState, LoadingSkeleton } from "../components/common/StateViews";
import { SeverityBadge } from "../components/common/StatusBadge";
import { PageTransition } from "../components/layout/PageTransition";

const MAP_STRATA: Array<{
  id: string;
  label: string;
  domain: SourceDomain;
  indicatorCode?: string;
  antibiotic?: string;
}> = [
  { id: "ecoli", label: "E. coli 3GCR", domain: "WHO_GHO_INDICATOR", indicatorCode: "AMR_INFECT_ECOLI" },
  { id: "mrsa", label: "MRSA (BSI)", domain: "WHO_GHO_INDICATOR", indicatorCode: "AMR_INFECT_MRSA" },
  { id: "gasp_cip", label: "GASP Ciprofloxacin", domain: "WHO_GHO_GASP_PAIRED", antibiotic: "Ciprofloxacin" },
  { id: "gasp_azm", label: "GASP Azithromycin", domain: "WHO_GHO_GASP_PAIRED", antibiotic: "Azithromycin" },
  { id: "gasp_cro", label: "GASP Ceftriaxone", domain: "WHO_GHO_GASP_PAIRED", antibiotic: "Ceftriaxone" },
];

export const CommandOverviewPage: React.FC<{
  onNavigateAlerts: () => void;
}> = ({ onNavigateAlerts }) => {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [geo, setGeo] = useState<GeoResponse | null>(null);
  const [trend, setTrend] = useState<TrendsResponse | null>(null);
  const [selectedStratumId, setSelectedStratumId] = useState("ecoli");
  const [loading, setLoading] = useState(true);
  const [stratumLoading, setStratumLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeAlertId, setActiveAlertId] = useState<string | null>(null);

  const loadOverview = async () => {
    setLoading(true);
    setError(null);
    try {
      setOverview(await api.getOverview());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview();
  }, []);

  useEffect(() => {
    const stratum = MAP_STRATA.find((s) => s.id === selectedStratumId) || MAP_STRATA[0];
    setStratumLoading(true);
    Promise.all([
      api.getGeo({
        source_domain: stratum.domain,
        indicator_code: stratum.indicatorCode,
        antibiotic: stratum.antibiotic,
      }),
      api.getTrends({
        source_domain: stratum.domain,
        indicator_code: stratum.indicatorCode,
        antibiotic: stratum.antibiotic,
      }),
    ])
      .then(([g, t]) => {
        setGeo(g);
        setTrend(t);
      })
      .catch(() => {
        setGeo(null);
        setTrend(null);
      })
      .finally(() => setStratumLoading(false));
  }, [selectedStratumId]);

  if (loading) return <LoadingSkeleton rows={4} heightClass="h-28" />;
  if (error || !overview) {
    return <ErrorState message={error || "Overview unavailable"} onRetry={loadOverview} />;
  }

  const activeStratum = MAP_STRATA.find((s) => s.id === selectedStratumId) || MAP_STRATA[0];
  const totalAlerts = Math.max(1, overview.alert_summary.total_actionable ?? 1);
  const critPct = ((overview.alert_summary.CRITICAL ?? 0) / totalAlerts) * 100;
  const highPct = ((overview.alert_summary.HIGH ?? 0) / totalAlerts) * 100;
  const totalAware = Math.max(
    1,
    Object.values(overview.aware_catalog_breakdown).reduce((a, b) => a + b, 0)
  );
  const accessPct = ((overview.aware_catalog_breakdown.Access ?? 0) / totalAware) * 100;
  const watchPct = ((overview.aware_catalog_breakdown.Watch ?? 0) / totalAware) * 100;

  return (
    <PageTransition>
      {/* 4 Animated KPI Tiles with Micro Visual Bars */}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <GlassCard hover accentTop="cyan" className="p-4 sm:p-5" delay={0.02}>
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Countries</span>
            <span className="rounded-lg bg-accent/12 p-1.5 text-accent">
              <Globe2 className="h-3.5 w-3.5" />
            </span>
          </div>
          <div className="mt-2 text-3xl font-bold text-ink">
            <AnimatedCounter value={overview.countries_monitored} />
          </div>
          <div className="mt-2.5 flex items-center justify-between font-mono text-[10px] text-muted">
            <span>WHO ISO-3 verified</span>
            <span className="text-accent">6 regions</span>
          </div>
        </GlassCard>

        <GlassCard hover accentTop="rose" className="p-4 sm:p-5" delay={0.07}>
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Critical Alerts</span>
            <span className="rounded-lg bg-rose-500/15 p-1.5 text-rose-500">
              <ShieldAlert className="h-3.5 w-3.5" />
            </span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-rose-500">
              <AnimatedCounter value={overview.alert_summary.CRITICAL ?? 0} />
            </span>
            <span className="font-mono text-xs text-amber-500">
              +{overview.alert_summary.HIGH ?? 0} High
            </span>
          </div>
          <div className="mt-2.5 flex h-1.5 w-full overflow-hidden rounded-full bg-elevated">
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${critPct}%` }}
              transition={{ duration: 0.7 }}
              className="bg-rose-500"
            />
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${highPct}%` }}
              transition={{ duration: 0.7, delay: 0.1 }}
              className="bg-amber-500"
            />
            <div className="flex-1 bg-sky-500/60" />
          </div>
        </GlassCard>

        <GlassCard hover accentTop="emerald" className="p-4 sm:p-5" delay={0.12}>
          <div className="flex items-center justify-between text-xs text-muted">
            <span>WHO AWaRe 2023</span>
            <span className="rounded-lg bg-bio/15 p-1.5 text-bio">
              <TrendingUp className="h-3.5 w-3.5" />
            </span>
          </div>
          <div className="mt-2 text-3xl font-bold text-ink">
            <AnimatedCounter value={totalAware} />
          </div>
          <div className="mt-2.5 flex h-1.5 w-full overflow-hidden rounded-full bg-elevated">
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${accessPct}%` }}
              transition={{ duration: 0.7 }}
              className="bg-emerald-500"
            />
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${watchPct}%` }}
              transition={{ duration: 0.7, delay: 0.1 }}
              className="bg-amber-500"
            />
            <div className="flex-1 bg-rose-500" />
          </div>
        </GlassCard>

        <GlassCard hover accentTop="amber" className="p-4 sm:p-5" delay={0.17}>
          <div
            className="flex items-center justify-between text-xs text-muted"
            title={overview.glass_lab_notice}
          >
            <span>GLASS Lab Exports</span>
            <span className="rounded-lg bg-amber-500/15 p-1.5 text-amber-500">
              <Database className="h-3.5 w-3.5" />
            </span>
          </div>
          <div className="mt-2 text-3xl font-bold text-ink">
            <AnimatedCounter value={overview.glass_lab_records_count} />
          </div>
          <div
            className="mt-2.5 font-mono text-[10px] text-amber-500"
            title={overview.glass_lab_notice}
          >
            0 imported • No synthetic rows
          </div>
        </GlassCard>
      </div>

      {/* Hero Visual #1: Large Interactive World Surveillance Map */}
      <GlassCard accentTop="cyan" className="p-5 space-y-3.5" delay={0.08}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-base font-semibold text-ink">
            Global Resistance Map
          </h2>
          <div className="flex flex-wrap gap-1.5">
            {MAP_STRATA.map((s) => {
              const active = selectedStratumId === s.id;
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setSelectedStratumId(s.id)}
                  className={`relative rounded-lg border px-2.5 py-1 font-mono text-[11px] transition ${
                    active
                      ? "border-accent text-accent font-semibold"
                      : "border-line bg-elevated/40 text-muted hover:text-ink"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="overviewMapStratumPill"
                      transition={{ type: "spring", stiffness: 400, damping: 32 }}
                      className="absolute inset-0 -z-10 rounded-lg bg-accent/15"
                    />
                  )}
                  {s.label}
                </button>
              );
            })}
          </div>
        </div>

        {stratumLoading || !geo ? (
          <LoadingSkeleton rows={1} heightClass="h-[440px]" />
        ) : (
          <>
            <WorldAmrMap countries={geo.countries} stratumLabel={geo.indicator_or_stratum} />
            <ProvenanceBanner provenance={geo.provenance} />
          </>
        )}
      </GlassCard>

      {/* Hero Visual #2: Synced Trajectory + Priority Alerts */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <GlassCard className="p-5 xl:col-span-7" delay={0.12}>
          {stratumLoading || !trend ? (
            <LoadingSkeleton rows={1} heightClass="h-[340px]" />
          ) : (
            <ResistanceTrendChart
              yearlySummary={trend.global_yearly_summary}
              hasDenominator={trend.provenance.has_isolate_denominator}
              title={`Trajectory — ${activeStratum.label}`}
              heightClass="h-[340px]"
            />
          )}
        </GlassCard>

        <GlassCard accentTop="rose" className="p-5 xl:col-span-5 flex flex-col justify-between" delay={0.16}>
          <div>
            <div className="mb-3.5 flex items-center justify-between">
              <h2 className="font-display text-sm font-semibold text-ink">
                Critical Early Warnings
              </h2>
              <button
                type="button"
                onClick={onNavigateAlerts}
                className="inline-flex items-center gap-1 font-mono text-[11px] text-accent hover:underline"
              >
                View all <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="space-y-2">
              {overview.top_critical_alerts.slice(0, 6).map((a, idx) => (
                <motion.button
                  key={a.alert_id}
                  type="button"
                  initial={{ opacity: 0, x: 8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.25, delay: 0.1 + idx * 0.04 }}
                  whileHover={{ x: 3 }}
                  onClick={() => setActiveAlertId(a.alert_id)}
                  className="flex w-full items-center justify-between gap-3 rounded-xl border border-line/80 bg-elevated/40 px-3.5 py-2.5 text-left transition hover:border-accent/50 hover:bg-elevated/75"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={a.severity} />
                      <span className="truncate font-display text-xs font-semibold text-ink">
                        {a.country_name} ({a.country_code})
                      </span>
                    </div>
                    <div className="mt-0.5 truncate font-mono text-[10px] text-muted">
                      {a.pathogen} • {a.antibiotic} • {a.latest_resistance_pct.toFixed(1)}%
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    <span className="font-mono text-base font-bold text-rose-500">
                      {a.amr_risk_index.toFixed(1)}
                    </span>
                  </div>
                </motion.button>
              ))}
            </div>
          </div>
        </GlassCard>
      </div>

      {/* Balanced Visual Summary Row: Domain Benchmarks + WHO AWaRe / BPPL Rings */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <GlassCard className="p-5 xl:col-span-4 space-y-3" delay={0.18}>
          <div className="flex items-center justify-between">
            <h3 className="font-display text-sm font-semibold text-ink">WHO GHO SDG 3.d.2</h3>
            <span className="font-mono text-[10px] text-muted">Median / IQR</span>
          </div>
          <div className="space-y-2.5">
            {overview.sdg3d2_indicators.map((ind) => (
              <div
                key={ind.indicator_code}
                className="rounded-xl border border-line/70 bg-elevated/40 p-3 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-mono text-[10px] text-accent">{ind.indicator_code}</div>
                    <div className="text-xs font-medium text-ink">{ind.pathogen}</div>
                  </div>
                  <div className="text-right font-mono">
                    <div className="text-base font-bold text-ink">
                      {ind.global_median_pct?.toFixed(1)}%
                    </div>
                    <div className="text-[10px] text-muted">
                      IQR {ind.global_q1_pct?.toFixed(0)}–{ind.global_q3_pct?.toFixed(0)}%
                    </div>
                  </div>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${Math.min(100, ind.global_median_pct ?? 0)}%` }}
                    transition={{ duration: 0.7 }}
                    className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-sky-500"
                  />
                </div>
              </div>
            ))}
          </div>
        </GlassCard>

        <GlassCard className="p-5 xl:col-span-4 space-y-3" delay={0.2}>
          <div className="flex items-center justify-between">
            <h3 className="font-display text-sm font-semibold text-ink">
              WHO-GASP <em>N. gonorrhoeae</em>
            </h3>
            <span className="font-mono text-[10px] text-muted">Weighted (Σr/Σn)</span>
          </div>
          <div className="space-y-2">
            {overview.gasp_antibiotic_summaries.map((ab) => (
              <div
                key={ab.antibiotic}
                className="rounded-xl border border-line/70 bg-elevated/40 px-3 py-2 space-y-1.5"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="truncate font-medium text-ink">{ab.antibiotic}</span>
                  <span className="font-mono font-bold text-ink">
                    {ab.global_weighted_pct?.toFixed(1)}%{" "}
                    <span className="text-[10px] font-normal text-muted">
                      (n={ab.total_tested_isolates_latest?.toLocaleString()})
                    </span>
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${Math.min(100, ab.global_weighted_pct ?? 0)}%` }}
                    transition={{ duration: 0.7 }}
                    className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400"
                  />
                </div>
              </div>
            ))}
          </div>
        </GlassCard>

        <GlassCard className="p-5 xl:col-span-4" delay={0.22}>
          <AwareDonutChart
            title="WHO AWaRe 2023"
            subtitle="Access / Watch / Reserve"
            counts={overview.aware_catalog_breakdown}
          />
        </GlassCard>
      </div>

      {activeAlertId && (
        <AlertDetailModal
          alertId={activeAlertId}
          onClose={() => setActiveAlertId(null)}
          onStatusUpdated={loadOverview}
        />
      )}
    </PageTransition>
  );
};
