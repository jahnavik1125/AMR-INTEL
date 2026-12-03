"""
AMR-INTEL — PySpark ETL: Validation, Cleaning, Enrichment & Parquet Conversion (Phase 2, Step 3)

Reads verified Phase 1 WHO data from the HDFS / local data lake raw zone and outputs
THREE strictly isolated curated Parquet datasets (+ curated JSONL feeds for MapReduce):

  1. curated/parquet/who_gho_sdg3d2.parquet
     - source_domain = 'WHO_GHO_INDICATOR'
     - AMR_INFECT_MRSA & AMR_INFECT_ECOLI (has_isolate_denominator = False)
  2. curated/parquet/who_gho_gasp_paired.parquet
     - source_domain = 'WHO_GHO_GASP_PAIRED'
     - WHO-GASP N. gonorrhoeae proportions strictly joined on (country, year, antibiotic)
       with official WHO-GASP tested isolate counts (GASP_ISOLATESTESTED_NUMBER)
  3. curated/parquet/who_glass_lab.parquet
     - source_domain = 'WHO_GLASS_LAB_SURVEILLANCE'
     - Strictly populated ONLY from verified official WHO GLASS lab imports (0 rows if none imported;
       ZERO fabricated laboratory records).

Runs via PySpark when Spark+JVM are installed, or via schema-identical PyArrow/Pandas fallback.
"""

from __future__ import annotations

import json
import math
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

Z_95 = 1.959963984540054

# Official WHO-GASP Dim1 antibiotic code mappings
GASP_ANTIBIOTIC_MAP: dict[str, dict[str, str]] = {
    "ANTIBIOTIC_CIP": {"antibiotic": "Ciprofloxacin", "aware_lookup": "ciprofloxacin"},
    "ANTIBIOTIC_CRO": {"antibiotic": "Ceftriaxone", "aware_lookup": "ceftriaxone"},
    "ANTIBIOTIC_AZM": {"antibiotic": "Azithromycin", "aware_lookup": "azithromycin"},
    "ANTIBIOTIC_CFM": {"antibiotic": "Cefixime", "aware_lookup": "cefixime"},
    "ANTIBIOTIC_ESC": {
        "antibiotic": "Extended-spectrum cephalosporins",
        "aware_lookup": "ceftriaxone",
    },
}

# Official SDG 3.d.2 indicator metadata mappings (strictly separate indicators)
SDG3D2_METADATA: dict[str, dict[str, str]] = {
    "AMR_INFECT_MRSA": {
        "pathogen": "Staphylococcus aureus",
        "antibiotic": "Methicillin / Oxacillin (MRSA)",
        "specimen_type": "Bloodstream",
        "bppl_tier": "HIGH",
        "aware_lookup": "cloxacillin",
    },
    "AMR_INFECT_ECOLI": {
        "pathogen": "Escherichia coli",
        "antibiotic": "Third-generation cephalosporins",
        "specimen_type": "Bloodstream",
        "bppl_tier": "CRITICAL",
        "aware_lookup": "ceftriaxone",
    },
}

GLASS_LAB_ARROW_SCHEMA = pa.schema(
    [
        ("source_domain", pa.string()),
        ("country_code", pa.string()),
        ("country_name", pa.string()),
        ("who_region_code", pa.string()),
        ("who_region_name", pa.string()),
        ("year", pa.int32()),
        ("specimen_type", pa.string()),
        ("pathogen", pa.string()),
        ("antibiotic", pa.string()),
        ("n_tested", pa.int64()),
        ("n_resistant", pa.int64()),
        ("resistance_pct", pa.float64()),
        ("wilson_ci95_low_pct", pa.float64()),
        ("wilson_ci95_high_pct", pa.float64()),
        ("has_isolate_denominator", pa.bool_()),
        ("denominator_status", pa.string()),
        ("bppl_priority_tier", pa.string()),
        ("aware_category", pa.string()),
        ("who_publication_date", pa.string()),
        ("source_dataset_name", pa.string()),
    ]
)


def wilson_ci_95(resistant: int, tested: int) -> tuple[float, float]:
    if tested <= 0:
        return 0.0, 0.0
    p = resistant / tested
    z2 = Z_95 * Z_95
    denom = 1.0 + z2 / tested
    center = (p + z2 / (2.0 * tested)) / denom
    half = (Z_95 * math.sqrt((p * (1.0 - p)) / tested + z2 / (4.0 * tested * tested))) / denom
    return round(max(0.0, (center - half) * 100.0), 4), round(min(100.0, (center + half) * 100.0), 4)


def classify_denominator(n_tested: int) -> str:
    if n_tested >= 30:
        return "VALID_CLSI_30_PLUS"
    if n_tested >= 10:
        return "LOW_DENOMINATOR_10_TO_29"
    return "INSUFFICIENT_UNDER_10"


def load_reference_lookups(raw_lake: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Load official WHO AWaRe 2023 and WHO BPPL 2024 lookups from the lake."""
    aware_map: dict[str, str] = {}
    aware_path = raw_lake / "who_reference" / "who_aware_2023.json"
    if aware_path.exists():
        doc = json.loads(aware_path.read_text(encoding="utf-8"))
        for rec in doc.get("records", []):
            name = str(rec.get("antibiotic") or "").strip().lower()
            cat = str(rec.get("aware_category") or "").strip()
            if name and cat:
                aware_map[name] = cat

    bppl_map: dict[str, str] = {}
    bppl_path = raw_lake / "who_reference" / "who_bppl_2024.json"
    if bppl_path.exists():
        doc = json.loads(bppl_path.read_text(encoding="utf-8"))
        for rec in doc.get("pathogens", []):
            tier = str(rec.get("priority_tier") or "").strip().upper()
            p_name = str(rec.get("pathogen") or "").strip().lower()
            if p_name and tier:
                bppl_map[p_name] = tier
            for sp in rec.get("representative_species", []):
                bppl_map[str(sp).strip().lower()] = tier

    return aware_map, bppl_map


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            rows.append(json.loads(ln))
    return rows


def deduplicate_latest(
    records: list[dict[str, Any]], key_fields: tuple[str, ...]
) -> tuple[list[dict[str, Any]], int]:
    """Deduplicate records by key_fields keeping the newest who_publication_date (tie-break: record_id)."""
    best: dict[tuple[Any, ...], dict[str, Any]] = {}
    dups = 0
    for rec in records:
        key = tuple(rec.get(k) for k in key_fields)
        if key in best:
            dups += 1
            prev = best[key]
            cur_sort = (str(rec.get("who_publication_date") or ""), str(rec.get("record_id") or ""))
            prev_sort = (str(prev.get("who_publication_date") or ""), str(prev.get("record_id") or ""))
            if cur_sort > prev_sort:
                best[key] = rec
        else:
            best[key] = rec
    return list(best.values()), dups


def clean_gho_sdg3d2(raw_lake: Path, aware_map: dict[str, str]) -> tuple[pd.DataFrame, dict[str, Any]]:
    raw_rows: list[dict[str, Any]] = []
    for fname in ("amr_infect_mrsa.jsonl", "amr_infect_ecoli.jsonl"):
        raw_rows.extend(read_jsonl(raw_lake / "who_gho_sdg3d2" / fname))

    valid_rows: list[dict[str, Any]] = []
    dropped = 0
    for r in raw_rows:
        code = str(r.get("indicator_code") or "")
        val = r.get("numeric_value")
        year = r.get("year")
        cc = str(r.get("spatial_dim") or "").strip().upper()
        if code not in SDG3D2_METADATA or val is None or year is None or not cc:
            dropped += 1
            continue
        pct = float(val)
        if not (0.0 <= pct <= 100.0):
            dropped += 1
            continue
        meta = SDG3D2_METADATA[code]
        valid_rows.append(
            {
                "source_domain": "WHO_GHO_INDICATOR",
                "indicator_code": code,
                "indicator_name": str(r.get("indicator_name") or code),
                "value_unit": "PERCENT",
                "country_code": cc,
                "country_name": str(r.get("country_name") or cc),
                "who_region_code": str(r.get("parent_location_code") or "UNKNOWN"),
                "who_region_name": str(r.get("parent_location") or "Unknown"),
                "year": int(year),
                "specimen_type": meta["specimen_type"],
                "pathogen": meta["pathogen"],
                "antibiotic": meta["antibiotic"],
                "resistance_pct": round(pct, 4),
                "low_value": float(r["low_value"]) if r.get("low_value") is not None else None,
                "high_value": float(r["high_value"]) if r.get("high_value") is not None else None,
                "has_isolate_denominator": False,
                "denominator_status": "NO_ISOLATE_DENOMINATOR",
                "bppl_priority_tier": meta["bppl_tier"],
                "aware_category": aware_map.get(meta["aware_lookup"], "Watch"),
                "who_publication_date": str(r.get("who_publication_date") or ""),
                "record_id": str(r.get("record_id") or ""),
            }
        )

    deduped, dup_count = deduplicate_latest(valid_rows, ("indicator_code", "country_code", "year"))
    df = pd.DataFrame(deduped).sort_values(["indicator_code", "country_code", "year"]).reset_index(drop=True)
    return df, {
        "raw_rows": len(raw_rows),
        "dropped_null_or_invalid": dropped,
        "deduplicated_rows": dup_count,
        "curated_rows": len(df),
    }


def clean_gho_gasp_paired(
    raw_lake: Path, aware_map: dict[str, str], bppl_map: dict[str, str]
) -> tuple[pd.DataFrame, dict[str, Any]]:
    prop_raw = read_jsonl(raw_lake / "who_gho_sdg3d2" / "gasp_isolatesdsr_proportion.jsonl")
    cnt_raw = read_jsonl(raw_lake / "who_gho_sdg3d2" / "gasp_isolatestested_number.jsonl")

    prop_dedup, prop_dups = deduplicate_latest(prop_raw, ("spatial_dim", "year", "dim1"))
    cnt_dedup, cnt_dups = deduplicate_latest(cnt_raw, ("spatial_dim", "year", "dim1"))

    cnt_index: dict[tuple[str, int, str], dict[str, Any]] = {}
    for c in cnt_dedup:
        if c.get("numeric_value") is None or c.get("year") is None:
            continue
        key = (str(c["spatial_dim"]).upper(), int(c["year"]), str(c.get("dim1") or ""))
        cnt_index[key] = c

    paired_rows: list[dict[str, Any]] = []
    dropped = 0
    unmatched = 0
    bppl_tier = bppl_map.get("neisseria gonorrhoeae", "HIGH")

    for p in prop_dedup:
        cc = str(p.get("spatial_dim") or "").strip().upper()
        year = p.get("year")
        dim1 = str(p.get("dim1") or "").strip()
        pct_val = p.get("numeric_value")

        if not cc or year is None or not dim1 or pct_val is None:
            dropped += 1
            continue
        pct = float(pct_val)
        if not (0.0 <= pct <= 100.0):
            dropped += 1
            continue

        key = (cc, int(year), dim1)
        cnt_rec = cnt_index.get(key)
        if cnt_rec is None:
            unmatched += 1
            continue

        n_tested = int(round(float(cnt_rec["numeric_value"])))
        if n_tested < 1:
            dropped += 1
            continue

        # Reconstruct integer resistant isolate count strictly from WHO-GASP proportion * tested count
        n_resistant = int(round((pct / 100.0) * n_tested))
        n_resistant = max(0, min(n_tested, n_resistant))
        ci_lo, ci_hi = wilson_ci_95(n_resistant, n_tested)

        ab_meta = GASP_ANTIBIOTIC_MAP.get(dim1, {"antibiotic": dim1, "aware_lookup": ""})
        aware_cat = aware_map.get(ab_meta["aware_lookup"], "Watch")

        paired_rows.append(
            {
                "source_domain": "WHO_GHO_GASP_PAIRED",
                "indicator_code": f"WHO_GASP_{dim1}",
                "indicator_name": str(p.get("indicator_name") or "WHO-GASP N. gonorrhoeae DS/R"),
                "country_code": cc,
                "country_name": str(p.get("country_name") or cc),
                "who_region_code": str(p.get("parent_location_code") or "UNKNOWN"),
                "who_region_name": str(p.get("parent_location") or "Unknown"),
                "year": int(year),
                "specimen_type": "Genital / Gonococcal (WHO-GASP)",
                "pathogen": "Neisseria gonorrhoeae",
                "antibiotic_code": dim1,
                "antibiotic": ab_meta["antibiotic"],
                "n_tested": n_tested,
                "n_resistant": n_resistant,
                "resistance_pct": round(pct, 4),
                "wilson_ci95_low_pct": ci_lo,
                "wilson_ci95_high_pct": ci_hi,
                "has_isolate_denominator": True,
                "denominator_source": "WHO_GHO_GASP_ISOLATESTESTED_NUMBER",
                "denominator_status": classify_denominator(n_tested),
                "bppl_priority_tier": bppl_tier,
                "aware_category": aware_cat,
                "who_publication_date": max(
                    str(p.get("who_publication_date") or ""),
                    str(cnt_rec.get("who_publication_date") or ""),
                ),
            }
        )

    df = pd.DataFrame(paired_rows).sort_values(["antibiotic", "country_code", "year"]).reset_index(drop=True)
    return df, {
        "raw_proportion_rows": len(prop_raw),
        "raw_tested_count_rows": len(cnt_raw),
        "deduplicated_proportion_rows": prop_dups,
        "deduplicated_tested_count_rows": cnt_dups,
        "unmatched_keys": unmatched,
        "dropped_null_or_invalid": dropped,
        "curated_paired_rows": len(df),
    }


def clean_glass_lab(
    raw_lake: Path, aware_map: dict[str, str], bppl_map: dict[str, str]
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load ONLY verified official WHO GLASS lab exports if present (0 rows if none imported)."""
    glass_dir = raw_lake / "who_glass_lab"
    files = sorted(glass_dir.glob("*.jsonl")) if glass_dir.exists() else []
    raw_rows: list[dict[str, Any]] = []
    for f in files:
        raw_rows.extend(read_jsonl(f))

    valid: list[dict[str, Any]] = []
    dropped = 0
    for r in raw_rows:
        if r.get("source_domain") != "WHO_GLASS_LAB_SURVEILLANCE":
            dropped += 1
            continue
        nt = int(r["n_tested"])
        nr = int(r["n_resistant"])
        if nt < 1 or nr < 0 or nr > nt:
            dropped += 1
            continue
        ci_lo, ci_hi = wilson_ci_95(nr, nt)
        pathogen = str(r["pathogen"])
        antibiotic = str(r["antibiotic"])
        valid.append(
            {
                "source_domain": "WHO_GLASS_LAB_SURVEILLANCE",
                "country_code": str(r["country_code"]).upper(),
                "country_name": str(r.get("country_name") or r["country_code"]),
                "who_region_code": str(r.get("who_region") or "UNKNOWN"),
                "who_region_name": str(r.get("who_region") or "Unknown"),
                "year": int(r["year"]),
                "specimen_type": str(r["specimen_type"]),
                "pathogen": pathogen,
                "antibiotic": antibiotic,
                "n_tested": nt,
                "n_resistant": nr,
                "resistance_pct": round(100.0 * nr / nt, 4),
                "wilson_ci95_low_pct": ci_lo,
                "wilson_ci95_high_pct": ci_hi,
                "has_isolate_denominator": True,
                "denominator_status": classify_denominator(nt),
                "bppl_priority_tier": bppl_map.get(pathogen.lower(), "OTHER"),
                "aware_category": aware_map.get(antibiotic.lower(), "Unmapped"),
                "who_publication_date": str(r.get("source_publication_date") or ""),
                "source_dataset_name": str(r.get("source_dataset_name") or ""),
            }
        )

    df = pd.DataFrame(valid) if valid else pd.DataFrame(columns=[f.name for f in GLASS_LAB_ARROW_SCHEMA])
    return df, {
        "glass_files_found": len(files),
        "raw_rows": len(raw_rows),
        "dropped_invalid": dropped,
        "curated_rows": len(df),
    }


def write_jsonl_feed(df: pd.DataFrame, out_path: Path) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for rec in df.to_dict(orient="records"):
            cleaned = {k: (None if pd.isna(v) else v) for k, v in rec.items()}
            f.write(json.dumps(cleaned, ensure_ascii=False) + "\n")
    return len(df)


def run_etl() -> dict[str, Any]:
    t0 = time.perf_counter()
    raw_lake = hdfs_to_local_path(f"{HDFS_BASE_PATH}/raw")
    parquet_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/parquet")
    jsonl_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/jsonl")
    parquet_dir.mkdir(parents=True, exist_ok=True)
    jsonl_dir.mkdir(parents=True, exist_ok=True)

    # Attempt live PySpark session; fall back transparently when PySpark/JVM unavailable
    spark = None
    engine_mode = "LOCAL_PYARROW_FALLBACK"
    engine_detail = ""
    try:
        spark = build_spark_session("AMR-INTEL-ETL")
        engine_mode = "PYSPARK_LIVE"
        engine_detail = f"PySpark {spark.version}"
    except SparkUnavailableError as exc:
        engine_detail = str(exc)

    aware_map, bppl_map = load_reference_lookups(raw_lake)

    sdg_df, sdg_stats = clean_gho_sdg3d2(raw_lake, aware_map)
    gasp_df, gasp_stats = clean_gho_gasp_paired(raw_lake, aware_map, bppl_map)
    glass_df, glass_stats = clean_glass_lab(raw_lake, aware_map, bppl_map)

    sdg_pq = parquet_dir / "who_gho_sdg3d2.parquet"
    gasp_pq = parquet_dir / "who_gho_gasp_paired.parquet"
    glass_pq = parquet_dir / "who_glass_lab.parquet"

    if spark is not None:
        try:
            spark.createDataFrame(sdg_df).write.mode("overwrite").parquet(str(parquet_dir / "who_gho_sdg3d2_spark"))
            spark.createDataFrame(gasp_df).write.mode("overwrite").parquet(str(parquet_dir / "who_gho_gasp_paired_spark"))
        finally:
            spark.stop()

    # Always write canonical single-file Snappy Parquet for portable fast reads
    pq.write_table(pa.Table.from_pandas(sdg_df, preserve_index=False), sdg_pq, compression="snappy")
    pq.write_table(pa.Table.from_pandas(gasp_df, preserve_index=False), gasp_pq, compression="snappy")
    if len(glass_df) > 0:
        pq.write_table(
            pa.Table.from_pandas(glass_df, schema=GLASS_LAB_ARROW_SCHEMA, preserve_index=False),
            glass_pq,
            compression="snappy",
        )
    else:
        pq.write_table(pa.Table.from_pylist([], schema=GLASS_LAB_ARROW_SCHEMA), glass_pq, compression="snappy")

    # Export curated JSONL feeds for Hadoop Streaming MapReduce
    write_jsonl_feed(sdg_df, jsonl_dir / "who_gho_sdg3d2.jsonl")
    write_jsonl_feed(gasp_df, jsonl_dir / "who_gho_gasp_paired.jsonl")
    if len(glass_df) > 0:
        write_jsonl_feed(glass_df, jsonl_dir / "who_glass_lab.jsonl")

    # Sync Parquet artifacts to live HDFS if active
    hdfs_live, _ = probe_webhdfs() if STORAGE_MODE == "hdfs" else (False, "STORAGE_MODE=local")
    if STORAGE_MODE == "hdfs" and hdfs_live:
        for pq_file in (sdg_pq, gasp_pq, glass_pq):
            put_file_to_lake(pq_file, f"{HDFS_BASE_PATH}/curated/parquet/{pq_file.name}")

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    metrics = {
        "stage": "pyspark_etl_clean_standardize",
        "executed_at_utc": utc_now_iso(),
        "execution_mode": engine_mode,
        "engine_detail": engine_detail,
        "datasets": {
            "who_gho_sdg3d2": {
                **sdg_stats,
                "parquet_path": sdg_pq.relative_to(PROJECT_ROOT).as_posix(),
                "parquet_bytes": sdg_pq.stat().st_size,
            },
            "who_gho_gasp_paired": {
                **gasp_stats,
                "parquet_path": gasp_pq.relative_to(PROJECT_ROOT).as_posix(),
                "parquet_bytes": gasp_pq.stat().st_size,
            },
            "who_glass_lab": {
                **glass_stats,
                "parquet_path": glass_pq.relative_to(PROJECT_ROOT).as_posix(),
                "parquet_bytes": glass_pq.stat().st_size,
            },
        },
        "total_curated_rows": len(sdg_df) + len(gasp_df) + len(glass_df),
        "duration_ms": duration_ms,
    }
    write_metrics_artifact("02_pyspark_etl", metrics)
    return metrics


def main() -> int:
    m = run_etl()
    d = m["datasets"]
    print(
        f"[PySpark ETL] mode={m['execution_mode']} | "
        f"SDG 3.d.2={d['who_gho_sdg3d2']['curated_rows']} rows | "
        f"WHO-GASP paired={d['who_gho_gasp_paired']['curated_paired_rows']} rows "
        f"(deduped={d['who_gho_gasp_paired']['deduplicated_proportion_rows']}) | "
        f"GLASS lab={d['who_glass_lab']['curated_rows']} rows | "
        f"duration={m['duration_ms']} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
