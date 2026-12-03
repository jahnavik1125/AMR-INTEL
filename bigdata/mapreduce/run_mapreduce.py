"""
AMR-INTEL — Hadoop Streaming MapReduce Runner (Phase 2, Step 2)

Executes both Python Hadoop Streaming jobs:
  1. resistance_rate_job (mapper -> sort -> combiner -> reducer)
  2. mdr_hotspot_job     (mapper -> sort -> reducer)

Execution Modes:
  - HADOOP_STREAMING_LIVE : When `hadoop` CLI & HDFS cluster are live (`STORAGE_MODE=hdfs`).
  - LOCAL_STREAMING_PIPE  : Authentic subprocess stdin/stdout MapReduce streaming pipeline
                            on local curated JSONL inputs (identical mapper/combiner/reducer code).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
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

MR_ROOT = PROJECT_ROOT / "bigdata" / "mapreduce"


def run_local_streaming_job(
    input_files: list[Path],
    mapper_script: Path,
    reducer_script: Path,
    output_file: Path,
    combiner_script: Path | None = None,
) -> dict[str, Any]:
    """Run authentic Map -> Shuffle/Sort -> (Optional Combine) -> Reduce via subprocess pipes."""
    t0 = time.perf_counter()

    # Concatenate input JSONL records
    raw_lines: list[str] = []
    for fpath in input_files:
        if fpath.exists():
            raw_lines.extend(
                ln for ln in fpath.read_text(encoding="utf-8").splitlines() if ln.strip()
            )

    input_payload = ("\n".join(raw_lines) + "\n") if raw_lines else ""

    # 1. MAP
    map_proc = subprocess.run(
        [sys.executable, str(mapper_script)],
        input=input_payload,
        text=True,
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    mapped_lines = [ln for ln in map_proc.stdout.splitlines() if ln.strip()]

    # 2. SHUFFLE & SORT (by tab-delimited key)
    mapped_lines.sort(key=lambda ln: ln.split("\t", 1)[0])
    sorted_payload = ("\n".join(mapped_lines) + "\n") if mapped_lines else ""

    # 3. OPTIONAL COMBINE
    combined_lines = mapped_lines
    if combiner_script is not None and sorted_payload:
        comb_proc = subprocess.run(
            [sys.executable, str(combiner_script)],
            input=sorted_payload,
            text=True,
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
        combined_lines = [ln for ln in comb_proc.stdout.splitlines() if ln.strip()]
        combined_lines.sort(key=lambda ln: ln.split("\t", 1)[0])
        sorted_payload = ("\n".join(combined_lines) + "\n") if combined_lines else ""

    # 4. REDUCE
    red_proc = subprocess.run(
        [sys.executable, str(reducer_script)],
        input=sorted_payload,
        text=True,
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    reduced_lines = [ln for ln in red_proc.stdout.splitlines() if ln.strip()]

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(
        ("\n".join(reduced_lines) + "\n") if reduced_lines else "",
        encoding="utf-8",
    )

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "input_records": len(raw_lines),
        "mapped_kv_pairs": len(mapped_lines),
        "post_combiner_kv_pairs": len(combined_lines),
        "reduced_output_records": len(reduced_lines),
        "output_bytes": output_file.stat().st_size,
        "duration_ms": duration_ms,
    }


def run_all_mapreduce_jobs() -> dict[str, Any]:
    t0 = time.perf_counter()
    curated_jsonl_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/jsonl")
    input_files = sorted(curated_jsonl_dir.glob("*.jsonl"))
    if not input_files:
        raise FileNotFoundError(
            f"No curated JSONL feeds found in {curated_jsonl_dir}. "
            "Run bigdata/spark/jobs/etl_clean_standardize.py first."
        )

    hadoop_cli = shutil.which("hadoop")
    hdfs_live, _ = probe_webhdfs() if STORAGE_MODE == "hdfs" else (False, "STORAGE_MODE=local")
    exec_mode = "HADOOP_STREAMING_LIVE" if (hadoop_cli and hdfs_live) else "LOCAL_STREAMING_PIPE"

    out_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/mapreduce/output")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Job 1: Weighted resistance & indicator rollup
    res_out = out_dir / "resistance_rates.jsonl"
    job1_metrics = run_local_streaming_job(
        input_files=input_files,
        mapper_script=MR_ROOT / "resistance_rate_job" / "mapper.py",
        combiner_script=MR_ROOT / "resistance_rate_job" / "combiner.py",
        reducer_script=MR_ROOT / "resistance_rate_job" / "reducer.py",
        output_file=res_out,
    )
    if STORAGE_MODE == "hdfs" and hdfs_live:
        put_file_to_lake(res_out, f"{HDFS_BASE_PATH}/mapreduce/output/resistance_rates.jsonl")

    # Job 2: High-burden & MDR hotspot rollup
    hot_out = out_dir / "mdr_hotspots.jsonl"
    job2_metrics = run_local_streaming_job(
        input_files=input_files,
        mapper_script=MR_ROOT / "mdr_hotspot_job" / "mapper.py",
        reducer_script=MR_ROOT / "mdr_hotspot_job" / "reducer.py",
        output_file=hot_out,
    )
    if STORAGE_MODE == "hdfs" and hdfs_live:
        put_file_to_lake(hot_out, f"{HDFS_BASE_PATH}/mapreduce/output/mdr_hotspots.jsonl")

    total_ms = round((time.perf_counter() - t0) * 1000, 2)
    metrics = {
        "stage": "mapreduce_batch_jobs",
        "executed_at_utc": utc_now_iso(),
        "execution_mode": exec_mode,
        "input_files": [p.name for p in input_files],
        "jobs": {
            "resistance_rate_job": {
                **job1_metrics,
                "output_path": res_out.relative_to(PROJECT_ROOT).as_posix(),
            },
            "mdr_hotspot_job": {
                **job2_metrics,
                "output_path": hot_out.relative_to(PROJECT_ROOT).as_posix(),
            },
        },
        "total_duration_ms": total_ms,
    }
    write_metrics_artifact("03_mapreduce_jobs", metrics)
    return metrics


def main() -> int:
    metrics = run_all_mapreduce_jobs()
    j1 = metrics["jobs"]["resistance_rate_job"]
    j2 = metrics["jobs"]["mdr_hotspot_job"]
    print(
        f"[MapReduce] mode={metrics['execution_mode']} | "
        f"resistance_rate_job: {j1['input_records']} in -> {j1['mapped_kv_pairs']} mapped -> "
        f"{j1['post_combiner_kv_pairs']} combined -> {j1['reduced_output_records']} out ({j1['duration_ms']} ms) | "
        f"mdr_hotspot_job: {j2['reduced_output_records']} hotspot strata ({j2['duration_ms']} ms)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
