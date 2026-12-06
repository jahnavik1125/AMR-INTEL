import React from "react";
import type { AiConnectionStatus, ServiceStatus } from "../../types/api";

export type BadgeSize = "sm" | "md" | "lg";

const SIZE_CLASSES: Record<BadgeSize, string> = {
  sm: "h-6 px-2.5 text-[10px] rounded-full",
  md: "h-7 px-3 text-xs rounded-lg",
  lg: "h-8 min-w-[146px] justify-center px-3.5 text-[13px] sm:text-[13.5px] rounded-lg",
};

export const ServiceStatusBadge: React.FC<{
  status: ServiceStatus;
  compact?: boolean;
  size?: BadgeSize;
  labelOverride?: string;
}> = ({ status, compact = false, size, labelOverride }) => {
  const resolvedSize: BadgeSize = size ?? (compact ? "sm" : "md");

  const styles: Record<ServiceStatus, { pill: string; dot: string; label: string }> = {
    HEALTHY: {
      pill: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/40",
      dot: "bg-emerald-400",
      label: "LIVE",
    },
    STARTING: {
      pill: "bg-sky-500/15 text-sky-600 dark:text-sky-300 border-sky-500/40",
      dot: "bg-sky-400",
      label: "STARTING",
    },
    LOCAL_FALLBACK: {
      pill: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40",
      dot: "bg-amber-400",
      label: "LOCAL FALLBACK",
    },
    NOT_CONFIGURED: {
      pill: "bg-slate-500/15 text-slate-600 dark:text-slate-300 border-slate-500/40",
      dot: "bg-slate-400",
      label: "NOT CONFIGURED",
    },
    CONNECTION_ERROR: {
      pill: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/45",
      dot: "bg-rose-500",
      label: "CONNECTION ERROR",
    },
    AUTHENTICATION_ERROR: {
      pill: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/45",
      dot: "bg-rose-500",
      label: "AUTH ERROR",
    },
    UNAVAILABLE: {
      pill: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/40",
      dot: "bg-rose-500",
      label: "UNAVAILABLE",
    },
  };

  const cfg = styles[status] ?? styles.UNAVAILABLE;

  return (
    <span
      className={`inline-flex shrink-0 items-center gap-2 border font-mono font-semibold tracking-wide whitespace-nowrap ${SIZE_CLASSES[resolvedSize]} ${cfg.pill}`}
    >
      <span
        className={`h-2 w-2 shrink-0 rounded-full ${cfg.dot} ${
          status === "HEALTHY" || status === "STARTING" ? "animate-pulse" : ""
        }`}
      />
      <span>{labelOverride ?? cfg.label}</span>
    </span>
  );
};

export const AiConnectionStatusBadge: React.FC<{
  status: AiConnectionStatus;
  compact?: boolean;
  size?: BadgeSize;
}> = ({ status, compact = false, size }) => {
  const resolvedSize: BadgeSize = size ?? (compact ? "sm" : "md");

  const styles: Record<AiConnectionStatus, { pill: string; dot: string; label: string }> = {
    GEMINI_CONNECTED: {
      pill: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/40",
      dot: "bg-emerald-400",
      label: "GEMINI_CONNECTED",
    },
    GEMINI_NOT_CONFIGURED: {
      pill: "bg-slate-500/15 text-slate-600 dark:text-slate-300 border-slate-500/40",
      dot: "bg-slate-400",
      label: "GEMINI_NOT_CONFIGURED",
    },
    GEMINI_AUTH_FAILED: {
      pill: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/45",
      dot: "bg-rose-500",
      label: "GEMINI_AUTH_FAILED",
    },
    GEMINI_API_ERROR: {
      pill: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/40",
      dot: "bg-rose-400",
      label: "GEMINI_API_ERROR",
    },
    LOCAL_FALLBACK: {
      pill: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40",
      dot: "bg-amber-400",
      label: "LOCAL_FALLBACK",
    },
  };

  const cfg = styles[status] ?? styles.LOCAL_FALLBACK;

  return (
    <span
      className={`inline-flex shrink-0 items-center gap-2 border font-mono font-semibold tracking-wide whitespace-nowrap ${SIZE_CLASSES[resolvedSize]} ${cfg.pill}`}
    >
      <span
        className={`h-2 w-2 shrink-0 rounded-full ${cfg.dot} ${
          status === "GEMINI_CONNECTED" ? "animate-pulse" : ""
        }`}
      />
      <span>{cfg.label}</span>
    </span>
  );
};

export const AiResponseStatusStrip: React.FC<{
  aiMode?: string;
  aiConnectionStatus?: AiConnectionStatus;
  geminiInvoked?: boolean;
  cacheHit?: boolean;
  modelUsed?: string;
  notice?: string | null;
}> = ({ aiMode, aiConnectionStatus, geminiInvoked, cacheHit, modelUsed, notice }) => {
  const isLive = Boolean(geminiInvoked) || aiMode === "GEMINI_LIVE";
  const isApiError =
    aiConnectionStatus === "GEMINI_API_ERROR" || aiConnectionStatus === "GEMINI_AUTH_FAILED";
  const isNotConfigured = aiConnectionStatus === "GEMINI_NOT_CONFIGURED";

  return (
    <div className="mb-2.5 space-y-1.5">
      <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
        {isLive ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 font-semibold text-emerald-600 dark:text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            GEMINI LIVE{modelUsed ? ` • ${modelUsed}` : ""}
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 font-semibold text-amber-700 dark:text-amber-300">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
            DETERMINISTIC FALLBACK
          </span>
        )}

        {isApiError && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/45 bg-rose-500/15 px-2.5 py-0.5 font-semibold text-rose-600 dark:text-rose-300">
            <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
            {aiConnectionStatus === "GEMINI_AUTH_FAILED"
              ? "GEMINI AUTH ERROR"
              : "GEMINI API ERROR"}
          </span>
        )}

        {!isLive && isNotConfigured && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-500/40 bg-slate-500/15 px-2.5 py-0.5 font-semibold text-slate-600 dark:text-slate-300">
            NOT CONFIGURED
          </span>
        )}

        {cacheHit && (
          <span className="inline-flex items-center gap-1 rounded-full border border-sky-500/40 bg-sky-500/15 px-2.5 py-0.5 font-semibold text-sky-700 dark:text-sky-300">
            CACHED RESPONSE
          </span>
        )}
      </div>

      {notice && !isLive && (
        <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 font-mono text-[10px] leading-relaxed text-amber-700 dark:text-amber-300">
          {notice}
        </p>
      )}
    </div>
  );
};

export const SeverityBadge: React.FC<{ severity: string }> = ({ severity }) => {
  const key = severity.toUpperCase();
  const map: Record<string, string> = {
    CRITICAL: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/40",
    HIGH: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40",
    ELEVATED: "bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/40",
    BASELINE: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/40",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold tracking-wider ${
        map[key] ?? "bg-slate-500/15 text-muted border-line"
      }`}
    >
      {key === "CRITICAL" && (
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-rose-400 opacity-75" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-rose-500" />
        </span>
      )}
      {key}
    </span>
  );
};

export const TriageBadge: React.FC<{ status: string }> = ({ status }) => {
  const key = status.toUpperCase();
  const map: Record<string, string> = {
    OPEN: "bg-rose-500/10 text-rose-600 dark:text-rose-300 border-rose-500/30",
    INVESTIGATING: "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30",
    ACKNOWLEDGED: "bg-sky-500/10 text-sky-700 dark:text-sky-300 border-sky-500/30",
    RESOLVED: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-[10px] font-medium ${
        map[key] ?? "bg-elevated text-muted border-line"
      }`}
    >
      {key}
    </span>
  );
};
