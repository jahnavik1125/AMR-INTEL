"""Pydantic v2 schemas for honest service health monitoring."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ServiceStatus = Literal[
    "HEALTHY",
    "STARTING",
    "LOCAL_FALLBACK",
    "NOT_CONFIGURED",
    "CONNECTION_ERROR",
    "AUTHENTICATION_ERROR",
    "UNAVAILABLE",
]
OverallStatus = Literal["HEALTHY", "DEGRADED_LOCAL_FALLBACK", "DEGRADED_UNAVAILABLE"]
AiConnectionStatus = Literal[
    "GEMINI_CONNECTED",
    "GEMINI_NOT_CONFIGURED",
    "GEMINI_AUTH_FAILED",
    "GEMINI_API_ERROR",
    "LOCAL_FALLBACK",
]


class ServiceHealthItem(BaseModel):
    service: str
    status: ServiceStatus
    live_connected: bool
    fallback_active: bool
    latency_ms: float | None = None
    endpoint: str | None = None
    detail: str
    ai_connection_status: AiConnectionStatus | None = None


class SystemHealthResponse(BaseModel):
    overall_status: OverallStatus
    api_status: Literal["HEALTHY"] = "HEALTHY"
    ai_connection_status: AiConnectionStatus = "GEMINI_NOT_CONFIGURED"
    execution_mode: str
    storage_mode: str
    checked_at_utc: str
    live_services_count: int
    total_services_count: int
    services: dict[str, ServiceHealthItem]
