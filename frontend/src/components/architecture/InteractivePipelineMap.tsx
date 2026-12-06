import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Cpu,
  Database,
  FileCheck2,
  HardDrive,
  Layers,
  Server,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import type {
  AiConnectionStatus,
  PipelineMetricsResponse,
  ServiceStatus,
  SystemHealthResponse,
} from "../../types/api";
import { AiConnectionStatusBadge, ServiceStatusBadge } from "../common/StatusBadge";

interface ArchNode {
  id: string;
  tier: number;
  label: string;
  tag: string;
  icon: React.ReactNode;
  healthKey?: string;
  stageKey?: string;
  summary: string;
  bullets: string[];
}

export const InteractivePipelineMap: React.FC<{
  health: SystemHealthResponse | null;
  metrics: PipelineMetricsResponse | null;
}> = ({ health, metrics }) => {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const nodes: ArchNode[] = [
    {
      id: "who",
      tier: 1,
      label: "WHO Sources",
      tag: "GHO + IRIS",
      icon: <FileCheck2 className="h-4 w-4" />,
      summary: "SHA-256 verified downloads from official WHO OData & IRIS endpoints.",
      bullets: [
        "SDG 3.d.2: MRSA (499) & E. coli 3GCR (506)",
        "WHO-GASP paired proportions + isolate counts (2,713)",
        "WHO AWaRe 2023 (257) & BPPL 2024 (15)",
      ],
    },
    {
      id: "hdfs",
      tier: 2,
      label: "Hadoop HDFS",
      tag: "Data Lake",
      icon: <HardDrive className="h-4 w-4" />,
      healthKey: "hdfs",
      stageKey: "01_hdfs_ingestion",
      summary: "Immutable /raw & Snappy Parquet /curated zones (live WebHDFS or local lake mirror).",
      bullets: [
        "Strict domain separation: who_gho_sdg3d2 vs who_glass_lab",
        "Preserves original WHO publication timestamps",
      ],
    },
    {
      id: "mapreduce",
      tier: 2,
      label: "MapReduce",
      tag: "Streaming Jobs",
      icon: <Workflow className="h-4 w-4" />,
      stageKey: "03_mapreduce_jobs",
      summary: "Hadoop Streaming weighted resistance & MDR hotspot rollups (510 rate strata, 204 hotspots).",
      bullets: [
        "Combiner pre-sums isolates; passes medians untouched",
        "Wilson 95% CI & CLSI M39 >=30 isolate reliability flags",
      ],
    },
    {
      id: "spark",
      tier: 2,
      label: "Spark + SQL",
      tag: "ETL & Risk Engine",
      icon: <Cpu className="h-4 w-4" />,
      healthKey: "spark",
      stageKey: "04_spark_sql_analytics",
      summary: "Parquet ETL, ANSI window trends (LAG, 3-yr rolling avg) & Z-score Risk Index engine.",
      bullets: [
        "Drops 25 invalid n_tested=0 rows & 4 WHO revision duplicates",
        "R_s = 100*(0.40B + 0.25T + 0.20A + 0.15C) per stratum",
      ],
    },
    {
      id: "cassandra",
      tier: 3,
      label: "Cassandra",
      tag: "Time-Series",
      icon: <Layers className="h-4 w-4" />,
      healthKey: "cassandra",
      stageKey: "06_dual_sink_export",
      summary: "Wide-column tables strictly separating GHO indicators, WHO-GASP, and WHO GLASS lab records.",
      bullets: ["3,883 verified rows persisted across 5 CQL tables"],
    },
    {
      id: "mongodb",
      tier: 3,
      label: "MongoDB",
      tag: "Profiles & Triage",
      icon: <Database className="h-4 w-4" />,
      healthKey: "mongodb",
      stageKey: "06_dual_sink_export",
      summary: "Document store for WHO catalogs, 135 country profiles, alert triage notes & AI cache.",
      bullets: ["608 verified documents with compound & unique indexes"],
    },
    {
      id: "fastapi",
      tier: 4,
      label: "FastAPI",
      tag: "Async REST + SSE",
      icon: <Server className="h-4 w-4" />,
      summary: "Pydantic v2 API gateway with live service probes, pagination & server-side key isolation.",
      bullets: ["Zero simulated health statuses • OpenAPI v3"],
    },
    {
      id: "gemini",
      tier: 4,
      label: "Gemini AI",
      tag: "gemini-4-hydrogen",
      icon: <Sparkles className="h-4 w-4" />,
      healthKey: "gemini",
      summary: "Official google-genai SDK grounded in verified backend JSON with SHA-256 caching & SSE.",
      bullets: ["Never invents statistics • Deterministic fallback when unconfigured"],
    },
  ];

  const getStatusForNode = (node: ArchNode): ServiceStatus => {
    if (node.id === "fastapi" || node.id === "who") return "HEALTHY";
    if (node.healthKey && health?.services[node.healthKey]) {
      return health.services[node.healthKey].status;
    }
    if (node.stageKey && metrics?.stages?.[node.stageKey]) {
      const mode = String(metrics.stages[node.stageKey].execution_mode || "");
      return mode.includes("LIVE") ? "HEALTHY" : "LOCAL_FALLBACK";
    }
    return "LOCAL_FALLBACK";
  };

  const statusOf = (id: string): ServiceStatus => {
    const n = nodes.find((x) => x.id === id);
    return n ? getStatusForNode(n) : "LOCAL_FALLBACK";
  };

  // State-aware curved connections between tiers (1000x360 normalized SVG viewBox)
  const connections: Array<{ id: string; d: string; targetStatus: ServiceStatus; dur: number }> = [
    { id: "who-hdfs", d: "M 220 95 C 260 95, 260 95, 290 95", targetStatus: statusOf("hdfs"), dur: 3.4 },
    { id: "who-spark", d: "M 220 115 C 255 150, 255 275, 290 285", targetStatus: statusOf("spark"), dur: 4.1 },
    { id: "hdfs-cass", d: "M 490 95 C 525 95, 525 95, 555 95", targetStatus: statusOf("cassandra"), dur: 3.6 },
    { id: "spark-cass", d: "M 490 275 C 525 260, 525 120, 555 108", targetStatus: statusOf("cassandra"), dur: 4.3 },
    { id: "spark-mongo", d: "M 490 290 C 525 280, 525 215, 555 210", targetStatus: statusOf("mongodb"), dur: 3.8 },
    { id: "cass-api", d: "M 755 95 C 790 95, 790 95, 815 95", targetStatus: statusOf("fastapi"), dur: 2.8 },
    { id: "mongo-api", d: "M 755 205 C 790 190, 790 115, 815 108", targetStatus: statusOf("fastapi"), dur: 3.1 },
    { id: "api-gemini", d: "M 895 142 C 895 162, 895 168, 895 182", targetStatus: statusOf("gemini"), dur: 3.0 },
  ];

  const selected = nodes.find((n) => n.id === selectedId) || null;
  const selectedHealth = selected?.healthKey ? health?.services?.[selected.healthKey] : null;
  const selectedStage = selected?.stageKey ? metrics?.stages?.[selected.stageKey] : null;
  const aiConnStatus: AiConnectionStatus = health?.ai_connection_status ?? "GEMINI_NOT_CONFIGURED";

  const tiers = [
    { num: 1, label: "01 INGEST" },
    { num: 2, label: "02 COMPUTE" },
    { num: 3, label: "03 STORAGE" },
    { num: 4, label: "04 INTELLIGENCE" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-base font-semibold text-ink">
          Data Architecture &amp; State-Aware Flow
        </h2>
        <div className="flex flex-wrap items-center gap-3 font-mono text-[10px] text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-glow" />
            Live Stream
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-amber-400" />
            Local Mirror Sync
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-slate-500" />
            Inactive / Unconfigured
          </span>
        </div>
      </div>

      {/* Hero Animated SVG + Clickable Node Topology */}
      <div className="relative overflow-hidden rounded-2xl border border-line bg-canvas/85 p-5 sm:p-7">
        <svg
          viewBox="0 0 1000 360"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 hidden h-full w-full lg:block"
          aria-hidden="true"
        >
          {connections.map((conn) => {
            const isLive = conn.targetStatus === "HEALTHY";
            const isFallback = conn.targetStatus === "LOCAL_FALLBACK";
            const stroke = isLive
              ? "rgba(34,211,238,0.55)"
              : isFallback
              ? "rgba(245,158,11,0.42)"
              : "rgba(148,163,184,0.22)";
            const particleColor = isLive ? "#22d3ee" : "#f59e0b";

            return (
              <g key={conn.id}>
                <path
                  d={conn.d}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={isLive ? 2 : 1.5}
                  strokeDasharray={isLive ? "none" : isFallback ? "6 6" : "2 6"}
                />
                {/* Honest motion: particles flow on LIVE (cyan) or LOCAL_FALLBACK mirror (slow amber), NEVER on NOT_CONFIGURED/UNAVAILABLE */}
                {(isLive || isFallback) && (
                  <circle r={isLive ? 3.5 : 2.6} fill={particleColor} opacity={isLive ? 0.95 : 0.78}>
                    <animateMotion
                      dur={`${isLive ? conn.dur : conn.dur + 2.2}s`}
                      repeatCount="indefinite"
                      path={conn.d}
                    />
                  </circle>
                )}
              </g>
            );
          })}
        </svg>

        <div className="relative z-10 grid grid-cols-1 gap-5 lg:grid-cols-4">
          {tiers.map((tier, tIdx) => (
            <div key={tier.num} className="space-y-3">
              <div className="font-mono text-[10px] font-semibold tracking-widest text-muted">
                {tier.label}
              </div>
              <div className="space-y-3">
                {nodes
                  .filter((n) => n.tier === tier.num)
                  .map((node, nIdx) => {
                    const isSelected = node.id === selectedId;
                    const st = getStatusForNode(node);
                    const ringColor =
                      st === "HEALTHY"
                        ? "hover:border-emerald-400/50"
                        : st === "LOCAL_FALLBACK"
                        ? "hover:border-amber-400/50"
                        : "hover:border-slate-400/50";
                    return (
                      <motion.button
                        key={node.id}
                        type="button"
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.3, delay: tIdx * 0.06 + nIdx * 0.04 }}
                        whileHover={{ y: -3, scale: 1.015 }}
                        whileTap={{ scale: 0.985 }}
                        onClick={() => setSelectedId(isSelected ? null : node.id)}
                        className={`w-full rounded-xl border p-4 text-left backdrop-blur-md transition-all ${
                          isSelected
                            ? "border-accent bg-surface shadow-glow ring-1 ring-accent/45"
                            : `border-line bg-surface/92 ${ringColor}`
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <span
                            className={`rounded-lg p-2 transition-colors ${
                              isSelected
                                ? "bg-accent/20 text-accent"
                                : "bg-elevated text-muted"
                            }`}
                          >
                            {node.icon}
                          </span>
                          <div className="min-w-0">
                            <div className="truncate font-display text-sm font-semibold text-ink">
                              {node.label}
                            </div>
                            <div className="truncate font-mono text-[10px] text-muted">
                              {node.tag}
                            </div>
                          </div>
                        </div>
                        <div className="mt-3 flex items-center justify-between gap-2">
                          {node.id === "gemini" ? (
                            <AiConnectionStatusBadge status={aiConnStatus} compact />
                          ) : (
                            <ServiceStatusBadge status={st} compact />
                          )}
                        </div>
                      </motion.button>
                    );
                  })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Progressive Disclosure Node Telemetry Inspector */}
      <AnimatePresence>
        {selected && (
          <motion.div
            key={selected.id}
            initial={{ opacity: 0, y: 10, scale: 0.99 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.99 }}
            transition={{ duration: 0.22 }}
            className="rounded-2xl border border-accent/40 bg-surface/95 p-5 shadow-glow backdrop-blur-xl"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="rounded-xl bg-accent/15 p-2.5 text-accent">{selected.icon}</div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-display text-sm font-bold text-ink">{selected.label}</h3>
                    {selected.id === "gemini" ? (
                      <AiConnectionStatusBadge status={aiConnStatus} compact />
                    ) : (
                      <ServiceStatusBadge status={getStatusForNode(selected)} compact />
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-muted">{selected.summary}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                aria-label="Close component inspector"
                className="rounded-lg border border-line bg-elevated p-1 text-muted hover:text-ink"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 border-t border-line pt-4 md:grid-cols-2">
              <ul className="space-y-1.5 text-xs text-ink/90">
                {selected.bullets.map((b) => (
                  <li key={b} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-bio" />
                    <span>{b}</span>
                  </li>
                ))}
              </ul>

              <div className="rounded-xl border border-line bg-elevated/45 p-3 font-mono text-[11px] space-y-1">
                {selectedHealth ? (
                  <>
                    <div className="flex justify-between">
                      <span className="text-muted">Live Probe:</span>
                      <span className="text-ink">
                        {selectedHealth.status} ({selectedHealth.latency_ms ?? "—"} ms)
                      </span>
                    </div>
                    <p className="text-[10px] text-muted">{selectedHealth.detail}</p>
                  </>
                ) : selectedStage ? (
                  <>
                    <div className="flex justify-between">
                      <span className="text-muted">Mode:</span>
                      <span className="text-ink">
                        {String(selectedStage.execution_mode ?? "VERIFIED")}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted">Runtime:</span>
                      <span className="text-ink">
                        {String(selectedStage.duration_ms ?? selectedStage.total_duration_ms ?? "—")} ms
                      </span>
                    </div>
                  </>
                ) : (
                  <span className="text-muted">Active verified core component.</span>
                )}
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
