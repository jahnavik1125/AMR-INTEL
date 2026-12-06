"""
AMR-INTEL — Production Hardening Verification Suite

Validates:
  1. MongoDB URI credential redaction across /api/v1/health, error details, and application logs
     using a dummy URI containing a fake username and password.
  2. Per-IP AI endpoint rate limiting returning HTTP 429 + Retry-After header, including
     resistance against spoofed left-side X-Forwarded-For headers behind Render.
  3. Bounded Gemini probe & generation timeouts with honest fallback behavior.
  4. Restrictive CORS policy (allow_credentials=False, approved origins allowed, rogue domains blocked).
  5. SSE anti-buffering headers (Cache-Control, X-Accel-Buffering: no) on AI streaming endpoints.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import Settings, get_settings
from backend.app.core.database import DatabaseManager
from backend.app.core.logging import SecretRedactingFilter, redact_uri_credentials
from backend.app.core.rate_limit import ai_rate_limiter
from backend.app.main import create_app
from backend.app.repositories.cassandra_repo import CassandraRepository
from backend.app.repositories.mongo_repo import MongoRepository
from backend.app.schemas.ai import BriefingRequest
from backend.app.services.alert_service import AlertService
from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.gemini_service import GeminiIntelligenceService
from backend.app.services.pipeline_service import PipelineService


class TestProductionHardening(unittest.TestCase):
    def setUp(self) -> None:
        ai_rate_limiter.reset()

    def tearDown(self) -> None:
        ai_rate_limiter.reset()

    def test_01_mongodb_uri_credential_redaction_in_health_and_logs(self) -> None:
        fake_user = "amr_dummy_user"
        fake_pass = "FakeSecretPass987!"
        dummy_uri = f"mongodb+srv://{fake_user}:{fake_pass}@cluster0.example.mongodb.net/amr_intel?retryWrites=true"
        # Dynamically constructed invalid synthetic token (never resembles a real 39-char Google API key)
        synthetic_token = ("AI" + "za") + ("0" * 24)

        # 1. Direct helper & log filter verification
        redacted_uri = redact_uri_credentials(dummy_uri)
        self.assertIsNotNone(redacted_uri)
        self.assertNotIn(fake_user, redacted_uri or "")
        self.assertNotIn(fake_pass, redacted_uri or "")
        self.assertIn("mongodb+srv://***:***@cluster0.example.mongodb.net/amr_intel", redacted_uri or "")

        rec = logging.LogRecord(
            name="amr_intel",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Attempting connection to %s with token %s",
            args=(dummy_uri, synthetic_token),
            exc_info=None,
        )
        SecretRedactingFilter().filter(rec)
        self.assertNotIn(fake_user, rec.msg)
        self.assertNotIn(fake_pass, rec.msg)
        self.assertNotIn(synthetic_token, rec.msg)
        self.assertIn("***:***@", rec.msg)
        self.assertIn("[REDACTED_API_KEY]", rec.msg)

        # 2. Live DatabaseManager.probe_mongodb() verification with unreachable dummy URI
        base = get_settings()
        dummy_settings = Settings(**{**base.model_dump(), "mongo_uri": dummy_uri})
        db = DatabaseManager(dummy_settings)
        probe = asyncio.run(db.probe_mongodb())
        serialized = json.dumps(probe.__dict__)
        self.assertNotIn(fake_user, serialized)
        self.assertNotIn(fake_pass, serialized)
        self.assertIn("mongodb+srv://***:***@cluster0.example.mongodb.net", probe.endpoint or "")
        self.assertFalse(probe.live_connected)
        self.assertNotEqual(probe.status, "HEALTHY")

    def test_02_ai_endpoint_per_ip_rate_limiting_and_proxy_spoof_resistance(self) -> None:
        base = get_settings()
        tight_settings = Settings(
            **{
                **base.model_dump(),
                "ai_rate_limit_per_minute": 2,
                "trusted_proxy_hops": 1,
            }
        )

        with patch("backend.app.core.rate_limit.get_settings", return_value=tight_settings):
            app = create_app()
            with TestClient(app) as client:
                payload = {"question": "Summarize MRSA anomalies in Oman."}

                # Client attempts to spoof left-side X-Forwarded-For while Render appends real IP on the right
                r1 = client.post(
                    "/api/v1/ai/copilot",
                    json=payload,
                    headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.42"},
                )
                r2 = client.post(
                    "/api/v1/ai/copilot",
                    json=payload,
                    headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.42"},
                )
                r3 = client.post(
                    "/api/v1/ai/copilot",
                    json=payload,
                    headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.42"},
                )

                self.assertEqual(r1.status_code, 200)
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r3.status_code, 429)
                self.assertIn("retry-after", r3.headers)
                self.assertGreaterEqual(int(r3.headers["retry-after"]), 1)

                # Distinct real client IP (via edge header) is tracked independently
                r_other = client.post(
                    "/api/v1/ai/copilot",
                    json=payload,
                    headers={"CF-Connecting-IP": "198.51.100.77"},
                )
                self.assertEqual(r_other.status_code, 200)

    def test_03_bounded_gemini_probe_and_generation_timeouts(self) -> None:
        base = get_settings()
        timeout_settings = Settings(
            **{
                **base.model_dump(),
                "gemini_api_key": SecretStr("TEST_ONLY_INVALID_PLACEHOLDER_KEY_000000"),
                "gemini_probe_timeout_seconds": 2.0,
                "gemini_request_timeout_seconds": 5.0,
            }
        )

        # 1. Verify probe timeout returns honest CONNECTION_ERROR / GEMINI_API_ERROR
        db = DatabaseManager(timeout_settings)
        with patch("backend.app.core.database.asyncio.wait_for", side_effect=asyncio.TimeoutError()):
            probe = asyncio.run(db.probe_gemini(force_live_check=True))
            self.assertEqual(probe.status, "CONNECTION_ERROR")
            self.assertEqual(probe.ai_connection_status, "GEMINI_API_ERROR")
            self.assertFalse(probe.live_connected)
            self.assertIn("timed out", probe.detail.lower())

        # 2. Verify unary Gemini generation timeout degrades safely to deterministic grounded fallback
        iso_db = DatabaseManager(timeout_settings)
        iso_mongo = MongoRepository(iso_db)
        iso_cass = CassandraRepository(iso_db)
        svc = GeminiIntelligenceService(
            settings=timeout_settings,
            analytics=AnalyticsService(mongo_repo=iso_mongo, cass_repo=iso_cass),
            alerts=AlertService(mongo_repo=iso_mongo, cass_repo=iso_cass),
            pipeline=PipelineService(settings=timeout_settings, mongo_repo=iso_mongo, cass_repo=iso_cass),
            mongo=iso_mongo,
        )

        with patch("backend.app.services.gemini_service.asyncio.wait_for", side_effect=asyncio.TimeoutError()):
            res = asyncio.run(
                svc.generate_briefing(
                    BriefingRequest(
                        source_domain="WHO_GHO_INDICATOR",
                        indicator_code="AMR_INFECT_MRSA",
                        force_refresh=True,
                    )
                )
            )
            self.assertEqual(res.ai_mode, "DETERMINISTIC_GROUNDED_FALLBACK")
            self.assertEqual(res.ai_connection_status, "GEMINI_API_ERROR")
            self.assertFalse(res.gemini_invoked)
            self.assertIn("timed out", (res.notice or "").lower())
            # Verify failed Gemini responses are NEVER stored in cache
            self.assertNotIn(res.cache_key, svc._mem_cache)
            self.assertIsNone(asyncio.run(svc._get_cached(res.cache_key)))

    def test_04_restrictive_cors_and_no_credentials(self) -> None:
        base = get_settings()
        prod_cors = Settings(
            **{
                **base.model_dump(),
                "cors_origins": ["http://localhost:5173"],
                "cors_origin_regex": r"^https://amr-intel(-[a-z0-9-]+)?\.(onrender\.com|vercel\.app|netlify\.app)$",
            }
        )

        with patch("backend.app.main.get_settings", return_value=prod_cors):
            app = create_app()
            with TestClient(app) as client:
                # Approved Render frontend domain
                ok_resp = client.options(
                    "/api/v1/health",
                    headers={
                        "Origin": "https://amr-intel-web.onrender.com",
                        "Access-Control-Request-Method": "GET",
                    },
                )
                self.assertEqual(ok_resp.status_code, 200)
                self.assertEqual(
                    ok_resp.headers.get("access-control-allow-origin"),
                    "https://amr-intel-web.onrender.com",
                )
                self.assertIsNone(ok_resp.headers.get("access-control-allow-credentials"))

                # Unauthorized third-party Render/Vercel domain MUST be rejected
                evil_resp = client.options(
                    "/api/v1/health",
                    headers={
                        "Origin": "https://evil-third-party.onrender.com",
                        "Access-Control-Request-Method": "GET",
                    },
                )
                self.assertIsNone(evil_resp.headers.get("access-control-allow-origin"))

    def test_05_sse_anti_buffering_headers(self) -> None:
        app = create_app()
        with TestClient(app) as client:
            with client.stream(
                "POST",
                "/api/v1/ai/copilot/stream",
                json={"question": "Summarize Oman MRSA surveillance."},
            ) as resp:
                self.assertEqual(resp.status_code, 200)
                self.assertIn("text/event-stream", resp.headers.get("content-type", ""))
                self.assertIn("no-cache", resp.headers.get("cache-control", ""))
                self.assertEqual(resp.headers.get("x-accel-buffering"), "no")

    def test_06_gemini_multimodel_failover_and_thinking_level_compatibility(self) -> None:
        import types

        base = get_settings()
        failover_settings = Settings(
            **{
                **base.model_dump(),
                "gemini_api_key": SecretStr("TEST_ONLY_INVALID_PLACEHOLDER_KEY_000000"),
                "gemini_model": "gemini-4-hydrogen",
                "gemini_fallback_models": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
                "gemini_thinking_level": "minimal",
                "gemini_request_timeout_seconds": 30.0,
            }
        )
        iso_db = DatabaseManager(failover_settings)
        iso_mongo = MongoRepository(iso_db)
        iso_cass = CassandraRepository(iso_db)
        svc = GeminiIntelligenceService(
            settings=failover_settings,
            analytics=AnalyticsService(mongo_repo=iso_mongo, cass_repo=iso_cass),
            alerts=AlertService(mongo_repo=iso_mongo, cass_repo=iso_cass),
            pipeline=PipelineService(settings=failover_settings, mongo_repo=iso_mongo, cass_repo=iso_cass),
            mongo=iso_mongo,
        )

        # Verify model-aware thinking level mapping (gemini-4-* cannot use 'minimal')
        self.assertEqual(svc._thinking_level_for_model("gemini-4-hydrogen"), "low")
        self.assertEqual(svc._thinking_level_for_model("gemini-3.5-flash-lite"), "minimal")

        attempted: list[tuple[str, str | None]] = []

        class FakeInteractions:
            def create(self, **kwargs):
                m = kwargs["model"]
                tl = (kwargs.get("generation_config") or {}).get("thinking_level")
                attempted.append((m, tl))
                if m == "gemini-4-hydrogen":
                    raise RuntimeError("503 UNAVAILABLE: model overloaded")
                return types.SimpleNamespace(output_text=f"Live verified answer from {m}.")

        class FakeClient:
            def __init__(self) -> None:
                self.interactions = FakeInteractions()

        with patch.object(svc, "_create_genai_client", return_value=FakeClient()):
            res = asyncio.run(
                svc.generate_briefing(
                    BriefingRequest(
                        source_domain="WHO_GHO_INDICATOR",
                        indicator_code="AMR_INFECT_MRSA",
                        force_refresh=True,
                    )
                )
            )
            self.assertEqual(res.ai_mode, "GEMINI_LIVE")
            self.assertEqual(res.ai_connection_status, "GEMINI_CONNECTED")
            self.assertTrue(res.gemini_invoked)
            self.assertEqual(res.model_used, "gemini-3.5-flash-lite")
            self.assertEqual(
                attempted,
                [("gemini-4-hydrogen", "low"), ("gemini-3.5-flash-lite", "minimal")],
            )
            # Subsequent candidate ordering demotes cooled-down primary model
            self.assertEqual(svc._candidate_models()[0], "gemini-3.5-flash-lite")


if __name__ == "__main__":
    unittest.main(verbosity=2)
