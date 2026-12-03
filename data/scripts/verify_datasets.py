"""
AMR-INTEL — Independent Dataset Verification & Integrity Auditor (Phase 1)

Independently audits data/raw/manifest.json and every ingested WHO file:
  1. Validates manifest.json against data/schemas/dataset_manifest.schema.json.
  2. Recomputes SHA-256 hashes and byte sizes for every dataset on disk.
  3. Validates every WHO_GHO_INDICATOR record against who_gho_indicator.schema.json.
  4. Validates every WHO_GLASS_LAB_SURVEILLANCE record against who_glass_lab.schema.json
     and enforces statistical denominator invariants (0 <= n_resistant <= n_tested).
  5. Verifies strict domain separation (no mixing between GHO indicators and GLASS lab files).
  6. Confirms official WHO publication dates and source URLs are preserved.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
SCHEMAS_DIR = PROJECT_ROOT / "data" / "schemas"
MANIFEST_PATH = DATA_RAW_DIR / "manifest.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_validator(schema_filename: str) -> Draft202012Validator:
    schema_path = SCHEMAS_DIR / schema_filename
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def verify_all() -> tuple[bool, list[str]]:
    errors: list[str] = []

    if not MANIFEST_PATH.exists():
        return False, [f"Missing manifest file: {MANIFEST_PATH}. Run data/scripts/fetch_who_data.py first."]

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest_validator = load_validator("dataset_manifest.schema.json")
    for err in manifest_validator.iter_errors(manifest):
        errors.append(f"Manifest schema error at {list(err.path)}: {err.message}")

    gho_validator = load_validator("who_gho_indicator.schema.json")
    glass_validator = load_validator("who_glass_lab.schema.json")

    datasets: list[dict[str, Any]] = manifest.get("datasets", [])
    if not datasets:
        errors.append("Manifest contains 0 datasets.")

    print("=" * 88)
    print("AMR-INTEL DATASET PROVENANCE & INTEGRITY VERIFICATION REPORT")
    print("=" * 88)
    print(f"{'Dataset ID':34s} {'Domain':26s} {'Records':>8s} {'Status':>12s}")
    print("-" * 88)

    for ds in datasets:
        ds_id = ds.get("dataset_id", "<unknown>")
        domain = ds.get("source_domain", "<unknown>")
        local_path = PROJECT_ROOT / ds["local_path"]

        if not local_path.exists():
            errors.append(f"[{ds_id}] Local file missing: {local_path}")
            print(f"{ds_id:34s} {domain:26s} {'MISSING':>8s} {'FAIL':>12s}")
            continue

        # 1. Cryptographic checksum & size check
        actual_hash = sha256_file(local_path)
        actual_size = local_path.stat().st_size
        if actual_hash != ds["sha256"]:
            errors.append(f"[{ds_id}] SHA-256 mismatch! Manifest={ds['sha256']} Actual={actual_hash}")
        if actual_size != ds["byte_size"]:
            errors.append(f"[{ds_id}] Byte size mismatch! Manifest={ds['byte_size']} Actual={actual_size}")

        # 2. Check official source authority & publication date presence
        if "who" not in str(ds.get("official_authority", "")).lower():
            errors.append(f"[{ds_id}] Non-WHO official_authority: {ds.get('official_authority')}")
        if not ds.get("source_publication_date") or ds["source_publication_date"] == "UNKNOWN":
            errors.append(f"[{ds_id}] Missing source_publication_date metadata.")

        # 3. Domain-specific schema & directory isolation checks
        observed_count = ds.get("record_count", 0)
        if domain == "WHO_GHO_INDICATOR":
            if "who_gho_sdg3d2" not in ds["local_path"]:
                errors.append(f"[{ds_id}] GHO indicator stored outside who_gho_sdg3d2/: {ds['local_path']}")
            if ds.get("has_isolate_denominator") is not False:
                errors.append(f"[{ds_id}] GHO indicator must have has_isolate_denominator=False.")
            lines = [ln for ln in local_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            observed_count = len(lines)
            if observed_count != ds["record_count"]:
                errors.append(f"[{ds_id}] Record count mismatch: manifest={ds['record_count']} file={observed_count}")
            indicator_codes_seen: set[str] = set()
            for i, ln in enumerate(lines, start=1):
                rec = json.loads(ln)
                for err in gho_validator.iter_errors(rec):
                    errors.append(f"[{ds_id}] Line {i} schema error: {err.message}")
                    break
                indicator_codes_seen.add(rec["indicator_code"])
            if len(indicator_codes_seen) > 1:
                errors.append(f"[{ds_id}] Mixed incompatible GHO indicator codes in one file: {indicator_codes_seen}")

        elif domain == "WHO_GLASS_LAB_SURVEILLANCE":
            if "who_glass_lab" not in ds["local_path"]:
                errors.append(f"[{ds_id}] GLASS lab dataset stored outside who_glass_lab/: {ds['local_path']}")
            if ds.get("has_isolate_denominator") is not True:
                errors.append(f"[{ds_id}] GLASS lab dataset must have has_isolate_denominator=True.")
            lines = [ln for ln in local_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            observed_count = len(lines)
            if observed_count != ds["record_count"]:
                errors.append(f"[{ds_id}] Record count mismatch: manifest={ds['record_count']} file={observed_count}")
            for i, ln in enumerate(lines, start=1):
                rec = json.loads(ln)
                for err in glass_validator.iter_errors(rec):
                    errors.append(f"[{ds_id}] Line {i} schema error: {err.message}")
                    break
                if rec["n_resistant"] > rec["n_tested"]:
                    errors.append(
                        f"[{ds_id}] Line {i} invalid denominator: n_resistant ({rec['n_resistant']}) > n_tested ({rec['n_tested']})"
                    )

        ds_status = "PASS" if not any(e.startswith(f"[{ds_id}]") for e in errors) else "FAIL"
        print(f"{ds_id:34s} {domain:26s} {observed_count:8d} {ds_status:>12s}")

    print("-" * 88)
    if errors:
        print(f"VERIFICATION FAILED ({len(errors)} issue(s)):")
        for e in errors:
            print(f"  - {e}")
        return False, errors

    print(f"ALL CHECKS PASSED ({len(datasets)} verified official WHO datasets, 0 integrity errors).")
    return True, []


def main() -> int:
    ok, _ = verify_all()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
