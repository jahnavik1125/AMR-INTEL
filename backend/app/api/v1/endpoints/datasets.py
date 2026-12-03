"""Dataset Information & Cryptographic Provenance Endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.pipeline import DatasetProvenanceResponse
from backend.app.services.pipeline_service import PipelineService

router = APIRouter(tags=["Dataset Provenance"])


@router.get(
    "/datasets",
    response_model=DatasetProvenanceResponse,
    summary="Official WHO dataset manifest, SHA-256 checksums, publication dates & domain policy",
)
async def get_datasets() -> DatasetProvenanceResponse:
    return await PipelineService().get_dataset_provenance()
