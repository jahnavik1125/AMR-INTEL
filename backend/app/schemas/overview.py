"""Pydantic v2 schemas for Dashboard Overview KPIs (strictly separated by indicator)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class IndicatorOverviewBlock(BaseModel):
    source_domain: str
    indicator_code: str
    indicator_name: str
    pathogen: str
    antibiotic: str
    specimen_type: str
    aggregation_method: str
    has_isolate_denominator: bool
    latest_year: int | None
    reporting_countries_latest: int
    total_observations: int
    global_median_pct: float | None = None
    global_q1_pct: float | None = None
    global_q3_pct: float | None = None
    global_weighted_pct: float | None = None
    total_tested_isolates_latest: int | None = None
    latest_who_publication_date: str | None = None


class OverviewResponse(BaseModel):
    generated_at_utc: str
    countries_monitored: int
    sdg3d2_indicators: list[IndicatorOverviewBlock]
    gasp_antibiotic_summaries: list[IndicatorOverviewBlock]
    glass_lab_records_count: int
    glass_lab_notice: str
    alert_summary: dict[str, int]
    aware_catalog_breakdown: dict[str, int]
    bppl_priority_breakdown: dict[str, int]
    top_critical_alerts: list[dict[str, Any]]
    methodology_reference: str = "docs/METHODOLOGY.md"
