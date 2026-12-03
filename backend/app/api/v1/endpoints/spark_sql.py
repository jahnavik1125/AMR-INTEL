"""Curated Spark SQL Analytical Explorer Endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from backend.app.repositories.spark_sql_repo import SparkSqlRepository
from backend.app.schemas.pipeline import (
    SparkSqlQueryRequest,
    SparkSqlQueryResponse,
    SparkSqlViewInfo,
)

router = APIRouter(prefix="/spark-sql", tags=["Spark SQL Explorer"])


@router.get(
    "/views",
    response_model=list[SparkSqlViewInfo],
    summary="List curated Spark SQL analytical views over verified Phase 2 Parquet outputs",
)
async def list_spark_sql_views() -> list[SparkSqlViewInfo]:
    views = SparkSqlRepository().list_views()
    return [SparkSqlViewInfo(**v) for v in views]


@router.post(
    "/query",
    response_model=SparkSqlQueryResponse,
    summary="Execute a safe parameterized Spark SQL / ANSI SQL analytical view query",
)
async def execute_spark_sql_view(req: SparkSqlQueryRequest) -> SparkSqlQueryResponse:
    try:
        res = await SparkSqlRepository().execute_curated_view(
            view_id=req.view_id,
            who_region_code=req.who_region_code,
            country_code=req.country_code,
            indicator_code=req.indicator_code,
            antibiotic=req.antibiotic,
            year_from=req.year_from,
            year_to=req.year_to,
            limit=req.limit,
        )
        return SparkSqlQueryResponse(**res)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
