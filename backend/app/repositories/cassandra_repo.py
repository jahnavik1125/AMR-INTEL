"""
AMR-INTEL — Async Cassandra Time-Series Repository (Phase 3)

Queries wide-column surveillance tables from live Apache Cassandra when connected,
or falls back transparently to the Phase 2 schema-mirrored SQLite store
(.local_data/local_stores/cassandra_mirror.db) while keeping all three domains
strictly isolated.
"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from backend.app.core.database import DatabaseManager, get_db_manager


class CassandraRepository:
    def __init__(self, db: DatabaseManager | None = None) -> None:
        self.db = db or get_db_manager()

    @property
    def mirror_db_path(self):
        return self.db.settings.local_stores_dir / "cassandra_mirror.db"

    def _sqlite_query(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if not self.mirror_db_path.exists():
            return []
        conn = sqlite3.connect(self.mirror_db_path)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
            for r in rows:
                if "has_isolate_denominator" in r:
                    r["has_isolate_denominator"] = bool(r["has_isolate_denominator"])
            return rows
        finally:
            conn.close()

    def _cql_query(self, cql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        rows = self.db.cassandra_session.execute(cql, params)
        return [dict(r._asdict()) for r in rows]

    async def get_gho_timeseries(
        self,
        indicator_code: str,
        country_code: str | None = None,
        who_region_code: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch WHO GHO SDG 3.d.2 time-series strictly for a single indicator_code."""
        if self.db.cassandra_live and self.db.cassandra_session is not None:
            rows = await asyncio.to_thread(
                self._cql_query,
                "SELECT * FROM gho_indicator_timeseries WHERE indicator_code = %s",
                (indicator_code,),
            )
        else:
            clauses = ["indicator_code = ?"]
            params: list[Any] = [indicator_code]
            if country_code:
                clauses.append("country_code = ?")
                params.append(country_code.upper())
            if who_region_code:
                clauses.append("who_region_code = ?")
                params.append(who_region_code.upper())
            if year_from is not None:
                clauses.append("year >= ?")
                params.append(year_from)
            if year_to is not None:
                clauses.append("year <= ?")
                params.append(year_to)
            sql = (
                f"SELECT * FROM gho_indicator_timeseries WHERE {' AND '.join(clauses)} "
                "ORDER BY year ASC, country_code ASC"
            )
            return await asyncio.to_thread(self._sqlite_query, sql, tuple(params))

        # Apply optional in-memory filters for live Cassandra partition reads
        out = []
        for r in rows:
            if country_code and r["country_code"] != country_code.upper():
                continue
            if who_region_code and r["who_region_code"] != who_region_code.upper():
                continue
            if year_from is not None and r["year"] < year_from:
                continue
            if year_to is not None and r["year"] > year_to:
                continue
            out.append(r)
        return sorted(out, key=lambda x: (x["year"], x["country_code"]))

    async def get_gasp_timeseries(
        self,
        antibiotic: str,
        pathogen: str = "Neisseria gonorrhoeae",
        country_code: str | None = None,
        who_region_code: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch WHO-GASP paired isolate time-series strictly for one (pathogen, antibiotic)."""
        if self.db.cassandra_live and self.db.cassandra_session is not None:
            rows = await asyncio.to_thread(
                self._cql_query,
                "SELECT * FROM gasp_surveillance_timeseries WHERE pathogen = %s AND antibiotic = %s",
                (pathogen, antibiotic),
            )
        else:
            clauses = ["pathogen = ?", "LOWER(antibiotic) = LOWER(?)"]
            params: list[Any] = [pathogen, antibiotic]
            if country_code:
                clauses.append("country_code = ?")
                params.append(country_code.upper())
            if who_region_code:
                clauses.append("who_region_code = ?")
                params.append(who_region_code.upper())
            if year_from is not None:
                clauses.append("year >= ?")
                params.append(year_from)
            if year_to is not None:
                clauses.append("year <= ?")
                params.append(year_to)
            sql = (
                f"SELECT * FROM gasp_surveillance_timeseries WHERE {' AND '.join(clauses)} "
                "ORDER BY year ASC, country_code ASC"
            )
            return await asyncio.to_thread(self._sqlite_query, sql, tuple(params))

        out = []
        for r in rows:
            if country_code and r["country_code"] != country_code.upper():
                continue
            if who_region_code and r["who_region_code"] != who_region_code.upper():
                continue
            if year_from is not None and r["year"] < year_from:
                continue
            if year_to is not None and r["year"] > year_to:
                continue
            out.append(r)
        return sorted(out, key=lambda x: (x["year"], x["country_code"]))

    async def get_glass_lab_timeseries(
        self,
        specimen_type: str | None = None,
        pathogen: str | None = None,
        antibiotic: str | None = None,
        country_code: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch verified official WHO GLASS laboratory isolate time-series (0 rows if none imported)."""
        if self.db.cassandra_live and self.db.cassandra_session is not None:
            rows = await asyncio.to_thread(self._cql_query, "SELECT * FROM glass_lab_timeseries")
            return [
                r
                for r in rows
                if (not specimen_type or r["specimen_type"] == specimen_type)
                and (not pathogen or r["pathogen"] == pathogen)
                and (not antibiotic or r["antibiotic"] == antibiotic)
                and (not country_code or r["country_code"] == country_code.upper())
            ]

        clauses: list[str] = ["1=1"]
        params: list[Any] = []
        if specimen_type:
            clauses.append("specimen_type = ?")
            params.append(specimen_type)
        if pathogen:
            clauses.append("pathogen = ?")
            params.append(pathogen)
        if antibiotic:
            clauses.append("antibiotic = ?")
            params.append(antibiotic)
        if country_code:
            clauses.append("country_code = ?")
            params.append(country_code.upper())
        sql = f"SELECT * FROM glass_lab_timeseries WHERE {' AND '.join(clauses)} ORDER BY year ASC"
        return await asyncio.to_thread(self._sqlite_query, sql, tuple(params))

    async def get_all_gasp_rows(self) -> list[dict[str, Any]]:
        if self.db.cassandra_live and self.db.cassandra_session is not None:
            return await asyncio.to_thread(
                self._cql_query, "SELECT * FROM gasp_surveillance_timeseries"
            )
        return await asyncio.to_thread(
            self._sqlite_query,
            "SELECT * FROM gasp_surveillance_timeseries ORDER BY antibiotic ASC, year ASC, country_code ASC",
        )

    async def get_all_gho_rows(self) -> list[dict[str, Any]]:
        if self.db.cassandra_live and self.db.cassandra_session is not None:
            return await asyncio.to_thread(
                self._cql_query, "SELECT * FROM gho_indicator_timeseries"
            )
        return await asyncio.to_thread(
            self._sqlite_query,
            "SELECT * FROM gho_indicator_timeseries ORDER BY indicator_code ASC, year ASC, country_code ASC",
        )

    async def get_pipeline_job_metrics(self, limit: int = 20) -> list[dict[str, Any]]:
        if self.db.cassandra_live and self.db.cassandra_session is not None:
            rows = await asyncio.to_thread(self._cql_query, "SELECT * FROM pipeline_job_metrics")
            return sorted(rows, key=lambda r: r.get("run_timestamp", ""), reverse=True)[:limit]
        return await asyncio.to_thread(
            self._sqlite_query,
            "SELECT * FROM pipeline_job_metrics ORDER BY run_timestamp DESC LIMIT ?",
            (limit,),
        )
