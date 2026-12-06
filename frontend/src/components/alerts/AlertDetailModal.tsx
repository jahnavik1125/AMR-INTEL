import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { motion } from "framer-motion";
import {
  CheckCircle2,
  Loader2,
  Sparkles,
  X,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../../services/api";
import type {
  AlertDetailResponse,
  GroundedAiResponse,
  TriageStatus,
} from "../../types/api";
import { MarkdownRenderer } from "../common/MarkdownRenderer";
import { AiConnectionStatusBadge, SeverityBadge, TriageBadge } from "../common/StatusBadge";

interface AlertDetailModalProps {
  alertId: string;
  onClose: () => void;
  onStatusUpdated?: () => void;
}

export const AlertDetailModal: React.FC<AlertDetailModalProps> = ({
  alertId,
  onClose,
  onStatusUpdated,
}) => {
  const [detail, setDetail] = useState<AlertDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [triageStatus, setTriageStatus] = useState<TriageStatus>("ACKNOWLEDGED");
  const [actor, setActor] = useState("Clinical Epidemiologist");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const [aiResult, setAiResult] = useState<GroundedAiResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .getAlertDetail(alertId)
      .then((res) => {
        if (!active) return;
        setDetail(res);
        setTriageStatus(res.alert.triage_status);
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [alertId]);

  const handleSaveTriage = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveMessage(null);
    try {
      const updated = await api.updateAlertStatus(alertId, {
        triage_status: triageStatus,
        actor,
        note: note || undefined,
      });
      setDetail((prev) => (prev ? { ...prev, alert: updated } : prev));
      setNote("");
      setSaveMessage(`Alert status updated to ${updated.triage_status}`);
      onStatusUpdated?.();
    } catch (err) {
      setSaveMessage(err instanceof Error ? err.message : "Failed to update alert status");
    } finally {
      setSaving(false);
    }
  };

  const handleExplainWithGemini = async () => {
    setAiLoading(true);
    try {
      const res = await api.explainAlert(alertId);
      setAiResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI explanation failed");
    } finally {
      setAiLoading(false);
    }
  };

  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={`Alert details for ${alertId}`}
    >
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-line bg-surface p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4 border-b border-line pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-accent">{alertId}</span>
              {detail && <SeverityBadge severity={detail.alert.severity} />}
              {detail && <TriageBadge status={detail.alert.triage_status} />}
            </div>
            <h2 className="mt-1 font-display text-lg font-bold text-ink">
              {detail
                ? `${detail.alert.country_name} — ${detail.alert.pathogen} / ${detail.alert.antibiotic}`
                : "Loading Early Warning Dossier..."}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close alert modal"
            className="rounded-lg border border-line bg-elevated p-1.5 text-muted hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {loading && (
          <div className="flex items-center justify-center py-12 text-muted">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-accent" />
            Fetching Cassandra trajectory & Risk Index breakdown...
          </div>
        )}

        {error && <p className="mt-4 text-xs text-rose-500">{error}</p>}

        {detail && (
          <div className="mt-5 space-y-6">
            {/* Risk Formula Component Bars */}
            <div className="rounded-xl border border-line bg-elevated/40 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-semibold text-accent">
                  {detail.risk_formula_breakdown.formula}
                </span>
                <span className="font-mono text-sm font-bold text-ink">
                  AMR Risk Index: {detail.alert.amr_risk_index.toFixed(2)} / 100
                </span>
              </div>
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  {
                    label: "Burden (B × 40)",
                    val: detail.alert.subscore_burden_b,
                    pts: (detail.alert.subscore_burden_b * 40).toFixed(1),
                    color: "bg-rose-500",
                  },
                  {
                    label: "Trend Velocity (T × 25)",
                    val: detail.alert.subscore_trend_t,
                    pts: (detail.alert.subscore_trend_t * 25).toFixed(1),
                    color: "bg-amber-500",
                  },
                  {
                    label: "Z-Score Anomaly (A × 20)",
                    val: detail.alert.subscore_anomaly_a,
                    pts: (detail.alert.subscore_anomaly_a * 20).toFixed(1),
                    color: "bg-sky-500",
                  },
                  {
                    label: "Clinical Criticality (C × 15)",
                    val: detail.alert.subscore_criticality_c,
                    pts: (detail.alert.subscore_criticality_c * 15).toFixed(1),
                    color: "bg-emerald-500",
                  },
                ].map((comp, idx) => (
                  <div key={comp.label} className="rounded-lg border border-line bg-surface p-2.5">
                    <div className="flex justify-between font-mono text-[10px] text-muted">
                      <span>{comp.label}</span>
                      <span className="font-semibold text-ink">+{comp.pts}</span>
                    </div>
                    <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-elevated">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${Math.min(100, comp.val * 100)}%` }}
                        transition={{ duration: 0.65, delay: 0.06 * idx, ease: [0.22, 1, 0.36, 1] }}
                        className={`h-full rounded-full ${comp.color}`}
                      />
                    </div>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex flex-wrap gap-3 font-mono text-[11px] text-muted">
                <span>Domain: {detail.alert.source_domain}</span>
                <span>Confidence: {detail.alert.confidence_tier}</span>
                <span>Denominator: {detail.alert.denominator_status}</span>
                {detail.alert.n_tested_latest !== null && (
                  <span>Latest Tested: n={detail.alert.n_tested_latest}</span>
                )}
              </div>
            </div>

            {/* Cassandra Historical Trajectory */}
            <div className="rounded-xl border border-line bg-elevated/30 p-4">
              <h3 className="mb-2 font-display text-xs font-semibold uppercase tracking-wider text-muted">
                Historical Surveillance Trajectory ({detail.historical_series.length} observations)
              </h3>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={detail.historical_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.16)" />
                    <XAxis dataKey="year" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                    <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "rgb(var(--bg-surface))",
                        borderColor: "rgb(var(--border-subtle))",
                        borderRadius: "10px",
                        fontSize: "11px",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="resistance_pct"
                      stroke="#f43f5e"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: "#f43f5e" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Grounded Gemini Alert Explanation */}
            <div className="rounded-xl border border-accent/35 bg-accent/5 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-accent" />
                  <h3 className="font-display text-sm font-semibold text-ink">
                    Grounded Clinical & WHO AWaRe Explanation
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={handleExplainWithGemini}
                  disabled={aiLoading}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:opacity-90 disabled:opacity-50"
                >
                  {aiLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                  {aiResult ? "Refresh Explanation" : "Explain with Gemini AI"}
                </button>
              </div>
              {aiResult && (
                <div className="mt-3 space-y-2 border-t border-accent/20 pt-3">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                    <AiConnectionStatusBadge status={aiResult.ai_connection_status} compact />
                    <span className="rounded bg-surface px-2 py-0.5 border border-line text-muted">
                      Model: {aiResult.model_used}
                    </span>
                    <span className="rounded bg-surface px-2 py-0.5 border border-line text-muted">
                      Cache Hit: {String(aiResult.cache_hit)}
                    </span>
                  </div>
                  {aiResult.notice && (
                    <p className="text-[11px] text-amber-600 dark:text-amber-300">{aiResult.notice}</p>
                  )}
                  <MarkdownRenderer content={aiResult.content_markdown} />
                </div>
              )}
            </div>

            {/* Alert Acknowledgement & Resolution Form */}
            <form
              onSubmit={handleSaveTriage}
              className="rounded-xl border border-line bg-elevated/40 p-4 space-y-3"
            >
              <h3 className="font-display text-sm font-semibold text-ink">
                Triage Workflow & Audit Log
              </h3>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase text-muted">
                    Status
                  </label>
                  <select
                    value={triageStatus}
                    onChange={(e) => setTriageStatus(e.target.value as TriageStatus)}
                    className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
                  >
                    <option value="OPEN">OPEN</option>
                    <option value="INVESTIGATING">INVESTIGATING</option>
                    <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
                    <option value="RESOLVED">RESOLVED</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase text-muted">
                    Analyst / Clinician
                  </label>
                  <input
                    value={actor}
                    onChange={(e) => setActor(e.target.value)}
                    className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase text-muted">
                    Audit Note
                  </label>
                  <input
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. Escalated to national AMR focal point"
                    className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                {saveMessage ? (
                  <span className="inline-flex items-center gap-1.5 text-xs text-emerald-500">
                    <CheckCircle2 className="h-4 w-4" />
                    {saveMessage}
                  </span>
                ) : (
                  <span className="text-[11px] text-muted">
                    Persisted to MongoDB alert_investigations (or local mirror)
                  </span>
                )}
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-bio px-4 py-2 text-xs font-semibold text-slate-950 transition hover:opacity-90 disabled:opacity-50"
                >
                  {saving ? "Saving..." : "Save Triage Status"}
                </button>
              </div>
            </form>
          </div>
        )}
      </motion.div>
    </div>,
    document.body
  );
};
