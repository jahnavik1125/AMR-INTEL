#!/usr/bin/env python3
"""
AMR-INTEL Hadoop Streaming Reducer — High-Burden Hotspot Rollup

Produces region-year-stratum hotspot summaries ranked by peak observed resistance,
retaining country evidence and denominator reliability flags.
"""

from __future__ import annotations

import json
import sys
from typing import Any


def emit_hotspot(key: str, rows: list[dict[str, Any]]) -> None:
    parts = key.split("|")
    if len(parts) != 7 or not rows:
        return
    domain, indicator_code, region, year_s, specimen, pathogen, antibiotic = parts
    rows_sorted = sorted(rows, key=lambda r: r["resistance_pct"], reverse=True)
    critical_count = sum(1 for r in rows_sorted if r["burden_tier"] == "CRITICAL_BURDEN")
    high_count = sum(1 for r in rows_sorted if r["burden_tier"] == "HIGH_BURDEN")

    out = {
        "source_domain": domain,
        "indicator_code": indicator_code,
        "who_region_code": region,
        "year": int(year_s),
        "specimen_type": specimen,
        "pathogen": pathogen,
        "antibiotic": antibiotic,
        "critical_burden_countries": critical_count,
        "high_burden_countries": high_count,
        "total_hotspot_countries": len(rows_sorted),
        "peak_resistance_pct": rows_sorted[0]["resistance_pct"],
        "peak_country_code": rows_sorted[0]["country_code"],
        "peak_country_name": rows_sorted[0]["country_name"],
        "top_hotspots": rows_sorted[:5],
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


def main() -> None:
    current_key: str | None = None
    rows: list[dict[str, Any]] = []

    for line in sys.stdin:
        line = line.rstrip("\r\n")
        if "\t" not in line:
            continue
        key, val = line.split("\t", 1)
        try:
            obj = json.loads(val)
        except json.JSONDecodeError:
            continue

        if key != current_key:
            if current_key is not None:
                emit_hotspot(current_key, rows)
            current_key = key
            rows = [obj]
        else:
            rows.append(obj)

    if current_key is not None:
        emit_hotspot(current_key, rows)


if __name__ == "__main__":
    main()
