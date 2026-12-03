"""
AMR-INTEL — MongoDB Collections & Index Initializer (Phase 2, Step 7)

Defines and creates collections + compound/unique/text indexes for:
  - pathogen_catalog
  - antibiotic_aware_catalog
  - country_surveillance_profiles
  - alert_investigations
  - dataset_provenance
  - pipeline_runs
  - ai_briefings

Connects to live MongoDB via pymongo when available, or initializes a local JSON
document store mirror (.local_data/local_stores/mongodb_mirror/) with index specs.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import LOCAL_STORES_DIR, utc_now_iso

MONGO_MIRROR_DIR = LOCAL_STORES_DIR / "mongodb_mirror"

INDEX_SPECIFICATIONS: dict[str, list[dict[str, Any]]] = {
    "pathogen_catalog": [
        {"keys": [("pathogen", 1), ("resistance_phenotype", 1)], "unique": True, "name": "uniq_pathogen_phenotype"},
        {"keys": [("priority_tier", 1)], "unique": False, "name": "idx_priority_tier"},
    ],
    "antibiotic_aware_catalog": [
        {"keys": [("antibiotic_key", 1)], "unique": True, "name": "uniq_antibiotic_key"},
        {"keys": [("aware_category", 1), ("class", 1)], "unique": False, "name": "idx_aware_class"},
        {"keys": [("atc_code", 1)], "unique": False, "name": "idx_atc_code"},
    ],
    "country_surveillance_profiles": [
        {"keys": [("country_code", 1)], "unique": True, "name": "uniq_country_code"},
        {"keys": [("who_region_code", 1)], "unique": False, "name": "idx_who_region"},
        {"keys": [("max_amr_risk_index", -1)], "unique": False, "name": "idx_max_risk_desc"},
    ],
    "alert_investigations": [
        {"keys": [("alert_id", 1)], "unique": True, "name": "uniq_alert_id"},
        {"keys": [("severity", 1), ("source_domain", 1), ("amr_risk_index", -1)], "unique": False, "name": "idx_severity_domain_risk"},
        {"keys": [("country_code", 1), ("latest_year", -1)], "unique": False, "name": "idx_country_year"},
        {"keys": [("triage_status", 1)], "unique": False, "name": "idx_triage_status"},
    ],
    "dataset_provenance": [
        {"keys": [("dataset_id", 1)], "unique": True, "name": "uniq_dataset_id"},
        {"keys": [("source_domain", 1)], "unique": False, "name": "idx_provenance_domain"},
    ],
    "pipeline_runs": [
        {"keys": [("run_id", 1)], "unique": True, "name": "uniq_run_id"},
        {"keys": [("started_at_utc", -1)], "unique": False, "name": "idx_started_desc"},
    ],
    "ai_briefings": [
        {"keys": [("cache_key", 1)], "unique": True, "name": "uniq_ai_cache_key"},
        {"keys": [("created_at_utc", -1)], "unique": False, "name": "idx_ai_created_desc"},
    ],
}


def init_mongodb_indexes() -> dict[str, Any]:
    t0 = time.perf_counter()
    MONGO_MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    # Persist canonical index catalog in local mirror
    (MONGO_MIRROR_DIR / "_indexes.json").write_text(
        json.dumps(INDEX_SPECIFICATIONS, indent=2), encoding="utf-8"
    )
    for col_name in INDEX_SPECIFICATIONS:
        col_file = MONGO_MIRROR_DIR / f"{col_name}.json"
        if not col_file.exists():
            col_file.write_text("[]", encoding="utf-8")

    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    db_name = os.getenv("MONGO_DB_NAME", "amr_intel")
    mode = "LOCAL_FALLBACK"
    detail = ""
    indexes_created = 0

    try:
        from pymongo import MongoClient

        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=2500)
        client.admin.command("ping")
        db = client[db_name]
        for col_name, specs in INDEX_SPECIFICATIONS.items():
            col = db[col_name]
            for spec in specs:
                col.create_index(spec["keys"], unique=spec["unique"], name=spec["name"])
                indexes_created += 1
        client.close()
        mode = "MONGODB_LIVE"
        detail = f"Created/verified {indexes_created} indexes in {mongo_uri}/{db_name}"
    except ImportError:
        indexes_created = sum(len(v) for v in INDEX_SPECIFICATIONS.values())
        detail = "pymongo not installed locally; initialized local JSON document mirror & index specs"
    except Exception as exc:
        indexes_created = sum(len(v) for v in INDEX_SPECIFICATIONS.values())
        detail = f"MongoDB unreachable at {mongo_uri} ({type(exc).__name__}); using local JSON mirror"

    return {
        "store": "mongodb",
        "mode": mode,
        "detail": detail,
        "collections": list(INDEX_SPECIFICATIONS.keys()),
        "indexes_defined": indexes_created,
        "local_mirror_dir": MONGO_MIRROR_DIR.relative_to(PROJECT_ROOT).as_posix(),
        "initialized_at_utc": utc_now_iso(),
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def main() -> int:
    res = init_mongodb_indexes()
    print(
        f"[MongoDB Init] mode={res['mode']} | collections={len(res['collections'])} | "
        f"indexes={res['indexes_defined']} | {res['detail']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
