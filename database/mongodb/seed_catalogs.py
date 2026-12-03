"""
AMR-INTEL — MongoDB Official WHO Reference Catalog Seeder (Phase 2, Step 7)

Seeds verified official WHO reference metadata into MongoDB (or local mirror):
  - pathogen_catalog          <- data/reference/who_bppl_2024.json (15 WHO BPPL 2024 entries)
  - antibiotic_aware_catalog  <- data/raw/who_reference/who_aware_2023.json (257 WHO AWaRe 2023 drugs)
  - dataset_provenance        <- data/raw/manifest.json (7 cryptographically verified datasets)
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

from bigdata.common.storage import DATA_RAW_DIR, utc_now_iso
from database.mongodb.init_indexes import MONGO_MIRROR_DIR, init_mongodb_indexes


def _write_local_collection(name: str, docs: list[dict[str, Any]]) -> None:
    MONGO_MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    (MONGO_MIRROR_DIR / f"{name}.json").write_text(
        json.dumps(docs, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def seed_catalogs() -> dict[str, Any]:
    t0 = time.perf_counter()
    init_res = init_mongodb_indexes()

    bppl_doc = json.loads((PROJECT_ROOT / "data" / "reference" / "who_bppl_2024.json").read_text(encoding="utf-8"))
    aware_doc = json.loads((DATA_RAW_DIR / "who_reference" / "who_aware_2023.json").read_text(encoding="utf-8"))
    manifest_doc = json.loads((DATA_RAW_DIR / "manifest.json").read_text(encoding="utf-8"))

    pathogen_docs = [
        {
            **p,
            "source_authority": bppl_doc["official_authority"],
            "publication_isbn": bppl_doc["isbn"],
            "publication_date": bppl_doc["publication_date"],
            "source_url": bppl_doc["source_url"],
            "seeded_at_utc": utc_now_iso(),
        }
        for p in bppl_doc.get("pathogens", [])
    ]

    aware_docs = [
        {
            "antibiotic_key": str(r["antibiotic"]).strip().lower(),
            "antibiotic": r["antibiotic"],
            "class": r.get("class", ""),
            "atc_code": r.get("atc_code", ""),
            "aware_category": r["aware_category"],
            "publication_reference": aware_doc["publication_reference"],
            "publication_date": aware_doc["publication_date"],
            "source_url": aware_doc["source_url"],
            "seeded_at_utc": utc_now_iso(),
        }
        for r in aware_doc.get("records", [])
    ]

    provenance_docs = [
        {**d, "manifest_version": manifest_doc["manifest_version"], "seeded_at_utc": utc_now_iso()}
        for d in manifest_doc.get("datasets", [])
    ]

    # Always update local mirror for instant local fallback access
    _write_local_collection("pathogen_catalog", pathogen_docs)
    _write_local_collection("antibiotic_aware_catalog", aware_docs)
    _write_local_collection("dataset_provenance", provenance_docs)

    mode = "LOCAL_FALLBACK"
    if init_res["mode"] == "MONGODB_LIVE":
        from pymongo import MongoClient, UpdateOne

        mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        db_name = os.getenv("MONGO_DB_NAME", "amr_intel")
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=2500)
        try:
            db = client[db_name]
            db["pathogen_catalog"].bulk_write(
                [
                    UpdateOne(
                        {"pathogen": d["pathogen"], "resistance_phenotype": d["resistance_phenotype"]},
                        {"$set": d},
                        upsert=True,
                    )
                    for d in pathogen_docs
                ]
            )
            db["antibiotic_aware_catalog"].bulk_write(
                [
                    UpdateOne({"antibiotic_key": d["antibiotic_key"]}, {"$set": d}, upsert=True)
                    for d in aware_docs
                ]
            )
            db["dataset_provenance"].bulk_write(
                [
                    UpdateOne({"dataset_id": d["dataset_id"]}, {"$set": d}, upsert=True)
                    for d in provenance_docs
                ]
            )
            mode = "MONGODB_LIVE"
        finally:
            client.close()

    return {
        "stage": "mongodb_seed_catalogs",
        "mode": mode,
        "seeded_counts": {
            "pathogen_catalog": len(pathogen_docs),
            "antibiotic_aware_catalog": len(aware_docs),
            "dataset_provenance": len(provenance_docs),
        },
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def main() -> int:
    res = seed_catalogs()
    c = res["seeded_counts"]
    print(
        f"[MongoDB Seed] mode={res['mode']} | pathogens={c['pathogen_catalog']} | "
        f"AWaRe antibiotics={c['antibiotic_aware_catalog']} | provenance={c['dataset_provenance']} | "
        f"duration={res['duration_ms']} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
