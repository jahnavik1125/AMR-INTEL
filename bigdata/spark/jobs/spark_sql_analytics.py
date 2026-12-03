"""
AMR-INTEL — Spark SQL Window-Based Trend Analytics (Phase 2, Step 4)

Executes the canonical ANSI/Spark SQL window query suite in bigdata/spark/sql/:
  - gho_sdg3d2_window_trends.sql  (LAG, 3-yr rolling avg, regional percentile rank)
  - gasp_paired_window_trends.sql (LAG, denominator-weighted 3-yr rolling rate, percentile rank)
  - regional_benchmarks.sql       (denominator-weighted regional benchmarks)

Runs natively on Apache Spark SQL when PySpark + JVM are available, or runs the
EXACT SAME .sql files against SQLite's ANSI SQL window engine in local-mode fallback.
"""

from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import (
    HDFS_BASE_PATH,
    STORAGE_MODE,
    hdfs_to_local_path,
    probe_webhdfs,
    put_file_to_lake,
    utc_now_iso,
    write_metrics_artifact,
)
from bigdata.spark.config.spark_session import SparkUnavailableError, build_spark_session

SQL_DIR = PROJECT_ROOT / "bigdata" / "spark" / "sql"


def run_spark_sql_analytics() -> dict[str, Any]:
    t0 = time.perf_counter()
    curated_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/parquet")
    out_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/analytics/parquet")
    out_dir.mkdir(parents=True, exist_ok=True)

    sdg_pq = curated_dir / "who_gho_sdg3d2.parquet"
    gasp_pq = curated_dir / "who_gho_gasp_paired.parquet"
    if not sdg_pq.exists() or not gasp_pq.exists():
        raise FileNotFoundError("Curated Parquet files missing. Run etl_clean_standardize.py first.")

    queries = {
        "window_trends_gho_sdg3d2": (SQL_DIR / "gho_sdg3d2_window_trends.sql").read_text(encoding="utf-8"),
        "window_trends_gasp_paired": (SQL_DIR / "gasp_paired_window_trends.sql").read_text(encoding="utf-8"),
        "regional_benchmarks_gasp": (SQL_DIR / "regional_benchmarks.sql").read_text(encoding="utf-8"),
    }

    results: dict[str, pd.DataFrame] = {}
    engine_mode = "LOCAL_SQLITE_ANSI_WINDOW_FALLBACK"
    engine_detail = f"SQLite {sqlite3.sqlite_version} ANSI window fallback"

    try:
        spark = build_spark_session("AMR-INTEL-SparkSQL")
        engine_mode = "SPARK_SQL_LIVE"
        engine_detail = f"Apache Spark SQL {spark.version}"
        try:
            spark.read.parquet(str(sdg_pq)).createOrReplaceTempView("who_gho_sdg3d2")
            spark.read.parquet(str(gasp_pq)).createOrReplaceTempView("who_gho_gasp_paired")
            for name, sql_text in queries.items():
                results[name] = spark.sql(sql_text).toPandas()
        finally:
            spark.stop()
    except SparkUnavailableError as exc:
        engine_detail = f"{exc}; executed identical .sql queries on SQLite {sqlite3.sqlite_version}"
        sdg_df = pd.read_parquet(sdg_pq)
        gasp_df = pd.read_parquet(gasp_pq)
        conn = sqlite3.connect(":memory:")
        try:
            sdg_df.to_sql("who_gho_sdg3d2", conn, index=False, if_exists="replace")
            gasp_df.to_sql("who_gho_gasp_paired", conn, index=False, if_exists="replace")
            for name, sql_text in queries.items():
                results[name] = pd.read_sql_query(sql_text, conn)
        finally:
            conn.close()

    # Save analytical outputs as Snappy Parquet
    output_summary: dict[str, Any] = {}
    hdfs_live, _ = probe_webhdfs() if STORAGE_MODE == "hdfs" else (False, "STORAGE_MODE=local")

    for name, df in results.items():
        pq_path = out_dir / f"{name}.parquet"
        pq.write_table(pa.Table.from_pandas(df, preserve_index=False), pq_path, compression="snappy")
        if STORAGE_MODE == "hdfs" and hdfs_live:
            put_file_to_lake(pq_path, f"{HDFS_BASE_PATH}/analytics/parquet/{pq_path.name}")
        output_summary[name] = {
            "rows": len(df),
            "parquet_path": pq_path.relative_to(PROJECT_ROOT).as_posix(),
            "parquet_bytes": pq_path.stat().st_size,
        }

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    metrics = {
        "stage": "spark_sql_window_analytics",
        "executed_at_utc": utc_now_iso(),
        "execution_mode": engine_mode,
        "engine_detail": engine_detail,
        "queries_executed": list(queries.keys()),
        "outputs": output_summary,
        "duration_ms": duration_ms,
    }
    write_metrics_artifact("04_spark_sql_analytics", metrics)
    return metrics


def main() -> int:
    m = run_spark_sql_analytics()
    out = m["outputs"]
    print(
        f"[Spark SQL] mode={m['execution_mode']} | "
        f"SDG3.d.2 trends={out['window_trends_gho_sdg3d2']['rows']} rows | "
        f"GASP trends={out['window_trends_gasp_paired']['rows']} rows | "
        f"Regional benchmarks={out['regional_benchmarks_gasp']['rows']} rows | "
        f"duration={m['duration_ms']} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
