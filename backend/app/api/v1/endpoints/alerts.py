"""Early Warning Alerts & Triage Workflow Endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from backend.app.schemas.alerts import (
    AlertDetailResponse,
    AlertListResponse,
    AlertStatusUpdateRequest,
    AlertSummaryItem,
)
from backend.app.services.alert_service import AlertService

router = APIRouter(prefix="/alerts", tags=["Early Warning Alerts"])


@router.get(
    "",
    response_model=AlertListResponse,
    summary="List prioritized AMR early warning alerts with severity and triage counts",
)
async def list_alerts(
    severity: str | None = Query(default=None, description="CRITICAL | HIGH | ELEVATED"),
    source_domain: str | None = Query(default=None),
    triage_status: str | None = Query(default=None, description="OPEN | INVESTIGATING | ACKNOWLEDGED | RESOLVED"),
    who_region_code: str | None = Query(default=None),
    country_code: str | None = Query(default=None),
    confidence_tier: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AlertListResponse:
    return await AlertService().list_alerts(
        severity=severity,
        source_domain=source_domain,
        triage_status=triage_status,
        who_region_code=who_region_code,
        country_code=country_code,
        confidence_tier=confidence_tier,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{alert_id}",
    response_model=AlertDetailResponse,
    summary="Inspect a single alert with Cassandra historical series & AMR Risk Index decomposition",
)
async def get_alert_detail(alert_id: str) -> AlertDetailResponse:
    detail = await AlertService().get_alert_detail(alert_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Early warning alert '{alert_id}' not found.",
        )
    return detail


@router.patch(
    "/{alert_id}/status",
    response_model=AlertSummaryItem,
    summary="Acknowledge, investigate, or resolve an early warning alert with audit note",
)
async def update_alert_status(
    alert_id: str, payload: AlertStatusUpdateRequest
) -> AlertSummaryItem:
    updated = await AlertService().update_alert_status(alert_id, payload)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Early warning alert '{alert_id}' not found.",
        )
    return updated
