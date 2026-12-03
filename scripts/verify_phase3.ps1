<#
.SYNOPSIS
    AMR-INTEL Phase 3 FastAPI Backend & Gemini AI Verification Script (Windows PowerShell)
.DESCRIPTION
    Runs the complete Phase 3 backend unit & integration test suite against real
    Phase 2 verified WHO analytics outputs and validates OpenAPI + service health.
#>

$ErrorActionPreference = "Stop"

Write-Host "=== AMR-INTEL Phase 3 Backend & Gemini AI Verification ===" -ForegroundColor Cyan

# 1. Verify Phase 2 outputs exist (or generate them cleanly if missing)
if (-not (Test-Path ".local_data/metrics/phase2_pipeline_summary.json")) {
    Write-Host "Phase 2 local outputs not found; running Phase 2 pipeline..." -ForegroundColor Yellow
    python scripts/run_phase2_pipeline.py
    if ($LASTEXITCODE -ne 0) { throw "Phase 2 pipeline failed." }
}

# 2. Run Phase 3 FastAPI + Gemini test suite
python -m unittest tests.test_phase3_backend -v
if ($LASTEXITCODE -ne 0) {
    throw "Phase 3 backend test suite failed."
}

# 3. Also re-verify Phase 2 tests stay 100% green (regression check)
python -m unittest tests.test_phase2_pipeline -v
if ($LASTEXITCODE -ne 0) {
    throw "Phase 2 regression test suite failed."
}

# 4. Print actual live service health probe payload
python -c "import json; from fastapi.testclient import TestClient; from backend.app.main import create_app; c = TestClient(create_app()); print(json.dumps(c.get('/api/v1/health').json(), indent=2))"

Write-Host "=== Phase 3 Verification Completed Successfully ===" -ForegroundColor Cyan
