"""Pydantic v2 schemas for Grounded Gemini AI Epidemiological Intelligence."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.schemas.health import AiConnectionStatus


class BriefingRequest(BaseModel):
    source_domain: Literal["WHO_GHO_INDICATOR", "WHO_GHO_GASP_PAIRED"] = "WHO_GHO_INDICATOR"
    indicator_code: str | None = None
    who_region_code: str | None = None
    country_code: str | None = None
    force_refresh: bool = False


class TrendExplanationRequest(BaseModel):
    source_domain: Literal["WHO_GHO_INDICATOR", "WHO_GHO_GASP_PAIRED"] = "WHO_GHO_INDICATOR"
    indicator_code: str | None = None
    antibiotic: str | None = None
    country_code: str | None = None
    who_region_code: str | None = None
    force_refresh: bool = False


class AlertExplanationRequest(BaseModel):
    alert_id: str = Field(..., min_length=4, max_length=64)
    force_refresh: bool = False


class CopilotRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)
    country_code: str | None = None
    who_region_code: str | None = None
    indicator_code: str | None = None
    antibiotic: str | None = None
    force_refresh: bool = False


class ExecutiveReportRequest(BaseModel):
    who_region_code: str | None = None
    audience: Literal["PUBLIC_HEALTH_MINISTRY", "HOSPITAL_STEWARDSHIP", "EXECUTIVE_SUMMARY"] = (
        "EXECUTIVE_SUMMARY"
    )
    force_refresh: bool = False


class GroundedAiResponse(BaseModel):
    feature: str
    ai_mode: Literal["GEMINI_LIVE", "DETERMINISTIC_GROUNDED_FALLBACK"]
    ai_connection_status: AiConnectionStatus = "LOCAL_FALLBACK"
    gemini_invoked: bool
    model_used: str
    cache_hit: bool
    cache_key: str
    generated_at_utc: str
    content_markdown: str
    notice: str | None = None
    grounded_evidence: dict[str, Any]
    grounding_policy: str = (
        "All statistics strictly grounded in verified AMR-INTEL backend analytics; "
        "no synthetic values or unverified estimates."
    )
