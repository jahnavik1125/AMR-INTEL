"""
AMR-INTEL — Apache Cassandra Schema Initializer (Phase 2, Step 6)

Applies database/cassandra/init_schema.cql to a live Apache Cassandra cluster when
cassandra-driver is installed and Cassandra is reachable. Falls back cleanly to a
schema-mirrored local SQLite time-series store (.local_data/local_stores/cassandra_mirror.db)
when Cassandra is not running, reporting the real mode honestly.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import LOCAL_STORES_DIR, utc_now_iso

CQL_SCHEMA_PATH = Path(__file__).resolve().parent / "init_schema.cql"
CASSANDRA_MIRROR_DB = LOCAL_STORES_DIR / "cassandra_mirror.db"

SQLITE_MIRROR_DDL = """
CREATE TABLE IF NOT EXISTS gho_indicator_timeseries (
    indicator_code TEXT NOT NULL,
    year INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    source_domain TEXT NOT NULL,
    indicator_name TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    specimen_type TEXT,
    pathogen TEXT,
    antibiotic TEXT,
    resistance_pct REAL,
    prev_year INTEGER,
    prev_resistance_pct REAL,
    annualized_yoy_delta_pp REAL,
    rolling_3yr_avg_pct REAL,
    regional_percentile_rank REAL,
    has_isolate_denominator INTEGER NOT NULL,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    who_publication_date TEXT,
    PRIMARY KEY (indicator_code, year, country_code)
);

CREATE TABLE IF NOT EXISTS gasp_surveillance_timeseries (
    pathogen TEXT NOT NULL,
    antibiotic TEXT NOT NULL,
    year INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    source_domain TEXT NOT NULL,
    indicator_code TEXT,
    antibiotic_code TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    specimen_type TEXT,
    n_tested INTEGER,
    n_resistant INTEGER,
    resistance_pct REAL,
    wilson_ci95_low_pct REAL,
    wilson_ci95_high_pct REAL,
    annualized_yoy_delta_pp REAL,
    rolling_3yr_weighted_pct REAL,
    regional_percentile_rank REAL,
    has_isolate_denominator INTEGER NOT NULL,
    denominator_source TEXT,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    who_publication_date TEXT,
    PRIMARY KEY (pathogen, antibiotic, year, country_code)
);

CREATE TABLE IF NOT EXISTS glass_lab_timeseries (
    specimen_type TEXT NOT NULL,
    pathogen TEXT NOT NULL,
    antibiotic TEXT NOT NULL,
    year INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    source_domain TEXT NOT NULL,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    n_tested INTEGER,
    n_resistant INTEGER,
    resistance_pct REAL,
    wilson_ci95_low_pct REAL,
    wilson_ci95_high_pct REAL,
    has_isolate_denominator INTEGER NOT NULL,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    who_publication_date TEXT,
    source_dataset_name TEXT,
    PRIMARY KEY (specimen_type, pathogen, antibiotic, year, country_code)
);

CREATE TABLE IF NOT EXISTS early_warning_alerts_by_severity (
    severity TEXT NOT NULL,
    source_domain TEXT NOT NULL,
    amr_risk_index REAL NOT NULL,
    alert_id TEXT NOT NULL,
    indicator_code TEXT,
    country_code TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    specimen_type TEXT,
    pathogen TEXT,
    antibiotic TEXT,
    latest_year INTEGER,
    history_years INTEGER,
    latest_resistance_pct REAL,
    historical_mean_pct REAL,
    historical_std_pct REAL,
    trend_slope_pp_per_yr REAL,
    anomaly_z_score REAL,
    subscore_burden_b REAL,
    subscore_trend_t REAL,
    subscore_anomaly_a REAL,
    subscore_criticality_c REAL,
    confidence_tier TEXT,
    has_isolate_denominator INTEGER,
    n_tested_latest INTEGER,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    trigger_summary TEXT,
    who_publication_date TEXT,
    detected_at_utc TEXT,
    PRIMARY KEY (severity, source_domain, alert_id)
);

CREATE TABLE IF NOT EXISTS pipeline_job_metrics (
    pipeline_stage TEXT NOT NULL,
    run_timestamp TEXT NOT NULL,
    run_id TEXT NOT NULL,
    execution_mode TEXT,
    records_processed INTEGER,
    duration_ms REAL,
    status TEXT,
    details_json TEXT,
    PRIMARY KEY (pipeline_stage, run_timestamp, run_id)
);
"""


def parse_cql_statements(cql_text: str) -> list[str]:
    cleaned_lines = [ln for ln in cql_text.splitlines() if not ln.strip().startswith("--")]
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


def init_local_cassandra_mirror() -> Path:
    CASSANDRA_MIRROR_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(CASSANDRA_MIRROR_DB)
    try:
        conn.executescript(SQLITE_MIRROR_DDL)
        conn.commit()
    finally:
        conn.close()
    return CASSANDRA_MIRROR_DB


def init_cassandra() -> dict[str, Any]:
    t0 = time.perf_counter()
    cql_text = CQL_SCHEMA_PATH.read_text(encoding="utf-8")
    statements = parse_cql_statements(cql_text)
    mirror_path = init_local_cassandra_mirror()

    hosts = [h.strip() for h in os.getenv("CASSANDRA_HOSTS", "127.0.0.1").split(",") if h.strip()]
    port = int(os.getenv("CASSANDRA_PORT", "9042"))

    live_status = "LOCAL_FALLBACK"
    detail = ""
    try:
        from cassandra.cluster import Cluster

        cluster = Cluster(contact_points=hosts, port=port, connect_timeout=3)
        session = cluster.connect()
        try:
            for stmt in statements:
                session.execute(stmt)
        finally:
            cluster.shutdown()
        live_status = "CASSANDRA_LIVE"
        detail = f"Applied {len(statements)} CQL statements to {hosts}:{port}"
    except ImportError:
        detail = "cassandra-driver not installed locally; initialized local SQLite mirror matching CQL schema"
    except Exception as exc:
        detail = f"Cassandra unreachable at {hosts}:{port} ({type(exc).__name__}); using local SQLite mirror"

    return {
        "store": "cassandra",
        "mode": live_status,
        "detail": detail,
        "cql_statements_parsed": len(statements),
        "tables": [
            "gho_indicator_timeseries",
            "gasp_surveillance_timeseries",
            "glass_lab_timeseries",
            "early_warning_alerts_by_severity",
            "pipeline_job_metrics",
        ],
        "local_mirror_path": mirror_path.relative_to(PROJECT_ROOT).as_posix(),
        "initialized_at_utc": utc_now_iso(),
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def main() -> int:
    res = init_cassandra()
    print(
        f"[Cassandra Init] mode={res['mode']} | tables={len(res['tables'])} | "
        f"cql_stmts={res['cql_statements_parsed']} | {res['detail']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
