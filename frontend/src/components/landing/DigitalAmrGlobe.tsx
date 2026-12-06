import React, { useEffect, useMemo, useRef, useState } from "react";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import worldAtlas from "world-atlas/countries-110m.json";

interface DigitalAmrGlobeProps {
  entering: boolean;
  isDark: boolean;
  reducedMotion: boolean;
}

interface Vec3 {
  x: number;
  y: number;
  z: number;
}

interface HubNode {
  id: string;
  label: string;
  lat: number;
  lon: number;
  primary: boolean;
  vec: Vec3;
}

interface AmbientParticle {
  angle: number;
  radiusFactor: number;
  speed: number;
  size: number;
  alpha: number;
  radialBias: number;
}

const DEG2RAD = Math.PI / 180;

function latLonToVec3(lat: number, lon: number): Vec3 {
  const phi = (90 - lat) * DEG2RAD;
  const theta = (lon + 180) * DEG2RAD;
  return {
    x: -Math.sin(phi) * Math.cos(theta),
    y: Math.cos(phi),
    z: Math.sin(phi) * Math.sin(theta),
  };
}

function rotatePoint(p: Vec3, rotY: number, rotX: number): Vec3 {
  const cosY = Math.cos(rotY);
  const sinY = Math.sin(rotY);
  const x1 = p.x * cosY + p.z * sinY;
  const z1 = -p.x * sinY + p.z * cosY;

  const cosX = Math.cos(rotX);
  const sinX = Math.sin(rotX);
  const y2 = p.y * cosX - z1 * sinX;
  const z2 = p.y * sinX + z1 * cosX;

  return { x: x1, y: y2, z: z2 };
}

function slerpArc(a: Vec3, b: Vec3, steps: number, lift: number): Vec3[] {
  const dot = Math.max(-1, Math.min(1, a.x * b.x + a.y * b.y + a.z * b.z));
  const omega = Math.acos(dot);
  const sinOmega = Math.sin(omega);
  const pts: Vec3[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    let x: number;
    let y: number;
    let z: number;
    if (sinOmega < 1e-4) {
      x = a.x + (b.x - a.x) * t;
      y = a.y + (b.y - a.y) * t;
      z = a.z + (b.z - a.z) * t;
    } else {
      const w0 = Math.sin((1 - t) * omega) / sinOmega;
      const w1 = Math.sin(t * omega) / sinOmega;
      x = a.x * w0 + b.x * w1;
      y = a.y * w0 + b.y * w1;
      z = a.z * w0 + b.z * w1;
    }
    const altitude = 1 + Math.sin(Math.PI * t) * lift;
    const len = Math.hypot(x, y, z) || 1;
    pts.push({
      x: (x / len) * altitude,
      y: (y / len) * altitude,
      z: (z / len) * altitude,
    });
  }
  return pts;
}

// Conceptual WHO Regional surveillance reference coordinates (no fabricated clinical stats)
const WHO_HUB_DEFS: Array<{ id: string; label: string; lat: number; lon: number; primary: boolean }> = [
  { id: "EUR", label: "WHO EUR", lat: 46.2, lon: 6.1, primary: true },
  { id: "AMR", label: "WHO AMR", lat: 38.9, lon: -77.0, primary: true },
  { id: "AFR", label: "WHO AFR", lat: -4.3, lon: 15.3, primary: true },
  { id: "EMR", label: "WHO EMR", lat: 30.0, lon: 31.2, primary: true },
  { id: "SEAR", label: "WHO SEAR", lat: 28.6, lon: 77.2, primary: true },
  { id: "WPR", label: "WHO WPR", lat: 14.6, lon: 121.0, primary: true },
  { id: "TYO", label: "APAC", lat: 35.7, lon: 139.7, primary: false },
  { id: "SAO", label: "LATAM", lat: -23.5, lon: -46.6, primary: false },
  { id: "SYD", label: "OCEANIA", lat: -33.9, lon: 151.2, primary: false },
  { id: "NBO", label: "E-AFR", lat: -1.3, lon: 36.8, primary: false },
  { id: "LON", label: "N-EUR", lat: 51.5, lon: -0.1, primary: false },
  { id: "TOR", label: "N-AMR", lat: 43.7, lon: -79.4, primary: false },
];

const NETWORK_LINKS: Array<[string, string]> = [
  ["EUR", "AMR"],
  ["EUR", "EMR"],
  ["EUR", "AFR"],
  ["EUR", "SEAR"],
  ["EMR", "SEAR"],
  ["EMR", "AFR"],
  ["SEAR", "WPR"],
  ["WPR", "TYO"],
  ["WPR", "SYD"],
  ["AMR", "SAO"],
  ["AMR", "TOR"],
  ["LON", "EUR"],
  ["AFR", "NBO"],
  ["NBO", "SEAR"],
  ["TYO", "AMR"],
];

function buildEarthLandPoints(): Vec3[] {
  const pts: Vec3[] = [];
  try {
    const topo = worldAtlas as unknown as Topology<{ countries: GeometryCollection }>;
    const geo = feature(topo, topo.objects.countries);
    const seen = new Set<string>();

    const addCoord = (lon: number, lat: number) => {
      // Quantize to ~2.4 degree grid for an even holographic dot-matrix density
      const qLat = Math.round(lat / 2.4) * 2.4;
      const qLon = Math.round(lon / 2.4) * 2.4;
      const key = `${qLat},${qLon}`;
      if (seen.has(key)) return;
      seen.add(key);
      pts.push(latLonToVec3(qLat, qLon));
    };

    const walkRing = (ring: number[][]) => {
      for (let i = 0; i < ring.length; i++) {
        const [lon, lat] = ring[i];
        addCoord(lon, lat);
        if (i + 1 < ring.length) {
          const [nLon, nLat] = ring[i + 1];
          const d = Math.hypot(nLon - lon, nLat - lat);
          if (d > 3.5 && d < 45) {
            const sub = Math.min(8, Math.ceil(d / 3));
            for (let s = 1; s < sub; s++) {
              const f = s / sub;
              addCoord(lon + (nLon - lon) * f, lat + (nLat - lat) * f);
            }
          }
        }
      }
    };

    for (const f of geo.features) {
      const geom = f.geometry;
      if (!geom) continue;
      if (geom.type === "Polygon") {
        geom.coordinates.forEach((ring) => walkRing(ring));
      } else if (geom.type === "MultiPolygon") {
        geom.coordinates.forEach((poly) => poly.forEach((ring) => walkRing(ring)));
      }
    }
  } catch {
    // Fallback Fibonacci sphere lattice if topojson fails
    for (let i = 0; i < 650; i++) {
      const lat = Math.asin(-1 + (2 * i) / 650) / DEG2RAD;
      const lon = ((i * 137.5) % 360) - 180;
      pts.push(latLonToVec3(lat, lon));
    }
  }
  return pts;
}

const SvgGlobeFallback: React.FC<{ isDark: boolean; entering: boolean }> = ({
  isDark,
  entering,
}) => (
  <div
    className="relative flex h-full w-full items-center justify-center"
    aria-label="Global AMR Surveillance Digital Earth"
    role="img"
  >
    <svg viewBox="0 0 500 500" className="h-full w-full overflow-visible">
      <defs>
        <radialGradient id="fallbackGlobeCore" cx="38%" cy="34%" r="65%">
          <stop offset="0%" stopColor={isDark ? "#0e2a4a" : "#dbeafe"} />
          <stop offset="65%" stopColor={isDark ? "#06142a" : "#bfdbfe"} />
          <stop offset="100%" stopColor={isDark ? "#030816" : "#93c5fd"} />
        </radialGradient>
        <radialGradient id="fallbackGlow" cx="50%" cy="50%" r="50%">
          <stop offset="62%" stopColor={isDark ? "rgba(34,211,238,0.28)" : "rgba(2,132,199,0.2)"} />
          <stop offset="100%" stopColor="rgba(34,211,238,0)" />
        </radialGradient>
      </defs>

      <circle
        cx="250"
        cy="250"
        r={entering ? 236 : 220}
        fill="url(#fallbackGlow)"
        className="transition-all duration-700"
      />
      <circle
        cx="250"
        cy="250"
        r="168"
        fill="url(#fallbackGlobeCore)"
        stroke={isDark ? "rgba(56,189,248,0.5)" : "rgba(2,132,199,0.5)"}
        strokeWidth="1.5"
      />
      {/* Wireframe latitude/longitude arcs */}
      {[-105, -55, 0, 55, 105].map((dy) => {
        const rx = Math.sqrt(Math.max(1, 168 * 168 - dy * dy));
        return (
          <ellipse
            key={dy}
            cx="250"
            cy={250 + dy}
            rx={rx}
            ry={rx * 0.24}
            fill="none"
            stroke={isDark ? "rgba(56,189,248,0.18)" : "rgba(2,132,199,0.22)"}
            strokeWidth="1"
          />
        );
      })}
      {[42, 95, 145].map((rx) => (
        <ellipse
          key={rx}
          cx="250"
          cy="250"
          rx={rx}
          ry="168"
          fill="none"
          stroke={isDark ? "rgba(56,189,248,0.16)" : "rgba(2,132,199,0.2)"}
          strokeWidth="1"
        />
      ))}
      {/* Glowing surveillance network arcs */}
      <path
        d="M 150 185 Q 250 95 348 188"
        fill="none"
        stroke={isDark ? "#22d3ee" : "#0284c7"}
        strokeWidth="2"
        strokeDasharray="6 6"
      />
      <path
        d="M 175 292 Q 260 220 355 268"
        fill="none"
        stroke={isDark ? "#38bdf8" : "#0369a1"}
        strokeWidth="1.8"
      />
      <path
        d="M 248 164 Q 305 235 288 320"
        fill="none"
        stroke={isDark ? "#34d399" : "#059669"}
        strokeWidth="1.6"
      />
      {[
        [150, 185],
        [248, 164],
        [348, 188],
        [175, 292],
        [355, 268],
        [288, 320],
      ].map(([cx, cy], i) => (
        <g key={i}>
          <circle cx={cx} cy={cy} r="7" fill={isDark ? "rgba(34,211,238,0.24)" : "rgba(2,132,199,0.2)"} />
          <circle cx={cx} cy={cy} r="3.2" fill={isDark ? "#67e8f9" : "#0284c7"} />
        </g>
      ))}
    </svg>
  </div>
);

export const DigitalAmrGlobe: React.FC<DigitalAmrGlobeProps> = ({
  entering,
  isDark,
  reducedMotion,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const enteringRef = useRef(entering);
  const pointerTargetRef = useRef({ x: 0, y: 0 });
  const [canvasFailed, setCanvasFailed] = useState(false);

  enteringRef.current = entering;

  const landPoints = useMemo(() => buildEarthLandPoints(), []);

  const hubs = useMemo<HubNode[]>(
    () =>
      WHO_HUB_DEFS.map((h) => ({
        ...h,
        vec: latLonToVec3(h.lat, h.lon),
      })),
    []
  );

  const arcs = useMemo(() => {
    const byId = new Map(hubs.map((h) => [h.id, h]));
    return NETWORK_LINKS.map(([aId, bId], idx) => {
      const a = byId.get(aId);
      const b = byId.get(bId);
      if (!a || !b) return null;
      return {
        points: slerpArc(a.vec, b.vec, 32, 0.16 + (idx % 3) * 0.045),
        phase: (idx * 0.17) % 1,
        speed: 0.18 + (idx % 4) * 0.045,
      };
    }).filter((x): x is NonNullable<typeof x> => x !== null);
  }, [hubs]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      ctx = null;
    }

    if (!ctx) {
      setCanvasFailed(true);
      return;
    }

    // Seed deterministic ambient orbital/converging particles
    const particles: AmbientParticle[] = Array.from({ length: 110 }, (_, i) => ({
      angle: ((i * 137.508) % 360) * DEG2RAD,
      radiusFactor: 1.08 + ((i * 29) % 100) / 105,
      speed: (0.0014 + (i % 7) * 0.00035) * (i % 2 === 0 ? 1 : -1),
      size: 1.1 + (i % 4) * 0.55,
      alpha: 0.25 + (i % 5) * 0.14,
      radialBias: (i % 10) / 10,
    }));

    let rafId = 0;
    let rotY = -0.35; // Initial longitude framing Europe/Africa/EMR/Asia
    let rotX = 0.24;
    let speedBoost = 1;
    let glowBoost = 0;
    let convergeProgress = 0;
    let time = 0;
    let lastTs = performance.now();

    const resize = () => {
      const parent = canvas.parentElement;
      if (!parent) return;
      const rect = parent.getBoundingClientRect();
      const size = Math.max(240, Math.min(rect.width || 520, 620));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(size * dpr);
      canvas.height = Math.round(size * dpr);
      canvas.style.width = `${size}px`;
      canvas.style.height = `${size}px`;
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    const drawFrame = (now: number) => {
      const dt = Math.min(0.05, (now - lastTs) / 1000);
      lastTs = now;

      const isEntering = enteringRef.current;

      if (isEntering) {
        speedBoost += (6.8 - speedBoost) * Math.min(1, dt * 4.5);
        glowBoost += (1 - glowBoost) * Math.min(1, dt * 3.8);
        convergeProgress = Math.min(1, convergeProgress + dt * 1.15);
      } else {
        speedBoost += (1 - speedBoost) * Math.min(1, dt * 3);
        glowBoost += (0 - glowBoost) * Math.min(1, dt * 3);
        convergeProgress = Math.max(0, convergeProgress - dt * 2);
      }

      if (!reducedMotion) {
        rotY += dt * 0.17 * speedBoost;
        time += dt * (1 + glowBoost * 2.2);
      }

      const targetRotX = 0.24 + pointerTargetRef.current.y * 0.16;
      rotX += (targetRotX - rotX) * Math.min(1, dt * 4);

      const width = canvas.width / Math.min(window.devicePixelRatio || 1, 2);
      const height = canvas.height / Math.min(window.devicePixelRatio || 1, 2);
      const cx = width / 2;
      const cy = height / 2;
      const radius = width * 0.335;

      ctx!.clearRect(0, 0, width, height);

      // 1. Deep Atmospheric Outer Halo
      const haloRadius = radius * (1.42 + glowBoost * 0.24);
      const halo = ctx!.createRadialGradient(cx, cy, radius * 0.72, cx, cy, haloRadius);
      if (isDark) {
        halo.addColorStop(0, `rgba(14, 165, 233, ${0.22 + glowBoost * 0.34})`);
        halo.addColorStop(0.55, `rgba(34, 211, 238, ${0.1 + glowBoost * 0.2})`);
        halo.addColorStop(1, "rgba(2, 6, 23, 0)");
      } else {
        halo.addColorStop(0, `rgba(2, 132, 199, ${0.18 + glowBoost * 0.26})`);
        halo.addColorStop(0.55, `rgba(14, 165, 233, ${0.08 + glowBoost * 0.16})`);
        halo.addColorStop(1, "rgba(238, 245, 252, 0)");
      }
      ctx!.fillStyle = halo;
      ctx!.beginPath();
      ctx!.arc(cx, cy, haloRadius, 0, Math.PI * 2);
      ctx!.fill();

      // 2. Converging / Orbiting Ambient Data Particles
      for (const p of particles) {
        if (!reducedMotion) {
          p.angle += p.speed * (isEntering ? 3.2 : 1) * (dt * 60);
        }
        const effectiveRadius =
          radius *
          (p.radiusFactor * (1 - convergeProgress * 0.86) +
            convergeProgress * 0.12 * p.radialBias);
        const px = cx + Math.cos(p.angle) * effectiveRadius;
        const py = cy + Math.sin(p.angle) * effectiveRadius * 0.92;

        if (convergeProgress > 0.04) {
          // Radial converging motion streak toward globe center
          const tailFactor = 1 + convergeProgress * 0.24;
          const tx = cx + Math.cos(p.angle) * effectiveRadius * tailFactor;
          const ty = cy + Math.sin(p.angle) * effectiveRadius * 0.92 * tailFactor;
          ctx!.strokeStyle = isDark
            ? `rgba(103, 232, 249, ${Math.min(0.95, p.alpha + convergeProgress * 0.55)})`
            : `rgba(2, 132, 199, ${Math.min(0.85, p.alpha + convergeProgress * 0.45)})`;
          ctx!.lineWidth = p.size * 0.9;
          ctx!.beginPath();
          ctx!.moveTo(tx, ty);
          ctx!.lineTo(px, py);
          ctx!.stroke();
        }

        ctx!.fillStyle = isDark
          ? `rgba(56, 189, 248, ${Math.min(1, p.alpha + glowBoost * 0.45)})`
          : `rgba(2, 132, 199, ${Math.min(0.9, p.alpha + glowBoost * 0.35)})`;
        ctx!.beginPath();
        ctx!.arc(px, py, p.size * (1 + glowBoost * 0.35), 0, Math.PI * 2);
        ctx!.fill();
      }

      // 3. Tilted Outer Holographic Orbital Ring
      ctx!.save();
      ctx!.translate(cx, cy);
      ctx!.rotate(-0.26);
      ctx!.strokeStyle = isDark
        ? `rgba(56, 189, 248, ${0.18 + glowBoost * 0.32})`
        : `rgba(2, 132, 199, ${0.2 + glowBoost * 0.25})`;
      ctx!.lineWidth = 1.1;
      ctx!.setLineDash([5, 7]);
      ctx!.beginPath();
      ctx!.ellipse(0, 0, radius * 1.24, radius * 0.36, 0, 0, Math.PI * 2);
      ctx!.stroke();
      ctx!.setLineDash([]);
      ctx!.restore();

      // 4. Core Digital Ocean Sphere
      const sphereGrad = ctx!.createRadialGradient(
        cx - radius * 0.32,
        cy - radius * 0.32,
        radius * 0.1,
        cx,
        cy,
        radius
      );
      if (isDark) {
        sphereGrad.addColorStop(0, `rgba(14, 48, 86, ${0.95})`);
        sphereGrad.addColorStop(0.55, "rgba(7, 21, 46, 0.96)");
        sphereGrad.addColorStop(1, "rgba(2, 8, 22, 0.98)");
      } else {
        sphereGrad.addColorStop(0, "#eff6ff");
        sphereGrad.addColorStop(0.6, "#dbeafe");
        sphereGrad.addColorStop(1, "#bfdbfe");
      }

      ctx!.fillStyle = sphereGrad;
      ctx!.beginPath();
      ctx!.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx!.fill();

      // 5. Spherical Graticule (Subtle Latitude & Longitude Wireframe)
      ctx!.strokeStyle = isDark
        ? `rgba(56, 189, 248, ${0.09 + glowBoost * 0.08})`
        : `rgba(2, 132, 199, ${0.11 + glowBoost * 0.07})`;
      ctx!.lineWidth = 0.85;

      for (let lat = -60; lat <= 60; lat += 30) {
        ctx!.beginPath();
        let started = false;
        for (let lon = -180; lon <= 180; lon += 10) {
          const r = rotatePoint(latLonToVec3(lat, lon), rotY, rotX);
          if (r.z > -0.05) {
            const x = cx + r.x * radius;
            const y = cy - r.y * radius;
            if (!started) {
              ctx!.moveTo(x, y);
              started = true;
            } else {
              ctx!.lineTo(x, y);
            }
          } else {
            started = false;
          }
        }
        ctx!.stroke();
      }

      for (let lon = -180; lon < 180; lon += 30) {
        ctx!.beginPath();
        let started = false;
        for (let lat = -85; lat <= 85; lat += 8) {
          const r = rotatePoint(latLonToVec3(lat, lon), rotY, rotX);
          if (r.z > -0.05) {
            const x = cx + r.x * radius;
            const y = cy - r.y * radius;
            if (!started) {
              ctx!.moveTo(x, y);
              started = true;
            } else {
              ctx!.lineTo(x, y);
            }
          } else {
            started = false;
          }
        }
        ctx!.stroke();
      }

      // 6. Real Earth Continents (Glowing 3D Holographic Dot-Matrix)
      for (let i = 0; i < landPoints.length; i++) {
        const r = rotatePoint(landPoints[i], rotY, rotX);
        if (r.z < -0.18) continue;

        const px = cx + r.x * radius;
        const py = cy - r.y * radius;
        const depth = Math.max(0, (r.z + 0.18) / 1.18);
        const dotSize = 1.05 + depth * 1.15;

        if (isDark) {
          const alpha = 0.14 + depth * (0.72 + glowBoost * 0.22);
          ctx!.fillStyle =
            depth > 0.65
              ? `rgba(103, 232, 249, ${Math.min(1, alpha)})`
              : `rgba(56, 189, 248, ${Math.min(1, alpha * 0.85)})`;
        } else {
          const alpha = 0.2 + depth * (0.68 + glowBoost * 0.2);
          ctx!.fillStyle =
            depth > 0.65
              ? `rgba(2, 132, 199, ${Math.min(1, alpha)})`
              : `rgba(3, 105, 161, ${Math.min(1, alpha * 0.8)})`;
        }
        ctx!.beginPath();
        ctx!.arc(px, py, dotSize, 0, Math.PI * 2);
        ctx!.fill();
      }

      // 7. 3D Elevated Global Network Connections & Traveling Data Pulses
      for (const arc of arcs) {
        const projected = arc.points.map((pt) => {
          const r = rotatePoint(pt, rotY, rotX);
          return { x: cx + r.x * radius, y: cy - r.y * radius, z: r.z };
        });

        ctx!.beginPath();
        let penDown = false;
        for (const p of projected) {
          if (p.z > -0.1) {
            if (!penDown) {
              ctx!.moveTo(p.x, p.y);
              penDown = true;
            } else {
              ctx!.lineTo(p.x, p.y);
            }
          } else {
            penDown = false;
          }
        }
        ctx!.strokeStyle = isDark
          ? `rgba(34, 211, 238, ${0.34 + glowBoost * 0.42})`
          : `rgba(2, 132, 199, ${0.36 + glowBoost * 0.35})`;
        ctx!.lineWidth = 1.2 + glowBoost * 0.8;
        ctx!.stroke();

        // Animated light packet traveling along the great-circle arc
        const pulseT = (time * arc.speed + arc.phase) % 1;
        const idx = Math.min(projected.length - 1, Math.floor(pulseT * (projected.length - 1)));
        const pkt = projected[idx];
        if (pkt && pkt.z > 0.05) {
          const pktGlow = ctx!.createRadialGradient(pkt.x, pkt.y, 0.5, pkt.x, pkt.y, 8 + glowBoost * 5);
          pktGlow.addColorStop(0, isDark ? "rgba(165, 243, 252, 0.98)" : "rgba(2, 132, 199, 0.95)");
          pktGlow.addColorStop(0.5, isDark ? "rgba(34, 211, 238, 0.45)" : "rgba(14, 165, 233, 0.4)");
          pktGlow.addColorStop(1, "rgba(34, 211, 238, 0)");
          ctx!.fillStyle = pktGlow;
          ctx!.beginPath();
          ctx!.arc(pkt.x, pkt.y, 8 + glowBoost * 5, 0, Math.PI * 2);
          ctx!.fill();
        }
      }

      // 8. WHO Regional Surveillance Hub Beacons
      for (const hub of hubs) {
        const r = rotatePoint(hub.vec, rotY, rotX);
        if (r.z < 0.05) continue;

        const hx = cx + r.x * radius;
        const hy = cy - r.y * radius;
        const pulse = 0.5 + 0.5 * Math.sin(time * 2.8 + hub.lon);
        const beaconR = (hub.primary ? 4.2 : 2.6) * (1 + glowBoost * 0.35);

        // Outer pulse halo
        ctx!.strokeStyle = isDark
          ? `rgba(52, 211, 153, ${0.3 + pulse * 0.45})`
          : `rgba(5, 150, 105, ${0.32 + pulse * 0.4})`;
        ctx!.lineWidth = 1.2;
        ctx!.beginPath();
        ctx!.arc(hx, hy, beaconR + 3 + pulse * 4.5, 0, Math.PI * 2);
        ctx!.stroke();

        // Bright core beacon
        ctx!.fillStyle = hub.primary
          ? isDark
            ? "#67e8f9"
            : "#0284c7"
          : isDark
          ? "#38bdf8"
          : "#0369a1";
        ctx!.beginPath();
        ctx!.arc(hx, hy, beaconR * 0.72, 0, Math.PI * 2);
        ctx!.fill();

        if (hub.primary && r.z > 0.38) {
          ctx!.font = "600 9.5px 'JetBrains Mono', monospace";
          ctx!.fillStyle = isDark
            ? `rgba(224, 242, 254, ${Math.min(0.95, r.z * 0.9)})`
            : `rgba(15, 23, 42, ${Math.min(0.9, r.z * 0.85)})`;
          ctx!.fillText(hub.id, hx + 8, hy + 3);
        }
      }

      // 9. Atmospheric Fresnel Rim Edge
      const rim = ctx!.createRadialGradient(cx, cy, radius * 0.82, cx, cy, radius * 1.03);
      if (isDark) {
        rim.addColorStop(0, "rgba(34, 211, 238, 0)");
        rim.addColorStop(0.82, `rgba(56, 189, 248, ${0.22 + glowBoost * 0.38})`);
        rim.addColorStop(1, `rgba(165, 243, 252, ${0.52 + glowBoost * 0.35})`);
      } else {
        rim.addColorStop(0, "rgba(2, 132, 199, 0)");
        rim.addColorStop(0.84, `rgba(2, 132, 199, ${0.22 + glowBoost * 0.32})`);
        rim.addColorStop(1, `rgba(14, 165, 233, ${0.42 + glowBoost * 0.3})`);
      }
      ctx!.strokeStyle = rim;
      ctx!.lineWidth = 2.4 + glowBoost * 2.2;
      ctx!.beginPath();
      ctx!.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx!.stroke();

      if (!reducedMotion || isEntering) {
        rafId = requestAnimationFrame(drawFrame);
      }
    };

    rafId = requestAnimationFrame(drawFrame);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    };
  }, [arcs, hubs, isDark, landPoints, reducedMotion]);

  if (canvasFailed) {
    return <SvgGlobeFallback isDark={isDark} entering={entering} />;
  }

  return (
    <div
      className="relative flex h-full w-full items-center justify-center select-none"
      onPointerMove={(e) => {
        if (reducedMotion) return;
        const rect = e.currentTarget.getBoundingClientRect();
        const nx = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
        const ny = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
        pointerTargetRef.current = { x: nx, y: ny };
      }}
      onPointerLeave={() => {
        pointerTargetRef.current = { x: 0, y: 0 };
      }}
    >
      {/* Subtle CSS Orbital Telemetry Rings around the 3D Globe */}
      <div
        aria-hidden="true"
        className={`orbit-ring-slow pointer-events-none absolute inset-4 rounded-full border border-dashed transition-all duration-700 ${
          isDark ? "border-cyan-400/20" : "border-sky-600/20"
        } ${entering ? "scale-125 border-cyan-300/60 opacity-100" : "opacity-75"}`}
      />
      <div
        aria-hidden="true"
        className={`orbit-ring-reverse pointer-events-none absolute inset-10 rounded-full border border-dotted transition-all duration-700 ${
          isDark ? "border-sky-400/20" : "border-sky-700/20"
        } ${entering ? "scale-110 border-sky-300/60" : ""}`}
      />

      <canvas
        ref={canvasRef}
        aria-label="Interactive 3D Digital Earth representing Global AMR Surveillance Network"
        role="img"
        className="relative z-10 max-h-full max-w-full"
      />
    </div>
  );
};
