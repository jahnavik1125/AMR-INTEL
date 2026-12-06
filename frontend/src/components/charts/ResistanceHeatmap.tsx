import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import type { HeatmapCell, HeatmapResponse } from "../../types/api";

function heatCellColor(pct: number): string {
  if (pct >= 70) return "bg-rose-600/85 text-white border-rose-400/50";
  if (pct >= 50) return "bg-rose-500/65 text-white border-rose-400/40";
  if (pct >= 30) return "bg-amber-500/55 text-ink dark:text-white border-amber-400/40";
  if (pct >= 15) return "bg-sky-500/40 text-ink dark:text-sky-100 border-sky-400/35";
  return "bg-emerald-500/30 text-ink dark:text-emerald-100 border-emerald-400/35";
}

export const ResistanceHeatmap: React.FC<{ data: HeatmapResponse }> = ({ data }) => {
  const [selected, setSelected] = useState<HeatmapCell | null>(null);

  const cellMap = new Map<string, HeatmapCell>();
  data.cells.forEach((c) => cellMap.set(`${c.row_key}||${c.col_key}`, c));

  return (
    <div className="space-y-3">
      {/* Compact intensity scale */}
      <div className="flex flex-wrap items-center justify-end gap-2 font-mono text-[10px] text-muted">
        <span>0%</span>
        <div className="flex h-2 w-36 overflow-hidden rounded-full border border-line/60">
          <span className="flex-1 bg-emerald-500/75" />
          <span className="flex-1 bg-sky-500/75" />
          <span className="flex-1 bg-amber-500/80" />
          <span className="flex-1 bg-rose-500/85" />
          <span className="flex-1 bg-rose-600" />
        </div>
        <span>100%</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-1.5 text-left text-xs">
          <thead>
            <tr>
              <th className="px-2 py-1.5 font-mono text-[10px] uppercase tracking-wider text-muted">
                {data.row_dimension} \ {data.col_dimension}
              </th>
              {data.cols.map((col) => (
                <th
                  key={col}
                  className="px-2 py-1.5 text-center font-mono text-[11px] font-semibold text-ink"
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, rIdx) => (
              <tr key={row}>
                <td className="whitespace-nowrap px-2 py-2 font-mono text-xs font-semibold text-ink">
                  {row}
                </td>
                {data.cols.map((col, cIdx) => {
                  const cell = cellMap.get(`${row}||${col}`);
                  if (!cell) {
                    return (
                      <td
                        key={col}
                        className="rounded-lg border border-dashed border-line/50 bg-elevated/25 px-2 py-3 text-center font-mono text-[10px] text-muted"
                      >
                        —
                      </td>
                    );
                  }
                  const isActive =
                    selected?.row_key === cell.row_key && selected?.col_key === cell.col_key;
                  return (
                    <td key={col} className="p-0">
                      <motion.button
                        type="button"
                        initial={{ opacity: 0, scale: 0.94 }}
                        animate={{ opacity: 1, scale: 1 }}
                        transition={{
                          duration: 0.24,
                          delay: Math.min(0.32, (rIdx * data.cols.length + cIdx) * 0.012),
                        }}
                        whileHover={{ scale: 1.04, y: -1 }}
                        whileTap={{ scale: 0.98 }}
                        onClick={() => setSelected(cell)}
                        onMouseEnter={() => setSelected(cell)}
                        className={`w-full rounded-xl border px-2.5 py-2.5 text-center font-mono transition-shadow ${heatCellColor(
                          cell.value_pct
                        )} ${isActive ? "ring-2 ring-accent shadow-glow" : ""}`}
                      >
                        <div className="text-xs font-bold">{cell.value_pct.toFixed(1)}%</div>
                        <div className="text-[9px] opacity-85">
                          {cell.n_tested_total
                            ? `n=${cell.n_tested_total.toLocaleString()}`
                            : `${cell.observations} obs`}
                        </div>
                      </motion.button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <AnimatePresence>
        {selected && (
          <motion.div
            key={`${selected.row_key}-${selected.col_key}`}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 4 }}
            transition={{ duration: 0.16 }}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent/40 bg-elevated/65 px-4 py-2.5 text-xs shadow-md"
          >
            <div className="font-mono text-ink">
              <span className="font-semibold text-accent">{selected.row_key}</span> ×{" "}
              <span className="font-semibold">{selected.col_key}</span> →{" "}
              <span className="font-bold">{selected.value_pct.toFixed(2)}%</span>
            </div>
            <div className="flex flex-wrap gap-3 font-mono text-[11px] text-muted">
              <span>Obs: {selected.observations}</span>
              {selected.n_tested_total !== null && (
                <span>n={selected.n_tested_total.toLocaleString()}</span>
              )}
              {selected.wilson_ci95_low_pct !== null && (
                <span>
                  95% CI: {selected.wilson_ci95_low_pct.toFixed(1)}–
                  {selected.wilson_ci95_high_pct?.toFixed(1)}%
                </span>
              )}
              {selected.iqr_pct !== null && <span>IQR: {selected.iqr_pct.toFixed(1)} pp</span>}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
