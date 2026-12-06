import React from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

const COLORS: Record<string, string> = {
  Access: "#10b981",
  Watch: "#f59e0b",
  Reserve: "#f43f5e",
  CRITICAL: "#f43f5e",
  HIGH: "#f59e0b",
  MEDIUM: "#38bdf8",
};

export const AwareDonutChart: React.FC<{
  title: string;
  subtitle: string;
  counts: Record<string, number>;
}> = ({ title, subtitle, counts }) => {
  const data = Object.entries(counts).map(([name, value]) => ({ name, value }));
  const total = data.reduce((acc, d) => acc + d.value, 0);

  return (
    <div className="flex flex-col justify-between">
      <div>
        <h3 className="font-display text-sm font-semibold text-ink">{title}</h3>
        <p className="text-[11px] text-muted">{subtitle}</p>
      </div>
      <div className="mt-2 grid grid-cols-1 items-center gap-2 sm:grid-cols-2">
        <div className="relative h-44 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data}
                dataKey="value"
                nameKey="name"
                innerRadius={48}
                outerRadius={70}
                paddingAngle={3}
              >
                {data.map((entry) => (
                  <Cell key={entry.name} fill={COLORS[entry.name] || "#64748b"} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  backgroundColor: "rgb(var(--bg-surface))",
                  borderColor: "rgb(var(--border-subtle))",
                  borderRadius: "10px",
                  fontSize: "11px",
                }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="font-mono text-xl font-bold text-ink">{total}</span>
            <span className="font-mono text-[10px] text-muted">TOTAL</span>
          </div>
        </div>
        <div className="space-y-2">
          {data.map((item) => (
            <div
              key={item.name}
              className="flex items-center justify-between rounded-lg border border-line/70 bg-elevated/40 px-3 py-1.5 text-xs"
            >
              <span className="flex items-center gap-2 text-ink">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: COLORS[item.name] || "#64748b" }}
                />
                {item.name}
              </span>
              <span className="font-mono font-semibold text-ink">
                {item.value}{" "}
                <span className="text-[10px] text-muted">
                  ({total ? Math.round((item.value / total) * 100) : 0}%)
                </span>
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
