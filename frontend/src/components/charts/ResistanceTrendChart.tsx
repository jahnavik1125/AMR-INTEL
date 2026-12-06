import React from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface ResistanceTrendChartProps {
  yearlySummary: Array<Record<string, unknown>>;
  hasDenominator: boolean;
  title: string;
  heightClass?: string;
}

export const ResistanceTrendChart: React.FC<ResistanceTrendChartProps> = ({
  yearlySummary,
  hasDenominator,
  title,
  heightClass = "h-[330px]",
}) => {
  const chartData = yearlySummary.map((row) => ({
    year: Number(row.year),
    primary: Number(hasDenominator ? row.weighted_resistance_pct : row.median_pct),
    low: Number(hasDenominator ? row.wilson_ci95_low_pct : row.q1_pct),
    high: Number(hasDenominator ? row.wilson_ci95_high_pct : row.q3_pct),
    countries: Number(row.countries ?? 0),
  }));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-sm font-semibold text-ink">{title}</h3>
        <span className="font-mono text-[10px] text-muted">
          {hasDenominator ? "Weighted % ± Wilson 95% CI" : "Median % (IQR Q1–Q3)"}
        </span>
      </div>

      <div className={`${heightClass} w-full`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: -8, bottom: 2 }}>
            <defs>
              <linearGradient id="bandFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.26} />
                <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.14)" />
            <XAxis
              dataKey="year"
              stroke="rgb(var(--text-muted))"
              tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }}
            />
            <YAxis
              domain={[0, 100]}
              unit="%"
              stroke="rgb(var(--text-muted))"
              tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "rgb(var(--bg-surface))",
                borderColor: "rgb(var(--border-subtle))",
                borderRadius: "10px",
                fontSize: "12px",
                color: "rgb(var(--text-primary))",
              }}
              formatter={(value: unknown, name: string) => [
                `${Number(value).toFixed(2)}%`,
                name === "primary"
                  ? hasDenominator
                    ? "Weighted"
                    : "Median"
                  : name === "high"
                  ? hasDenominator
                    ? "CI High"
                    : "Q3"
                  : hasDenominator
                  ? "CI Low"
                  : "Q1",
              ]}
              labelFormatter={(label) => `Year ${label}`}
            />
            <Area
              type="monotone"
              dataKey="high"
              stroke="rgba(34,211,238,0.4)"
              strokeDasharray="4 4"
              fill="url(#bandFill)"
              strokeWidth={1.2}
            />
            <Area
              type="monotone"
              dataKey="low"
              stroke="rgba(34,211,238,0.3)"
              strokeDasharray="4 4"
              fill="transparent"
              strokeWidth={1.2}
            />
            <Line
              type="monotone"
              dataKey="primary"
              stroke="#22d3ee"
              strokeWidth={2.8}
              dot={{ r: 4, fill: "#22d3ee", strokeWidth: 1.5 }}
              activeDot={{ r: 6, fill: "#10b981" }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
