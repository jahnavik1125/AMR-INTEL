"""
AMR-INTEL — Unified Storage & Service Telemetry Helper (Phase 2)

Provides a clean abstraction over:
  - Live Hadoop HDFS via WebHDFS REST API (when STORAGE_MODE=hdfs and NameNode is reachable)
  - Local-mode Data Lake mirror (.local_data/hdfs/amr_intel/...) when HDFS is unavailable

Always reports HONEST execution mode ('HDFS_LIVE' vs 'LOCAL_FALLBACK') — never simulates cluster health.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
LOCAL_STORAGE_ROOT = Path(os.getenv("LOCAL_STORAGE_ROOT", str(PROJECT_ROOT / ".local_data")))
if not LOCAL_STORAGE_ROOT.is_absolute():
    LOCAL_STORAGE_ROOT = (PROJECT_ROOT / LOCAL_STORAGE_ROOT).resolve()

LOCAL_HDFS_MIRROR = LOCAL_STORAGE_ROOT / "hdfs"
LOCAL_STORES_DIR = LOCAL_STORAGE_ROOT / "local_stores"

STORAGE_MODE = os.getenv("STORAGE_MODE", "local").strip().lower()
HDFS_NAMENODE_HOST = os.getenv("HDFS_NAMENODE_HOST", "localhost")
HDFS_WEBHDFS_PORT = int(os.getenv("HDFS_WEBHDFS_PORT", "9870"))
HDFS_BASE_PATH = os.getenv("HDFS_BASE_PATH", "/amr_intel").rstrip("/")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hdfs_to_local_path(hdfs_path: str) -> Path:
    """Map an HDFS path like '/amr_intel/raw/...' to local mirror path."""
    clean = hdfs_path.lstrip("/")
    return LOCAL_HDFS_MIRROR / clean


def probe_webhdfs(timeout: float = 2.5) -> tuple[bool, str]:
    """Perform a live WebHDFS NameNode health check."""
    url = f"http://{HDFS_NAMENODE_HOST}:{HDFS_WEBHDFS_PORT}/webhdfs/v1/?op=LISTSTATUS"
    try:
        resp = requests.get(url, timeout=timeout)
        if resp.status_code == 200:
            return True, f"WebHDFS reachable at {HDFS_NAMENODE_HOST}:{HDFS_WEBHDFS_PORT}"
        return False, f"WebHDFS HTTP {resp.status_code}"
    except Exception as exc:
        return False, f"WebHDFS unreachable ({type(exc).__name__}: {exc})"


def put_file_to_lake(local_src: Path, hdfs_dest: str) -> dict[str, Any]:
    """
    Upload a local file to Hadoop HDFS (via WebHDFS) if STORAGE_MODE=hdfs and NameNode
    is live; otherwise mirror to .local_data/hdfs/... with exact HDFS path layout.
    """
    if not local_src.exists():
        raise FileNotFoundError(f"Source file not found: {local_src}")

    byte_size = local_src.stat().st_size

    # Always maintain local mirror for seamless local Spark/MR/backend fallback
    mirror_dest = hdfs_to_local_path(hdfs_dest)
    mirror_dest.parent.mkdir(parents=True, exist_ok=True)
    if local_src.resolve() != mirror_dest.resolve():
        shutil.copy2(local_src, mirror_dest)

    if STORAGE_MODE == "hdfs":
        is_live, detail = probe_webhdfs()
        if is_live:
            parent_dir = "/" + "/".join(hdfs_dest.strip("/").split("/")[:-1])
            mkdir_url = (
                f"http://{HDFS_NAMENODE_HOST}:{HDFS_WEBHDFS_PORT}/webhdfs/v1{parent_dir}"
                "?op=MKDIRS&user.name=root"
            )
            requests.put(mkdir_url, timeout=10).raise_for_status()

            create_url = (
                f"http://{HDFS_NAMENODE_HOST}:{HDFS_WEBHDFS_PORT}/webhdfs/v1{hdfs_dest}"
                "?op=CREATE&overwrite=true&user.name=root"
            )
            init_resp = requests.put(create_url, allow_redirects=False, timeout=10)
            if init_resp.status_code in (307, 302) and "Location" in init_resp.headers:
                redirect_url = init_resp.headers["Location"]
                # Replace container hostname with localhost ONLY when running from host
                if HDFS_NAMENODE_HOST in ("localhost", "127.0.0.1"):
                    redirect_url = redirect_url.replace("hdfs-datanode", HDFS_NAMENODE_HOST)
                with local_src.open("rb") as f:
                    upload_resp = requests.put(redirect_url, data=f, timeout=30)
                upload_resp.raise_for_status()
                return {
                    "hdfs_path": hdfs_dest,
                    "local_mirror": mirror_dest.relative_to(PROJECT_ROOT).as_posix(),
                    "byte_size": byte_size,
                    "mode": "HDFS_LIVE",
                    "detail": detail,
                }

    return {
        "hdfs_path": hdfs_dest,
        "local_mirror": mirror_dest.relative_to(PROJECT_ROOT).as_posix(),
        "byte_size": byte_size,
        "mode": "LOCAL_FALLBACK",
        "detail": (
            "STORAGE_MODE=local"
            if STORAGE_MODE != "hdfs"
            else f"HDFS unavailable at {HDFS_NAMENODE_HOST}:{HDFS_WEBHDFS_PORT}; mirrored locally"
        ),
    }


def write_metrics_artifact(stage_name: str, payload: dict[str, Any]) -> Path:
    """Persist structured Phase 2 stage execution telemetry."""
    metrics_dir = LOCAL_STORAGE_ROOT / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)
    out_path = metrics_dir / f"{stage_name}.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path
