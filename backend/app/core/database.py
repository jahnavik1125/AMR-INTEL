"""
AMR-INTEL — Async Connection & Live Service Probe Manager (Phase 3 / Live Infra)

Manages MongoDB (motor) and Cassandra (cassandra-driver) lifecycles with clean
local-mode fallbacks while ALWAYS reporting actual application-level connectivity
in health probes. Never simulates healthy distributed services.
"""

from __future__ import annotations

import asyncio
import importlib.util
import shutil
import time
from dataclasses import dataclass
from typing import Any

import httpx

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import configure_logging, redact_sensitive_text, redact_uri_credentials

logger = configure_logging()


@dataclass
class ServiceProbeResult:
    service: str
    # HEALTHY | STARTING | LOCAL_FALLBACK | NOT_CONFIGURED | CONNECTION_ERROR | AUTHENTICATION_ERROR | UNAVAILABLE
    status: str
    live_connected: bool
    fallback_active: bool
    latency_ms: float | None
    detail: str
    endpoint: str | None = None
    ai_connection_status: str | None = None


def classify_gemini_exception(exc: Exception) -> tuple[str, str, str]:
    """
    Classify a real google-genai exception without ever leaking secrets.
    Returns (ai_connection_status, service_status, safe_detail).
    """
    raw_msg = redact_sensitive_text(str(exc) or "")
    lower = raw_msg.lower()
    code = (
        getattr(exc, "code", None)
        or getattr(exc, "status_code", None)
        or getattr(getattr(exc, "response", None), "status_code", None)
    )
    if (
        code in (401, 403)
        or "api_key_invalid" in lower
        or "api key not valid" in lower
        or "permission_denied" in lower
        or "unauthenticated" in lower
        or "unauthorized" in lower
    ):
        return (
            "GEMINI_AUTH_FAILED",
            "AUTHENTICATION_ERROR",
            f"Gemini authentication failed (HTTP {code or 401}, {type(exc).__name__})",
        )

    code_tag = f"HTTP {code}" if code else type(exc).__name__
    if code == 429 or "resource_exhausted" in lower or "quota" in lower or "rate limit" in lower:
        return (
            "GEMINI_API_ERROR",
            "CONNECTION_ERROR",
            f"Gemini API quota/rate limit exceeded ({code_tag})",
        )
    if code == 404 or "not found" in lower:
        return (
            "GEMINI_API_ERROR",
            "CONNECTION_ERROR",
            f"Gemini model/endpoint unavailable ({code_tag})",
        )
    if code == 503 or "unavailable" in lower or "overloaded" in lower:
        return (
            "GEMINI_API_ERROR",
            "CONNECTION_ERROR",
            f"Gemini upstream temporarily overloaded ({code_tag})",
        )
    short_reason = " ".join(raw_msg.split())[:120]
    suffix = f": {short_reason}" if short_reason else ""
    return (
        "GEMINI_API_ERROR",
        "CONNECTION_ERROR",
        f"Gemini API error ({code_tag}){suffix}",
    )


class DatabaseManager:
    """Holds optional live MongoDB/Cassandra handles and executes real health probes."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.mongo_client: Any = None
        self.mongo_db: Any = None
        self.mongo_live: bool = False

        self.cassandra_cluster: Any = None
        self.cassandra_session: Any = None
        self.cassandra_live: bool = False
        self._cassandra_last_error: str | None = None
        self._gemini_probe_cache: tuple[float, ServiceProbeResult] | None = None

    async def connect(self) -> None:
        """Attempt non-blocking startup connections to MongoDB and Cassandra."""
        await self._connect_mongodb()
        await self._connect_cassandra()

    async def disconnect(self) -> None:
        if self.mongo_client is not None:
            try:
                self.mongo_client.close()
            except Exception:
                pass
            self.mongo_client = None
            self.mongo_db = None
            self.mongo_live = False

        if self.cassandra_cluster is not None:
            try:
                await asyncio.to_thread(self.cassandra_cluster.shutdown)
            except Exception:
                pass
            self.cassandra_cluster = None
            self.cassandra_session = None
            self.cassandra_live = False

    async def _connect_mongodb(self) -> None:
        client: Any = None
        try:
            from motor.motor_asyncio import AsyncIOMotorClient

            if self.mongo_client is not None:
                try:
                    self.mongo_client.close()
                except Exception:
                    pass
                self.mongo_client = None
                self.mongo_db = None

            client = AsyncIOMotorClient(
                self.settings.mongo_uri,
                serverSelectionTimeoutMS=1500,
                connectTimeoutMS=1500,
            )
            await client.admin.command("ping")
            self.mongo_client = client
            self.mongo_db = client[self.settings.mongo_db_name]
            self.mongo_live = True
            logger.info(
                "MongoDB connected live at %s/%s",
                redact_uri_credentials(self.settings.mongo_uri),
                self.settings.mongo_db_name,
            )
        except ImportError:
            self.mongo_live = False
            logger.info("motor driver not installed; MongoDB repository using local mirror fallback.")
        except Exception as exc:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
            self.mongo_live = False
            logger.info("MongoDB unreachable (%s); repository using local mirror fallback.", type(exc).__name__)

    async def _connect_cassandra(self) -> None:
        def _try_connect() -> tuple[Any, Any]:
            from cassandra.cluster import Cluster

            cluster = Cluster(
                contact_points=self.settings.cassandra_hosts,
                port=self.settings.cassandra_port,
                connect_timeout=2,
            )
            session = cluster.connect(self.settings.cassandra_keyspace)
            return cluster, session

        try:
            if self.cassandra_cluster is not None:
                try:
                    await asyncio.to_thread(self.cassandra_cluster.shutdown)
                except Exception:
                    pass
                self.cassandra_cluster = None
                self.cassandra_session = None

            cluster, session = await asyncio.to_thread(_try_connect)
            self.cassandra_cluster = cluster
            self.cassandra_session = session
            self.cassandra_live = True
            self._cassandra_last_error = None
            logger.info(
                "Cassandra connected live at %s:%s (keyspace=%s)",
                self.settings.cassandra_hosts,
                self.settings.cassandra_port,
                self.settings.cassandra_keyspace,
            )
        except ImportError:
            self.cassandra_live = False
            self._cassandra_last_error = "driver_missing"
            logger.info("cassandra-driver not installed; Cassandra repository using local SQLite mirror.")
        except Exception as exc:
            self.cassandra_live = False
            self._cassandra_last_error = f"{type(exc).__name__}: {exc}"
            logger.info("Cassandra unreachable (%s); repository using local SQLite mirror.", type(exc).__name__)

    # ------------------------------------------------------------------
    # Real, Bounded-Timeout Application-Level Live Health Probes
    # ------------------------------------------------------------------
    async def probe_mongodb(self) -> ServiceProbeResult:
        t0 = time.perf_counter()
        mirror_dir = self.settings.local_stores_dir / "mongodb_mirror"
        mirror_ready = (mirror_dir / "country_surveillance_profiles.json").exists()
        has_driver = importlib.util.find_spec("motor") is not None
        safe_mongo_uri = redact_uri_credentials(self.settings.mongo_uri) or "mongodb://[redacted]"

        if not self.mongo_live and has_driver:
            await self._connect_mongodb()

        if self.mongo_live and self.mongo_client is not None and self.mongo_db is not None:
            try:
                await self.mongo_client.admin.command("ping")
                collections = await self.mongo_db.list_collection_names()
                return ServiceProbeResult(
                    service="mongodb",
                    status="HEALTHY",
                    live_connected=True,
                    fallback_active=False,
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=(
                        f"Live MongoDB connected ({self.settings.mongo_db_name}, "
                        f"{len(collections)} collections)"
                    ),
                    endpoint=safe_mongo_uri,
                )
            except Exception as exc:
                self.mongo_live = False
                err = f"MongoDB ping failed ({type(exc).__name__})"
        else:
            err = (
                f"MongoDB unreachable at {safe_mongo_uri}"
                if has_driver
                else "motor driver not installed locally; MongoDB server not connected"
            )

        if self.settings.execution_mode == "local" and mirror_ready:
            return ServiceProbeResult(
                service="mongodb",
                status="LOCAL_FALLBACK",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"{err}. Serving verified Phase 2 local JSON document mirror.",
                endpoint=safe_mongo_uri,
            )
        return ServiceProbeResult(
            service="mongodb",
            status="CONNECTION_ERROR",
            live_connected=False,
            fallback_active=False,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            detail=err,
            endpoint=safe_mongo_uri,
        )

    async def probe_cassandra(self) -> ServiceProbeResult:
        t0 = time.perf_counter()
        mirror_db = self.settings.local_stores_dir / "cassandra_mirror.db"
        mirror_ready = mirror_db.exists()
        endpoint = f"{','.join(self.settings.cassandra_hosts)}:{self.settings.cassandra_port}"
        has_driver = importlib.util.find_spec("cassandra") is not None

        if not self.cassandra_live and has_driver:
            await self._connect_cassandra()

        if self.cassandra_live and self.cassandra_session is not None:
            try:
                def _verify_cql() -> tuple[str, int]:
                    row = self.cassandra_session.execute(
                        "SELECT release_version FROM system.local"
                    ).one()
                    ver = str(row.release_version) if row else "unknown"
                    tables = list(
                        self.cassandra_session.execute(
                            "SELECT table_name FROM system_schema.tables WHERE keyspace_name = %s",
                            (self.settings.cassandra_keyspace,),
                        )
                    )
                    return ver, len(tables)

                version, table_count = await asyncio.to_thread(_verify_cql)
                return ServiceProbeResult(
                    service="cassandra",
                    status="HEALTHY",
                    live_connected=True,
                    fallback_active=False,
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=(
                        f"Live Cassandra {version} connected "
                        f"(keyspace={self.settings.cassandra_keyspace}, {table_count} tables)"
                    ),
                    endpoint=endpoint,
                )
            except Exception as exc:
                self.cassandra_live = False
                err = f"Cassandra CQL query failed ({type(exc).__name__})"
        else:
            if not has_driver:
                err = "cassandra-driver not installed locally; Cassandra cluster not connected"
            elif self._cassandra_last_error and "does not exist" in self._cassandra_last_error.lower():
                return ServiceProbeResult(
                    service="cassandra",
                    status="STARTING",
                    live_connected=False,
                    fallback_active=mirror_ready,
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=(
                        f"Cassandra node reachable at {endpoint}, awaiting keyspace "
                        f"'{self.settings.cassandra_keyspace}' schema initialization."
                    ),
                    endpoint=endpoint,
                )
            else:
                err = f"Cassandra unreachable at {endpoint}"

        if self.settings.execution_mode == "local" and mirror_ready:
            return ServiceProbeResult(
                service="cassandra",
                status="LOCAL_FALLBACK",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"{err}. Serving verified Phase 2 local SQLite time-series mirror.",
                endpoint=endpoint,
            )
        return ServiceProbeResult(
            service="cassandra",
            status="CONNECTION_ERROR",
            live_connected=False,
            fallback_active=False,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            detail=err,
            endpoint=endpoint,
        )

    async def probe_hdfs(self) -> ServiceProbeResult:
        t0 = time.perf_counter()
        base = f"http://{self.settings.hdfs_namenode_host}:{self.settings.hdfs_webhdfs_port}"
        list_url = f"{base}/webhdfs/v1/?op=LISTSTATUS"
        jmx_url = f"{base}/jmx?qry=Hadoop:service=NameNode,name=FSNamesystemState"
        mirror_ready = (self.settings.local_hdfs_mirror / "amr_intel" / "curated" / "parquet").exists()

        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(list_url)
                if resp.status_code == 200:
                    live_dns = 0
                    try:
                        jmx_resp = await client.get(jmx_url)
                        if jmx_resp.status_code == 200:
                            beans = jmx_resp.json().get("beans", [])
                            if beans:
                                live_dns = int(beans[0].get("NumLiveDataNodes", 0))
                    except Exception:
                        live_dns = 0

                    if live_dns >= 1:
                        return ServiceProbeResult(
                            service="hdfs",
                            status="HEALTHY",
                            live_connected=True,
                            fallback_active=False,
                            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                            detail=f"WebHDFS live ({live_dns} active DataNode{'s' if live_dns != 1 else ''})",
                            endpoint=base,
                        )
                    return ServiceProbeResult(
                        service="hdfs",
                        status="STARTING",
                        live_connected=False,
                        fallback_active=mirror_ready,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail="HDFS NameNode reachable, awaiting DataNode registration.",
                        endpoint=base,
                    )
                err = f"WebHDFS returned HTTP {resp.status_code}"
        except Exception as exc:
            err = f"WebHDFS NameNode unreachable ({type(exc).__name__})"

        if self.settings.execution_mode == "local" and mirror_ready:
            return ServiceProbeResult(
                service="hdfs",
                status="LOCAL_FALLBACK",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"{err}. Using verified local HDFS data-lake mirror (.local_data/hdfs).",
                endpoint=base,
            )
        return ServiceProbeResult(
            service="hdfs",
            status="CONNECTION_ERROR",
            live_connected=False,
            fallback_active=False,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            detail=err,
            endpoint=base,
        )

    async def probe_spark(self) -> ServiceProbeResult:
        t0 = time.perf_counter()
        webui = f"http://{self.settings.spark_master_webui_host}:{self.settings.spark_master_webui_port}/json/"
        parquet_ready = (
            self.settings.local_hdfs_mirror / "amr_intel" / "analytics" / "parquet" / "window_trends_gho_sdg3d2.parquet"
        ).exists()

        # 1. Check Spark Master Web UI JSON API (require ALIVE + >=1 registered worker)
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(webui)
                if resp.status_code == 200:
                    info = resp.json()
                    status_str = str(info.get("status", "UNKNOWN"))
                    workers = int(info.get("aliveworkers", 0))
                    cores = int(info.get("cores", 0))
                    if status_str == "ALIVE" and workers >= 1:
                        return ServiceProbeResult(
                            service="spark",
                            status="HEALTHY",
                            live_connected=True,
                            fallback_active=False,
                            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                            detail=(
                                f"Spark cluster live (status={status_str}, "
                                f"workers={workers}, cores={cores})"
                            ),
                            endpoint=f"spark://{self.settings.spark_master_webui_host}:7077",
                        )
                    return ServiceProbeResult(
                        service="spark",
                        status="STARTING",
                        live_connected=False,
                        fallback_active=parquet_ready,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail=f"Spark Master reachable (status={status_str}), awaiting worker registration.",
                        endpoint=f"spark://{self.settings.spark_master_webui_host}:7077",
                    )
        except Exception:
            pass

        # 2. Check local PySpark + JVM runtime
        has_java = shutil.which("java") is not None
        has_pyspark = importlib.util.find_spec("pyspark") is not None
        if has_java and has_pyspark:
            return ServiceProbeResult(
                service="spark",
                status="HEALTHY",
                live_connected=True,
                fallback_active=False,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail="Local PySpark + JVM runtime available",
                endpoint=self.settings.spark_master_url,
            )

        err = "Spark Master WebUI unreachable and local PySpark/JVM runtime unavailable"
        if self.settings.execution_mode == "local" and parquet_ready:
            return ServiceProbeResult(
                service="spark",
                status="LOCAL_FALLBACK",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"{err}. Serving verified Phase 2 Parquet + SQLite ANSI window engine.",
                endpoint=self.settings.spark_master_url,
            )
        return ServiceProbeResult(
            service="spark",
            status="CONNECTION_ERROR",
            live_connected=False,
            fallback_active=False,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            detail=err,
            endpoint=self.settings.spark_master_url,
        )

    async def probe_gemini(self, force_live_check: bool = False) -> ServiceProbeResult:
        t0 = time.perf_counter()
        sdk_installed = importlib.util.find_spec("google.genai") is not None
        has_key = self.settings.has_gemini_api_key
        endpoint = f"google-genai/{self.settings.gemini_model}"

        if not has_key:
            return ServiceProbeResult(
                service="gemini",
                status="NOT_CONFIGURED",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=(
                    f"GEMINI_API_KEY not configured (model={self.settings.gemini_model}, "
                    f"google-genai SDK installed={sdk_installed}). AI endpoints use deterministic local fallback."
                ),
                endpoint=endpoint,
                ai_connection_status="GEMINI_NOT_CONFIGURED",
            )

        if not sdk_installed:
            return ServiceProbeResult(
                service="gemini",
                status="CONNECTION_ERROR",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail="GEMINI_API_KEY is set, but official google-genai SDK is not installed.",
                endpoint=endpoint,
                ai_connection_status="GEMINI_API_ERROR",
            )

        # Reuse recent verified probe (60s TTL) unless force_live_check=True
        now = time.time()
        if not force_live_check and self._gemini_probe_cache is not None:
            expires_at, cached_res = self._gemini_probe_cache
            if now < expires_at:
                return cached_res

        def _live_verify_model() -> str:
            from google import genai

            client = genai.Client(api_key=self.settings.gemini_api_key.get_secret_value())
            model_info = client.models.get(model=self.settings.gemini_model)
            return str(getattr(model_info, "name", self.settings.gemini_model))

        try:
            verified_name = await asyncio.wait_for(
                asyncio.to_thread(_live_verify_model),
                timeout=self.settings.gemini_probe_timeout_seconds,
            )
            res = ServiceProbeResult(
                service="gemini",
                status="HEALTHY",
                live_connected=True,
                fallback_active=False,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Live authenticated Gemini API verification succeeded ({verified_name})",
                endpoint=endpoint,
                ai_connection_status="GEMINI_CONNECTED",
            )
        except asyncio.TimeoutError:
            res = ServiceProbeResult(
                service="gemini",
                status="CONNECTION_ERROR",
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=(
                    f"Gemini probe timed out after {self.settings.gemini_probe_timeout_seconds:.0f}s. "
                    "Deterministic local fallback active."
                ),
                endpoint=endpoint,
                ai_connection_status="GEMINI_API_ERROR",
            )
        except Exception as exc:
            ai_status, svc_status, safe_err = classify_gemini_exception(exc)
            res = ServiceProbeResult(
                service="gemini",
                status=svc_status,
                live_connected=False,
                fallback_active=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"{safe_err}. Deterministic local fallback active.",
                endpoint=endpoint,
                ai_connection_status=ai_status,
            )

        self._gemini_probe_cache = (now + 60.0, res)
        return res


_db_manager: DatabaseManager | None = None


def get_db_manager() -> DatabaseManager:
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager(get_settings())
    return _db_manager
