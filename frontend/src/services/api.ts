import type {
  AlertDetailResponse,
  AlertListResponse,
  AlertSummaryItem,
  AnomaliesResponse,
  ComparisonResponse,
  DatasetProvenanceResponse,
  GeoResponse,
  GroundedAiResponse,
  HeatmapResponse,
  OverviewResponse,
  PipelineMetricsResponse,
  SourceDomain,
  SparkSqlQueryResponse,
  SparkSqlViewInfo,
  SystemHealthResponse,
  TrendsResponse,
  TriageStatus,
} from "../types/api";

export function normalizeApiBase(raw: string | undefined): string {
  const trimmed = (raw || "").trim().replace(/\/+$/, "");
  if (!trimmed) return "/api/v1";
  if (trimmed.startsWith("/")) {
    return trimmed.endsWith("/api/v1") ? trimmed : `${trimmed}/api/v1`;
  }

  let candidate = trimmed;
  // Guard against Render Blueprint `fromService.property: host` injecting bare internal service names (e.g. "amr-intel-api")
  if (!/^https?:\/\//i.test(candidate)) {
    const bareHost = candidate.split("/")[0].split(":")[0];
    if (bareHost && !bareHost.includes(".") && bareHost.toLowerCase() !== "localhost") {
      candidate = `${bareHost}.onrender.com`;
    }
    candidate = `https://${candidate}`;
  }

  return candidate.endsWith("/api/v1") ? candidate : `${candidate}/api/v1`;
}

const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);
const DEFAULT_TIMEOUT_MS = 45_000;
const AI_TIMEOUT_MS = 60_000;
const STREAM_CONNECT_TIMEOUT_MS = 45_000;

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  });
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

async function requestJson<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number }
): Promise<T> {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, ...fetchInit } = init || {};
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...fetchInit,
      signal: fetchInit.signal ?? controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(fetchInit.headers || {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s. Please retry.`);
    }
    throw err;
  } finally {
    window.clearTimeout(timer);
  }

  if (!res.ok) {
    let msg = `API request failed (${res.status})`;
    try {
      const errBody = await res.json();
      msg = errBody?.detail || errBody?.error || msg;
    } catch {
      // keep default
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export interface StreamHandlers {
  onMetadata?: (meta: Record<string, unknown>) => void;
  onChunk?: (text: string) => void;
  onDone?: (payload: Record<string, unknown>) => void;
}

async function streamSsePost(
  path: string,
  body: Record<string, unknown>,
  handlers: StreamHandlers
): Promise<void> {
  const controller = new AbortController();
  const connectTimer = window.setTimeout(() => controller.abort(), STREAM_CONNECT_TIMEOUT_MS);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(
        `Streaming connection timed out after ${Math.round(STREAM_CONNECT_TIMEOUT_MS / 1000)}s. Please retry.`
      );
    }
    throw err;
  } finally {
    window.clearTimeout(connectTimer);
  }

  if (!res.ok || !res.body) {
    let msg = `Streaming request failed (${res.status})`;
    try {
      const errBody = await res.json();
      msg = errBody?.detail || errBody?.error || msg;
    } catch {
      // keep default
    }
    throw new Error(msg);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      const line = frame.trim();
      if (!line.startsWith("data:")) continue;
      const jsonStr = line.slice(5).trim();
      if (!jsonStr) continue;
      try {
        const evt = JSON.parse(jsonStr) as Record<string, unknown>;
        if (evt.type === "metadata") handlers.onMetadata?.(evt);
        else if (evt.type === "chunk" && typeof evt.text === "string") handlers.onChunk?.(evt.text);
        else if (evt.type === "done") handlers.onDone?.(evt);
      } catch {
        // ignore malformed chunk
      }
    }
  }
}

export const api = {
  getHealth: () => requestJson<SystemHealthResponse>("/health"),
  getOverview: () => requestJson<OverviewResponse>("/overview"),
  getTrends: (params: {
    source_domain: SourceDomain;
    indicator_code?: string;
    antibiotic?: string;
    country_code?: string;
    who_region_code?: string;
    year_from?: number;
    year_to?: number;
  }) => requestJson<TrendsResponse>(`/surveillance/trends${buildQuery(params)}`),

  getGeo: (params: {
    source_domain: SourceDomain;
    indicator_code?: string;
    antibiotic?: string;
    year?: number;
  }) => requestJson<GeoResponse>(`/surveillance/geo${buildQuery(params)}`),

  getComparisons: (params: {
    source_domain: SourceDomain;
    group_by: "antibiotic" | "region" | "country";
    indicator_code?: string;
    who_region_code?: string;
    year?: number;
  }) => requestJson<ComparisonResponse>(`/surveillance/comparisons${buildQuery(params)}`),

  getHeatmap: (params: {
    source_domain: SourceDomain;
    indicator_code?: string;
    year_from?: number;
    year_to?: number;
  }) => requestJson<HeatmapResponse>(`/surveillance/heatmap${buildQuery(params)}`),

  getAnomalies: (params: {
    source_domain?: SourceDomain;
    severity?: string;
    who_region_code?: string;
    min_z_score?: number;
    min_risk_index?: number;
    limit?: number;
  }) => requestJson<AnomaliesResponse>(`/surveillance/anomalies${buildQuery(params)}`),

  listAlerts: (params: {
    severity?: string;
    source_domain?: string;
    triage_status?: string;
    who_region_code?: string;
    country_code?: string;
    confidence_tier?: string;
    limit?: number;
    offset?: number;
  }) => requestJson<AlertListResponse>(`/alerts${buildQuery(params)}`),

  getAlertDetail: (alertId: string) =>
    requestJson<AlertDetailResponse>(`/alerts/${encodeURIComponent(alertId)}`),

  updateAlertStatus: (
    alertId: string,
    payload: { triage_status: TriageStatus; actor: string; note?: string }
  ) =>
    requestJson<AlertSummaryItem>(`/alerts/${encodeURIComponent(alertId)}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getDatasets: () => requestJson<DatasetProvenanceResponse>("/datasets"),
  getPipelineMetrics: () => requestJson<PipelineMetricsResponse>("/pipeline/metrics"),
  listSparkSqlViews: () => requestJson<SparkSqlViewInfo[]>("/spark-sql/views"),
  runSparkSqlQuery: (payload: {
    view_id: string;
    who_region_code?: string;
    country_code?: string;
    indicator_code?: string;
    antibiotic?: string;
    year_from?: number;
    year_to?: number;
    limit?: number;
  }) =>
    requestJson<SparkSqlQueryResponse>("/spark-sql/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createBriefing: (payload: {
    source_domain: "WHO_GHO_INDICATOR" | "WHO_GHO_GASP_PAIRED";
    indicator_code?: string;
    who_region_code?: string;
    country_code?: string;
    force_refresh?: boolean;
  }) =>
    requestJson<GroundedAiResponse>("/ai/briefing", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: AI_TIMEOUT_MS,
    }),

  streamBriefing: (
    payload: {
      source_domain: "WHO_GHO_INDICATOR" | "WHO_GHO_GASP_PAIRED";
      indicator_code?: string;
      who_region_code?: string;
      country_code?: string;
      force_refresh?: boolean;
    },
    handlers: StreamHandlers
  ) => streamSsePost("/ai/briefing/stream", payload, handlers),

  explainTrend: (payload: {
    source_domain: "WHO_GHO_INDICATOR" | "WHO_GHO_GASP_PAIRED";
    indicator_code?: string;
    antibiotic?: string;
    country_code?: string;
    who_region_code?: string;
  }) =>
    requestJson<GroundedAiResponse>("/ai/explain-trend", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: AI_TIMEOUT_MS,
    }),

  explainAlert: (alertId: string, forceRefresh = false) =>
    requestJson<GroundedAiResponse>("/ai/explain-alert", {
      method: "POST",
      body: JSON.stringify({ alert_id: alertId, force_refresh: forceRefresh }),
      timeoutMs: AI_TIMEOUT_MS,
    }),

  askCopilot: (payload: {
    question: string;
    country_code?: string;
    who_region_code?: string;
  }) =>
    requestJson<GroundedAiResponse>("/ai/copilot", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: AI_TIMEOUT_MS,
    }),

  streamCopilot: (
    payload: { question: string; country_code?: string; who_region_code?: string; force_refresh?: boolean },
    handlers: StreamHandlers
  ) => streamSsePost("/ai/copilot/stream", payload, handlers),

  createExecutiveReport: (payload: {
    who_region_code?: string;
    audience: "PUBLIC_HEALTH_MINISTRY" | "HOSPITAL_STEWARDSHIP" | "EXECUTIVE_SUMMARY";
    force_refresh?: boolean;
  }) =>
    requestJson<GroundedAiResponse>("/ai/executive-report", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: AI_TIMEOUT_MS,
    }),

  listCachedBriefings: (limit = 20) =>
    requestJson<{ count: number; items: GroundedAiResponse[] }>(`/ai/briefings?limit=${limit}`),
};
