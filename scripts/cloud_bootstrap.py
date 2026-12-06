"""
AMR-INTEL — Cloud & Container Startup Bootstrapper

Ensures verified official WHO datasets and Phase 2 analytical Parquet / local-mirror
stores are present on stateless cloud containers (e.g., Render, Railway, Fly.io)
before starting Uvicorn on 0.0.0.0:${PORT:-8000}.

Strictly downloads ONLY real official WHO datasets (zero synthetic fabrication).
If datasets and pipeline outputs already exist (e.g., local Docker volume mount),
skips bootstrap and starts Uvicorn immediately.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def ensure_verified_data() -> None:
    ecoli_file = PROJECT_ROOT / "data" / "raw" / "who_gho_sdg3d2" / "amr_infect_ecoli.jsonl"
    aware_file = PROJECT_ROOT / "data" / "raw" / "who_reference" / "who_aware_2023.json"
    summary_file = PROJECT_ROOT / ".local_data" / "metrics" / "phase2_pipeline_summary.json"

    if not ecoli_file.exists() or not aware_file.exists():
        print("[AMR-INTEL Bootstrap] Downloading official verified WHO datasets...", flush=True)
        subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "data" / "scripts" / "fetch_who_data.py")],
            cwd=str(PROJECT_ROOT),
            check=True,
        )

    if not summary_file.exists():
        print("[AMR-INTEL Bootstrap] Running Phase 2 analytics pipeline on verified WHO data...", flush=True)
        subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "scripts" / "run_phase2_pipeline.py")],
            cwd=str(PROJECT_ROOT),
            check=True,
        )


def main() -> int:
    ensure_verified_data()
    port = os.getenv("PORT", os.getenv("BACKEND_PORT", "8000"))
    host = os.getenv("BACKEND_HOST", "0.0.0.0")
    workers = os.getenv("UVICORN_WORKERS", "1")
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.app.main:app",
        "--host",
        host,
        "--port",
        str(port),
        "--workers",
        str(workers),
    ]
    print(f"[AMR-INTEL Bootstrap] Starting FastAPI on {host}:{port} (workers={workers})", flush=True)
    os.execvp(cmd[0], cmd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
