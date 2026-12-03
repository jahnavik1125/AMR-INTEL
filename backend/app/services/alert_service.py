"""AMR-INTEL — Early Warning Alerts & Triage Workflow Service (Phase 3)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from backend.app.repositories.cassandra_repo import CassandraRepository
from backend.app.repositories.mongo_repo import MongoRepository
from backend.app.schemas.alerts import (
    AlertDetailResponse,
    AlertListResponse,
    AlertStatusUpdateRequest,
    AlertSummaryItem,
)


class AlertService:
    def __init__(
        self,
        mongo_repo: MongoRepository | None = None,
        cass_repo: CassandraRepository | None = None,
    ) -> None:
        self.mongo = mongo_repo or MongoRepository()
        self.cass = cass_repo or CassandraRepository()

    async def list_alerts(
        self,
        severity: str | None = None,
        source_domain: str | None = None,
        triage_status: str | None = None,
        who_region_code: str | None = None,
        country_code: str | None = None,
        confidence_tier: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AlertListResponse:
        all_alerts = await self.mongo.list_alert_investigations()
        sev_counts = Counter(a.get("severity", "UNKNOWN") for a in all_alerts)
        triage_counts = Counter(a.get("triage_status", "OPEN") for a in all_alerts)

        matched: list[dict[str, Any]] = []
        for a in all_alerts:
            if severity and a.get("severity") != severity.upper():
                continue
            if source_domain and a.get("source_domain") != source_domain:
                continue
            if triage_status and a.get("triage_status", "OPEN") != triage_status.upper():
                continue
            if who_region_code and a.get("who_region_code") != who_region_code.upper():
                continue
            if country_code and a.get("country_code") != country_code.upper():
                continue
            if confidence_tier and a.get("confidence_tier") != confidence_tier.upper():
                continue
            matched.append(a)

        page = matched[offset : offset + limit]
        return AlertListResponse(
            total_matching=len(matched),
            limit=limit,
            offset=offset,
            severity_counts=dict(sev_counts),
            triage_counts=dict(triage_counts),
            alerts=[AlertSummaryItem(**item) for item in page],
        )

    async def get_alert_detail(self, alert_id: str) -> AlertDetailResponse | None:
        doc = await self.mongo.get_alert_investigation(alert_id)
        if doc is None:
            return None

        if doc["source_domain"] == "WHO_GHO_INDICATOR":
            hist = await self.cass.get_gho_timeseries(
                indicator_code=doc["indicator_code"], country_code=doc["country_code"]
            )
        elif doc["source_domain"] == "WHO_GHO_GASP_PAIRED":
            hist = await self.cass.get_gasp_timeseries(
                antibiotic=doc["antibiotic"],
                pathogen=doc["pathogen"],
                country_code=doc["country_code"],
            )
        else:
            hist = await self.cass.get_glass_lab_timeseries(
                specimen_type=doc["specimen_type"],
                pathogen=doc["pathogen"],
                antibiotic=doc["antibiotic"],
                country_code=doc["country_code"],
            )

        formula_breakdown = {
            "formula": "R_s = 100 * (0.40*B_s + 0.25*T_s + 0.20*A_s + 0.15*C_s)",
            "components": {
                "B_s_burden": {"value": doc["subscore_burden_b"], "weight": 0.40, "contribution": round(40.0 * doc["subscore_burden_b"], 2)},
                "T_s_trend_velocity": {"value": doc["subscore_trend_t"], "weight": 0.25, "contribution": round(25.0 * doc["subscore_trend_t"], 2), "slope_pp_per_yr": doc.get("trend_slope_pp_per_yr")},
                "A_s_anomaly_zscore": {"value": doc["subscore_anomaly_a"], "weight": 0.20, "contribution": round(20.0 * doc["subscore_anomaly_a"], 2), "z_score": doc.get("anomaly_z_score")},
                "C_s_clinical_criticality": {"value": doc["subscore_criticality_c"], "weight": 0.15, "contribution": round(15.0 * doc["subscore_criticality_c"], 2), "bppl_tier": doc["bppl_priority_tier"], "aware_category": doc["aware_category"]},
            },
            "amr_risk_index": doc["amr_risk_index"],
            "confidence_tier": doc["confidence_tier"],
            "denominator_status": doc["denominator_status"],
        }

        return AlertDetailResponse(
            alert=AlertSummaryItem(**doc),
            historical_series=hist,
            risk_formula_breakdown=formula_breakdown,
        )

    async def update_alert_status(
        self, alert_id: str, req: AlertStatusUpdateRequest
    ) -> AlertSummaryItem | None:
        updated = await self.mongo.update_alert_status(
            alert_id=alert_id,
            triage_status=req.triage_status,
            actor=req.actor,
            note=req.note,
        )
        if updated is None:
            return None
        return AlertSummaryItem(**updated)
