"""
AMR-INTEL — Official WHO GLASS Laboratory Surveillance Export Importer

Use this script to ingest official WHO GLASS laboratory surveillance CSV exports
downloaded from the WHO GLASS Dashboard:
    https://worldhealthorg.shinyapps.io/glass-dashboard/

STRICT GUARANTEES:
  - Enforces real isolate denominators (n_tested >= 1, 0 <= n_resistant <= n_tested).
  - Never fabricates missing counts or merges with WHO GHO indicators.
  - Tags every record with source_domain = 'WHO_GLASS_LAB_SURVEILLANCE'.
  - Computes CLSI M39 / WHO GLASS denominator reliability status.
  - Records cryptographic SHA-256 provenance and publication date in data/raw/manifest.json.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
GLASS_LAB_DIR = DATA_RAW_DIR / "who_glass_lab"
MANIFEST_PATH = DATA_RAW_DIR / "manifest.json"

COLUMN_ALIASES: dict[str, list[str]] = {
    "country_code": ["country_code", "iso3", "countrycode", "country_iso3", "spatialdim"],
    "country_name": ["country_name", "country", "countryterritoryarea", "country_territory_area"],
    "who_region": ["who_region", "whoregion", "region", "parentlocation"],
    "year": ["year", "reportingyear", "reporting_year", "timedim"],
    "specimen_type": ["specimen_type", "specimen", "infectiontype", "infection_type", "syndrome"],
    "pathogen": ["pathogen", "pathogenname", "pathogen_name", "organism"],
    "antibiotic": ["antibiotic", "antibioticname", "antibiotic_name", "antimicrobial"],
    "n_tested": [
        "n_tested",
        "totaltested",
        "total_tested",
        "interpretableast",
        "interpretable_ast",
        "tested_isolates",
        "num_tested",
    ],
    "n_resistant": [
        "n_resistant",
        "resistant",
        "resistant_isolates",
        "num_resistant",
        "r_count",
    ],
    "n_intermediate": ["n_intermediate", "intermediate", "i_count"],
    "n_susceptible": ["n_susceptible", "susceptible", "s_count"],
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_column_map(fieldnames: list[str]) -> dict[str, str]:
    normalized_headers = {
        h.strip().lower().replace(" ", "_").replace("-", "_"): h for h in fieldnames if h
    }
    resolved: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized_headers:
                resolved[canonical] = normalized_headers[alias]
                break
    required = ["country_code", "year", "specimen_type", "pathogen", "antibiotic", "n_tested", "n_resistant"]
    missing = [c for c in required if c not in resolved]
    if missing:
        raise ValueError(
            f"Official GLASS CSV is missing required isolate surveillance columns: {missing}. "
            f"Detected headers: {fieldnames}"
        )
    return resolved


def classify_denominator(n_tested: int) -> str:
    if n_tested >= 30:
        return "VALID_CLSI_30_PLUS"
    if n_tested >= 10:
        return "LOW_DENOMINATOR_10_TO_29"
    return "INSUFFICIENT_UNDER_10"


def import_glass_csv(
    input_csv: Path,
    dataset_name: str,
    publication_date: str,
    source_url: str,
) -> dict[str, Any]:
    if not input_csv.exists():
        raise FileNotFoundError(f"Input file not found: {input_csv}")

    GLASS_LAB_DIR.mkdir(parents=True, exist_ok=True)
    normalized: list[dict[str, Any]] = []
    skipped_rows = 0

    with input_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Input CSV has no header row.")
        col_map = resolve_column_map(list(reader.fieldnames))

        for line_no, row in enumerate(reader, start=2):
            try:
                country_code = str(row[col_map["country_code"]]).strip().upper()
                year = int(str(row[col_map["year"]]).strip())
                specimen_type = str(row[col_map["specimen_type"]]).strip()
                pathogen = str(row[col_map["pathogen"]]).strip()
                antibiotic = str(row[col_map["antibiotic"]]).strip()
                n_tested = int(float(str(row[col_map["n_tested"]]).strip()))
                n_resistant = int(float(str(row[col_map["n_resistant"]]).strip()))
            except (ValueError, KeyError):
                skipped_rows += 1
                continue

            if not (country_code and specimen_type and pathogen and antibiotic):
                skipped_rows += 1
                continue
            if n_tested < 1 or n_resistant < 0 or n_resistant > n_tested:
                raise ValueError(
                    f"Statistical integrity error at CSV line {line_no}: "
                    f"n_tested={n_tested}, n_resistant={n_resistant} (must satisfy 0 <= n_resistant <= n_tested and n_tested >= 1)."
                )

            n_int = (
                int(float(row[col_map["n_intermediate"]]))
                if "n_intermediate" in col_map and str(row.get(col_map["n_intermediate"], "")).strip()
                else None
            )
            n_sus = (
                int(float(row[col_map["n_susceptible"]]))
                if "n_susceptible" in col_map and str(row.get(col_map["n_susceptible"], "")).strip()
                else None
            )

            normalized.append(
                {
                    "source_domain": "WHO_GLASS_LAB_SURVEILLANCE",
                    "country_code": country_code,
                    "country_name": (
                        str(row[col_map["country_name"]]).strip() or None
                        if "country_name" in col_map
                        else None
                    ),
                    "who_region": (
                        str(row[col_map["who_region"]]).strip() or None
                        if "who_region" in col_map
                        else None
                    ),
                    "year": year,
                    "specimen_type": specimen_type,
                    "pathogen": pathogen,
                    "antibiotic": antibiotic,
                    "n_tested": n_tested,
                    "n_resistant": n_resistant,
                    "n_intermediate": n_int,
                    "n_susceptible": n_sus,
                    "resistance_pct": round(100.0 * n_resistant / n_tested, 4),
                    "has_isolate_denominator": True,
                    "denominator_status": classify_denominator(n_tested),
                    "source_publication_date": publication_date,
                    "source_dataset_name": dataset_name,
                    "source_url": source_url,
                }
            )

    if not normalized:
        raise ValueError("No valid WHO GLASS isolate records were parsed from the input CSV.")

    safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in dataset_name.lower())
    out_jsonl = GLASS_LAB_DIR / f"{safe_slug}.jsonl"
    with out_jsonl.open("w", encoding="utf-8") as f:
        for rec in normalized:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    entry = {
        "dataset_id": f"who_glass_lab_{safe_slug}",
        "source_domain": "WHO_GLASS_LAB_SURVEILLANCE",
        "official_authority": "World Health Organization (WHO GLASS)",
        "source_url": source_url,
        "http_status": None,
        "import_mode": "OFFICIAL_MANUAL_IMPORT",
        "local_path": out_jsonl.relative_to(PROJECT_ROOT).as_posix(),
        "raw_snapshot_path": input_csv.resolve().as_posix(),
        "sha256": sha256_file(out_jsonl),
        "byte_size": out_jsonl.stat().st_size,
        "downloaded_at_utc": utc_now_iso(),
        "source_publication_date": publication_date,
        "indicator_code": None,
        "indicator_name": dataset_name,
        "record_count": len(normalized),
        "has_isolate_denominator": True,
        "verification_status": "VERIFIED_MANUAL_OFFICIAL_EXPORT",
        "notes": f"Validated WHO GLASS isolate surveillance export ({len(normalized)} valid rows, {skipped_rows} blank/incomplete rows skipped).",
    }

    manifest = {"manifest_version": "1.0.0", "generated_at_utc": utc_now_iso(), "datasets": []}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["datasets"] = [
        d for d in manifest.get("datasets", []) if d.get("dataset_id") != entry["dataset_id"]
    ] + [entry]
    manifest["generated_at_utc"] = utc_now_iso()
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import and validate an official WHO GLASS laboratory surveillance CSV export."
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to official WHO GLASS CSV export")
    parser.add_argument("--dataset-name", required=True, help="Official WHO GLASS dataset title/cycle (e.g. 'WHO GLASS 2022 BSI AMR')")
    parser.add_argument("--publication-date", required=True, help="Official WHO publication date (e.g. '2022-12-09')")
    parser.add_argument(
        "--source-url",
        default="https://worldhealthorg.shinyapps.io/glass-dashboard/",
        help="Official WHO GLASS portal/publication URL",
    )
    args = parser.parse_args()

    entry = import_glass_csv(
        input_csv=args.input,
        dataset_name=args.dataset_name,
        publication_date=args.publication_date,
        source_url=args.source_url,
    )
    print(f"Imported & verified {entry['record_count']} GLASS lab records -> {entry['local_path']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: GLASS laboratory import failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
