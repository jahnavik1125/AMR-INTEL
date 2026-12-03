#!/usr/bin/env python3
"""
AMR-INTEL Hadoop Streaming Combiner — Weighted Resistance Aggregation

Pre-aggregates associative WEIGHTED isolate sums (n_tested, n_resistant, obs_count)
to minimize shuffle volume. Passes non-associative INDICATOR percentage values through
unchanged so the reducer computes exact medians and IQRs.
"""

from __future__ import annotations

import sys


def flush_weighted(key: str, total_tested: int, total_resistant: int, obs_count: int) -> None:
    sys.stdout.write(f"{key}\t{total_tested},{total_resistant},{obs_count}\n")


def main() -> None:
    current_key: str | None = None
    total_tested = 0
    total_resistant = 0
    obs_count = 0

    for line in sys.stdin:
        line = line.rstrip("\r\n")
        if "\t" not in line:
            continue
        key, val = line.split("\t", 1)

        if key.startswith("INDICATOR|"):
            if current_key is not None:
                flush_weighted(current_key, total_tested, total_resistant, obs_count)
                current_key = None
                total_tested = total_resistant = obs_count = 0
            # Non-associative statistic (median/IQR): emit raw observation unchanged
            sys.stdout.write(f"{key}\t{val}\n")
            continue

        try:
            nt_s, nr_s, c_s = val.split(",")
            nt, nr, cnt = int(nt_s), int(nr_s), int(c_s)
        except ValueError:
            continue

        if key == current_key:
            total_tested += nt
            total_resistant += nr
            obs_count += cnt
        else:
            if current_key is not None:
                flush_weighted(current_key, total_tested, total_resistant, obs_count)
            current_key = key
            total_tested = nt
            total_resistant = nr
            obs_count = cnt

    if current_key is not None:
        flush_weighted(current_key, total_tested, total_resistant, obs_count)


if __name__ == "__main__":
    main()
