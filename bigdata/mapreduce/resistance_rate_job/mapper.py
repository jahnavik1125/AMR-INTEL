#!/usr/bin/env python3
"""
AMR-INTEL Hadoop Streaming Mapper — Weighted Resistance & Indicator Rollup

Reads canonical JSONL surveillance records from stdin and emits tab-separated
key/value pairs that strictly separate:
  1. WEIGHTED records (denominator-backed: WHO_GHO_GASP_PAIRED, WHO_GLASS_LAB_SURVEILLANCE)
     Value: "<n_tested>,<n_resistant>,1"
  2. INDICATOR records (percentage-only without raw denominators: WHO_GHO_INDICATOR)
     Value: "<numeric_value>"

Incompatible domains, indicator codes, specimens, pathogens, and antibiotics are
NEVER merged into the same reduce key.
"""

from __future__ import annotations

import json
import sys


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue

        domain = str(rec.get("source_domain") or "").strip()
        region = str(rec.get("who_region_code") or rec.get("parent_location_code") or "UNKNOWN").strip()
        year = rec.get("year")
        if not domain or year is None:
            continue

        specimen = str(rec.get("specimen_type") or "UNSPECIFIED").strip()
        pathogen = str(rec.get("pathogen") or "UNKNOWN").strip()
        antibiotic = str(rec.get("antibiotic") or "UNKNOWN").strip()
        indicator_code = str(rec.get("indicator_code") or "LAB_STRATUM").strip()

        has_denom = bool(rec.get("has_isolate_denominator"))
        n_tested = rec.get("n_tested")
        n_resistant = rec.get("n_resistant")

        if has_denom and n_tested is not None and n_resistant is not None:
            try:
                nt = int(n_tested)
                nr = int(n_resistant)
            except (TypeError, ValueError):
                continue
            if nt < 1 or nr < 0 or nr > nt:
                continue
            key = f"WEIGHTED|{domain}|{indicator_code}|{region}|{int(year)}|{specimen}|{pathogen}|{antibiotic}"
            sys.stdout.write(f"{key}\t{nt},{nr},1\n")
            # Also emit GLOBAL rollup key within the exact same homogeneous stratum
            global_key = f"WEIGHTED|{domain}|{indicator_code}|GLOBAL|{int(year)}|{specimen}|{pathogen}|{antibiotic}"
            sys.stdout.write(f"{global_key}\t{nt},{nr},1\n")

        elif domain == "WHO_GHO_INDICATOR" and rec.get("value_unit") == "PERCENT":
            val = rec.get("resistance_pct", rec.get("numeric_value"))
            if val is None:
                continue
            try:
                pct = float(val)
            except (TypeError, ValueError):
                continue
            if not (0.0 <= pct <= 100.0):
                continue
            key = f"INDICATOR|{domain}|{indicator_code}|{region}|{int(year)}|{specimen}|{pathogen}|{antibiotic}"
            sys.stdout.write(f"{key}\t{pct:.6f}\n")
            global_key = f"INDICATOR|{domain}|{indicator_code}|GLOBAL|{int(year)}|{specimen}|{pathogen}|{antibiotic}"
            sys.stdout.write(f"{global_key}\t{pct:.6f}\n")


if __name__ == "__main__":
    main()
