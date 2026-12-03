"""Pydantic v2 schemas for honest service health monitoring."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ServiceStatus = Literal["HEALTHY", "LOCAL_FALLBACK", "UNAVAILABLE", "NOT_CONFIGURED"]
OverallStatus = Literal["HEALTHY", "DEGRADED_LOCAL_FALLBACK", "DEGRADED_UNAVAILABLE"]


class ServiceHealthItem(BaseModel):
    service: str
    status: ServiceStatus
    live_connected: bool
    fallback_active: bool
    latency_ms: float | None = None
    endpoint: str | None = None
    detail: str


class SystemHealthResponse(BaseModel):
    overall_status: OverallStatus
    api_status: Literal["HEALTHY"] = "HEALTHY"
    execution_mode: str
    storage_mode: str
    checked_at_utc: str
    live_services_count: int
    total_services_count: int
    services: dict[str, ServiceHealthItem]
