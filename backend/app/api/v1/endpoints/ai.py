"""Grounded Gemini AI Epidemiological Intelligence Endpoints (Unary + SSE Streaming)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from backend.app.repositories.mongo_repo import MongoRepository
from backend.app.schemas.ai import (
    AlertExplanationRequest,
    BriefingRequest,
    CopilotRequest,
    ExecutiveReportRequest,
    GroundedAiResponse,
    TrendExplanationRequest,
)
from backend.app.services.gemini_service import GeminiIntelligenceService

router = APIRouter(prefix="/ai", tags=["Gemini AI Intelligence"])


@router.post(
    "/briefing",
    response_model=GroundedAiResponse,
    summary="Generate a grounded surveillance briefing (cached by filter scope & manifest hash)",
)
async def create_briefing(req: BriefingRequest) -> GroundedAiResponse:
    return await GeminiIntelligenceService().generate_briefing(req)


@router.post(
    "/briefing/stream",
    summary="Stream a grounded surveillance briefing via Server-Sent Events (SSE)",
)
async def stream_briefing(req: BriefingRequest) -> StreamingResponse:
    svc = GeminiIntelligenceService()
    evidence, task_prompt, fallback = await svc.build_briefing_context(req)
    gen = svc.stream_grounded_response(
        feature="surveillance_briefing",
        cache_params=req.model_dump(exclude={"force_refresh"}),
        task_prompt=task_prompt,
        evidence=evidence,
        fallback_markdown=fallback,
        force_refresh=req.force_refresh,
    )
    return StreamingResponse(gen, media_type="text/event-stream")


@router.post(
    "/explain-trend",
    response_model=GroundedAiResponse,
    summary="Explain verified Spark SQL antimicrobial resistance trends",
)
async def explain_trend(req: TrendExplanationRequest) -> GroundedAiResponse:
    return await GeminiIntelligenceService().explain_trend(req)


@router.post(
    "/explain-alert",
    response_model=GroundedAiResponse,
    summary="Explain an early warning alert, AMR Risk Index decomposition & WHO AWaRe actions",
)
async def explain_alert(req: AlertExplanationRequest) -> GroundedAiResponse:
    res = await GeminiIntelligenceService().explain_alert(req)
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Early warning alert '{req.alert_id}' not found.",
        )
    return res


@router.post(
    "/copilot",
    response_model=GroundedAiResponse,
    summary="Natural-language AMR Copilot grounded dynamically in verified backend analytics",
)
async def ask_copilot(req: CopilotRequest) -> GroundedAiResponse:
    return await GeminiIntelligenceService().ask_copilot(req)


@router.post(
    "/copilot/stream",
    summary="Stream AMR Copilot response via Server-Sent Events (SSE)",
)
async def stream_copilot(req: CopilotRequest) -> StreamingResponse:
    svc = GeminiIntelligenceService()
    evidence, task_prompt, fallback = await svc.build_copilot_context(req)
    gen = svc.stream_grounded_response(
        feature="amr_copilot",
        cache_params=req.model_dump(exclude={"force_refresh"}),
        task_prompt=task_prompt,
        evidence=evidence,
        fallback_markdown=fallback,
        force_refresh=req.force_refresh,
    )
    return StreamingResponse(gen, media_type="text/event-stream")


@router.post(
    "/executive-report",
    response_model=GroundedAiResponse,
    summary="Generate an audience-tailored executive AMR surveillance report",
)
async def create_executive_report(req: ExecutiveReportRequest) -> GroundedAiResponse:
    return await GeminiIntelligenceService().generate_executive_report(req)


@router.get(
    "/briefings",
    summary="List cached AI briefings & reports stored in MongoDB (or local mirror)",
)
async def list_cached_briefings(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
    items = await MongoRepository().list_ai_briefings(limit=limit)
    return {"count": len(items), "items": items}
