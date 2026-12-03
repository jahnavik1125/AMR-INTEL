"""Pydantic v2 schemas for Surveillance Trends, Geo, Comparisons, Heatmaps & Anomalies."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from backend.app.schemas.common import ProvenanceNote


class TrendPoint(BaseModel):
    year: int
    country_code: str
    country_name: str
    who_region_code: str
    who_region_name: str
    source_domain: str
    indicator_code: str
    pathogen: str
    antibiotic: str
    specimen_type: str
    resistance_pct: float
    rolling_3yr_pct: float | None = None
    annualized_yoy_delta_pp: float | None = None
    regional_percentile_rank: float | None = None
    has_isolate_denominator: bool
    n_tested: int | None = None
    n_resistant: int | None = None
    wilson_ci95_low_pct: float | None = None
    wilson_ci95_high_pct: float | None = None
    denominator_status: str
    who_publication_date: str | None = None


class TrendsResponse(BaseModel):
    provenance: ProvenanceNote
    filters_applied: dict[str, Any]
    total_points: int
    series: list[TrendPoint]
    global_yearly_summary: list[dict[str, Any]]


class GeoCountryDatum(BaseModel):
    country_code: str
    country_name: str
    who_region_code: str
    who_region_name: str
    year: int
    resistance_pct: float
    amr_risk_index: float | None = None
    severity: str | None = None
    has_isolate_denominator: bool
    n_tested: int | None = None
    wilson_ci95_low_pct: float | None = None
    wilson_ci95_high_pct: float | None = None
    denominator_status: str
    who_publication_date: str | None = None


class GeoResponse(BaseModel):
    provenance: ProvenanceNote
    indicator_or_stratum: str
    year_filter: int | None
    countries_count: int
    countries: list[GeoCountryDatum]
    regional_summary: list[dict[str, Any]]


class ComparisonResponse(BaseModel):
    provenance: ProvenanceNote
    group_by: str
    year_filter: int | None
    items: list[dict[str, Any]]


class HeatmapCell(BaseModel):
    row_key: str
    col_key: str
    value_pct: float
    observations: int
    n_tested_total: int | None = None
    wilson_ci95_low_pct: float | None = None
    wilson_ci95_high_pct: float | None = None
    iqr_pct: float | None = None
    denominator_status: str | None = None


class HeatmapResponse(BaseModel):
    provenance: ProvenanceNote
    row_dimension: str
    col_dimension: str
    rows: list[str]
    cols: list[str]
    cells: list[HeatmapCell]


class AnomalyRecord(BaseModel):
    alert_id: str
    source_domain: str
    indicator_code: str
    country_code: str
    country_name: str
    who_region_code: str
    who_region_name: str
    pathogen: str
    antibiotic: str
    specimen_type: str
    latest_year: int
    history_years: int
    latest_resistance_pct: float
    historical_mean_pct: float | None = None
    historical_std_pct: float | None = None
    trend_slope_pp_per_yr: float | None = None
    anomaly_z_score: float | None = None
    subscore_burden_b: float
    subscore_trend_t: float
    subscore_anomaly_a: float
    subscore_criticality_c: float
    amr_risk_index: float
    severity: str
    confidence_tier: str
    has_isolate_denominator: bool
    n_tested_latest: int | None = None
    denominator_status: str
    bppl_priority_tier: str
    aware_category: str
    trigger_summary: str
    who_publication_date: str | None = None


class AnomaliesResponse(BaseModel):
    total_evaluated: int
    returned_count: int
    filters_applied: dict[str, Any]
    formula_reference: str = "R_s = 100 * (0.40*B_s + 0.25*T_s + 0.20*A_s + 0.15*C_s)"
    anomalies: list[AnomalyRecord]
