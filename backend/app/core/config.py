"""
AMR-INTEL Backend Configuration (Pydantic v2)

Loads environment variables (including optional project-root .env) safely,
never exposing GEMINI_API_KEY in logs, reprs, or serialized API payloads.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEPRECATED_GEMINI_PREFIXES = ("gemini-2.5", "gemini-2.0", "gemini-1.5", "gemini-1.0")
PLACEHOLDER_API_KEYS = {"", "your_gemini_api_key_here", "changeme", "replace_me"}


def _load_dotenv_into_environ(env_path: Path) -> None:
    """Minimal zero-dependency .env loader (does not overwrite existing OS env vars)."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


class Settings(BaseModel):
    app_name: str = "AMR-INTEL Surveillance & Early Warning API"
    app_version: str = "0.3.0"
    app_env: str = Field(default="development")
    execution_mode: Literal["local", "docker"] = Field(default="local")
    storage_mode: Literal["local", "hdfs"] = Field(default="local")
    local_storage_root: Path = Field(default=PROJECT_ROOT / ".local_data")

    # FastAPI / HTTP
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    cors_origin_regex: str | None = None
    log_level: str = "INFO"

    # MongoDB
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db_name: str = "amr_intel"

    # Cassandra
    cassandra_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1"])
    cassandra_port: int = 9042
    cassandra_keyspace: str = "amr_intel"

    # Hadoop HDFS
    hdfs_namenode_host: str = "localhost"
    hdfs_webhdfs_port: int = 9870
    hdfs_ipc_port: int = 9000
    hdfs_base_path: str = "/amr_intel"

    # Apache Spark
    spark_master_url: str = "local[2]"
    spark_master_webui_host: str = "localhost"
    spark_master_webui_port: int = 8080

    # Google Gemini API (official google-genai SDK)
    gemini_api_key: SecretStr = Field(default=SecretStr(""))
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_fallback_models: list[str] = Field(
        default_factory=lambda: [
            "gemini-3.1-flash-lite",
            "gemini-3.6-flash",
            "gemini-4-hydrogen",
        ]
    )
    gemini_thinking_level: Literal["minimal", "low", "medium", "high"] = Field(default="minimal")
    gemini_max_output_tokens: int = Field(default=1536, ge=128, le=8192)
    gemini_cache_ttl_seconds: int = Field(default=3600, ge=30, le=86400)
    gemini_request_timeout_seconds: float = Field(default=45.0, ge=5.0, le=180.0)
    gemini_probe_timeout_seconds: float = Field(default=10.0, ge=2.0, le=30.0)
    ai_rate_limit_per_minute: int = Field(default=20, ge=0, le=600)
    trusted_proxy_hops: int = Field(default=1, ge=0, le=5)

    @field_validator("gemini_model")
    @classmethod
    def enforce_current_gemini_model(cls, value: str) -> str:
        clean = (value or "").strip()
        if not clean:
            return "gemini-3.5-flash-lite"
        if clean.startswith(DEPRECATED_GEMINI_PREFIXES):
            return "gemini-4-hydrogen"
        return clean

    @field_validator("gemini_fallback_models")
    @classmethod
    def sanitize_fallback_models(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value or []:
            m = (item or "").strip()
            if not m or m.startswith(DEPRECATED_GEMINI_PREFIXES) or m in cleaned:
                continue
            cleaned.append(m)
        return cleaned

    @property
    def has_gemini_api_key(self) -> bool:
        raw = self.gemini_api_key.get_secret_value().strip()
        return raw.lower() not in PLACEHOLDER_API_KEYS and len(raw) >= 12

    @property
    def local_hdfs_mirror(self) -> Path:
        return self.local_storage_root / "hdfs"

    @property
    def local_stores_dir(self) -> Path:
        return self.local_storage_root / "local_stores"

    @property
    def metrics_dir(self) -> Path:
        return self.local_storage_root / "metrics"

    @property
    def data_raw_dir(self) -> Path:
        return PROJECT_ROOT / "data" / "raw"

    @property
    def manifest_path(self) -> Path:
        return self.data_raw_dir / "manifest.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv_into_environ(PROJECT_ROOT / ".env")

    local_root_env = os.getenv("LOCAL_STORAGE_ROOT", str(PROJECT_ROOT / ".local_data"))
    local_root = Path(local_root_env)
    if not local_root.is_absolute():
        local_root = (PROJECT_ROOT / local_root).resolve()

    cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    cors_list = [o.strip() for o in cors_raw.split(",") if o.strip()]

    cass_raw = os.getenv("CASSANDRA_HOSTS", "127.0.0.1")
    cass_list = [h.strip() for h in cass_raw.split(",") if h.strip()]

    exec_mode = os.getenv("EXECUTION_MODE", "local").strip().lower()
    if exec_mode not in ("local", "docker"):
        exec_mode = "local"

    stor_mode = os.getenv("STORAGE_MODE", "local").strip().lower()
    if stor_mode not in ("local", "hdfs"):
        stor_mode = "local"

    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        execution_mode=exec_mode,  # type: ignore[arg-type]
        storage_mode=stor_mode,  # type: ignore[arg-type]
        local_storage_root=local_root,
        backend_host=os.getenv("BACKEND_HOST", "0.0.0.0"),
        backend_port=int(os.getenv("BACKEND_PORT", "8000")),
        cors_origins=cors_list,
        cors_origin_regex=(os.getenv("CORS_ORIGIN_REGEX", "").strip() or None),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27017"),
        mongo_db_name=os.getenv("MONGO_DB_NAME", "amr_intel"),
        cassandra_hosts=cass_list,
        cassandra_port=int(os.getenv("CASSANDRA_PORT", "9042")),
        cassandra_keyspace=os.getenv("CASSANDRA_KEYSPACE", "amr_intel"),
        hdfs_namenode_host=os.getenv("HDFS_NAMENODE_HOST", "localhost"),
        hdfs_webhdfs_port=int(os.getenv("HDFS_WEBHDFS_PORT", "9870")),
        hdfs_ipc_port=int(os.getenv("HDFS_IPC_PORT", "9000")),
        hdfs_base_path=os.getenv("HDFS_BASE_PATH", "/amr_intel").rstrip("/"),
        spark_master_url=os.getenv("SPARK_MASTER_URL", "local[2]"),
        spark_master_webui_host=os.getenv("SPARK_MASTER_WEBUI_HOST", "localhost"),
        spark_master_webui_port=int(os.getenv("SPARK_MASTER_WEBUI_PORT", "8080")),
        gemini_api_key=SecretStr(os.getenv("GEMINI_API_KEY", "")),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        gemini_fallback_models=[
            m.strip()
            for m in os.getenv(
                "GEMINI_FALLBACK_MODELS",
                "gemini-3.1-flash-lite,gemini-3.6-flash,gemini-4-hydrogen",
            ).split(",")
            if m.strip()
        ],
        gemini_thinking_level=os.getenv("GEMINI_THINKING_LEVEL", "minimal").strip().lower(),  # type: ignore[arg-type]
        gemini_max_output_tokens=int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1536")),
        gemini_cache_ttl_seconds=int(os.getenv("GEMINI_CACHE_TTL_SECONDS", "3600")),
        gemini_request_timeout_seconds=float(os.getenv("GEMINI_REQUEST_TIMEOUT_SECONDS", "45.0")),
        gemini_probe_timeout_seconds=float(os.getenv("GEMINI_PROBE_TIMEOUT_SECONDS", "10.0")),
        ai_rate_limit_per_minute=int(os.getenv("AI_RATE_LIMIT_PER_MINUTE", "20")),
        trusted_proxy_hops=int(os.getenv("TRUSTED_PROXY_HOPS", "1")),
    )
