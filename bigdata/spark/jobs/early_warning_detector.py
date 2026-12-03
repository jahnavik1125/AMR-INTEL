"""
AMR-INTEL — Statistical Anomaly Detection & Early Warning Engine (Phase 2, Step 5)

Implements the exact mathematical AMR Risk Index specification documented in
docs/METHODOLOGY.md strictly within homogeneous strata (never combining
incompatible indicators or source domains):

    R_s = 100 * (0.40 * B_s + 0.25 * T_s + 0.20 * A_s + 0.15 * C_s)

Where:
  - B_s : Current resistance burden clip(p_t / 100, 0, 1)
  - T_s : OLS trailing 3-5 year trend velocity clip(max(0, beta_s) / 10.0, 0, 1)
  - A_s : One-sided historical Z-score anomaly signal clip(max(0, z_s) / 3.0, 0, 1)
  - C_s : WHO BPPL 2024 x WHO AWaRe 2023 clinical criticality weight

Applies CLSI M39 denominator guardrails (n_tested < 10 cannot escalate to CRITICAL/HIGH)
and preserves full mathematical decomposition for auditability and Gemini grounding.
"""

from __future__ import annotations

import hashlib
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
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

# Deterministic Clinical Criticality Matrix (WHO BPPL 2024 x WHO AWaRe 2023)
CRITICALITY_MATRIX: dict[tuple[str, str], float] = {
    ("CRITICAL", "Reserve"): 1.00,
    ("CRITICAL", "Watch"): 0.95,
    ("CRITICAL", "Access"): 0.80,
    ("CRITICAL", "Unmapped"): 0.90,
    ("HIGH", "Reserve"): 0.90,
    ("HIGH", "Watch"): 0.75,
    ("HIGH", "Access"): 0.60,
    ("HIGH", "Unmapped"): 0.75,
    ("MEDIUM", "Reserve"): 0.75,
    ("MEDIUM", "Watch"): 0.55,
    ("MEDIUM", "Access"): 0.45,
    ("MEDIUM", "Unmapped"): 0.50,
    ("OTHER", "Reserve"): 0.65,
    ("OTHER", "Watch"): 0.45,
    ("OTHER", "Access"): 0.30,
    ("OTHER", "Unmapped"): 0.35,
}


def clip01(val: float) -> float:
    return max(0.0, min(1.0, val))


def clinical_criticality_weight(bppl_tier: str, aware_category: str) -> float:
    tier = (bppl_tier or "OTHER").strip().upper()
    if tier not in ("CRITICAL", "HIGH", "MEDIUM"):
        tier = "OTHER"
    aware = (aware_category or "Unmapped").strip().title()
    if aware not in ("Reserve", "Watch", "Access"):
        aware = "Unmapped"
    return CRITICALITY_MATRIX[(tier, aware)]


def compute_ols_slope(years: list[int], values: list[float]) -> float | None:
    """Compute OLS linear slope (percentage points/year) over trailing 3-5 observations."""
    if len(years) < 3:
        return None
    x = np.array(years[-5:], dtype=float)
    y = np.array(values[-5:], dtype=float)
    x_mean = float(np.mean(x))
    y_mean = float(np.mean(y))
    denom = float(np.sum((x - x_mean) ** 2))
    if denom <= 0.0:
        return 0.0
    slope = float(np.sum((x - x_mean) * (y - y_mean)) / denom)
    return round(slope, 4)


def compute_historical_zscore(values: list[float]) -> tuple[float | None, float | None, float | None]:
    """
    Compute one-sided Z-score of the latest value against all prior historical observations
    (requires at least 3 prior years; uses stability floor sigma >= 1.0 pp).
    """
    if len(values) < 4:
        return None, None, None
    hist = np.array(values[:-1], dtype=float)
    latest = float(values[-1])
    mu = float(np.mean(hist))
    sigma = float(np.std(hist, ddof=1)) if len(hist) >= 2 else 0.0
    denom = max(sigma, 1.0)
    z = (latest - mu) / denom
    return round(z, 4), round(mu, 4), round(sigma, 4)


def score_homogeneous_stratum(group_df: pd.DataFrame) -> dict[str, Any]:
    """Compute full AMR Risk Index & statistical anomaly evidence for a single homogeneous stratum."""
    ordered = group_df.sort_values("year", ascending=True).reset_index(drop=True)
    years = [int(y) for y in ordered["year"].tolist()]
    values = [float(v) for v in ordered["resistance_pct"].tolist()]

    latest = ordered.iloc[-1]
    latest_year = int(latest["year"])
    latest_pct = round(float(latest["resistance_pct"]), 4)
    history_years = len(years)

    # 1. Resistance Burden B_s
    b_s = round(clip01(latest_pct / 100.0), 4)

    # 2. Trend Acceleration T_s (OLS over trailing 3-5 years)
    beta_s = compute_ols_slope(years, values)
    t_s = round(clip01(max(0.0, beta_s) / 10.0), 4) if beta_s is not None else 0.0

    # 3. Statistical Anomaly Signal A_s (Z-score vs prior >=3 years)
    z_s, hist_mean, hist_std = compute_historical_zscore(values)
    a_s = round(clip01(max(0.0, z_s) / 3.0), 4) if z_s is not None else 0.0

    # 4. Clinical Criticality C_s
    bppl_tier = str(latest.get("bppl_priority_tier") or "OTHER")
    aware_cat = str(latest.get("aware_category") or "Unmapped")
    c_s = clinical_criticality_weight(bppl_tier, aware_cat)

    # Composite AMR Risk Index (0-100)
    risk_index = round(100.0 * (0.40 * b_s + 0.25 * t_s + 0.20 * a_s + 0.15 * c_s), 2)

    has_denom = bool(latest.get("has_isolate_denominator"))
    n_tested_latest = int(latest["n_tested"]) if has_denom and pd.notna(latest.get("n_tested")) else None
    n_resistant_latest = (
        int(latest["n_resistant"]) if has_denom and pd.notna(latest.get("n_resistant")) else None
    )
    denom_status = str(latest.get("denominator_status") or "NO_ISOLATE_DENOMINATOR")

    # Confidence classification
    if has_denom and n_tested_latest is not None and n_tested_latest < 10:
        confidence_tier = "INSUFFICIENT_DENOMINATOR"
    elif has_denom and n_tested_latest is not None and n_tested_latest < 30:
        confidence_tier = "LOW_DENOMINATOR"
    elif history_years < 3:
        confidence_tier = "INSUFFICIENT_HISTORY"
    elif history_years == 3:
        confidence_tier = "MODERATE"
    else:
        confidence_tier = "HIGH"

    # Severity classification + CLSI denominator guardrail
    if risk_index >= 75.0 or (
        latest_pct >= 50.0 and z_s is not None and z_s >= 2.0 and confidence_tier != "INSUFFICIENT_DENOMINATOR"
    ):
        severity = "CRITICAL"
    elif risk_index >= 55.0:
        severity = "HIGH"
    elif risk_index >= 35.0:
        severity = "ELEVATED"
    else:
        severity = "BASELINE"

    if confidence_tier == "INSUFFICIENT_DENOMINATOR" and severity in ("CRITICAL", "HIGH"):
        severity = "ELEVATED"

    # Trigger reason summary (grounded strictly in computed metrics)
    triggers: list[str] = []
    if latest_pct >= 50.0:
        triggers.append(f"High resistance burden ({latest_pct:.1f}%)")
    if beta_s is not None and beta_s >= 2.0:
        triggers.append(f"Accelerating trend (+{beta_s:.2f} pp/yr)")
    if z_s is not None and z_s >= 1.5:
        triggers.append(f"Statistical anomaly (Z={z_s:.2f} vs baseline {hist_mean:.1f}%)")
    if not triggers:
        triggers.append(f"Composite AMR Risk Index {risk_index:.1f}/100")

    source_domain = str(latest["source_domain"])
    indicator_code = str(latest.get("indicator_code") or "LAB_STRATUM")
    country_code = str(latest["country_code"])
    specimen_type = str(latest.get("specimen_type") or "UNSPECIFIED")
    pathogen = str(latest.get("pathogen") or "UNKNOWN")
    antibiotic = str(latest.get("antibiotic") or "UNKNOWN")

    raw_id = f"{source_domain}|{indicator_code}|{country_code}|{specimen_type}|{pathogen}|{antibiotic}|{latest_year}"
    alert_id = "AMR-" + hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:12].upper()

    return {
        "alert_id": alert_id,
        "source_domain": source_domain,
        "indicator_code": indicator_code,
        "country_code": country_code,
        "country_name": str(latest.get("country_name") or country_code),
        "who_region_code": str(latest.get("who_region_code") or "UNKNOWN"),
        "who_region_name": str(latest.get("who_region_name") or "Unknown"),
        "specimen_type": specimen_type,
        "pathogen": pathogen,
        "antibiotic": antibiotic,
        "latest_year": latest_year,
        "first_year": years[0],
        "history_years": history_years,
        "latest_resistance_pct": latest_pct,
        "historical_mean_pct": hist_mean,
        "historical_std_pct": hist_std,
        "trend_slope_pp_per_yr": beta_s,
        "anomaly_z_score": z_s,
        "subscore_burden_b": b_s,
        "subscore_trend_t": t_s,
        "subscore_anomaly_a": a_s,
        "subscore_criticality_c": c_s,
        "amr_risk_index": risk_index,
        "severity": severity,
        "confidence_tier": confidence_tier,
        "has_isolate_denominator": has_denom,
        "n_tested_latest": n_tested_latest,
        "n_resistant_latest": n_resistant_latest,
        "denominator_status": denom_status,
        "bppl_priority_tier": bppl_tier,
        "aware_category": aware_cat,
        "trigger_summary": "; ".join(triggers),
        "who_publication_date": str(latest.get("who_publication_date") or ""),
        "detected_at_utc": utc_now_iso(),
    }


def run_early_warning_detection() -> dict[str, Any]:
    t0 = time.perf_counter()
    curated_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/parquet")
    out_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/analytics/parquet")
    out_dir.mkdir(parents=True, exist_ok=True)

    signals: list[dict[str, Any]] = []

    # 1. WHO GHO SDG 3.d.2 Indicators (strictly grouped by indicator_code + country_code)
    sdg_pq = curated_dir / "who_gho_sdg3d2.parquet"
    if sdg_pq.exists():
        sdg_df = pd.read_parquet(sdg_pq)
        for _, grp in sdg_df.groupby(["source_domain", "indicator_code", "country_code"]):
            signals.append(score_homogeneous_stratum(grp))

    # 2. WHO-GASP Paired Surveillance (strictly grouped by pathogen + antibiotic + country_code)
    gasp_pq = curated_dir / "who_gho_gasp_paired.parquet"
    if gasp_pq.exists():
        gasp_df = pd.read_parquet(gasp_pq)
        for _, grp in gasp_df.groupby(["source_domain", "pathogen", "antibiotic", "country_code"]):
            signals.append(score_homogeneous_stratum(grp))

    # 3. Official WHO GLASS Lab Exports (strictly grouped by specimen + pathogen + antibiotic + country)
    glass_pq = curated_dir / "who_glass_lab.parquet"
    if glass_pq.exists():
        glass_df = pd.read_parquet(glass_pq)
        if len(glass_df) > 0:
            for _, grp in glass_df.groupby(
                ["source_domain", "specimen_type", "pathogen", "antibiotic", "country_code"]
            ):
                signals.append(score_homogeneous_stratum(grp))

    signals_df = pd.DataFrame(signals).sort_values(
        ["amr_risk_index", "latest_resistance_pct"], ascending=[False, False]
    ).reset_index(drop=True)

    alerts_df = signals_df[signals_df["severity"].isin(["CRITICAL", "HIGH", "ELEVATED"])].reset_index(
        drop=True
    )

    sig_pq = out_dir / "early_warning_signals.parquet"
    alrt_pq = out_dir / "early_warning_alerts.parquet"
    pq.write_table(pa.Table.from_pandas(signals_df, preserve_index=False), sig_pq, compression="snappy")
    pq.write_table(pa.Table.from_pandas(alerts_df, preserve_index=False), alrt_pq, compression="snappy")

    hdfs_live, _ = probe_webhdfs() if STORAGE_MODE == "hdfs" else (False, "STORAGE_MODE=local")
    if STORAGE_MODE == "hdfs" and hdfs_live:
        put_file_to_lake(sig_pq, f"{HDFS_BASE_PATH}/analytics/parquet/{sig_pq.name}")
        put_file_to_lake(alrt_pq, f"{HDFS_BASE_PATH}/analytics/parquet/{alrt_pq.name}")

    sev_counts = {str(k): int(v) for k, v in signals_df["severity"].value_counts().items()}
    domain_counts = {str(k): int(v) for k, v in signals_df["source_domain"].value_counts().items()}
    anomaly_z2_count = int((signals_df["anomaly_z_score"].fillna(0) >= 2.0).sum())
    duration_ms = round((time.perf_counter() - t0) * 1000, 2)

    metrics = {
        "stage": "early_warning_anomaly_detection",
        "executed_at_utc": utc_now_iso(),
        "total_strata_evaluated": len(signals_df),
        "actionable_alerts_emitted": len(alerts_df),
        "severity_breakdown": sev_counts,
        "domain_breakdown": domain_counts,
        "statistical_anomalies_z_ge_2": anomaly_z2_count,
        "signals_parquet": sig_pq.relative_to(PROJECT_ROOT).as_posix(),
        "alerts_parquet": alrt_pq.relative_to(PROJECT_ROOT).as_posix(),
        "duration_ms": duration_ms,
    }
    write_metrics_artifact("05_early_warning_detection", metrics)
    return metrics


def main() -> int:
    m = run_early_warning_detection()
    print(
        f"[Early Warning] strata={m['total_strata_evaluated']} | "
        f"alerts={m['actionable_alerts_emitted']} | "
        f"severity={m['severity_breakdown']} | "
        f"Z>=2 anomalies={m['statistical_anomalies_z_ge_2']} | "
        f"duration={m['duration_ms']} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
