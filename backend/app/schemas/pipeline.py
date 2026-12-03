"""Pydantic v2 schemas for Dataset Provenance, Pipeline Telemetry & Spark SQL Explorer."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DatasetProvenanceResponse(BaseModel):
    manifest_version: str
    generated_at_utc: str
    total_datasets: int
    strict_separation_policy: str
    datasets: list[dict[str, Any]]


class PipelineMetricsResponse(BaseModel):
    available: bool
    run_id: str | None = None
    completed_at_utc: str | None = None
    total_duration_ms: float | None = None
    stages: dict[str, Any] = Field(default_factory=dict)
    recent_runs: list[dict[str, Any]] = Field(default_factory=list)


class SparkSqlViewInfo(BaseModel):
    view_id: str
    title: str
    source_domain: str
    description: str
    sql_file: str | None = None
    supported_filters: list[str]


class SparkSqlQueryRequest(BaseModel):
    view_id: str = Field(
        ...,
        description="Curated Spark SQL analytical view ID (see GET /api/v1/spark-sql/views)",
    )
    who_region_code: str | None = None
    country_code: str | None = None
    indicator_code: str | None = None
    antibiotic: str | None = None
    year_from: int | None = Field(default=None, ge=2000, le=2100)
    year_to: int | None = Field(default=None, ge=2000, le=2100)
    limit: int = Field(default=50, ge=1, le=500)


class SparkSqlQueryResponse(BaseModel):
    view_id: str
    engine_mode: str
    execution_ms: float
    total_matching_rows: int
    returned_rows: int
    columns: list[str]
    rows: list[dict[str, Any]]
    sql_preview: str
