"""AMR-INTEL — Honest Real-Time Service Health Service (Phase 3)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from backend.app.core.database import DatabaseManager, get_db_manager
from backend.app.schemas.health import ServiceHealthItem, SystemHealthResponse


class HealthService:
    def __init__(self, db: DatabaseManager | None = None) -> None:
        self.db = db or get_db_manager()

    async def get_system_health(self) -> SystemHealthResponse:
        probes = await asyncio.gather(
            self.db.probe_mongodb(),
            self.db.probe_cassandra(),
            self.db.probe_hdfs(),
            self.db.probe_spark(),
            self.db.probe_gemini(),
        )

        services: dict[str, ServiceHealthItem] = {}
        live_count = 0
        any_hard_unavailable = False

        for p in probes:
            item = ServiceHealthItem(
                service=p.service,
                status=p.status,  # type: ignore[arg-type]
                live_connected=p.live_connected,
                fallback_active=p.fallback_active,
                latency_ms=p.latency_ms,
                endpoint=p.endpoint,
                detail=p.detail,
                ai_connection_status=p.ai_connection_status,  # type: ignore[arg-type]
            )
            services[p.service] = item
            if p.status == "HEALTHY":
                live_count += 1
            elif p.status in ("UNAVAILABLE", "CONNECTION_ERROR", "AUTHENTICATION_ERROR"):
                any_hard_unavailable = True

        if live_count == len(probes):
            overall = "HEALTHY"
        elif any_hard_unavailable:
            overall = "DEGRADED_UNAVAILABLE"
        else:
            overall = "DEGRADED_LOCAL_FALLBACK"

        gemini_probe = services.get("gemini")
        ai_conn_status = (
            gemini_probe.ai_connection_status
            if gemini_probe and gemini_probe.ai_connection_status
            else "GEMINI_NOT_CONFIGURED"
        )

        return SystemHealthResponse(
            overall_status=overall,  # type: ignore[arg-type]
            ai_connection_status=ai_conn_status,  # type: ignore[arg-type]
            execution_mode=self.db.settings.execution_mode,
            storage_mode=self.db.settings.storage_mode,
            checked_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            live_services_count=live_count,
            total_services_count=len(probes),
            services=services,
        )
