<#
.SYNOPSIS
    AMR-INTEL Phase 2 Big Data Processing Verification Script (Windows PowerShell)
.DESCRIPTION
    Executes the full Phase 2 Big Data pipeline (HDFS ingestion -> PySpark ETL ->
    Hadoop Streaming MapReduce -> Spark SQL Window Analytics -> Statistical Early Warning ->
    Cassandra & MongoDB Dual-Sink Persistence) and runs the automated unittest suite.
#>

$ErrorActionPreference = "Stop"

Write-Host "=== AMR-INTEL Phase 2 Big Data Verification ===" -ForegroundColor Cyan

# 1. Verify Phase 1 verified datasets exist before running Phase 2
python data/scripts/verify_datasets.py
if ($LASTEXITCODE -ne 0) {
    throw "Phase 1 dataset verification failed. Run data/scripts/fetch_who_data.py first."
}

# 2. Run automated Phase 2 test suite (executes full pipeline + verifies all 7 test groups)
python -m unittest tests.test_phase2_pipeline -v
if ($LASTEXITCODE -ne 0) {
    throw "Phase 2 test suite failed."
}

Write-Host "=== Phase 2 Verification Completed Successfully ===" -ForegroundColor Cyan
