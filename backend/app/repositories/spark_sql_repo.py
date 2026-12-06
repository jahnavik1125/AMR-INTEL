"""
AMR-INTEL — Spark SQL & Parquet Analytics Repository (Phase 3)

Reads verified Phase 2 analytical Parquet datasets and MapReduce rollups, and
executes curated parameterized ANSI/Spark SQL views for the interactive explorer.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

import pandas as pd

from backend.app.core.config import PROJECT_ROOT, Settings, get_settings

CURATED_VIEWS: dict[str, dict[str, Any]] = {
    "gho_sdg3d2_window_trends": {
        "title": "WHO GHO SDG 3.d.2 Windowed Trends (MRSA & E. coli 3GCR)",
        "source_domain": "WHO_GHO_INDICATOR",
        "description": "Country-level bloodstream infection trajectories with LAG YoY delta, 3-year rolling average, and regional percentile ranks.",
        "parquet": "window_trends_gho_sdg3d2.parquet",
        "sql_file": "bigdata/spark/sql/gho_sdg3d2_window_trends.sql",
        "supported_filters": ["indicator_code", "who_region_code", "country_code", "year_from", "year_to"],
    },
    "gasp_paired_window_trends": {
        "title": "WHO-GASP N. gonorrhoeae Denominator-Weighted Trends",
        "source_domain": "WHO_GHO_GASP_PAIRED",
        "description": "Isolate-weighted 3-year moving resistance with Wilson 95% CIs and CLSI M39 reliability tiers.",
        "parquet": "window_trends_gasp_paired.parquet",
        "sql_file": "bigdata/spark/sql/gasp_paired_window_trends.sql",
        "supported_filters": ["antibiotic", "who_region_code", "country_code", "year_from", "year_to"],
    },
    "regional_benchmarks_gasp": {
        "title": "Regional Denominator-Weighted Benchmarks (WHO-GASP)",
        "source_domain": "WHO_GHO_GASP_PAIRED",
        "description": "WHO Region x Year x Antibiotic pooled resistance (100 * SUM(r)/SUM(n)) and reporting country coverage.",
        "parquet": "regional_benchmarks_gasp.parquet",
        "sql_file": "bigdata/spark/sql/regional_benchmarks.sql",
        "supported_filters": ["antibiotic", "who_region_code", "year_from", "year_to"],
    },
    "early_warning_signals": {
        "title": "Composite AMR Risk Index & Statistical Anomaly Signals",
        "source_domain": "MULTI_STRATIFIED",
        "description": "Full mathematical decomposition (B_s, T_s, A_s, C_s, OLS slope, historical Z-score) strictly per homogeneous stratum.",
        "parquet": "early_warning_signals.parquet",
        "sql_file": None,
        "supported_filters": ["indicator_code", "antibiotic", "who_region_code", "country_code"],
    },
}


class SparkSqlRepository:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def analytics_parquet_dir(self) -> Path:
        return self.settings.local_hdfs_mirror / "amr_intel" / "analytics" / "parquet"

    @property
    def mapreduce_output_dir(self) -> Path:
        return self.settings.local_hdfs_mirror / "amr_intel" / "mapreduce" / "output"

    def _read_parquet_clean(self, filename: str) -> pd.DataFrame:
        path = self.analytics_parquet_dir / filename
        if not path.exists():
            return pd.DataFrame()
        df = pd.read_parquet(path)
        for col in df.columns:
            if df[col].dtype == "object" and df[col].dropna().map(lambda x: isinstance(x, Decimal)).any():
                df[col] = df[col].map(lambda x: float(x) if isinstance(x, Decimal) else x)
        return df

    async def read_early_warning_signals(self) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            df = self._read_parquet_clean("early_warning_signals.parquet")
            if df.empty:
                return []
            return [
                {k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)) for k, v in r.items()}
                for r in df.to_dict(orient="records")
            ]

        return await asyncio.to_thread(_load)

    async def read_regional_benchmarks(self) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            df = self._read_parquet_clean("regional_benchmarks_gasp.parquet")
            if df.empty:
                return []
            return [
                {k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)) for k, v in r.items()}
                for r in df.to_dict(orient="records")
            ]

        return await asyncio.to_thread(_load)

    async def read_mapreduce_rates(self) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            p = self.mapreduce_output_dir / "resistance_rates.jsonl"
            if not p.exists():
                return []
            return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]

        return await asyncio.to_thread(_load)

    async def read_mapreduce_hotspots(self) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            p = self.mapreduce_output_dir / "mdr_hotspots.jsonl"
            if not p.exists():
                return []
            return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]

        return await asyncio.to_thread(_load)

    def list_views(self) -> list[dict[str, Any]]:
        return [{"view_id": vid, **meta} for vid, meta in CURATED_VIEWS.items()]

    async def execute_curated_view(
        self,
        view_id: str,
        who_region_code: str | None = None,
        country_code: str | None = None,
        indicator_code: str | None = None,
        antibiotic: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        if view_id not in CURATED_VIEWS:
            raise ValueError(f"Unsupported view_id '{view_id}'. Allowed: {sorted(CURATED_VIEWS.keys())}")

        meta = CURATED_VIEWS[view_id]

        def _run() -> dict[str, Any]:
            t0 = time.perf_counter()
            df = self._read_parquet_clean(meta["parquet"])
            if df.empty:
                return {
                    "view_id": view_id,
                    "engine_mode": "LOCAL_PARQUET_SQLITE_SQL",
                    "execution_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "total_matching_rows": 0,
                    "returned_rows": 0,
                    "columns": [],
                    "rows": [],
                    "sql_preview": f"SELECT * FROM {view_id} LIMIT {limit}",
                }

            conn = sqlite3.connect(":memory:")
            try:
                df.to_sql(view_id, conn, index=False, if_exists="replace")
                cols_available = set(df.columns.tolist())
                clauses: list[str] = ["1=1"]
                params: list[Any] = []

                if who_region_code and "who_region_code" in cols_available:
                    clauses.append("who_region_code = ?")
                    params.append(who_region_code.upper())
                if country_code and "country_code" in cols_available:
                    clauses.append("country_code = ?")
                    params.append(country_code.upper())
                if indicator_code and "indicator_code" in cols_available:
                    clauses.append("indicator_code = ?")
                    params.append(indicator_code.upper())
                if antibiotic and "antibiotic" in cols_available:
                    clauses.append("LOWER(antibiotic) = LOWER(?)")
                    params.append(antibiotic)
                year_col = "year" if "year" in cols_available else ("latest_year" if "latest_year" in cols_available else None)
                if year_col:
                    if year_from is not None:
                        clauses.append(f"{year_col} >= ?")
                        params.append(year_from)
                    if year_to is not None:
                        clauses.append(f"{year_col} <= ?")
                        params.append(year_to)

                where_sql = " AND ".join(clauses)
                total_matching = conn.execute(
                    f"SELECT COUNT(*) FROM {view_id} WHERE {where_sql}", tuple(params)
                ).fetchone()[0]

                order_clause = (
                    "ORDER BY amr_risk_index DESC"
                    if "amr_risk_index" in cols_available
                    else (f"ORDER BY {year_col} DESC" if year_col else "")
                )
                query_sql = f"SELECT * FROM {view_id} WHERE {where_sql} {order_clause} LIMIT ?"
                cur = conn.execute(query_sql, tuple(params + [limit]))
                col_names = [desc[0] for desc in cur.description]
                rows = [dict(zip(col_names, row)) for row in cur.fetchall()]
            finally:
                conn.close()

            sql_preview = (
                (PROJECT_ROOT / meta["sql_file"]).read_text(encoding="utf-8")
                if meta.get("sql_file") and (PROJECT_ROOT / meta["sql_file"]).exists()
                else query_sql
            )
            return {
                "view_id": view_id,
                "engine_mode": f"PARQUET_SQLITE_ANSI_SQL ({sqlite3.sqlite_version})",
                "execution_ms": round((time.perf_counter() - t0) * 1000, 2),
                "total_matching_rows": int(total_matching),
                "returned_rows": len(rows),
                "columns": col_names,
                "rows": rows,
                "sql_preview": sql_preview,
            }

        return await asyncio.to_thread(_run)
