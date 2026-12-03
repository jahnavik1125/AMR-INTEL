"""
AMR-INTEL — End-to-End Phase 2 Big Data Pipeline Orchestrator

Executes all 6 Big Data processing stages in deterministic order using real
verified Phase 1 WHO data (zero fabricated records):
  1. Hadoop HDFS / Data Lake Ingestion
  2. PySpark ETL (Validation, Cleaning, Deduplication, WHO AWaRe/BPPL Enrichment, Parquet)
  3. Python Hadoop Streaming MapReduce (Weighted Resistance + MDR Hotspot Rollups)
  4. Spark SQL Window Trend Analysis (LAG, Rolling 3-Yr Averages, Percentile Ranks)
  5. Statistical Anomaly Detection & Early Warning Engine (OLS Velocity + Z-Score + Risk Index)
  6. Dual-Sink Database Persistence (Apache Cassandra + MongoDB with local-mode fallback)

Outputs a complete consolidated processing metrics report to:
  .local_data/metrics/phase2_pipeline_summary.json
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import utc_now_iso, write_metrics_artifact
from bigdata.hadoop.upload_to_hdfs import ingest_to_hdfs
from bigdata.mapreduce.run_mapreduce import run_all_mapreduce_jobs
from bigdata.spark.jobs.early_warning_detector import run_early_warning_detection
from bigdata.spark.jobs.etl_clean_standardize import run_etl
from bigdata.spark.jobs.export_to_databases import export_dual_sink
from bigdata.spark.jobs.spark_sql_analytics import run_spark_sql_analytics


def run_full_phase2_pipeline() -> dict[str, Any]:
    run_id = f"amr-p2-{uuid.uuid4().hex[:8]}"
    t0 = time.perf_counter()

    print("=" * 84)
    print(f"AMR-INTEL PHASE 2 BIG DATA PIPELINE (run_id={run_id})")
    print("=" * 84)

    s1 = ingest_to_hdfs()
    print(f"[1/6] HDFS Ingestion    : mode={s1['execution_mode']} | {s1['files_ingested']} files ({s1['total_bytes_ingested']:,} B) | {s1['duration_ms']} ms")

    s2 = run_etl()
    d2 = s2["datasets"]
    print(
        f"[2/6] PySpark ETL       : mode={s2['execution_mode']} | "
        f"SDG3.d.2={d2['who_gho_sdg3d2']['curated_rows']}, "
        f"GASP_paired={d2['who_gho_gasp_paired']['curated_paired_rows']}, "
        f"GLASS_lab={d2['who_glass_lab']['curated_rows']} | {s2['duration_ms']} ms"
    )

    s3 = run_all_mapreduce_jobs()
    j1 = s3["jobs"]["resistance_rate_job"]
    j2 = s3["jobs"]["mdr_hotspot_job"]
    print(
        f"[3/6] MapReduce Jobs    : mode={s3['execution_mode']} | "
        f"resistance_rates={j1['reduced_output_records']} strata, "
        f"hotspots={j2['reduced_output_records']} strata | {s3['total_duration_ms']} ms"
    )

    s4 = run_spark_sql_analytics()
    o4 = s4["outputs"]
    print(
        f"[4/6] Spark SQL Windows : mode={s4['execution_mode']} | "
        f"SDG_trends={o4['window_trends_gho_sdg3d2']['rows']}, "
        f"GASP_trends={o4['window_trends_gasp_paired']['rows']}, "
        f"benchmarks={o4['regional_benchmarks_gasp']['rows']} | {s4['duration_ms']} ms"
    )

    s5 = run_early_warning_detection()
    print(
        f"[5/6] Early Warning     : strata={s5['total_strata_evaluated']} | "
        f"alerts={s5['actionable_alerts_emitted']} | "
        f"severity={s5['severity_breakdown']} | "
        f"Z>=2={s5['statistical_anomalies_z_ge_2']} | {s5['duration_ms']} ms"
    )

    s6 = export_dual_sink(run_id=run_id)
    print(
        f"[6/6] Dual-Sink Export  : Cassandra={s6['cassandra']['mode']} "
        f"({sum(s6['cassandra']['tables_written'].values())} rows) | "
        f"MongoDB={s6['mongodb']['mode']} "
        f"({sum(s6['mongodb']['collections_written'].values())} docs) | {s6['total_duration_ms']} ms"
    )

    total_ms = round((time.perf_counter() - t0) * 1000, 2)
    summary = {
        "run_id": run_id,
        "completed_at_utc": utc_now_iso(),
        "total_duration_ms": total_ms,
        "stages": {
            "01_hdfs_ingestion": s1,
            "02_pyspark_etl": s2,
            "03_mapreduce_jobs": s3,
            "04_spark_sql_analytics": s4,
            "05_early_warning_detection": s5,
            "06_dual_sink_export": s6,
        },
    }
    out_path = write_metrics_artifact("phase2_pipeline_summary", summary)
    print("-" * 84)
    print(f"PIPELINE COMPLETED IN {total_ms} ms | Summary: {out_path.relative_to(PROJECT_ROOT).as_posix()}")
    print("=" * 84)
    return summary


if __name__ == "__main__":
    run_full_phase2_pipeline()
