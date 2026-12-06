"""
AMR-INTEL — Real Apache Spark Cluster SQL Runner

Submitted directly to the live Apache Spark 3.5.3 cluster:
    /opt/spark/bin/spark-submit --master spark://spark-master:7077 \
        /opt/amr-intel/bigdata/spark/jobs/run_cluster_spark_sql.py

Reads curated Parquet files, executes the canonical Spark SQL queries in
bigdata/spark/sql/, writes real Snappy Parquet outputs produced by Spark,
and records genuine Spark cluster application_id & execution metrics.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    t0 = time.perf_counter()
    base_root = Path(os.getenv("AMR_CLUSTER_ROOT", "/opt/amr-intel"))
    curated_dir = base_root / ".local_data" / "hdfs" / "amr_intel" / "curated" / "parquet"
    out_dir = base_root / ".local_data" / "hdfs" / "amr_intel" / "analytics" / "parquet"
    stage_dir = base_root / ".local_data" / "hdfs" / "amr_intel" / "analytics" / "_spark_stage"
    sql_dir = base_root / "bigdata" / "spark" / "sql"
    metrics_dir = base_root / ".local_data" / "metrics"

    out_dir.mkdir(parents=True, exist_ok=True)
    stage_dir.mkdir(parents=True, exist_ok=True)
    metrics_dir.mkdir(parents=True, exist_ok=True)

    master_url = os.getenv("SPARK_MASTER_URL", "spark://spark-master:7077")

    spark = (
        SparkSession.builder.appName("AMR-INTEL-Cluster-SparkSQL")
        .master(master_url)
        .config("spark.driver.memory", "512m")
        .config("spark.executor.memory", "512m")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )

    try:
        app_id = spark.sparkContext.applicationId
        spark_version = spark.version

        sdg_path = str(curated_dir / "who_gho_sdg3d2.parquet")
        gasp_path = str(curated_dir / "who_gho_gasp_paired.parquet")

        spark.read.parquet(sdg_path).createOrReplaceTempView("who_gho_sdg3d2")
        spark.read.parquet(gasp_path).createOrReplaceTempView("who_gho_gasp_paired")

        queries = {
            "window_trends_gho_sdg3d2": (sql_dir / "gho_sdg3d2_window_trends.sql").read_text(encoding="utf-8"),
            "window_trends_gasp_paired": (sql_dir / "gasp_paired_window_trends.sql").read_text(encoding="utf-8"),
            "regional_benchmarks_gasp": (sql_dir / "regional_benchmarks.sql").read_text(encoding="utf-8"),
        }

        output_summary = {}
        for name, sql_text in queries.items():
            df = spark.sql(sql_text)
            row_count = df.count()
            tmp_out = stage_dir / name
            if tmp_out.exists():
                shutil.rmtree(tmp_out)

            (
                df.coalesce(1)
                .write.mode("overwrite")
                .option("compression", "snappy")
                .parquet(str(tmp_out))
            )

            part_files = sorted(tmp_out.glob("part-*.parquet"))
            if not part_files:
                raise RuntimeError(f"Spark produced no parquet part file for {name}")

            target_file = out_dir / f"{name}.parquet"
            shutil.copyfile(part_files[0], target_file)
            output_summary[name] = {
                "rows": int(row_count),
                "parquet_path": f".local_data/hdfs/amr_intel/analytics/parquet/{name}.parquet",
                "parquet_bytes": int(target_file.stat().st_size),
            }

        shutil.rmtree(stage_dir, ignore_errors=True)
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)

        metrics = {
            "stage": "spark_sql_window_analytics",
            "executed_at_utc": utc_now_iso(),
            "execution_mode": "SPARK_CLUSTER_LIVE",
            "engine_detail": (
                f"Apache Spark {spark_version} distributed cluster "
                f"(master={master_url}, app_id={app_id})"
            ),
            "spark_master": master_url,
            "spark_version": spark_version,
            "application_id": app_id,
            "queries_executed": list(queries.keys()),
            "outputs": output_summary,
            "duration_ms": duration_ms,
        }
        (metrics_dir / "04_spark_sql_analytics.json").write_text(
            json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(
            f"[Spark Cluster LIVE] app_id={app_id} | version={spark_version} | "
            f"SDG3.d.2={output_summary['window_trends_gho_sdg3d2']['rows']} rows | "
            f"GASP={output_summary['window_trends_gasp_paired']['rows']} rows | "
            f"Benchmarks={output_summary['regional_benchmarks_gasp']['rows']} rows | "
            f"duration={duration_ms} ms"
        )
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
