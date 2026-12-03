"""Big Data Pipeline Execution Metrics Endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.pipeline import PipelineMetricsResponse
from backend.app.services.pipeline_service import PipelineService

router = APIRouter(prefix="/pipeline", tags=["Big Data Pipeline Operations"])


@router.get(
    "/metrics",
    response_model=PipelineMetricsResponse,
    summary="Actual Phase 2 Big Data execution metrics across HDFS, ETL, MapReduce, Spark SQL & DB sinks",
)
async def get_pipeline_metrics() -> PipelineMetricsResponse:
    return await PipelineService().get_pipeline_metrics()
