"""API v1 Router Registration."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.v1.endpoints import (
    ai,
    alerts,
    datasets,
    health,
    overview,
    pipeline,
    spark_sql,
    surveillance,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(overview.router)
api_router.include_router(surveillance.router)
api_router.include_router(alerts.router)
api_router.include_router(datasets.router)
api_router.include_router(pipeline.router)
api_router.include_router(spark_sql.router)
api_router.include_router(ai.router)
