"""Surveillance Trends, Geographic, Comparison, Heatmap, Anomaly & Catalog Endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from backend.app.schemas.common import SourceDomain
from backend.app.schemas.surveillance import (
    AnomaliesResponse,
    ComparisonResponse,
    GeoResponse,
    HeatmapResponse,
    TrendsResponse,
)
from backend.app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/surveillance", tags=["AMR Surveillance Analytics"])


@router.get(
    "/trends",
    response_model=TrendsResponse,
    summary="Multi-year resistance trajectories with Spark SQL rolling averages & YoY velocity",
)
async def get_trends(
    source_domain: SourceDomain = Query(default="WHO_GHO_INDICATOR"),
    indicator_code: str | None = Query(default=None, description="e.g. AMR_INFECT_ECOLI or AMR_INFECT_MRSA"),
    antibiotic: str | None = Query(default=None, description="WHO-GASP antibiotic, e.g. Ciprofloxacin"),
    country_code: str | None = Query(default=None, description="ISO-3 country code, e.g. IND, ITA, USA"),
    who_region_code: str | None = Query(default=None, description="WHO region code: AFR, AMR, EMR, EUR, SEAR, WPR"),
    year_from: int | None = Query(default=None, ge=2000, le=2100),
    year_to: int | None = Query(default=None, ge=2000, le=2100),
) -> TrendsResponse:
    return await AnalyticsService().get_trends(
        source_domain=source_domain,
        indicator_code=indicator_code,
        antibiotic=antibiotic,
        country_code=country_code,
        who_region_code=who_region_code,
        year_from=year_from,
        year_to=year_to,
    )


@router.get(
    "/geo",
    response_model=GeoResponse,
    summary="Geographic country choropleth & WHO regional summary for one homogeneous stratum",
)
async def get_geo(
    source_domain: SourceDomain = Query(default="WHO_GHO_INDICATOR"),
    indicator_code: str = Query(default="AMR_INFECT_ECOLI"),
    antibiotic: str = Query(default="Ciprofloxacin"),
    year: int | None = Query(default=None, ge=2000, le=2100),
) -> GeoResponse:
    return await AnalyticsService().get_geo(
        source_domain=source_domain,
        indicator_code=indicator_code,
        antibiotic=antibiotic,
        year=year,
    )


@router.get(
    "/comparisons",
    response_model=ComparisonResponse,
    summary="Side-by-side pathogen, antibiotic, regional or country comparisons within compatible strata",
)
async def get_comparisons(
    source_domain: SourceDomain = Query(default="WHO_GHO_GASP_PAIRED"),
    group_by: str = Query(default="antibiotic", pattern="^(antibiotic|region|country)$"),
    indicator_code: str = Query(default="AMR_INFECT_ECOLI"),
    who_region_code: str | None = Query(default=None),
    year: int | None = Query(default=None, ge=2000, le=2100),
) -> ComparisonResponse:
    return await AnalyticsService().get_comparisons(
        source_domain=source_domain,
        group_by=group_by,
        indicator_code=indicator_code,
        who_region_code=who_region_code,
        year=year,
    )


@router.get(
    "/heatmap",
    response_model=HeatmapResponse,
    summary="Resistance matrix heatmap (Region x Antibiotic for WHO-GASP; Region x Year for GHO SDG 3.d.2)",
)
async def get_heatmap(
    source_domain: SourceDomain = Query(default="WHO_GHO_GASP_PAIRED"),
    indicator_code: str = Query(default="AMR_INFECT_ECOLI"),
    year_from: int | None = Query(default=None, ge=2000, le=2100),
    year_to: int | None = Query(default=None, ge=2000, le=2100),
) -> HeatmapResponse:
    return await AnalyticsService().get_heatmap(
        source_domain=source_domain,
        indicator_code=indicator_code,
        year_from=year_from,
        year_to=year_to,
    )


@router.get(
    "/anomalies",
    response_model=AnomaliesResponse,
    summary="Statistical anomaly detection signals with OLS slope, Z-score & AMR Risk Index decomposition",
)
async def get_anomalies(
    source_domain: SourceDomain | None = Query(default=None),
    severity: str | None = Query(default=None),
    who_region_code: str | None = Query(default=None),
    min_z_score: float | None = Query(default=None),
    min_risk_index: float | None = Query(default=None, ge=0.0, le=100.0),
    limit: int = Query(default=100, ge=1, le=500),
) -> AnomaliesResponse:
    return await AnalyticsService().get_anomalies(
        source_domain=source_domain,
        severity=severity,
        who_region_code=who_region_code,
        min_z_score=min_z_score,
        min_risk_index=min_risk_index,
        limit=limit,
    )


@router.get(
    "/catalogs",
    summary="Official WHO BPPL 2024 pathogens, WHO AWaRe 2023 antibiotics & country surveillance profiles",
)
async def get_catalogs() -> dict[str, Any]:
    return await AnalyticsService().get_catalogs()
