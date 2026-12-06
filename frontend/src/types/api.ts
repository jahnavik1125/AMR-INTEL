export type SourceDomain =
  | "WHO_GHO_INDICATOR"
  | "WHO_GHO_GASP_PAIRED"
  | "WHO_GLASS_LAB_SURVEILLANCE";

export type ServiceStatus =
  | "HEALTHY"
  | "STARTING"
  | "LOCAL_FALLBACK"
  | "NOT_CONFIGURED"
  | "CONNECTION_ERROR"
  | "AUTHENTICATION_ERROR"
  | "UNAVAILABLE";

export type AiConnectionStatus =
  | "GEMINI_CONNECTED"
  | "GEMINI_NOT_CONFIGURED"
  | "GEMINI_AUTH_FAILED"
  | "GEMINI_API_ERROR"
  | "LOCAL_FALLBACK";

export type TriageStatus = "OPEN" | "INVESTIGATING" | "ACKNOWLEDGED" | "RESOLVED";

export interface ServiceHealthItem {
  service: string;
  status: ServiceStatus;
  live_connected: boolean;
  fallback_active: boolean;
  latency_ms: number | null;
  endpoint: string | null;
  detail: string;
  ai_connection_status?: AiConnectionStatus | null;
}

export interface SystemHealthResponse {
  overall_status: "HEALTHY" | "DEGRADED_LOCAL_FALLBACK" | "DEGRADED_UNAVAILABLE";
  api_status: "HEALTHY";
  ai_connection_status: AiConnectionStatus;
  execution_mode: string;
  storage_mode: string;
  checked_at_utc: string;
  live_services_count: number;
  total_services_count: number;
  services: Record<string, ServiceHealthItem>;
}

export interface ProvenanceNote {
  source_domain: string;
  aggregation_method: string;
  has_isolate_denominator: boolean;
  note: string;
  latest_who_publication_date?: string | null;
}

export interface IndicatorOverviewBlock {
  source_domain: string;
  indicator_code: string;
  indicator_name: string;
  pathogen: string;
  antibiotic: string;
  specimen_type: string;
  aggregation_method: string;
  has_isolate_denominator: boolean;
  latest_year: number | null;
  reporting_countries_latest: number;
  total_observations: number;
  global_median_pct: number | null;
  global_q1_pct: number | null;
  global_q3_pct: number | null;
  global_weighted_pct: number | null;
  total_tested_isolates_latest: number | null;
  latest_who_publication_date: string | null;
}

export interface TopAlertPreview {
  alert_id: string;
  severity: string;
  amr_risk_index: number;
  source_domain: string;
  country_code: string;
  country_name: string;
  who_region_code: string;
  pathogen: string;
  antibiotic: string;
  latest_year: number;
  latest_resistance_pct: number;
  trend_slope_pp_per_yr: number | null;
  anomaly_z_score: number | null;
  confidence_tier: string;
  triage_status: TriageStatus;
}

export interface OverviewResponse {
  generated_at_utc: string;
  countries_monitored: number;
  sdg3d2_indicators: IndicatorOverviewBlock[];
  gasp_antibiotic_summaries: IndicatorOverviewBlock[];
  glass_lab_records_count: number;
  glass_lab_notice: string;
  alert_summary: Record<string, number>;
  aware_catalog_breakdown: Record<string, number>;
  bppl_priority_breakdown: Record<string, number>;
  top_critical_alerts: TopAlertPreview[];
  methodology_reference: string;
}

export interface TrendPoint {
  year: number;
  country_code: string;
  country_name: string;
  who_region_code: string;
  who_region_name: string;
  source_domain: string;
  indicator_code: string;
  pathogen: string;
  antibiotic: string;
  specimen_type: string;
  resistance_pct: number;
  rolling_3yr_pct: number | null;
  annualized_yoy_delta_pp: number | null;
  regional_percentile_rank: number | null;
  has_isolate_denominator: boolean;
  n_tested: number | null;
  n_resistant: number | null;
  wilson_ci95_low_pct: number | null;
  wilson_ci95_high_pct: number | null;
  denominator_status: string;
  who_publication_date: string | null;
}

export interface TrendsResponse {
  provenance: ProvenanceNote;
  filters_applied: Record<string, unknown>;
  total_points: number;
  series: TrendPoint[];
  global_yearly_summary: Array<Record<string, unknown>>;
}

export interface GeoCountryDatum {
  country_code: string;
  country_name: string;
  who_region_code: string;
  who_region_name: string;
  year: number;
  resistance_pct: number;
  amr_risk_index: number | null;
  severity: string | null;
  has_isolate_denominator: boolean;
  n_tested: number | null;
  wilson_ci95_low_pct: number | null;
  wilson_ci95_high_pct: number | null;
  denominator_status: string;
  who_publication_date: string | null;
}

export interface GeoResponse {
  provenance: ProvenanceNote;
  indicator_or_stratum: string;
  year_filter: number | null;
  countries_count: number;
  countries: GeoCountryDatum[];
  regional_summary: Array<Record<string, unknown>>;
}

export interface ComparisonResponse {
  provenance: ProvenanceNote;
  group_by: string;
  year_filter: number | null;
  items: Array<Record<string, unknown>>;
}

export interface HeatmapCell {
  row_key: string;
  col_key: string;
  value_pct: number;
  observations: number;
  n_tested_total: number | null;
  wilson_ci95_low_pct: number | null;
  wilson_ci95_high_pct: number | null;
  iqr_pct: number | null;
  denominator_status: string | null;
}

export interface HeatmapResponse {
  provenance: ProvenanceNote;
  row_dimension: string;
  col_dimension: string;
  rows: string[];
  cols: string[];
  cells: HeatmapCell[];
}

export interface AnomalyRecord {
  alert_id: string;
  source_domain: string;
  indicator_code: string;
  country_code: string;
  country_name: string;
  who_region_code: string;
  who_region_name: string;
  pathogen: string;
  antibiotic: string;
  specimen_type: string;
  latest_year: number;
  history_years: number;
  latest_resistance_pct: number;
  historical_mean_pct: number | null;
  historical_std_pct: number | null;
  trend_slope_pp_per_yr: number | null;
  anomaly_z_score: number | null;
  subscore_burden_b: number;
  subscore_trend_t: number;
  subscore_anomaly_a: number;
  subscore_criticality_c: number;
  amr_risk_index: number;
  severity: string;
  confidence_tier: string;
  has_isolate_denominator: boolean;
  n_tested_latest: number | null;
  denominator_status: string;
  bppl_priority_tier: string;
  aware_category: string;
  trigger_summary: string;
  who_publication_date: string | null;
}

export interface AnomaliesResponse {
  total_evaluated: number;
  returned_count: number;
  filters_applied: Record<string, unknown>;
  formula_reference: string;
  anomalies: AnomalyRecord[];
}

export interface AlertSummaryItem extends AnomalyRecord {
  triage_status: TriageStatus;
  analyst_notes: Array<{
    timestamp_utc: string;
    actor: string;
    note: string;
    status_change?: string;
  }>;
  detected_at_utc?: string | null;
  updated_at_utc?: string | null;
}

export interface AlertListResponse {
  total_matching: number;
  limit: number;
  offset: number;
  severity_counts: Record<string, number>;
  triage_counts: Record<string, number>;
  alerts: AlertSummaryItem[];
}

export interface AlertDetailResponse {
  alert: AlertSummaryItem;
  historical_series: Array<Record<string, unknown>>;
  risk_formula_breakdown: {
    formula: string;
    components: Record<string, Record<string, unknown>>;
    amr_risk_index: number;
    confidence_tier: string;
    denominator_status: string;
  };
}

export interface DatasetProvenanceResponse {
  manifest_version: string;
  generated_at_utc: string;
  total_datasets: number;
  strict_separation_policy: string;
  datasets: Array<{
    dataset_id: string;
    source_domain: string;
    official_authority: string;
    source_url: string;
    sha256: string;
    byte_size: number;
    downloaded_at_utc: string;
    source_publication_date: string;
    indicator_code: string | null;
    indicator_name: string | null;
    record_count: number;
    has_isolate_denominator: boolean;
    verification_status: string;
    notes: string | null;
  }>;
}

export interface PipelineMetricsResponse {
  available: boolean;
  run_id: string | null;
  completed_at_utc: string | null;
  total_duration_ms: number | null;
  stages: Record<string, Record<string, unknown>>;
  recent_runs: Array<Record<string, unknown>>;
}

export interface SparkSqlViewInfo {
  view_id: string;
  title: string;
  source_domain: string;
  description: string;
  sql_file: string | null;
  supported_filters: string[];
}

export interface SparkSqlQueryResponse {
  view_id: string;
  engine_mode: string;
  execution_ms: number;
  total_matching_rows: number;
  returned_rows: number;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  sql_preview: string;
}

export interface GroundedAiResponse {
  feature: string;
  ai_mode: "GEMINI_LIVE" | "DETERMINISTIC_GROUNDED_FALLBACK";
  ai_connection_status: AiConnectionStatus;
  gemini_invoked: boolean;
  model_used: string;
  cache_hit: boolean;
  cache_key: string;
  generated_at_utc: string;
  content_markdown: string;
  notice: string | null;
  grounded_evidence: Record<string, unknown>;
  grounding_policy: string;
}
