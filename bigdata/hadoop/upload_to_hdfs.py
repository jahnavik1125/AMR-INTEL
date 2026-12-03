"""
AMR-INTEL — Hadoop HDFS Dataset Ingestion (Phase 2, Step 1)

Ingests all verified Phase 1 WHO datasets (governed by data/raw/manifest.json)
into the structured HDFS Data Lake zones:
  - /amr_intel/raw/who_gho_sdg3d2/     (WHO GHO SDG 3.d.2 & WHO-GASP indicators)
  - /amr_intel/raw/who_glass_lab/      (Official WHO GLASS lab exports, if imported)
  - /amr_intel/raw/who_reference/      (WHO AWaRe 2023 & WHO BPPL 2024 catalogs)
  - /amr_intel/raw/manifest.json       (Cryptographic provenance manifest)

Uses live WebHDFS when STORAGE_MODE=hdfs and NameNode is reachable, with automatic
exact-layout local lake fallback (.local_data/hdfs/amr_intel/...) otherwise.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import (
    DATA_RAW_DIR,
    HDFS_BASE_PATH,
    put_file_to_lake,
    utc_now_iso,
    write_metrics_artifact,
)


def ingest_to_hdfs() -> dict[str, Any]:
    t0 = time.perf_counter()
    manifest_path = DATA_RAW_DIR / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Missing verified Phase 1 manifest: {manifest_path}. "
            "Run python data/scripts/fetch_who_data.py first."
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    uploaded: list[dict[str, Any]] = []

    # 1. Upload manifest itself
    uploaded.append(put_file_to_lake(manifest_path, f"{HDFS_BASE_PATH}/raw/manifest.json"))

    # 2. Upload official WHO BPPL 2024 reference taxonomy
    bppl_path = PROJECT_ROOT / "data" / "reference" / "who_bppl_2024.json"
    if bppl_path.exists():
        uploaded.append(
            put_file_to_lake(bppl_path, f"{HDFS_BASE_PATH}/raw/who_reference/who_bppl_2024.json")
        )

    # 3. Upload every verified dataset referenced in manifest.json (preserving strict domain layout)
    for ds in manifest.get("datasets", []):
        local_file = PROJECT_ROOT / ds["local_path"]
        if not local_file.exists():
            raise FileNotFoundError(f"Manifest dataset missing on disk: {local_file}")
        rel_under_raw = local_file.relative_to(DATA_RAW_DIR).as_posix()
        hdfs_dest = f"{HDFS_BASE_PATH}/raw/{rel_under_raw}"
        res = put_file_to_lake(local_file, hdfs_dest)
        res["dataset_id"] = ds["dataset_id"]
        res["source_domain"] = ds["source_domain"]
        res["record_count"] = ds["record_count"]
        uploaded.append(res)

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    modes = sorted({u["mode"] for u in uploaded})
    total_bytes = sum(u["byte_size"] for u in uploaded)

    metrics = {
        "stage": "hdfs_ingestion",
        "executed_at_utc": utc_now_iso(),
        "execution_mode": modes[0] if len(modes) == 1 else "MIXED",
        "hdfs_base_path": HDFS_BASE_PATH,
        "files_ingested": len(uploaded),
        "total_bytes_ingested": total_bytes,
        "duration_ms": duration_ms,
        "files": uploaded,
    }
    write_metrics_artifact("01_hdfs_ingestion", metrics)
    return metrics


def main() -> int:
    metrics = ingest_to_hdfs()
    print(
        f"[HDFS Ingestion] mode={metrics['execution_mode']} | "
        f"files={metrics['files_ingested']} | "
        f"bytes={metrics['total_bytes_ingested']:,} | "
        f"duration={metrics['duration_ms']} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
