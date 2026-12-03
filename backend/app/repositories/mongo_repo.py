"""
AMR-INTEL — Async MongoDB Document Repository (Phase 3)

Serves pathogen/antibiotic reference catalogs, nested country surveillance profiles,
alert investigation/triage workflow state, dataset provenance, pipeline runs, and
cached Gemini AI briefings.

Uses async motor against live MongoDB when connected, or falls back transparently
to the Phase 2 local JSON mirror (.local_data/local_stores/mongodb_mirror/).
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.core.database import DatabaseManager, get_db_manager


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class MongoRepository:
    def __init__(self, db: DatabaseManager | None = None) -> None:
        self.db = db or get_db_manager()
        self._write_lock = asyncio.Lock()

    @property
    def mirror_dir(self) -> Path:
        return self.db.settings.local_stores_dir / "mongodb_mirror"

    def _read_local_col(self, collection: str) -> list[dict[str, Any]]:
        path = self.mirror_dir / f"{collection}.json"
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _write_local_col(self, collection: str, docs: list[dict[str, Any]]) -> None:
        self.mirror_dir.mkdir(parents=True, exist_ok=True)
        path = self.mirror_dir / f"{collection}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(docs, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    async def list_collection(
        self, collection: str, query: dict[str, Any] | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        if self.db.mongo_live and self.db.mongo_db is not None:
            cursor = self.db.mongo_db[collection].find(query or {}, {"_id": 0}).limit(limit)
            return await cursor.to_list(length=limit)

        docs = await asyncio.to_thread(self._read_local_col, collection)
        if not query:
            return docs[:limit]
        matched = [
            d for d in docs if all(d.get(k) == v for k, v in query.items() if v is not None)
        ]
        return matched[:limit]

    async def get_pathogen_catalog(self) -> list[dict[str, Any]]:
        return await self.list_collection("pathogen_catalog", limit=200)

    async def get_aware_catalog(self) -> list[dict[str, Any]]:
        return await self.list_collection("antibiotic_aware_catalog", limit=500)

    async def get_country_profiles(
        self, who_region_code: str | None = None
    ) -> list[dict[str, Any]]:
        q = {"who_region_code": who_region_code.upper()} if who_region_code else None
        docs = await self.list_collection("country_surveillance_profiles", query=q, limit=500)
        return sorted(docs, key=lambda d: d.get("max_amr_risk_index", 0), reverse=True)

    async def get_country_profile(self, country_code: str) -> dict[str, Any] | None:
        docs = await self.list_collection(
            "country_surveillance_profiles", query={"country_code": country_code.upper()}, limit=1
        )
        return docs[0] if docs else None

    async def get_dataset_provenance(self) -> list[dict[str, Any]]:
        return await self.list_collection("dataset_provenance", limit=100)

    async def get_pipeline_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        docs = await self.list_collection("pipeline_runs", limit=200)
        return sorted(docs, key=lambda d: d.get("started_at_utc", ""), reverse=True)[:limit]

    # ------------------------------------------------------------------
    # Early Warning Alert Investigations & Triage Persistence
    # ------------------------------------------------------------------
    async def list_alert_investigations(self) -> list[dict[str, Any]]:
        docs = await self.list_collection("alert_investigations", limit=2000)
        return sorted(docs, key=lambda d: d.get("amr_risk_index", 0), reverse=True)

    async def get_alert_investigation(self, alert_id: str) -> dict[str, Any] | None:
        docs = await self.list_collection(
            "alert_investigations", query={"alert_id": alert_id}, limit=1
        )
        return docs[0] if docs else None

    async def update_alert_status(
        self,
        alert_id: str,
        triage_status: str,
        actor: str,
        note: str | None = None,
    ) -> dict[str, Any] | None:
        now = _utc_now_iso()
        note_entry = {
            "timestamp_utc": now,
            "actor": actor,
            "note": note or f"Status updated to {triage_status}",
            "status_change": triage_status,
        }

        if self.db.mongo_live and self.db.mongo_db is not None:
            col = self.db.mongo_db["alert_investigations"]
            res = await col.find_one_and_update(
                {"alert_id": alert_id},
                {
                    "$set": {"triage_status": triage_status, "updated_at_utc": now},
                    "$push": {"analyst_notes": note_entry},
                },
                projection={"_id": 0},
                return_document=True,
            )
            return res

        async with self._write_lock:
            docs = await asyncio.to_thread(self._read_local_col, "alert_investigations")
            updated_doc: dict[str, Any] | None = None
            for d in docs:
                if d.get("alert_id") == alert_id:
                    d["triage_status"] = triage_status
                    d["updated_at_utc"] = now
                    notes = d.get("analyst_notes")
                    if not isinstance(notes, list):
                        notes = []
                    notes.append(note_entry)
                    d["analyst_notes"] = notes
                    updated_doc = d
                    break
            if updated_doc is not None:
                await asyncio.to_thread(self._write_local_col, "alert_investigations", docs)
            return updated_doc

    # ------------------------------------------------------------------
    # Gemini AI Briefings Cache Persistence
    # ------------------------------------------------------------------
    async def get_cached_ai_briefing(self, cache_key: str) -> dict[str, Any] | None:
        docs = await self.list_collection(
            "ai_briefings", query={"cache_key": cache_key}, limit=1
        )
        return docs[0] if docs else None

    async def save_ai_briefing(self, doc: dict[str, Any]) -> None:
        if self.db.mongo_live and self.db.mongo_db is not None:
            await self.db.mongo_db["ai_briefings"].update_one(
                {"cache_key": doc["cache_key"]}, {"$set": doc}, upsert=True
            )
            return

        async with self._write_lock:
            docs = await asyncio.to_thread(self._read_local_col, "ai_briefings")
            docs = [d for d in docs if d.get("cache_key") != doc["cache_key"]]
            docs.append(doc)
            # Retain most recent 200 cached briefings locally
            await asyncio.to_thread(self._write_local_col, "ai_briefings", docs[-200:])

    async def list_ai_briefings(self, limit: int = 25) -> list[dict[str, Any]]:
        docs = await self.list_collection("ai_briefings", limit=200)
        return sorted(docs, key=lambda d: d.get("generated_at_utc", ""), reverse=True)[:limit]
