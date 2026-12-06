import React from "react";
import { AlertTriangle, Database, RefreshCw } from "lucide-react";

export const LoadingSkeleton: React.FC<{ rows?: number; heightClass?: string }> = ({
  rows = 3,
  heightClass = "h-24",
}) => (
  <div className="space-y-4 animate-pulse" role="status" aria-label="Loading surveillance data">
    {Array.from({ length: rows }).map((_, idx) => (
      <div
        key={idx}
        className={`w-full rounded-2xl border border-line bg-surface/60 ${heightClass}`}
      />
    ))}
  </div>
);

export const EmptyState: React.FC<{ title: string; description: string }> = ({
  title,
  description,
}) => (
  <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-line bg-surface/50 px-6 py-12 text-center">
    <Database className="mb-3 h-8 w-8 text-muted" />
    <h3 className="font-display text-base font-semibold text-ink">{title}</h3>
    <p className="mt-1 max-w-md text-xs text-muted">{description}</p>
  </div>
);

export const ErrorState: React.FC<{
  message: string;
  onRetry?: () => void;
}> = ({ message, onRetry }) => (
  <div
    role="alert"
    className="flex flex-col items-center justify-center rounded-2xl border border-rose-500/35 bg-rose-500/10 px-6 py-10 text-center"
  >
    <AlertTriangle className="mb-3 h-8 w-8 text-rose-500" />
    <h3 className="font-display text-base font-semibold text-ink">
      Backend Data Request Unavailable
    </h3>
    <p className="mt-1 max-w-lg text-xs text-muted">{message}</p>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-1.5 text-xs font-medium text-ink transition hover:bg-rose-500/25"
      >
        <RefreshCw className="h-3.5 w-3.5" />
        Retry Connection
      </button>
    )}
  </div>
);
