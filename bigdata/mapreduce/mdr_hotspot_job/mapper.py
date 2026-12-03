#!/usr/bin/env python3
"""
AMR-INTEL Hadoop Streaming Mapper — High-Burden & MDR Hotspot Identification

Identifies surveillance observations exceeding clinical resistance burden thresholds:
  - CRITICAL_BURDEN : resistance >= 50.0%
  - HIGH_BURDEN     : 25.0% <= resistance < 50.0%

Strictly preserves source_domain, indicator_code, specimen, pathogen, antibiotic,
and denominator metadata so incompatible datasets are never combined.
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
        country_code = str(rec.get("country_code") or rec.get("spatial_dim") or "").strip()
        country_name = str(rec.get("country_name") or country_code).strip()
        year = rec.get("year")
        pct_raw = rec.get("resistance_pct", rec.get("numeric_value"))

        if not (domain and country_code) or year is None or pct_raw is None:
            continue
        if domain == "WHO_GHO_INDICATOR" and rec.get("value_unit") != "PERCENT":
            continue

        try:
            pct = float(pct_raw)
        except (TypeError, ValueError):
            continue

        if pct < 25.0:
            continue

        tier = "CRITICAL_BURDEN" if pct >= 50.0 else "HIGH_BURDEN"
        indicator_code = str(rec.get("indicator_code") or "LAB_STRATUM").strip()
        specimen = str(rec.get("specimen_type") or "UNSPECIFIED").strip()
        pathogen = str(rec.get("pathogen") or "UNKNOWN").strip()
        antibiotic = str(rec.get("antibiotic") or "UNKNOWN").strip()
        n_tested = rec.get("n_tested")
        denom_status = str(rec.get("denominator_status") or "NO_ISOLATE_DENOMINATOR")

        # Exclude insufficient denominator (<10 isolates) from hotspot escalation
        if n_tested is not None and int(n_tested) < 10:
            continue

        key = f"{domain}|{indicator_code}|{region}|{int(year)}|{specimen}|{pathogen}|{antibiotic}"
        payload = json.dumps(
            {
                "country_code": country_code,
                "country_name": country_name,
                "resistance_pct": round(pct, 4),
                "burden_tier": tier,
                "n_tested": int(n_tested) if n_tested is not None else None,
                "denominator_status": denom_status,
            },
            ensure_ascii=False,
        )
        sys.stdout.write(f"{key}\t{payload}\n")


if __name__ == "__main__":
    main()
