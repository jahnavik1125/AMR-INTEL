import React, { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { geoNaturalEarth1, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import type { Topology, GeometryCollection } from "topojson-specification";
import worldAtlas from "world-atlas/countries-110m.json";
import { Crosshair, RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";
import type { GeoCountryDatum } from "../../types/api";
import { ISO_NUMERIC_TO_ALPHA3 } from "../../utils/isoNumericToAlpha3";
import { SeverityBadge } from "../common/StatusBadge";

interface WorldAmrMapProps {
  countries: GeoCountryDatum[];
  stratumLabel: string;
  onSelectCountry?: (datum: GeoCountryDatum | null) => void;
}

function getResistanceFill(pct: number | undefined): string {
  if (pct === undefined) return "rgba(100, 116, 139, 0.20)";
  if (pct >= 70) return "#e11d48";
  if (pct >= 50) return "#f43f5e";
  if (pct >= 30) return "#f59e0b";
  if (pct >= 15) return "#0ea5e9";
  return "#10b981";
}

export const WorldAmrMap: React.FC<WorldAmrMapProps> = ({
  countries,
  stratumLabel,
  onSelectCountry,
}) => {
  const [hovered, setHovered] = useState<{
    name: string;
    iso3: string;
    datum?: GeoCountryDatum;
  } | null>(null);
  const [selected, setSelected] = useState<GeoCountryDatum | null>(null);
  const [zoom, setZoom] = useState(1);

  const lookup = useMemo(() => {
    const map = new Map<string, GeoCountryDatum>();
    countries.forEach((c) => map.set(c.country_code.toUpperCase(), c));
    return map;
  }, [countries]);

  const { features, pathGen } = useMemo(() => {
    const topo = worldAtlas as unknown as Topology<{
      countries: GeometryCollection<{ name?: string }>;
    }>;
    const fc = feature(topo, topo.objects.countries);
    const projection = geoNaturalEarth1().fitSize([960, 460], fc);
    return {
      features: fc.features,
      pathGen: geoPath(projection),
    };
  }, []);

  const activeDisplay = hovered
    ? hovered
    : selected
    ? { name: selected.country_name, iso3: selected.country_code, datum: selected }
    : null;

  return (
    <div className="relative overflow-hidden rounded-2xl border border-line/80 bg-canvas/70">
      {/* Zoom Controls */}
      <div className="absolute left-3 top-3 z-10 flex items-center gap-1 rounded-xl border border-line bg-surface/85 p-1 shadow-lg backdrop-blur-md">
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(2.2, +(z + 0.25).toFixed(2)))}
          aria-label="Zoom in map"
          className="rounded-lg p-1.5 text-muted hover:bg-elevated hover:text-ink transition"
        >
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(1, +(z - 0.25).toFixed(2)))}
          aria-label="Zoom out map"
          className="rounded-lg p-1.5 text-muted hover:bg-elevated hover:text-ink transition"
        >
          <ZoomOut className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => {
            setZoom(1);
            setSelected(null);
            onSelectCountry?.(null);
          }}
          aria-label="Reset map zoom"
          className="rounded-lg p-1.5 text-muted hover:bg-elevated hover:text-ink transition"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Bottom Legend Bar */}
      <div className="pointer-events-none absolute left-3 bottom-3 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line/80 bg-surface/85 px-3 py-1.5 shadow-md backdrop-blur-md">
        {[
          { label: "<15%", color: "#10b981" },
          { label: "15–30%", color: "#0ea5e9" },
          { label: "30–50%", color: "#f59e0b" },
          { label: "50–70%", color: "#f43f5e" },
          { label: "≥70%", color: "#e11d48" },
        ].map((item) => (
          <span key={item.label} className="inline-flex items-center gap-1 font-mono text-[10px] text-muted">
            <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: item.color }} />
            {item.label}
          </span>
        ))}
        <span className="hidden font-mono text-[10px] text-ink sm:inline">
          • {countries.length} reporting
        </span>
      </div>

      <motion.svg
        key={stratumLabel}
        initial={{ opacity: 0.55 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.35 }}
        viewBox="0 0 960 460"
        className="h-[340px] w-full select-none transition-transform duration-300 ease-out sm:h-[430px] lg:h-[470px]"
        style={{ transform: `scale(${zoom})`, transformOrigin: "center center" }}
        role="img"
        aria-label={`World antimicrobial resistance map for ${stratumLabel}`}
      >
        <defs>
          <radialGradient id="amrMapGlow" cx="50%" cy="45%" r="58%">
            <stop offset="0%" stopColor="rgba(34,211,238,0.11)" />
            <stop offset="60%" stopColor="rgba(16,185,129,0.03)" />
            <stop offset="100%" stopColor="transparent" />
          </radialGradient>
        </defs>
        <rect width="960" height="460" fill="url(#amrMapGlow)" />
        <g>
          {features.map((feat, idx) => {
            const rawId = String(feat.id ?? "").padStart(3, "0");
            const iso3 = ISO_NUMERIC_TO_ALPHA3[rawId] || "";
            const datum = iso3 ? lookup.get(iso3) : undefined;
            const d = pathGen(feat) || "";
            const isHovered = hovered?.iso3 === iso3 && iso3 !== "";
            const isSelected = selected?.country_code === iso3 && iso3 !== "";
            return (
              <path
                key={`${rawId}-${idx}`}
                d={d}
                fill={getResistanceFill(datum?.resistance_pct)}
                fillOpacity={
                  datum
                    ? isSelected || isHovered
                      ? 1
                      : selected
                      ? 0.55
                      : 0.88
                    : 0.32
                }
                stroke={
                  isSelected
                    ? "#ffffff"
                    : isHovered
                    ? "#22d3ee"
                    : "rgba(148,163,184,0.28)"
                }
                strokeWidth={isSelected ? 1.8 : isHovered ? 1.4 : 0.55}
                className={datum ? "cursor-pointer transition-all duration-200" : "transition-all"}
                onMouseEnter={() =>
                  setHovered({
                    name: datum?.country_name || feat.properties?.name || "Unknown",
                    iso3: iso3 || rawId,
                    datum,
                  })
                }
                onMouseLeave={() => setHovered(null)}
                onClick={() => {
                  if (!datum) return;
                  const next = selected?.country_code === datum.country_code ? null : datum;
                  setSelected(next);
                  onSelectCountry?.(next);
                }}
              />
            );
          })}
        </g>
      </motion.svg>

      {/* Smooth Animated Hover / Pinned Country Telemetry Card */}
      <AnimatePresence>
        {activeDisplay && (
          <motion.div
            key={activeDisplay.iso3}
            initial={{ opacity: 0, y: -6, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.96 }}
            transition={{ duration: 0.16 }}
            className="absolute right-3 top-3 z-20 w-64 rounded-xl border border-accent/45 bg-surface/95 p-3.5 shadow-2xl backdrop-blur-xl"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  {selected && !hovered && <Crosshair className="h-3 w-3 text-accent" />}
                  <p className="truncate font-display text-xs font-semibold text-ink">
                    {activeDisplay.name}
                  </p>
                </div>
                <p className="font-mono text-[10px] text-muted">
                  {activeDisplay.iso3}
                  {activeDisplay.datum ? ` • ${activeDisplay.datum.who_region_code}` : ""}
                </p>
              </div>
              <div className="flex items-center gap-1">
                {activeDisplay.datum?.severity && (
                  <SeverityBadge severity={activeDisplay.datum.severity} />
                )}
                {selected && !hovered && (
                  <button
                    type="button"
                    onClick={() => {
                      setSelected(null);
                      onSelectCountry?.(null);
                    }}
                    aria-label="Clear selected country"
                    className="rounded p-0.5 text-muted hover:text-ink"
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>
            </div>

            {activeDisplay.datum ? (
              <div className="mt-2.5 space-y-1.5 border-t border-line pt-2 font-mono text-[11px]">
                <div className="flex justify-between">
                  <span className="text-muted">Rate ({activeDisplay.datum.year})</span>
                  <span className="font-bold text-ink">
                    {activeDisplay.datum.resistance_pct.toFixed(1)}%
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-elevated">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${Math.min(100, activeDisplay.datum.resistance_pct)}%`,
                      backgroundColor: getResistanceFill(activeDisplay.datum.resistance_pct),
                    }}
                  />
                </div>
                {activeDisplay.datum.amr_risk_index !== null && (
                  <div className="flex justify-between">
                    <span className="text-muted">Risk Index</span>
                    <span className="font-semibold text-accent">
                      {activeDisplay.datum.amr_risk_index.toFixed(1)} / 100
                    </span>
                  </div>
                )}
                {activeDisplay.datum.has_isolate_denominator && activeDisplay.datum.n_tested !== null && (
                  <div className="flex justify-between text-[10px]">
                    <span className="text-muted">Tested</span>
                    <span className="text-ink">
                      n={activeDisplay.datum.n_tested.toLocaleString()} (95% CI{" "}
                      {activeDisplay.datum.wilson_ci95_low_pct?.toFixed(0)}–
                      {activeDisplay.datum.wilson_ci95_high_pct?.toFixed(0)}%)
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <p className="mt-2 border-t border-line pt-2 font-mono text-[10px] text-muted">
                No report in this stratum
              </p>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
