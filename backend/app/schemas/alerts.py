"""Pydantic v2 schemas for Early Warning Alerts & Triage Workflow."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.app.schemas.common import TriageStatus


class AnalystNote(BaseModel):
    timestamp_utc: str
    actor: str
    note: str
    status_change: str | None = None


class AlertSummaryItem(BaseModel):
    alert_id: str
    source_domain: str
    indicator_code: str
    country_code: str
    country_name: str
    who_region_code: str
    who_region_name: str
    specimen_type: str
    pathogen: str
    antibiotic: str
    latest_year: int
    history_years: int
    latest_resistance_pct: float
    historical_mean_pct: float | None = None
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
    triage_status: TriageStatus = "OPEN"
    analyst_notes: list[dict[str, Any]] = Field(default_factory=list)
    who_publication_date: str | None = None
    detected_at_utc: str | None = None
    updated_at_utc: str | None = None


class AlertListResponse(BaseModel):
    total_matching: int
    limit: int
    offset: int
    severity_counts: dict[str, int]
    triage_counts: dict[str, int]
    alerts: list[AlertSummaryItem]


class AlertDetailResponse(BaseModel):
    alert: AlertSummaryItem
    historical_series: list[dict[str, Any]]
    risk_formula_breakdown: dict[str, Any]


class AlertStatusUpdateRequest(BaseModel):
    triage_status: TriageStatus
    actor: str = Field(default="Epidemiologist", min_length=2, max_length=80)
    note: str | None = Field(default=None, max_length=1000)
