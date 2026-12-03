"""
AMR-INTEL — Apache Spark Session Factory (Phase 2)

Provides a memory-tuned SparkSession for student Docker/cluster execution
and clean runtime detection so local-mode fallback activates transparently
when PySpark or Java is not available on the host.
"""

from __future__ import annotations

import os
import shutil
from typing import Any


class SparkUnavailableError(RuntimeError):
    """Raised when PySpark or JVM is unavailable in the current runtime."""


def is_spark_runtime_available() -> tuple[bool, str]:
    if not shutil.which("java"):
        return False, "Java runtime (JVM) not found on PATH"
    try:
        import pyspark  # noqa: F401
    except ImportError:
        return False, "pyspark package not installed in current Python environment"
    return True, "PySpark + JVM available"


def build_spark_session(app_name: str | None = None) -> Any:
    """Create a memory-tuned SparkSession for AMR-INTEL analytics."""
    available, reason = is_spark_runtime_available()
    if not available:
        raise SparkUnavailableError(reason)

    from pyspark.sql import SparkSession

    master = os.getenv("SPARK_MASTER_URL", "local[2]")
    driver_mem = os.getenv("SPARK_DRIVER_MEMORY", "512m")
    exec_mem = os.getenv("SPARK_EXECUTOR_MEMORY", "512m")
    hdfs_host = os.getenv("HDFS_NAMENODE_HOST", "localhost")
    hdfs_port = os.getenv("HDFS_IPC_PORT", "9000")
    storage_mode = os.getenv("STORAGE_MODE", "local").lower()

    builder = (
        SparkSession.builder.appName(app_name or os.getenv("SPARK_APP_NAME", "AMR-INTEL-Analytics"))
        .master(master)
        .config("spark.driver.memory", driver_mem)
        .config("spark.executor.memory", exec_mem)
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.parquet.compression.codec", "snappy")
    )

    if storage_mode == "hdfs":
        builder = builder.config("spark.hadoop.fs.defaultFS", f"hdfs://{hdfs_host}:{hdfs_port}")

    return builder.getOrCreate()
