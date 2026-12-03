#!/usr/bin/env python3
"""
AMR-INTEL Hadoop Streaming Reducer — Statistically Valid Resistance Aggregation

Computes:
  - WEIGHTED strata: pooled weighted resistance (100 * sum(r) / sum(n)), Wilson score
    95% confidence intervals, and CLSI M39 minimum denominator classification.
  - INDICATOR strata: exact country median, Q1, Q3, IQR, min, max, and country count (k)
    with aggregation_method='country_median_iqr_no_isolate_denominator'.
"""

from __future__ import annotations

import json
import math
import sys
from typing import Any

Z_95 = 1.959963984540054


def wilson_ci_95(resistant: int, tested: int) -> tuple[float, float]:
    if tested <= 0:
        return 0.0, 0.0
    p = resistant / tested
    z2 = Z_95 * Z_95
    denom = 1.0 + z2 / tested
    center = (p + z2 / (2.0 * tested)) / denom
    half = (Z_95 * math.sqrt((p * (1.0 - p)) / tested + z2 / (4.0 * tested * tested))) / denom
    low = max(0.0, (center - half) * 100.0)
    high = min(100.0, (center + half) * 100.0)
    return round(low, 4), round(high, 4)


def percentile(sorted_vals: list[float], q: float) -> float:
    """Linear-interpolated percentile (matching NumPy/pandas default)."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def denominator_status(n_tested: int) -> str:
    if n_tested >= 30:
        return "VALID_CLSI_30_PLUS"
    if n_tested >= 10:
        return "LOW_DENOMINATOR_10_TO_29"
    return "INSUFFICIENT_UNDER_10"


def emit_record(key: str, weighted_acc: list[int], indicator_vals: list[float]) -> None:
    parts = key.split("|")
    if len(parts) != 8:
        return
    mode, domain, indicator_code, region, year_s, specimen, pathogen, antibiotic = parts
    year = int(year_s)

    out: dict[str, Any]
    if mode == "WEIGHTED":
        total_tested, total_resistant, obs_count = weighted_acc
        if total_tested <= 0:
            return
        rate_pct = round(100.0 * total_resistant / total_tested, 4)
        ci_low, ci_high = wilson_ci_95(total_resistant, total_tested)
        out = {
            "aggregation_method": "denominator_weighted_pooled_rate",
            "source_domain": domain,
            "indicator_code": indicator_code,
            "who_region_code": region,
            "year": year,
            "specimen_type": specimen,
            "pathogen": pathogen,
            "antibiotic": antibiotic,
            "country_observations": obs_count,
            "n_tested_total": total_tested,
            "n_resistant_total": total_resistant,
            "weighted_resistance_pct": rate_pct,
            "wilson_ci95_low_pct": ci_low,
            "wilson_ci95_high_pct": ci_high,
            "denominator_status": denominator_status(total_tested),
            "has_isolate_denominator": True,
        }
    else:
        if not indicator_vals:
            return
        svals = sorted(indicator_vals)
        q1 = round(percentile(svals, 0.25), 4)
        med = round(percentile(svals, 0.50), 4)
        q3 = round(percentile(svals, 0.75), 4)
        out = {
            "aggregation_method": "country_median_iqr_no_isolate_denominator",
            "source_domain": domain,
            "indicator_code": indicator_code,
            "who_region_code": region,
            "year": year,
            "specimen_type": specimen,
            "pathogen": pathogen,
            "antibiotic": antibiotic,
            "country_observations": len(svals),
            "median_resistance_pct": med,
            "q1_resistance_pct": q1,
            "q3_resistance_pct": q3,
            "iqr_resistance_pct": round(q3 - q1, 4),
            "min_resistance_pct": round(svals[0], 4),
            "max_resistance_pct": round(svals[-1], 4),
            "has_isolate_denominator": False,
        }

    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


def main() -> None:
    current_key: str | None = None
    weighted_acc = [0, 0, 0]
    indicator_vals: list[float] = []

    for line in sys.stdin:
        line = line.rstrip("\r\n")
        if "\t" not in line:
            continue
        key, val = line.split("\t", 1)

        if key != current_key:
            if current_key is not None:
                emit_record(current_key, weighted_acc, indicator_vals)
            current_key = key
            weighted_acc = [0, 0, 0]
            indicator_vals = []

        if key.startswith("WEIGHTED|"):
            try:
                nt_s, nr_s, c_s = val.split(",")
                weighted_acc[0] += int(nt_s)
                weighted_acc[1] += int(nr_s)
                weighted_acc[2] += int(c_s)
            except ValueError:
                continue
        else:
            try:
                indicator_vals.append(float(val))
            except ValueError:
                continue

    if current_key is not None:
        emit_record(current_key, weighted_acc, indicator_vals)


if __name__ == "__main__":
    main()
