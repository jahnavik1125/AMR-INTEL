"""Service Health Monitoring Endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.health import SystemHealthResponse
from backend.app.services.health_service import HealthService

router = APIRouter(tags=["Service Health"])


@router.get(
    "/health",
    response_model=SystemHealthResponse,
    summary="Real-time health probe for MongoDB, Cassandra, HDFS, Spark & Gemini",
)
async def get_health() -> SystemHealthResponse:
    return await HealthService().get_system_health()
