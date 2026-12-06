import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Activity, ArrowRight, Moon, ShieldCheck, Sun } from "lucide-react";
import { useTheme } from "../context/ThemeContext";
import type { SystemHealthResponse } from "../types/api";
import { DigitalAmrGlobe } from "../components/landing/DigitalAmrGlobe";
import { AiConnectionStatusBadge } from "../components/common/StatusBadge";

const DATA_STREAM_COLUMNS = [
  { left: "7%", delay: "0s", duration: "10s", height: "120px" },
  { left: "19%", delay: "2.4s", duration: "12s", height: "90px" },
  { left: "34%", delay: "4.1s", duration: "9.5s", height: "140px" },
  { left: "63%", delay: "1.2s", duration: "11s", height: "110px" },
  { left: "78%", delay: "3.5s", duration: "8.8s", height: "130px" },
  { left: "92%", delay: "0.7s", duration: "10.5s", height: "95px" },
];

export const LandingPage: React.FC<{
  health: SystemHealthResponse | null;
}> = ({ health }) => {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const prefersReduced = useReducedMotion() ?? false;
  const isDark = theme === "dark";

  const [isEntering, setIsEntering] = useState(false);

  useEffect(() => {
    if (!isEntering) return;
    const delayMs = prefersReduced ? 180 : 1080;
    const timer = window.setTimeout(() => {
      navigate("/app/overview", { state: { fromPortal: true } });
    }, delayMs);
    return () => window.clearTimeout(timer);
  }, [isEntering, navigate, prefersReduced]);

  const handleEnter = () => {
    if (isEntering) return;
    setIsEntering(true);
  };

  return (
    <div
      className={`relative flex min-h-screen w-full flex-col overflow-hidden transition-colors duration-300 ${
        isDark
          ? "bg-[#020612] text-slate-100"
          : "bg-[#eef5fc] text-slate-900"
      }`}
    >
      {/* Background Layer 1: Deep Atmospheric Radial Lighting */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
        <div
          className={`absolute inset-0 ${
            isDark
              ? "bg-[radial-gradient(ellipse_at_72%_48%,rgba(14,165,233,0.18)_0%,rgba(2,6,18,0.88)_55%,#020612_100%)]"
              : "bg-[radial-gradient(ellipse_at_72%_48%,rgba(2,132,199,0.16)_0%,rgba(238,245,252,0.88)_58%,#eef5fc_100%)]"
          }`}
        />
        <div
          className={`ambient-orb absolute -left-32 top-1/4 h-[460px] w-[460px] rounded-full blur-[120px] ${
            isDark ? "bg-cyan-500/12" : "bg-sky-500/12"
          }`}
        />
        <div
          className={`ambient-orb absolute right-[-10%] bottom-[-12%] h-[520px] w-[520px] rounded-full blur-[130px] ${
            isDark ? "bg-blue-600/14" : "bg-cyan-500/12"
          }`}
          style={{ animationDelay: "3.5s" }}
        />

        {/* Background Layer 2: Subtle Telemetry Grid */}
        <div
          className={`absolute inset-0 opacity-75 ${
            isDark ? "landing-grid-bg" : "landing-grid-bg-light"
          }`}
          style={{
            maskImage:
              "radial-gradient(ellipse 85% 75% at 50% 50%, black 35%, transparent 100%)",
            WebkitMaskImage:
              "radial-gradient(ellipse 85% 75% at 50% 50%, black 35%, transparent 100%)",
          }}
        />

        {/* Background Layer 3: Subtle Vertical Data-Stream Filaments */}
        {DATA_STREAM_COLUMNS.map((col, idx) => (
          <span
            key={idx}
            className="data-stream-line absolute top-0 w-px"
            style={{
              left: col.left,
              height: col.height,
              animationDelay: col.delay,
              animationDuration: col.duration,
              background: isDark
                ? "linear-gradient(to bottom, transparent, rgba(34,211,238,0.45), transparent)"
                : "linear-gradient(to bottom, transparent, rgba(2,132,199,0.38), transparent)",
            }}
          />
        ))}
      </div>

      {/* Minimal Cinematic Top Bar */}
      <motion.header
        animate={isEntering ? { opacity: 0, y: -12 } : { opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
        className="relative z-20 mx-auto flex w-full max-w-[1400px] items-center justify-between px-5 py-5 sm:px-8 lg:px-12"
      >
        <div className="flex items-center gap-3">
          <div
            className={`relative flex h-10 w-10 items-center justify-center rounded-xl border shadow-lg ${
              isDark
                ? "border-cyan-400/35 bg-cyan-500/15 text-cyan-300 shadow-cyan-500/15"
                : "border-sky-600/30 bg-sky-500/15 text-sky-700 shadow-sky-500/10"
            }`}
          >
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <span className="block font-display text-base font-bold tracking-wider">
              AMR-INTEL
            </span>
            <span
              className={`block font-mono text-[10px] uppercase tracking-[0.22em] ${
                isDark ? "text-cyan-300/75" : "text-sky-700/80"
              }`}
            >
              Global Health Intelligence
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          {health?.ai_connection_status && (
            <div className="hidden sm:block">
              <AiConnectionStatusBadge status={health.ai_connection_status} compact />
            </div>
          )}

          <motion.button
            type="button"
            whileHover={{ scale: 1.06 }}
            whileTap={{ scale: 0.94 }}
            onClick={toggleTheme}
            aria-label={
              isDark
                ? "Switch to Light Clinical Mode"
                : "Switch to Dark Clinical Command Center"
            }
            className={`flex h-9 w-9 items-center justify-center rounded-xl border backdrop-blur-md transition ${
              isDark
                ? "border-slate-700/80 bg-slate-900/70 text-slate-300 hover:border-cyan-400/50 hover:text-cyan-300"
                : "border-slate-300/90 bg-white/80 text-slate-700 hover:border-sky-500/50 hover:text-sky-700"
            }`}
          >
            {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </motion.button>
        </div>
      </motion.header>

      {/* Main Cinematic Hero Stage */}
      <main className="relative z-10 mx-auto flex w-full max-w-[1400px] flex-1 flex-col justify-center px-5 pb-10 pt-4 sm:px-8 lg:px-12">
        <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12 lg:gap-6">
          {/* Left Focal Narrative Column */}
          <motion.div
            initial={{ opacity: 0, y: 22 }}
            animate={
              isEntering
                ? { opacity: 0, x: prefersReduced ? 0 : -28, scale: 0.96 }
                : { opacity: 1, x: 0, y: 0, scale: 1 }
            }
            transition={{ duration: isEntering ? 0.55 : 0.7, ease: [0.22, 1, 0.36, 1] }}
            className="order-2 flex flex-col items-center text-center lg:order-1 lg:col-span-6 lg:items-start lg:text-left"
          >
            {/* Eyebrow Pill */}
            <div
              className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-[0.2em] backdrop-blur-md ${
                isDark
                  ? "border-cyan-400/30 bg-cyan-950/50 text-cyan-300"
                  : "border-sky-600/25 bg-white/75 text-sky-700"
              }`}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-pulse" />
              <span>WHO Surveillance Analytics Platform</span>
            </div>

            {/* Monumental Headline */}
            <h1 className="mt-6 font-display text-4xl font-bold leading-[1.05] tracking-tight sm:text-5xl lg:text-6xl xl:text-[66px]">
              <span className="block">THE FUTURE OF</span>
              <span
                className={`mt-1 block bg-clip-text text-transparent ${
                  isDark
                    ? "bg-gradient-to-r from-cyan-300 via-sky-400 to-blue-400"
                    : "bg-gradient-to-r from-sky-700 via-cyan-600 to-blue-700"
                }`}
              >
                AMR SURVEILLANCE
              </span>
            </h1>

            {/* Subtitle */}
            <p
              className={`mt-5 max-w-xl font-sans text-base font-normal leading-relaxed sm:text-lg ${
                isDark ? "text-slate-300/90" : "text-slate-600"
              }`}
            >
              Detect Patterns. Understand Resistance. Enable Earlier Action.
            </p>

            {/* Primary Interactive CTA */}
            <div className="mt-9 flex flex-wrap items-center justify-center gap-4 lg:justify-start">
              <motion.button
                type="button"
                onClick={handleEnter}
                disabled={isEntering}
                whileHover={{ scale: 1.03, y: -1 }}
                whileTap={{ scale: 0.98 }}
                className={`group relative inline-flex items-center gap-3 overflow-hidden rounded-2xl px-8 py-4 font-display text-sm font-bold tracking-[0.14em] uppercase transition-all focus:outline-none focus:ring-2 focus:ring-cyan-400/60 disabled:cursor-wait ${
                  isDark
                    ? "bg-gradient-to-r from-cyan-400 via-sky-400 to-blue-500 text-slate-950 shadow-[0_0_36px_-4px_rgba(34,211,238,0.65)] hover:shadow-[0_0_52px_-2px_rgba(56,189,248,0.85)]"
                    : "bg-gradient-to-r from-sky-600 via-cyan-600 to-blue-700 text-white shadow-[0_14px_34px_-8px_rgba(2,132,199,0.55)] hover:shadow-[0_18px_40px_-6px_rgba(2,132,199,0.72)]"
                }`}
              >
                {/* Sweeping Light Shimmer */}
                <span
                  aria-hidden="true"
                  className="cta-shimmer-bar pointer-events-none absolute inset-y-0 left-0 w-24 bg-gradient-to-r from-transparent via-white/45 to-transparent"
                />
                <span className="relative z-10">
                  {isEntering ? "INITIALIZING..." : "ENTER AMR-INTEL"}
                </span>
                <ArrowRight className="relative z-10 h-4 w-4 transition-transform duration-300 group-hover:translate-x-1" />
              </motion.button>
            </div>

            {/* Supporting Pillar Labels */}
            <div
              className={`mt-9 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 font-mono text-[11px] font-semibold tracking-[0.2em] lg:justify-start ${
                isDark ? "text-cyan-200/80" : "text-sky-800/80"
              }`}
            >
              <span>DATA-DRIVEN</span>
              <span className="opacity-35">|</span>
              <span>AI-POWERED</span>
              <span className="opacity-35">|</span>
              <span>GLOBAL PERSPECTIVE</span>
            </div>

            {/* Verified Scope Provenance Strip (Honest, Zero Fabricated Stats) */}
            <div
              className={`mt-6 inline-flex flex-wrap items-center justify-center gap-2 rounded-xl border px-3.5 py-2 font-mono text-[10px] backdrop-blur-md lg:justify-start ${
                isDark
                  ? "border-slate-800/90 bg-slate-900/55 text-slate-400"
                  : "border-slate-300/80 bg-white/70 text-slate-600"
              }`}
            >
              <ShieldCheck
                className={`h-3.5 w-3.5 ${isDark ? "text-emerald-400" : "text-emerald-600"}`}
              />
              <span>WHO GHO SDG 3.d.2</span>
              <span className="opacity-40">•</span>
              <span>WHO-GASP</span>
              <span className="opacity-40">•</span>
              <span>WHO AWaRe 2023</span>
              <span className="opacity-40">•</span>
              <span>BPPL 2024</span>
            </div>
          </motion.div>

          {/* Right Monumental 3D Digital Earth Column */}
          <motion.div
            initial={{ opacity: 0, scale: 0.92 }}
            animate={
              isEntering
                ? {
                    opacity: prefersReduced ? 0 : 1,
                    scale: prefersReduced ? 1 : 2.35,
                    x: prefersReduced ? 0 : -120,
                  }
                : { opacity: 1, scale: 1, x: 0 }
            }
            transition={{
              duration: isEntering ? (prefersReduced ? 0.18 : 1.05) : 0.9,
              ease: isEntering ? [0.4, 0, 0.2, 1] : [0.22, 1, 0.36, 1],
            }}
            className="order-1 relative flex items-center justify-center lg:order-2 lg:col-span-6"
          >
            <div className="relative aspect-square w-full max-w-[330px] sm:max-w-[440px] lg:max-w-[560px]">
              {/* Subtle Corner Telemetry Brackets */}
              <div
                aria-hidden="true"
                className={`pointer-events-none absolute -inset-2 transition-opacity duration-500 ${
                  isEntering ? "opacity-0" : "opacity-60"
                }`}
              >
                <span
                  className={`absolute left-3 top-3 h-5 w-5 border-l-2 border-t-2 ${
                    isDark ? "border-cyan-400/45" : "border-sky-600/40"
                  }`}
                />
                <span
                  className={`absolute right-3 top-3 h-5 w-5 border-r-2 border-t-2 ${
                    isDark ? "border-cyan-400/45" : "border-sky-600/40"
                  }`}
                />
                <span
                  className={`absolute bottom-3 left-3 h-5 w-5 border-b-2 border-l-2 ${
                    isDark ? "border-cyan-400/45" : "border-sky-600/40"
                  }`}
                />
                <span
                  className={`absolute bottom-3 right-3 h-5 w-5 border-b-2 border-r-2 ${
                    isDark ? "border-cyan-400/45" : "border-sky-600/40"
                  }`}
                />
              </div>

              <DigitalAmrGlobe
                entering={isEntering}
                isDark={isDark}
                reducedMotion={prefersReduced}
              />
            </div>
          </motion.div>
        </div>
      </main>

      {/* Cinematic Portal Transition Overlay (Shockwave Rings + Radial Iris Bloom) */}
      <AnimatePresence>
        {isEntering && !prefersReduced && (
          <motion.div
            aria-hidden="true"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.45 }}
            className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center overflow-hidden"
          >
            {/* Expanding Shockwave Portal Ring 1 */}
            <motion.div
              initial={{ scale: 0.25, opacity: 0.9 }}
              animate={{ scale: 3.4, opacity: 0 }}
              transition={{ duration: 0.95, ease: [0.16, 1, 0.3, 1] }}
              className={`absolute h-72 w-72 rounded-full border-2 ${
                isDark
                  ? "border-cyan-300/80 shadow-[0_0_60px_rgba(34,211,238,0.65)]"
                  : "border-sky-500/80 shadow-[0_0_60px_rgba(2,132,199,0.5)]"
              }`}
            />
            {/* Expanding Shockwave Portal Ring 2 */}
            <motion.div
              initial={{ scale: 0.15, opacity: 0.75 }}
              animate={{ scale: 2.8, opacity: 0 }}
              transition={{ duration: 0.85, delay: 0.12, ease: [0.16, 1, 0.3, 1] }}
              className={`absolute h-72 w-72 rounded-full border ${
                isDark ? "border-sky-400/70" : "border-cyan-600/70"
              }`}
            />
            {/* Smooth Portal Veil Dissolve into Dashboard Canvas */}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.45, delay: 0.6 }}
              className={`absolute inset-0 ${
                isDark
                  ? "bg-[radial-gradient(circle_at_center,rgba(34,211,238,0.22)_0%,#060a13_70%)]"
                  : "bg-[radial-gradient(circle_at_center,rgba(2,132,199,0.18)_0%,#f2f6fc_70%)]"
              }`}
            />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
