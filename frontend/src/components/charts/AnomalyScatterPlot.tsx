import React from "react";
import {
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import type { AnomalyRecord } from "../../types/api";

const SEVERITY_COLORS: Record<string, string> = {
  CRITICAL: "#f43f5e",
  HIGH: "#f59e0b",
  ELEVATED: "#38bdf8",
  BASELINE: "#10b981",
};

export const AnomalyScatterPlot: React.FC<{
  anomalies: AnomalyRecord[];
  onSelect?: (record: AnomalyRecord) => void;
}> = ({ anomalies, onSelect }) => {
  const points = anomalies
    .filter((a) => a.trend_slope_pp_per_yr !== null && a.anomaly_z_score !== null)
    .map((a) => ({
      ...a,
      x: Number(a.trend_slope_pp_per_yr),
      y: Number(a.anomaly_z_score),
      z: Math.max(30, a.amr_risk_index * 2.5),
    }));

  return (
    <div className="h-[320px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 14, right: 40, bottom: 16, left: 6 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.16)" />
          <XAxis
            type="number"
            dataKey="x"
            name="Trend Slope"
            unit=" pp/yr"
            stroke="rgb(var(--text-muted))"
            tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }}
          />
          <YAxis
            type="number"
            dataKey="y"
            name="Z-Score"
            stroke="rgb(var(--text-muted))"
            tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }}
          />
          <ZAxis type="number" dataKey="z" range={[45, 280]} />
          <ReferenceLine y={2.0} stroke="#f43f5e" strokeDasharray="4 4" />
          <ReferenceLine x={2.0} stroke="#f59e0b" strokeDasharray="4 4" />
          <Tooltip
            cursor={{ strokeDasharray: "3 3" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as AnomalyRecord;
              return (
                <div className="rounded-xl border border-line bg-surface/95 p-3 text-xs shadow-xl backdrop-blur">
                  <p className="font-display font-semibold text-ink">
                    {d.country_name} ({d.country_code})
                  </p>
                  <p className="text-[11px] text-muted">
                    {d.pathogen} — {d.antibiotic} ({d.latest_year})
                  </p>
                  <div className="mt-2 space-y-0.5 font-mono text-[11px]">
                    <div>Risk Index: {d.amr_risk_index.toFixed(1)} ({d.severity})</div>
                    <div>Resistance: {d.latest_resistance_pct.toFixed(1)}%</div>
                    <div>Slope: {d.trend_slope_pp_per_yr?.toFixed(2)} pp/yr</div>
                    <div>Z-Score: {d.anomaly_z_score?.toFixed(2)}</div>
                    <div className="text-muted">Confidence: {d.confidence_tier}</div>
                  </div>
                </div>
              );
            }}
          />
          <Scatter
            data={points}
            onClick={(pt) => {
              if (onSelect && pt?.payload) onSelect(pt.payload as AnomalyRecord);
            }}
            className="cursor-pointer"
          >
            {points.map((entry) => (
              <Cell
                key={entry.alert_id}
                fill={SEVERITY_COLORS[entry.severity] || "#94a3b8"}
                fillOpacity={0.82}
              />
            ))}
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
};
