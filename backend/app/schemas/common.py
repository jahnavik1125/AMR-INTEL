"""Common Pydantic v2 schemas and surveillance domain literals."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SourceDomain = Literal[
    "WHO_GHO_INDICATOR",
    "WHO_GHO_GASP_PAIRED",
    "WHO_GLASS_LAB_SURVEILLANCE",
]

SeverityLevel = Literal["CRITICAL", "HIGH", "ELEVATED", "BASELINE"]
TriageStatus = Literal["OPEN", "INVESTIGATING", "ACKNOWLEDGED", "RESOLVED"]


class ErrorResponse(BaseModel):
    error: str
    detail: str
    status_code: int
    path: str | None = None


class ProvenanceNote(BaseModel):
    source_domain: str
    aggregation_method: str
    has_isolate_denominator: bool
    note: str
    latest_who_publication_date: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
