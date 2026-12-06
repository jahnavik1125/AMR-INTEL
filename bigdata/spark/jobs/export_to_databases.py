"""
AMR-INTEL — Dual-Sink Database Persistence: Spark Analytics -> Cassandra & MongoDB (Phase 2, Step 8)

Persists verified Phase 2 analytical Parquet outputs into BOTH datastores:
  1. Apache Cassandra (wide-column time-series, early warnings & pipeline metrics)
     - Live Cassandra via cassandra-driver when reachable, else local SQLite mirror
       (.local_data/local_stores/cassandra_mirror.db) with exact CQL table parity.
  2. MongoDB (catalogs, nested country surveillance profiles, alert triage docs & run logs)
     - Live MongoDB via pymongo when reachable, else local JSON document mirror
       (.local_data/local_stores/mongodb_mirror/).

Strictly preserves domain separation inside every table and nested country profile.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import (
    HDFS_BASE_PATH,
    hdfs_to_local_path,
    utc_now_iso,
    write_metrics_artifact,
)
from database.cassandra.init_cassandra import CASSANDRA_MIRROR_DB, init_cassandra
from database.mongodb.init_indexes import MONGO_MIRROR_DIR
from database.mongodb.seed_catalogs import seed_catalogs


def _clean_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, float) and pd.isna(v):
        return None
    if pd.isna(v):
        return None
    if hasattr(v, "item"):
        return v.item()
    return v


def _opt_int(v: Any) -> int | None:
    return None if v is None else int(v)


def _opt_float(v: Any) -> float | None:
    return None if v is None else float(v)


def _df_to_clean_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [{k: _clean_val(v) for k, v in rec.items()} for rec in df.to_dict(orient="records")]


def build_country_profiles(
    sdg_df: pd.DataFrame,
    gasp_df: pd.DataFrame,
    glass_df: pd.DataFrame,
    signals_df: pd.DataFrame,
) -> list[dict[str, Any]]:
    """
    Construct nested per-country surveillance profile documents for MongoDB.
    Keeps WHO GHO SDG 3.d.2 indicators, WHO-GASP paired records, and WHO GLASS lab
    records in strictly separated sub-sections (never pooling incompatible indicators).
    """
    country_codes = sorted(
        set(sdg_df["country_code"].dropna().tolist())
        | set(gasp_df["country_code"].dropna().tolist())
        | set(glass_df["country_code"].dropna().tolist() if len(glass_df) else [])
    )

    profiles: list[dict[str, Any]] = []
    for cc in country_codes:
        sdg_c = sdg_df[sdg_df["country_code"] == cc]
        gasp_c = gasp_df[gasp_df["country_code"] == cc]
        glass_c = glass_df[glass_df["country_code"] == cc] if len(glass_df) else pd.DataFrame()
        sig_c = signals_df[signals_df["country_code"] == cc]

        # Resolve canonical country name & WHO region
        ref_row = (
            sdg_c.iloc[-1]
            if len(sdg_c)
            else (gasp_c.iloc[-1] if len(gasp_c) else glass_c.iloc[-1])
        )
        country_name = str(ref_row["country_name"])
        region_code = str(ref_row["who_region_code"])
        region_name = str(ref_row["who_region_name"])

        # Separate SDG 3.d.2 indicators by exact indicator_code
        sdg_latest: dict[str, Any] = {}
        for code, grp in sdg_c.groupby("indicator_code"):
            ordered = grp.sort_values("year")
            last = ordered.iloc[-1]
            sdg_latest[str(code)] = {
                "source_domain": "WHO_GHO_INDICATOR",
                "pathogen": str(last["pathogen"]),
                "antibiotic": str(last["antibiotic"]),
                "specimen_type": str(last["specimen_type"]),
                "latest_year": int(last["year"]),
                "latest_resistance_pct": float(last["resistance_pct"]),
                "annualized_yoy_delta_pp": _clean_val(last.get("annualized_yoy_delta_pp")),
                "rolling_3yr_avg_pct": _clean_val(last.get("rolling_3yr_avg_pct")),
                "years_reported": int(len(ordered)),
                "has_isolate_denominator": False,
                "who_publication_date": str(last["who_publication_date"]),
            }

        # Separate WHO-GASP antibiotics (each with real tested isolate denominators)
        gasp_latest: dict[str, Any] = {}
        for ab, grp in gasp_c.groupby("antibiotic"):
            ordered = grp.sort_values("year")
            last = ordered.iloc[-1]
            gasp_latest[str(ab)] = {
                "source_domain": "WHO_GHO_GASP_PAIRED",
                "pathogen": "Neisseria gonorrhoeae",
                "antibiotic": str(ab),
                "latest_year": int(last["year"]),
                "latest_resistance_pct": float(last["resistance_pct"]),
                "n_tested_latest": int(last["n_tested"]),
                "n_resistant_latest": int(last["n_resistant"]),
                "wilson_ci95_low_pct": float(last["wilson_ci95_low_pct"]),
                "wilson_ci95_high_pct": float(last["wilson_ci95_high_pct"]),
                "denominator_status": str(last["denominator_status"]),
                "years_reported": int(len(ordered)),
                "has_isolate_denominator": True,
                "who_publication_date": str(last["who_publication_date"]),
            }

        alerts_c = sig_c[sig_c["severity"].isin(["CRITICAL", "HIGH", "ELEVATED"])]
        max_risk = float(sig_c["amr_risk_index"].max()) if len(sig_c) else 0.0
        top_signal = sig_c.sort_values("amr_risk_index", ascending=False).iloc[0] if len(sig_c) else None

        profiles.append(
            {
                "country_code": cc,
                "country_name": country_name,
                "who_region_code": region_code,
                "who_region_name": region_name,
                "sdg3d2_indicators": sdg_latest,
                "gasp_surveillance": gasp_latest,
                "glass_lab_records_count": int(len(glass_c)),
                "max_amr_risk_index": round(max_risk, 2),
                "highest_risk_stratum": (
                    {
                        "source_domain": str(top_signal["source_domain"]),
                        "indicator_code": str(top_signal["indicator_code"]),
                        "pathogen": str(top_signal["pathogen"]),
                        "antibiotic": str(top_signal["antibiotic"]),
                        "severity": str(top_signal["severity"]),
                        "amr_risk_index": float(top_signal["amr_risk_index"]),
                    }
                    if top_signal is not None
                    else None
                ),
                "active_alert_count": int(len(alerts_c)),
                "critical_alert_count": int((alerts_c["severity"] == "CRITICAL").sum()),
                "high_alert_count": int((alerts_c["severity"] == "HIGH").sum()),
                "updated_at_utc": utc_now_iso(),
            }
        )

    return profiles


def persist_to_cassandra(
    sdg_rows: list[dict[str, Any]],
    gasp_rows: list[dict[str, Any]],
    glass_rows: list[dict[str, Any]],
    alert_rows: list[dict[str, Any]],
    run_id: str,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    init_res = init_cassandra()

    # 1. Always sync local SQLite Cassandra mirror for seamless local fallback reads
    conn = sqlite3.connect(CASSANDRA_MIRROR_DB)
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM gho_indicator_timeseries")
        cur.execute("DELETE FROM gasp_surveillance_timeseries")
        cur.execute("DELETE FROM glass_lab_timeseries")
        cur.execute("DELETE FROM early_warning_alerts_by_severity")

        if sdg_rows:
            cur.executemany(
                """
                INSERT OR REPLACE INTO gho_indicator_timeseries (
                    indicator_code, year, country_code, source_domain, indicator_name,
                    country_name, who_region_code, who_region_name, specimen_type, pathogen,
                    antibiotic, resistance_pct, prev_year, prev_resistance_pct,
                    annualized_yoy_delta_pp, rolling_3yr_avg_pct, regional_percentile_rank,
                    has_isolate_denominator, denominator_status, bppl_priority_tier,
                    aware_category, who_publication_date
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        r["indicator_code"], r["year"], r["country_code"], r["source_domain"],
                        r["indicator_name"], r["country_name"], r["who_region_code"],
                        r["who_region_name"], r["specimen_type"], r["pathogen"], r["antibiotic"],
                        r["resistance_pct"], r.get("prev_year"), r.get("prev_resistance_pct"),
                        r.get("annualized_yoy_delta_pp"), r.get("rolling_3yr_avg_pct"),
                        r.get("regional_percentile_rank"), 0, r["denominator_status"],
                        r["bppl_priority_tier"], r["aware_category"], r["who_publication_date"],
                    )
                    for r in sdg_rows
                ],
            )

        if gasp_rows:
            cur.executemany(
                """
                INSERT OR REPLACE INTO gasp_surveillance_timeseries (
                    pathogen, antibiotic, year, country_code, source_domain, indicator_code,
                    antibiotic_code, country_name, who_region_code, who_region_name,
                    specimen_type, n_tested, n_resistant, resistance_pct, wilson_ci95_low_pct,
                    wilson_ci95_high_pct, annualized_yoy_delta_pp, rolling_3yr_weighted_pct,
                    regional_percentile_rank, has_isolate_denominator, denominator_source,
                    denominator_status, bppl_priority_tier, aware_category, who_publication_date
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        r["pathogen"], r["antibiotic"], r["year"], r["country_code"],
                        r["source_domain"], r["indicator_code"], r["antibiotic_code"],
                        r["country_name"], r["who_region_code"], r["who_region_name"],
                        r["specimen_type"], r["n_tested"], r["n_resistant"], r["resistance_pct"],
                        r["wilson_ci95_low_pct"], r["wilson_ci95_high_pct"],
                        r.get("annualized_yoy_delta_pp"), r.get("rolling_3yr_weighted_pct"),
                        r.get("regional_percentile_rank"), 1, r["denominator_source"],
                        r["denominator_status"], r["bppl_priority_tier"], r["aware_category"],
                        r["who_publication_date"],
                    )
                    for r in gasp_rows
                ],
            )

        if glass_rows:
            cur.executemany(
                """
                INSERT OR REPLACE INTO glass_lab_timeseries (
                    specimen_type, pathogen, antibiotic, year, country_code, source_domain,
                    country_name, who_region_code, who_region_name, n_tested, n_resistant,
                    resistance_pct, wilson_ci95_low_pct, wilson_ci95_high_pct,
                    has_isolate_denominator, denominator_status, bppl_priority_tier,
                    aware_category, who_publication_date, source_dataset_name
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        r["specimen_type"], r["pathogen"], r["antibiotic"], r["year"],
                        r["country_code"], r["source_domain"], r["country_name"],
                        r["who_region_code"], r["who_region_name"], r["n_tested"],
                        r["n_resistant"], r["resistance_pct"], r["wilson_ci95_low_pct"],
                        r["wilson_ci95_high_pct"], 1, r["denominator_status"],
                        r["bppl_priority_tier"], r["aware_category"], r["who_publication_date"],
                        r["source_dataset_name"],
                    )
                    for r in glass_rows
                ],
            )

        if alert_rows:
            cur.executemany(
                """
                INSERT OR REPLACE INTO early_warning_alerts_by_severity (
                    severity, source_domain, amr_risk_index, alert_id, indicator_code,
                    country_code, country_name, who_region_code, who_region_name,
                    specimen_type, pathogen, antibiotic, latest_year, history_years,
                    latest_resistance_pct, historical_mean_pct, historical_std_pct,
                    trend_slope_pp_per_yr, anomaly_z_score, subscore_burden_b,
                    subscore_trend_t, subscore_anomaly_a, subscore_criticality_c,
                    confidence_tier, has_isolate_denominator, n_tested_latest,
                    denominator_status, bppl_priority_tier, aware_category,
                    trigger_summary, who_publication_date, detected_at_utc
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        r["severity"], r["source_domain"], r["amr_risk_index"], r["alert_id"],
                        r["indicator_code"], r["country_code"], r["country_name"],
                        r["who_region_code"], r["who_region_name"], r["specimen_type"],
                        r["pathogen"], r["antibiotic"], r["latest_year"], r["history_years"],
                        r["latest_resistance_pct"], r.get("historical_mean_pct"),
                        r.get("historical_std_pct"), r.get("trend_slope_pp_per_yr"),
                        r.get("anomaly_z_score"), r["subscore_burden_b"], r["subscore_trend_t"],
                        r["subscore_anomaly_a"], r["subscore_criticality_c"],
                        r["confidence_tier"], 1 if r["has_isolate_denominator"] else 0,
                        r.get("n_tested_latest"), r["denominator_status"],
                        r["bppl_priority_tier"], r["aware_category"], r["trigger_summary"],
                        r["who_publication_date"], r["detected_at_utc"],
                    )
                    for r in alert_rows
                ],
            )

        cur.execute(
            """
            INSERT INTO pipeline_job_metrics (
                pipeline_stage, run_timestamp, run_id, execution_mode,
                records_processed, duration_ms, status, details_json
            ) VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                "dual_sink_cassandra_export",
                utc_now_iso(),
                run_id,
                init_res["mode"],
                len(sdg_rows) + len(gasp_rows) + len(glass_rows) + len(alert_rows),
                round((time.perf_counter() - t0) * 1000, 2),
                "SUCCESS",
                json.dumps(
                    {
                        "gho_indicator_timeseries": len(sdg_rows),
                        "gasp_surveillance_timeseries": len(gasp_rows),
                        "glass_lab_timeseries": len(glass_rows),
                        "early_warning_alerts_by_severity": len(alert_rows),
                    }
                ),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    # 2. If live Cassandra is reachable, execute prepared statements directly into keyspace amr_intel
    live_written = False
    if init_res["mode"] == "CASSANDRA_LIVE":
        from cassandra.cluster import Cluster

        hosts = [h.strip() for h in os.getenv("CASSANDRA_HOSTS", "127.0.0.1").split(",") if h.strip()]
        port = int(os.getenv("CASSANDRA_PORT", "9042"))
        keyspace = os.getenv("CASSANDRA_KEYSPACE", "amr_intel")
        cluster = Cluster(contact_points=hosts, port=port, connect_timeout=3)
        session = cluster.connect(keyspace)
        try:
            ps_sdg = session.prepare(
                """
                INSERT INTO gho_indicator_timeseries (
                    indicator_code, year, country_code, source_domain, indicator_name,
                    country_name, who_region_code, who_region_name, specimen_type, pathogen,
                    antibiotic, resistance_pct, prev_year, prev_resistance_pct,
                    annualized_yoy_delta_pp, rolling_3yr_avg_pct, regional_percentile_rank,
                    has_isolate_denominator, denominator_status, bppl_priority_tier,
                    aware_category, who_publication_date
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
            )
            for r in sdg_rows:
                session.execute(
                    ps_sdg,
                    (
                        r["indicator_code"], int(r["year"]), r["country_code"], r["source_domain"],
                        r["indicator_name"], r["country_name"], r["who_region_code"],
                        r["who_region_name"], r["specimen_type"], r["pathogen"], r["antibiotic"],
                        float(r["resistance_pct"]), _opt_int(r.get("prev_year")), _opt_float(r.get("prev_resistance_pct")),
                        _opt_float(r.get("annualized_yoy_delta_pp")), _opt_float(r.get("rolling_3yr_avg_pct")),
                        _opt_float(r.get("regional_percentile_rank")), False, r["denominator_status"],
                        r["bppl_priority_tier"], r["aware_category"], r["who_publication_date"],
                    ),
                )

            ps_gasp = session.prepare(
                """
                INSERT INTO gasp_surveillance_timeseries (
                    pathogen, antibiotic, year, country_code, source_domain, indicator_code,
                    antibiotic_code, country_name, who_region_code, who_region_name,
                    specimen_type, n_tested, n_resistant, resistance_pct, wilson_ci95_low_pct,
                    wilson_ci95_high_pct, annualized_yoy_delta_pp, rolling_3yr_weighted_pct,
                    regional_percentile_rank, has_isolate_denominator, denominator_source,
                    denominator_status, bppl_priority_tier, aware_category, who_publication_date
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
            )
            for r in gasp_rows:
                session.execute(
                    ps_gasp,
                    (
                        r["pathogen"], r["antibiotic"], int(r["year"]), r["country_code"],
                        r["source_domain"], r["indicator_code"], r["antibiotic_code"],
                        r["country_name"], r["who_region_code"], r["who_region_name"],
                        r["specimen_type"], int(r["n_tested"]), int(r["n_resistant"]),
                        float(r["resistance_pct"]), float(r["wilson_ci95_low_pct"]),
                        float(r["wilson_ci95_high_pct"]), _opt_float(r.get("annualized_yoy_delta_pp")),
                        _opt_float(r.get("rolling_3yr_weighted_pct")), _opt_float(r.get("regional_percentile_rank")),
                        True, r["denominator_source"], r["denominator_status"],
                        r["bppl_priority_tier"], r["aware_category"], r["who_publication_date"],
                    ),
                )

            ps_alert = session.prepare(
                """
                INSERT INTO early_warning_alerts_by_severity (
                    severity, source_domain, amr_risk_index, alert_id, indicator_code,
                    country_code, country_name, who_region_code, who_region_name,
                    specimen_type, pathogen, antibiotic, latest_year, history_years,
                    latest_resistance_pct, historical_mean_pct, historical_std_pct,
                    trend_slope_pp_per_yr, anomaly_z_score, subscore_burden_b,
                    subscore_trend_t, subscore_anomaly_a, subscore_criticality_c,
                    confidence_tier, has_isolate_denominator, n_tested_latest,
                    denominator_status, bppl_priority_tier, aware_category,
                    trigger_summary, who_publication_date, detected_at_utc
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
            )
            for r in alert_rows:
                session.execute(
                    ps_alert,
                    (
                        r["severity"], r["source_domain"], float(r["amr_risk_index"]), r["alert_id"],
                        r["indicator_code"], r["country_code"], r["country_name"],
                        r["who_region_code"], r["who_region_name"], r["specimen_type"],
                        r["pathogen"], r["antibiotic"], int(r["latest_year"]), int(r["history_years"]),
                        float(r["latest_resistance_pct"]), _opt_float(r.get("historical_mean_pct")),
                        _opt_float(r.get("historical_std_pct")), _opt_float(r.get("trend_slope_pp_per_yr")),
                        _opt_float(r.get("anomaly_z_score")), float(r["subscore_burden_b"]),
                        float(r["subscore_trend_t"]), float(r["subscore_anomaly_a"]),
                        float(r["subscore_criticality_c"]), r["confidence_tier"],
                        bool(r["has_isolate_denominator"]), _opt_int(r.get("n_tested_latest")),
                        r["denominator_status"], r["bppl_priority_tier"], r["aware_category"],
                        r["trigger_summary"], r["who_publication_date"], r["detected_at_utc"],
                    ),
                )

            session.execute(
                """
                INSERT INTO pipeline_job_metrics (
                    pipeline_stage, run_timestamp, run_id, execution_mode,
                    records_processed, duration_ms, status, details_json
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    "dual_sink_cassandra_export",
                    utc_now_iso(),
                    run_id,
                    "CASSANDRA_LIVE",
                    len(sdg_rows) + len(gasp_rows) + len(glass_rows) + len(alert_rows),
                    round((time.perf_counter() - t0) * 1000, 2),
                    "SUCCESS",
                    json.dumps(
                        {
                            "gho_indicator_timeseries": len(sdg_rows),
                            "gasp_surveillance_timeseries": len(gasp_rows),
                            "glass_lab_timeseries": len(glass_rows),
                            "early_warning_alerts_by_severity": len(alert_rows),
                        }
                    ),
                ),
            )
            live_written = True
        finally:
            cluster.shutdown()

    return {
        "mode": init_res["mode"],
        "live_cluster_written": live_written,
        "local_mirror_db": CASSANDRA_MIRROR_DB.relative_to(PROJECT_ROOT).as_posix(),
        "tables_written": {
            "gho_indicator_timeseries": len(sdg_rows),
            "gasp_surveillance_timeseries": len(gasp_rows),
            "glass_lab_timeseries": len(glass_rows),
            "early_warning_alerts_by_severity": len(alert_rows),
            "pipeline_job_metrics": 1,
        },
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def persist_to_mongodb(
    country_profiles: list[dict[str, Any]],
    alert_rows: list[dict[str, Any]],
    run_id: str,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    seed_res = seed_catalogs()

    triage_docs = [
        {
            **r,
            "triage_status": "OPEN",
            "analyst_notes": [],
            "updated_at_utc": utc_now_iso(),
        }
        for r in alert_rows
    ]

    run_doc = {
        "run_id": run_id,
        "started_at_utc": utc_now_iso(),
        "mongodb_mode": seed_res["mode"],
        "collections_updated": {
            **seed_res["seeded_counts"],
            "country_surveillance_profiles": len(country_profiles),
            "alert_investigations": len(triage_docs),
        },
        "status": "SUCCESS",
    }

    # Always write local JSON document mirror
    MONGO_MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    (MONGO_MIRROR_DIR / "country_surveillance_profiles.json").write_text(
        json.dumps(country_profiles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (MONGO_MIRROR_DIR / "alert_investigations.json").write_text(
        json.dumps(triage_docs, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    runs_path = MONGO_MIRROR_DIR / "pipeline_runs.json"
    existing_runs = json.loads(runs_path.read_text(encoding="utf-8")) if runs_path.exists() else []
    existing_runs.append(run_doc)
    runs_path.write_text(json.dumps(existing_runs[-50:], indent=2, ensure_ascii=False), encoding="utf-8")

    live_written = False
    if seed_res["mode"] == "MONGODB_LIVE":
        from pymongo import MongoClient, UpdateOne

        mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        db_name = os.getenv("MONGO_DB_NAME", "amr_intel")
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=2500)
        try:
            db = client[db_name]
            if country_profiles:
                db["country_surveillance_profiles"].bulk_write(
                    [
                        UpdateOne({"country_code": d["country_code"]}, {"$set": d}, upsert=True)
                        for d in country_profiles
                    ]
                )
            if triage_docs:
                db["alert_investigations"].bulk_write(
                    [
                        UpdateOne(
                            {"alert_id": d["alert_id"]},
                            {"$set": d, "$setOnInsert": {"created_at_utc": utc_now_iso()}},
                            upsert=True,
                        )
                        for d in triage_docs
                    ]
                )
            db["pipeline_runs"].insert_one(run_doc)
            live_written = True
        finally:
            client.close()

    return {
        "mode": seed_res["mode"],
        "live_cluster_written": live_written,
        "local_mirror_dir": MONGO_MIRROR_DIR.relative_to(PROJECT_ROOT).as_posix(),
        "collections_written": {
            **seed_res["seeded_counts"],
            "country_surveillance_profiles": len(country_profiles),
            "alert_investigations": len(triage_docs),
            "pipeline_runs": 1,
        },
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def export_dual_sink(run_id: str | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    run_id = run_id or f"run-{uuid.uuid4().hex[:10]}"

    curated_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/parquet")
    analytics_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/analytics/parquet")

    sdg_df = pd.read_parquet(analytics_dir / "window_trends_gho_sdg3d2.parquet")
    gasp_df = pd.read_parquet(analytics_dir / "window_trends_gasp_paired.parquet")
    glass_df = pd.read_parquet(curated_dir / "who_glass_lab.parquet")
    signals_df = pd.read_parquet(analytics_dir / "early_warning_signals.parquet")
    alerts_df = pd.read_parquet(analytics_dir / "early_warning_alerts.parquet")

    sdg_rows = _df_to_clean_records(sdg_df)
    gasp_rows = _df_to_clean_records(gasp_df)
    glass_rows = _df_to_clean_records(glass_df)
    alert_rows = _df_to_clean_records(alerts_df)

    country_profiles = build_country_profiles(sdg_df, gasp_df, glass_df, signals_df)

    cass_metrics = persist_to_cassandra(sdg_rows, gasp_rows, glass_rows, alert_rows, run_id)
    mongo_metrics = persist_to_mongodb(country_profiles, alert_rows, run_id)

    total_ms = round((time.perf_counter() - t0) * 1000, 2)
    metrics = {
        "stage": "dual_sink_database_export",
        "run_id": run_id,
        "executed_at_utc": utc_now_iso(),
        "cassandra": cass_metrics,
        "mongodb": mongo_metrics,
        "total_duration_ms": total_ms,
    }
    write_metrics_artifact("06_dual_sink_export", metrics)
    return metrics


def main() -> int:
    m = export_dual_sink()
    c = m["cassandra"]
    mg = m["mongodb"]
    print(
        f"[Dual-Sink Export] run_id={m['run_id']} | "
        f"Cassandra ({c['mode']}): {sum(c['tables_written'].values())} rows | "
        f"MongoDB ({mg['mode']}): {sum(mg['collections_written'].values())} docs "
        f"({mg['collections_written']['country_surveillance_profiles']} countries) | "
        f"duration={m['total_duration_ms']} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
