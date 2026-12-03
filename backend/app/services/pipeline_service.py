"""AMR-INTEL — Dataset Provenance & Pipeline Telemetry Service (Phase 3)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.cassandra_repo import CassandraRepository
from backend.app.repositories.mongo_repo import MongoRepository
from backend.app.schemas.pipeline import DatasetProvenanceResponse, PipelineMetricsResponse


class PipelineService:
    def __init__(
        self,
        settings: Settings | None = None,
        mongo_repo: MongoRepository | None = None,
        cass_repo: CassandraRepository | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.mongo = mongo_repo or MongoRepository()
        self.cass = cass_repo or CassandraRepository()

    async def get_dataset_provenance(self) -> DatasetProvenanceResponse:
        def _load_manifest() -> dict[str, Any]:
            if self.settings.manifest_path.exists():
                return json.loads(self.settings.manifest_path.read_text(encoding="utf-8"))
            return {"manifest_version": "unknown", "generated_at_utc": "", "datasets": []}

        manifest = await asyncio.to_thread(_load_manifest)
        datasets = manifest.get("datasets", [])
        if not datasets:
            datasets = await self.mongo.get_dataset_provenance()

        return DatasetProvenanceResponse(
            manifest_version=str(manifest.get("manifest_version", "1.0.0")),
            generated_at_utc=str(manifest.get("generated_at_utc", "")),
            total_datasets=len(datasets),
            strict_separation_policy=(
                "WHO_GHO_INDICATOR (SDG 3.d.2 percentages without raw isolate denominators), "
                "WHO_GHO_GASP_PAIRED (N. gonorrhoeae proportions paired with official tested isolate counts), "
                "and WHO_GLASS_LAB_SURVEILLANCE (official GLASS Dashboard CSV exports) are strictly separated "
                "across storage, analytics, and APIs."
            ),
            datasets=datasets,
        )

    async def get_pipeline_metrics(self) -> PipelineMetricsResponse:
        summary_path = self.settings.metrics_dir / "phase2_pipeline_summary.json"

        def _read_summary() -> dict[str, Any] | None:
            if not summary_path.exists():
                return None
            return json.loads(summary_path.read_text(encoding="utf-8"))

        summary = await asyncio.to_thread(_read_summary)
        recent_runs = await self.mongo.get_pipeline_runs(limit=15)
        cass_metrics = await self.cass.get_pipeline_job_metrics(limit=15)

        if summary is None:
            return PipelineMetricsResponse(
                available=False,
                stages={"cassandra_job_metrics": cass_metrics},
                recent_runs=recent_runs,
            )

        return PipelineMetricsResponse(
            available=True,
            run_id=summary.get("run_id"),
            completed_at_utc=summary.get("completed_at_utc"),
            total_duration_ms=summary.get("total_duration_ms"),
            stages=summary.get("stages", {}),
            recent_runs=recent_runs,
        )
