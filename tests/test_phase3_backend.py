"""
AMR-INTEL — Phase 3 FastAPI Backend & Grounded Gemini AI Integration Test Suite

Exercises every Phase 3 REST endpoint, repository fallback, Spark SQL explorer,
alert triage persistence, honest service health probes, caching, SSE streaming,
secret redaction, and official google-genai Interactions SDK integration against
actual Phase 2 verified WHO analytics outputs.
"""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.schemas.ai import BriefingRequest
from backend.app.services.gemini_service import GeminiIntelligenceService
from scripts.run_phase2_pipeline import run_full_phase2_pipeline


class TestPhase3FastApiBackend(unittest.TestCase):
    client: TestClient

    @classmethod
    def setUpClass(cls) -> None:
        # Ensure Phase 2 artifacts exist before API integration tests
        metrics_file = PROJECT_ROOT / ".local_data" / "metrics" / "phase2_pipeline_summary.json"
        if not metrics_file.exists():
            run_full_phase2_pipeline()
        cls.app = create_app()
        cls.client_cm = TestClient(cls.app)
        cls.client = cls.client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_cm.__exit__(None, None, None)

    def test_01_root_openapi_and_cors(self) -> None:
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["health"], "/api/v1/health")

        spec = self.client.get("/openapi.json")
        self.assertEqual(spec.status_code, 200)
        paths = spec.json()["paths"]
        self.assertIn("/api/v1/overview", paths)
        self.assertIn("/api/v1/ai/copilot/stream", paths)

        cors_resp = self.client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(cors_resp.status_code, 200)
        self.assertEqual(cors_resp.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_02_honest_service_health_monitoring(self) -> None:
        r = self.client.get("/api/v1/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["api_status"], "HEALTHY")
        self.assertIn(
            body["ai_connection_status"],
            ("GEMINI_CONNECTED", "GEMINI_NOT_CONFIGURED", "GEMINI_AUTH_FAILED", "GEMINI_API_ERROR", "LOCAL_FALLBACK"),
        )
        self.assertEqual(set(body["services"].keys()), {"mongodb", "cassandra", "hdfs", "spark", "gemini"})

        # Verify honest reporting: when services are not live-connected, they must NOT be marked HEALTHY
        for svc_name, svc in body["services"].items():
            if not svc["live_connected"]:
                self.assertNotEqual(
                    svc["status"],
                    "HEALTHY",
                    f"Service {svc_name} falsely reported HEALTHY while live_connected=False!",
                )
        if body["live_services_count"] < body["total_services_count"]:
            self.assertNotEqual(body["overall_status"], "HEALTHY")

    def test_03_dashboard_overview_strict_domain_separation(self) -> None:
        r = self.client.get("/api/v1/overview")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertGreater(data["countries_monitored"], 120)
        self.assertEqual(data["glass_lab_records_count"], 0)

        sdg_codes = {b["indicator_code"] for b in data["sdg3d2_indicators"]}
        self.assertEqual(sdg_codes, {"AMR_INFECT_ECOLI", "AMR_INFECT_MRSA"})
        for b in data["sdg3d2_indicators"]:
            self.assertFalse(b["has_isolate_denominator"])
            self.assertEqual(b["aggregation_method"], "country_median_iqr_no_isolate_denominator")
            self.assertIsNotNone(b["global_median_pct"])

        self.assertEqual(len(data["gasp_antibiotic_summaries"]), 5)
        for g in data["gasp_antibiotic_summaries"]:
            self.assertTrue(g["has_isolate_denominator"])
            self.assertEqual(g["aggregation_method"], "denominator_weighted_pooled_rate")
            self.assertGreater(g["total_tested_isolates_latest"], 0)

        self.assertEqual(sum(data["aware_catalog_breakdown"].values()), 257)
        self.assertEqual(sum(data["bppl_priority_breakdown"].values()), 15)
        self.assertGreater(len(data["top_critical_alerts"]), 0)

    def test_04_resistance_trends_gho_and_gasp(self) -> None:
        r1 = self.client.get(
            "/api/v1/surveillance/trends",
            params={"source_domain": "WHO_GHO_INDICATOR", "indicator_code": "AMR_INFECT_MRSA"},
        )
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertEqual(d1["total_points"], 499)
        self.assertFalse(d1["provenance"]["has_isolate_denominator"])
        self.assertGreaterEqual(len(d1["global_yearly_summary"]), 6)

        r2 = self.client.get(
            "/api/v1/surveillance/trends",
            params={"source_domain": "WHO_GHO_GASP_PAIRED", "antibiotic": "Ciprofloxacin"},
        )
        self.assertEqual(r2.status_code, 200)
        d2 = r2.json()
        self.assertGreater(d2["total_points"], 500)
        self.assertTrue(d2["provenance"]["has_isolate_denominator"])
        self.assertIn("wilson_ci95_low_pct", d2["series"][0])

    def test_05_geo_comparisons_heatmap_anomalies_and_catalogs(self) -> None:
        geo = self.client.get(
            "/api/v1/surveillance/geo",
            params={"source_domain": "WHO_GHO_INDICATOR", "indicator_code": "AMR_INFECT_ECOLI"},
        )
        self.assertEqual(geo.status_code, 200)
        self.assertGreater(geo.json()["countries_count"], 80)

        comp = self.client.get(
            "/api/v1/surveillance/comparisons",
            params={"source_domain": "WHO_GHO_GASP_PAIRED", "group_by": "antibiotic"},
        )
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(len(comp.json()["items"]), 5)

        hm_gasp = self.client.get(
            "/api/v1/surveillance/heatmap", params={"source_domain": "WHO_GHO_GASP_PAIRED"}
        )
        self.assertEqual(hm_gasp.status_code, 200)
        self.assertGreater(len(hm_gasp.json()["cells"]), 20)

        hm_gho = self.client.get(
            "/api/v1/surveillance/heatmap",
            params={"source_domain": "WHO_GHO_INDICATOR", "indicator_code": "AMR_INFECT_MRSA"},
        )
        self.assertEqual(hm_gho.status_code, 200)
        self.assertFalse(hm_gho.json()["provenance"]["has_isolate_denominator"])

        anom = self.client.get(
            "/api/v1/surveillance/anomalies", params={"min_z_score": 2.0, "limit": 25}
        )
        self.assertEqual(anom.status_code, 200)
        self.assertGreater(anom.json()["returned_count"], 10)
        for item in anom.json()["anomalies"]:
            self.assertGreaterEqual(item["anomaly_z_score"], 2.0)

        cat = self.client.get("/api/v1/surveillance/catalogs")
        self.assertEqual(cat.status_code, 200)
        self.assertEqual(cat.json()["antibiotic_aware_catalog_count"], 257)
        self.assertEqual(cat.json()["pathogen_catalog_count"], 15)

    def test_06_alerts_detail_and_triage_workflow(self) -> None:
        r = self.client.get("/api/v1/alerts", params={"severity": "CRITICAL", "limit": 10})
        self.assertEqual(r.status_code, 200)
        alerts = r.json()["alerts"]
        self.assertGreater(len(alerts), 0)
        target_id = alerts[0]["alert_id"]

        detail = self.client.get(f"/api/v1/alerts/{target_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertGreater(len(detail.json()["historical_series"]), 0)
        self.assertIn("B_s_burden", detail.json()["risk_formula_breakdown"]["components"])

        # Acknowledge alert
        ack = self.client.patch(
            f"/api/v1/alerts/{target_id}/status",
            json={
                "triage_status": "ACKNOWLEDGED",
                "actor": "Phase3 Test Suite",
                "note": "Verified anomaly spike against WHO GHO publication record.",
            },
        )
        self.assertEqual(ack.status_code, 200)
        self.assertEqual(ack.json()["triage_status"], "ACKNOWLEDGED")

        # Resolve then restore to OPEN so fixture stays clean
        res = self.client.patch(
            f"/api/v1/alerts/{target_id}/status",
            json={"triage_status": "RESOLVED", "actor": "Phase3 Test Suite", "note": "Closed in test."},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["triage_status"], "RESOLVED")

        restore = self.client.patch(
            f"/api/v1/alerts/{target_id}/status",
            json={"triage_status": "OPEN", "actor": "Phase3 Test Suite", "note": "Reset after automated test."},
        )
        self.assertEqual(restore.status_code, 200)

        # 404 check
        missing = self.client.get("/api/v1/alerts/AMR-NONEXISTENT")
        self.assertEqual(missing.status_code, 404)

    def test_07_datasets_pipeline_metrics_and_spark_sql_explorer(self) -> None:
        ds = self.client.get("/api/v1/datasets")
        self.assertEqual(ds.status_code, 200)
        self.assertEqual(ds.json()["total_datasets"], 7)

        pm = self.client.get("/api/v1/pipeline/metrics")
        self.assertEqual(pm.status_code, 200)
        self.assertTrue(pm.json()["available"])
        self.assertIn("04_spark_sql_analytics", pm.json()["stages"])

        views = self.client.get("/api/v1/spark-sql/views")
        self.assertEqual(views.status_code, 200)
        self.assertGreaterEqual(len(views.json()), 4)

        q = self.client.post(
            "/api/v1/spark-sql/query",
            json={
                "view_id": "gasp_paired_window_trends",
                "antibiotic": "Ciprofloxacin",
                "year_from": 2018,
                "limit": 15,
            },
        )
        self.assertEqual(q.status_code, 200)
        self.assertEqual(q.json()["returned_rows"], 15)
        self.assertIn("rolling_3yr_weighted_pct", q.json()["columns"])

        bad_q = self.client.post("/api/v1/spark-sql/query", json={"view_id": "invalid_view"})
        self.assertEqual(bad_q.status_code, 400)

    def test_08_gemini_features_caching_and_sse_streaming(self) -> None:
        # 1. Briefing + cache hit verification
        b1 = self.client.post(
            "/api/v1/ai/briefing",
            json={"source_domain": "WHO_GHO_INDICATOR", "indicator_code": "AMR_INFECT_MRSA", "force_refresh": True},
        )
        self.assertEqual(b1.status_code, 200)
        self.assertFalse(b1.json()["cache_hit"])
        self.assertIn("AMR_INFECT_MRSA", json.dumps(b1.json()["grounded_evidence"]))

        b2 = self.client.post(
            "/api/v1/ai/briefing",
            json={"source_domain": "WHO_GHO_INDICATOR", "indicator_code": "AMR_INFECT_MRSA"},
        )
        self.assertEqual(b2.status_code, 200)
        self.assertTrue(b2.json()["cache_hit"])
        self.assertEqual(b1.json()["cache_key"], b2.json()["cache_key"])

        # 2. Briefing SSE stream
        sb = self.client.post(
            "/api/v1/ai/briefing/stream",
            json={"source_domain": "WHO_GHO_GASP_PAIRED", "force_refresh": True},
        )
        self.assertEqual(sb.status_code, 200)
        self.assertIn("text/event-stream", sb.headers["content-type"])
        self.assertIn('"type": "metadata"', sb.text)
        self.assertIn('"type": "chunk"', sb.text)
        self.assertIn('"type": "done"', sb.text)

        # 3. Trend explanation
        tr = self.client.post(
            "/api/v1/ai/explain-trend",
            json={"source_domain": "WHO_GHO_GASP_PAIRED", "antibiotic": "Ceftriaxone"},
        )
        self.assertEqual(tr.status_code, 200)
        self.assertEqual(tr.json()["feature"], "trend_explanation")

        # 4. Alert explanation
        top_id = self.client.get("/api/v1/alerts", params={"limit": 1}).json()["alerts"][0]["alert_id"]
        ae = self.client.post("/api/v1/ai/explain-alert", json={"alert_id": top_id})
        self.assertEqual(ae.status_code, 200)
        self.assertIn(top_id, ae.json()["content_markdown"])

        # 5. Copilot unary & SSE streaming
        cop = self.client.post(
            "/api/v1/ai/copilot",
            json={"question": "Summarize the verified MRSA surveillance status in Oman."},
        )
        self.assertEqual(cop.status_code, 200)
        matched_codes = [p["country_code"] for p in cop.json()["grounded_evidence"]["matched_country_profiles"]]
        self.assertIn("OMN", matched_codes)

        cop_stream = self.client.post(
            "/api/v1/ai/copilot/stream",
            json={"question": "What are the top WHO-GASP Ciprofloxacin alerts?", "force_refresh": True},
        )
        self.assertEqual(cop_stream.status_code, 200)
        self.assertIn('"type": "done"', cop_stream.text)

        # 6. Executive report + cached history list
        rep = self.client.post(
            "/api/v1/ai/executive-report",
            json={"audience": "PUBLIC_HEALTH_MINISTRY"},
        )
        self.assertEqual(rep.status_code, 200)
        self.assertEqual(rep.json()["feature"], "executive_report")

        hist = self.client.get("/api/v1/ai/briefings")
        self.assertEqual(hist.status_code, 200)
        self.assertGreaterEqual(hist.json()["count"], 4)

    def test_09_mocked_live_google_genai_interactions_sdk_and_secret_safety(self) -> None:
        """Verify official google-genai Interactions API unary + streaming paths and zero secret leakage."""
        fake_secret = "TEST_ONLY_NON_GOOGLE_FAKE_KEY_9876543210"
        captured_calls: list[dict] = []

        class FakeDelta:
            def __init__(self, text: str) -> None:
                self.type = "text"
                self.text = text

        class FakeEvent:
            def __init__(self, event_type: str, text: str = "") -> None:
                self.event_type = event_type
                self.delta = FakeDelta(text)

        class FakeInteractions:
            def create(self, **kwargs):
                captured_calls.append(kwargs)
                if kwargs.get("stream"):
                    return [
                        FakeEvent("interaction.created"),
                        FakeEvent("step.delta", "Grounded live stream "),
                        FakeEvent("step.delta", "chunk verified."),
                        FakeEvent("interaction.completed"),
                    ]
                return types.SimpleNamespace(
                    output_text="Grounded Gemini 4 Hydrogen response citing verified WHO metrics."
                )

        class FakeClient:
            def __init__(self, api_key: str) -> None:
                self.api_key = api_key
                self.interactions = FakeInteractions()

        from backend.app.core.database import DatabaseManager
        from backend.app.repositories.cassandra_repo import CassandraRepository
        from backend.app.repositories.mongo_repo import MongoRepository
        from backend.app.services.alert_service import AlertService
        from backend.app.services.analytics_service import AnalyticsService
        from backend.app.services.pipeline_service import PipelineService

        base = get_settings()
        live_settings = Settings(**{**base.model_dump(), "gemini_api_key": SecretStr(fake_secret)})
        iso_db = DatabaseManager(live_settings)
        iso_mongo = MongoRepository(iso_db)
        iso_cass = CassandraRepository(iso_db)
        svc = GeminiIntelligenceService(
            settings=live_settings,
            analytics=AnalyticsService(mongo_repo=iso_mongo, cass_repo=iso_cass),
            alerts=AlertService(mongo_repo=iso_mongo, cass_repo=iso_cass),
            pipeline=PipelineService(settings=live_settings, mongo_repo=iso_mongo, cass_repo=iso_cass),
            mongo=iso_mongo,
        )

        with patch.object(svc, "_create_genai_client", return_value=FakeClient(fake_secret)):
            import asyncio

            res = asyncio.run(
                svc.generate_briefing(
                    BriefingRequest(
                        source_domain="WHO_GHO_INDICATOR",
                        indicator_code="AMR_INFECT_ECOLI",
                        force_refresh=True,
                    )
                )
            )
            self.assertEqual(res.ai_mode, "GEMINI_LIVE")
            self.assertEqual(res.ai_connection_status, "GEMINI_CONNECTED")
            self.assertTrue(res.gemini_invoked)
            self.assertEqual(res.model_used, live_settings.gemini_model)
            self.assertIn("Grounded Gemini 4 Hydrogen", res.content_markdown)
            # Ensure API key never appears anywhere in serialized response
            self.assertNotIn(fake_secret, json.dumps(res.model_dump()))
            # Ensure prompt sent to Gemini includes verified data tags
            self.assertIn("<VERIFIED_SURVEILLANCE_DATA>", captured_calls[0]["input"])
            self.assertEqual(captured_calls[0]["model"], live_settings.gemini_model)

            # Verify streaming path
            async def _collect_stream() -> str:
                ev, tp, fb = await svc.build_briefing_context(
                    BriefingRequest(source_domain="WHO_GHO_INDICATOR", indicator_code="AMR_INFECT_ECOLI")
                )
                frames = []
                async for frame in svc.stream_grounded_response(
                    "surveillance_briefing", {"test_stream": True}, tp, ev, fb, force_refresh=True
                ):
                    frames.append(frame)
                return "".join(frames)

            stream_out = asyncio.run(_collect_stream())
            self.assertIn("GEMINI_LIVE", stream_out)
            self.assertIn("Grounded live stream ", stream_out)
            self.assertNotIn(fake_secret, stream_out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
