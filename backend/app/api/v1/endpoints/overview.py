"""Dashboard Overview Endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.overview import OverviewResponse
from backend.app.services.analytics_service import AnalyticsService

router = APIRouter(tags=["Dashboard Overview"])


@router.get(
    "/overview",
    response_model=OverviewResponse,
    summary="Global AMR surveillance KPIs strictly separated by WHO data domain",
)
async def get_overview() -> OverviewResponse:
    return await AnalyticsService().get_overview()
