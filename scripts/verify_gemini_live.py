"""
AMR-INTEL — Standalone Real Gemini API Integration Verifier (Part B)

Performs an ACTUAL live verification of the Gemini API integration without ever
printing or exposing GEMINI_API_KEY, and without ever treating a mocked test or
an HTTP 200 fallback response as live Gemini connectivity.

Exit codes:
  0 : Live authenticated Gemini API succeeded for model probe, briefing, copilot & streaming.
  2 : GEMINI_NOT_CONFIGURED (no API key in local .env or environment).
  3 : GEMINI_AUTH_FAILED or GEMINI_API_ERROR (real live request failed).
"""

from __future__ import annotations

import importlib.metadata
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import get_settings
from backend.app.main import create_app


def main() -> int:
    get_settings.cache_clear()
    settings = get_settings()
    env_file = PROJECT_ROOT / ".env"

    try:
        sdk_version = importlib.metadata.version("google-genai")
    except importlib.metadata.PackageNotFoundError:
        sdk_version = "NOT_INSTALLED"

    print("=" * 78)
    print("AMR-INTEL REAL GEMINI API INTEGRATION AUDIT")
    print("=" * 78)
    print(f"Local .env file present       : {env_file.exists()}")
    print(f"GEMINI_API_KEY configured     : {settings.has_gemini_api_key}")
    print(f"Configured Gemini model       : {settings.gemini_model}")
    print(f"Installed google-genai SDK    : {sdk_version}")
    print("-" * 78)

    with TestClient(create_app()) as client:
        # 1. Inspect real /api/v1/health Gemini probe
        health = client.get("/api/v1/health").json()
        g_health = health["services"]["gemini"]
        print(f"[1/4] /api/v1/health          : status={g_health['status']} | "
              f"ai_connection_status={health['ai_connection_status']} | "
              f"live_connected={g_health['live_connected']}")
        print(f"      Detail                  : {g_health['detail']}")

        # 2. Test normal briefing endpoint (force_refresh=True)
        brief = client.post(
            "/api/v1/ai/briefing",
            json={
                "source_domain": "WHO_GHO_INDICATOR",
                "indicator_code": "AMR_INFECT_MRSA",
                "force_refresh": True,
            },
        )
        b_body = brief.json()
        print(f"[2/4] POST /ai/briefing       : HTTP {brief.status_code} | "
              f"ai_connection_status={b_body.get('ai_connection_status')} | "
              f"gemini_invoked={b_body.get('gemini_invoked')} | "
              f"ai_mode={b_body.get('ai_mode')}")

        # 3. Test Copilot endpoint (force_refresh=True)
        cop = client.post(
            "/api/v1/ai/copilot",
            json={
                "question": "In 2 sentences, summarize verified MRSA status in Oman using the provided data.",
                "force_refresh": True,
            },
        )
        c_body = cop.json()
        print(f"[3/4] POST /ai/copilot        : HTTP {cop.status_code} | "
              f"ai_connection_status={c_body.get('ai_connection_status')} | "
              f"gemini_invoked={c_body.get('gemini_invoked')} | "
              f"ai_mode={c_body.get('ai_mode')}")

        # 4. Test SSE streaming endpoint (force_refresh=True)
        stream = client.post(
            "/api/v1/ai/copilot/stream",
            json={
                "question": "List the top 2 verified WHO-GASP antibiotics by weighted resistance.",
                "force_refresh": True,
            },
        )
        meta_evt = {}
        chunk_count = 0
        for frame in stream.text.split("\n\n"):
            line = frame.strip()
            if not line.startswith("data:"):
                continue
            evt = json.loads(line[5:].strip())
            if evt.get("type") == "metadata":
                meta_evt = evt
            elif evt.get("type") == "chunk":
                chunk_count += 1
        print(f"[4/4] POST /ai/copilot/stream : HTTP {stream.status_code} | "
              f"ai_connection_status={meta_evt.get('ai_connection_status')} | "
              f"gemini_invoked={meta_evt.get('gemini_invoked')} | "
              f"streamed_chunks={chunk_count}")

    print("-" * 78)
    if not settings.has_gemini_api_key:
        print("RESULT: GEMINI_NOT_CONFIGURED (Deterministic local fallback verified; live Gemini NOT connected.)")
        print("HOW TO ENABLE LIVE GEMINI LOCALLY:")
        print("  1. Copy .env.example to .env in the AMR-INTEL project root.")
        print("  2. Set GEMINI_API_KEY=<your key from Google AI Studio> in .env (never commit .env).")
        print("  3. Re-run: python scripts/verify_gemini_live.py")
        return 2

    all_live = (
        g_health["live_connected"]
        and b_body.get("ai_connection_status") == "GEMINI_CONNECTED"
        and c_body.get("ai_connection_status") == "GEMINI_CONNECTED"
        and meta_evt.get("ai_connection_status") == "GEMINI_CONNECTED"
        and chunk_count > 0
    )
    if all_live:
        print("RESULT: GEMINI_CONNECTED (Live authenticated model probe, briefing, copilot & streaming verified!)")
        return 0

    print(f"RESULT: {b_body.get('ai_connection_status')} (Live Gemini call did NOT succeed; local fallback returned.)")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
