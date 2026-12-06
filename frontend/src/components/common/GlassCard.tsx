import React from "react";
import { motion } from "framer-motion";

interface GlassCardProps {
  children: React.ReactNode;
  className?: string;
  hover?: boolean;
  delay?: number;
  accentTop?: "cyan" | "rose" | "emerald" | "amber" | "none";
}

const ACCENT_BAR: Record<string, string> = {
  cyan: "from-cyan-400/80 via-sky-400/40 to-transparent",
  rose: "from-rose-500/80 via-amber-400/40 to-transparent",
  emerald: "from-emerald-400/80 via-cyan-400/40 to-transparent",
  amber: "from-amber-400/80 via-orange-400/35 to-transparent",
  none: "",
};

export const GlassCard: React.FC<GlassCardProps> = ({
  children,
  className = "",
  hover = false,
  delay = 0,
  accentTop = "none",
}) => {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.34, delay, ease: [0.22, 1, 0.36, 1] }}
      whileHover={hover ? { y: -3, transition: { duration: 0.18 } } : undefined}
      className={`clinical-card relative min-w-0 overflow-hidden rounded-2xl ${
        hover ? "clinical-card-interactive" : ""
      } ${className}`}
    >
      {accentTop !== "none" && (
        <div
          aria-hidden="true"
          className={`pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r ${ACCENT_BAR[accentTop]}`}
        />
      )}
      {children}
    </motion.div>
  );
};
