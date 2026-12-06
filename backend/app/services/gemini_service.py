"""
AMR-INTEL — Grounded Gemini AI Epidemiological Intelligence Service (Phase 3)

Uses the official `google-genai` Python SDK (Interactions API v1) with modern
model `gemini-4-hydrogen` (configurable via GEMINI_MODEL).

STRICT ANTI-HALLUCINATION & SECURITY CONTRACT:
  - GEMINI_API_KEY is read strictly from backend environment settings and NEVER
    exposed in responses, error messages, or logs.
  - Every prompt embeds exact verified JSON metrics retrieved from Cassandra,
    MongoDB, and Spark SQL Parquet outputs inside <VERIFIED_SURVEILLANCE_DATA>.
  - System instructions strictly forbid inventing statistics, years, countries,
    sample sizes, or combining incompatible WHO GHO & WHO GLASS indicators.
  - Repeated identical requests are cached (in-memory TTL + MongoDB `ai_briefings`).
  - Supports Server-Sent Events (SSE) streaming for briefings and AMR Copilot.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from backend.app.core.config import Settings, get_settings
from backend.app.core.database import classify_gemini_exception
from backend.app.core.logging import configure_logging
from backend.app.repositories.mongo_repo import MongoRepository
from backend.app.schemas.ai import (
    AlertExplanationRequest,
    BriefingRequest,
    CopilotRequest,
    ExecutiveReportRequest,
    GroundedAiResponse,
    TrendExplanationRequest,
)
from backend.app.services.alert_service import AlertService
from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.pipeline_service import PipelineService

logger = configure_logging()

GROUNDED_SYSTEM_INSTRUCTION = """You are the AMR-INTEL Clinical Epidemiological Intelligence Analyst.
You analyze verified World Health Organization (WHO) antimicrobial resistance surveillance outputs.

BINDING DATA INTEGRITY RULES:
1. Cite ONLY numbers, countries, WHO regions, years, percentages, denominators (n_tested),
   confidence intervals, Z-scores, slopes, AMR Risk Index values, and WHO publication dates
   explicitly provided inside <VERIFIED_SURVEILLANCE_DATA>.
2. NEVER invent, extrapolate, or estimate missing percentages, isolate counts, or medical statistics.
   If the user asks for a country, year, or metric absent from <VERIFIED_SURVEILLANCE_DATA>, explicitly
   state: "Not available in the verified AMR-INTEL dataset."
3. STRICT INDICATOR SEPARATION:
   - WHO_GHO_INDICATOR (SDG 3.d.2 MRSA & E. coli 3GCR) has NO raw isolate denominators; report country
     medians/IQRs or individual country percentages only. Never claim an isolate count for GHO SDG 3.d.2.
   - WHO_GHO_GASP_PAIRED (N. gonorrhoeae) pairs official proportions with official tested isolate counts
     (denominator-weighted pooled rates + Wilson 95% CI).
   - WHO_GLASS_LAB_SURVEILLANCE is kept strictly separate from WHO GHO indicators.
4. Always note confidence_tier and denominator_status (e.g., LOW_DENOMINATOR or INSUFFICIENT_DENOMINATOR)
   when interpreting early warning alerts.
5. Keep clinical stewardship recommendations aligned with the WHO AWaRe (Access, Watch, Reserve) framework
   and WHO Bacterial Priority Pathogens List (BPPL) 2024 without fabricating clinical trial outcomes.
6. Format responses in clean, concise GitHub-flavored Markdown with scannable headings and bullet points."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class GeminiIntelligenceService:
    def __init__(
        self,
        settings: Settings | None = None,
        analytics: AnalyticsService | None = None,
        alerts: AlertService | None = None,
        pipeline: PipelineService | None = None,
        mongo: MongoRepository | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.analytics = analytics or AnalyticsService()
        self.alerts = alerts or AlertService()
        self.pipeline = pipeline or PipelineService()
        self.mongo = mongo or MongoRepository()
        self._mem_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._model_cooldown_until: dict[str, float] = {}
        self._model_cooldown_seconds: float = 120.0

    def _manifest_fingerprint(self) -> str:
        if self.settings.manifest_path.exists():
            return hashlib.sha256(self.settings.manifest_path.read_bytes()).hexdigest()[:12]
        return "no-manifest"

    def _make_cache_key(self, feature: str, params: dict[str, Any]) -> str:
        canonical = json.dumps(
            {
                "feature": feature,
                "params": params,
                "model": self.settings.gemini_model,
                "manifest": self._manifest_fingerprint(),
                "live_key": self.settings.has_gemini_api_key,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

    def _is_cacheable_response(self, resp: GroundedAiResponse) -> bool:
        """
        Never cache failed/errored Gemini responses.
        When GEMINI_API_KEY is configured, only cache genuine GEMINI_LIVE outputs.
        """
        if resp.ai_connection_status in ("GEMINI_API_ERROR", "GEMINI_AUTH_FAILED"):
            return False
        if self.settings.has_gemini_api_key and not resp.gemini_invoked:
            return False
        return True

    def _is_valid_cached_doc(self, doc: dict[str, Any]) -> bool:
        status_val = doc.get("ai_connection_status")
        if status_val in ("GEMINI_API_ERROR", "GEMINI_AUTH_FAILED"):
            return False
        if self.settings.has_gemini_api_key and not bool(doc.get("gemini_invoked")):
            return False
        return True

    async def _get_cached(self, cache_key: str) -> GroundedAiResponse | None:
        now = time.time()
        entry = self._mem_cache.get(cache_key)
        if entry is not None:
            expires_at, doc = entry
            if now < expires_at and self._is_valid_cached_doc(doc):
                return GroundedAiResponse(**{**doc, "cache_hit": True})
            self._mem_cache.pop(cache_key, None)

        stored = await self.mongo.get_cached_ai_briefing(cache_key)
        if stored is not None and self._is_valid_cached_doc(stored):
            ttl = self.settings.gemini_cache_ttl_seconds
            self._mem_cache[cache_key] = (now + ttl, stored)
            return GroundedAiResponse(**{**stored, "cache_hit": True})
        return None

    async def _store_cache(self, resp: GroundedAiResponse) -> None:
        if not self._is_cacheable_response(resp):
            return
        doc = resp.model_dump()
        doc["cache_hit"] = False
        self._mem_cache[resp.cache_key] = (
            time.time() + self.settings.gemini_cache_ttl_seconds,
            doc,
        )
        await self.mongo.save_ai_briefing(doc)

    # ------------------------------------------------------------------
    # Official google-genai SDK Invocations (Unary + Streaming)
    # ------------------------------------------------------------------
    def _candidate_models(self) -> list[str]:
        """Return deduplicated configured Gemini models, prioritizing non-cooled-down models."""
        ordered: list[str] = []
        for m in [self.settings.gemini_model, *self.settings.gemini_fallback_models]:
            clean = (m or "").strip()
            if clean and clean not in ordered:
                ordered.append(clean)
        now = time.monotonic()
        healthy = [m for m in ordered if self._model_cooldown_until.get(m, 0.0) <= now]
        cooled = [m for m in ordered if m not in healthy]
        return healthy + cooled

    def _mark_model_cooldown(self, model: str) -> None:
        self._model_cooldown_until[model] = time.monotonic() + self._model_cooldown_seconds

    def _thinking_level_for_model(self, model: str) -> str | None:
        level = (self.settings.gemini_thinking_level or "").strip().lower()
        if not level:
            return None
        # Gemini 4 models & Gemini 3.8 Flash support low/medium/high (not minimal)
        if level == "minimal" and (model.startswith("gemini-4-") or model.startswith("gemini-3.8-")):
            return "low"
        return level

    def _create_genai_client(self, attempts: int = 1) -> Any:
        from google import genai

        retry_opts: dict[str, Any] = {"attempts": max(1, attempts)}
        if attempts > 1:
            retry_opts["initial_delay"] = 0.5
            retry_opts["max_delay"] = 2.0
        return genai.Client(
            api_key=self.settings.gemini_api_key.get_secret_value(),
            http_options={"retry_options": retry_opts},
        )

    def _generation_config(self, model: str, include_thinking: bool = True) -> dict[str, Any]:
        cfg: dict[str, Any] = {
            "max_output_tokens": self.settings.gemini_max_output_tokens,
        }
        if include_thinking:
            level = self._thinking_level_for_model(model)
            if level:
                cfg["thinking_level"] = level
        return cfg

    def _invoke_single_model_sync(self, client: Any, model: str, prompt: str, timeout_sec: float) -> str:
        if hasattr(client, "interactions"):
            try:
                interaction = client.interactions.create(
                    model=model,
                    input=prompt,
                    system_instruction=GROUNDED_SYSTEM_INSTRUCTION,
                    generation_config=self._generation_config(model, include_thinking=True),
                    store=False,
                    timeout=timeout_sec,
                )
            except Exception as exc:
                if "thinking" in str(exc).lower() and "400" in str(exc):
                    interaction = client.interactions.create(
                        model=model,
                        input=prompt,
                        system_instruction=GROUNDED_SYSTEM_INSTRUCTION,
                        generation_config=self._generation_config(model, include_thinking=False),
                        store=False,
                        timeout=timeout_sec,
                    )
                else:
                    raise
            text = getattr(interaction, "output_text", None)
            if text:
                return str(text).strip()
            raise RuntimeError(f"Gemini Interactions API returned empty output_text for {model}.")

        # Compatibility path for older google-genai releases without .interactions
        resp = client.models.generate_content(
            model=model,
            contents=prompt,
            config={
                "system_instruction": GROUNDED_SYSTEM_INSTRUCTION,
                "max_output_tokens": self.settings.gemini_max_output_tokens,
            },
        )
        text = getattr(resp, "text", None)
        if text:
            return str(text).strip()
        raise RuntimeError(f"Gemini generate_content returned empty text for {model}.")

    def _invoke_gemini_sync(self, prompt: str) -> tuple[str, str]:
        """Invoke official google-genai SDK with resilient multi-model failover."""
        candidates = self._candidate_models()
        # Use single-attempt SDK client when fallback models exist so 503/429 fail over fast
        client = self._create_genai_client(attempts=1 if len(candidates) > 1 else 2)
        deadline = time.monotonic() + self.settings.gemini_request_timeout_seconds
        last_exc: Exception | None = None

        for idx, model in enumerate(candidates):
            remaining = deadline - time.monotonic()
            if remaining <= 1.0:
                break
            has_more = idx < len(candidates) - 1
            per_model_timeout = min(18.0, remaining) if has_more else remaining
            try:
                text = self._invoke_single_model_sync(client, model, prompt, per_model_timeout)
                self._model_cooldown_until.pop(model, None)
                return text, model
            except Exception as exc:
                last_exc = exc
                ai_status, _svc_status, safe_reason = classify_gemini_exception(exc)
                if ai_status == "GEMINI_AUTH_FAILED":
                    raise
                self._mark_model_cooldown(model)
                if has_more:
                    logger.warning(
                        "Gemini model %s unavailable (%s); failing over to next candidate model",
                        model,
                        safe_reason,
                    )

        if last_exc is not None:
            raise last_exc
        raise TimeoutError("Gemini request budget exhausted across all candidate models.")

    def _iter_gemini_stream_sync(self, prompt: str):
        """Yield (model_used, text_delta) tuples from official google-genai SDK with failover."""
        candidates = self._candidate_models()
        client = self._create_genai_client(attempts=1 if len(candidates) > 1 else 2)
        deadline = time.monotonic() + self.settings.gemini_request_timeout_seconds
        last_exc: Exception | None = None

        for idx, model in enumerate(candidates):
            remaining = deadline - time.monotonic()
            if remaining <= 1.0:
                break
            has_more = idx < len(candidates) - 1
            per_model_timeout = min(18.0, remaining) if has_more else remaining
            emitted_any = False

            try:
                if hasattr(client, "interactions"):
                    try:
                        stream = client.interactions.create(
                            model=model,
                            input=prompt,
                            system_instruction=GROUNDED_SYSTEM_INSTRUCTION,
                            generation_config=self._generation_config(model, include_thinking=True),
                            store=False,
                            stream=True,
                            timeout=per_model_timeout,
                        )
                    except Exception as exc:
                        if "thinking" in str(exc).lower() and "400" in str(exc):
                            stream = client.interactions.create(
                                model=model,
                                input=prompt,
                                system_instruction=GROUNDED_SYSTEM_INSTRUCTION,
                                generation_config=self._generation_config(model, include_thinking=False),
                                store=False,
                                stream=True,
                                timeout=per_model_timeout,
                            )
                        else:
                            raise
                    for event in stream:
                        if getattr(event, "event_type", None) == "step.delta":
                            delta = getattr(event, "delta", None)
                            if getattr(delta, "type", None) == "text" and getattr(delta, "text", None):
                                emitted_any = True
                                yield model, str(delta.text)
                else:
                    for chunk in client.models.generate_content_stream(
                        model=model,
                        contents=prompt,
                        config={
                            "system_instruction": GROUNDED_SYSTEM_INSTRUCTION,
                            "max_output_tokens": self.settings.gemini_max_output_tokens,
                        },
                    ):
                        if getattr(chunk, "text", None):
                            emitted_any = True
                            yield model, str(chunk.text)

                if emitted_any:
                    self._model_cooldown_until.pop(model, None)
                    return
                raise RuntimeError(f"Gemini stream returned empty text for {model}.")
            except Exception as exc:
                last_exc = exc
                if emitted_any:
                    raise
                ai_status, _svc_status, safe_reason = classify_gemini_exception(exc)
                if ai_status == "GEMINI_AUTH_FAILED":
                    raise
                self._mark_model_cooldown(model)
                if has_more:
                    logger.warning(
                        "Gemini stream model %s unavailable (%s); failing over to next candidate model",
                        model,
                        safe_reason,
                    )

        if last_exc is not None:
            raise last_exc
        raise TimeoutError("Gemini streaming budget exhausted across all candidate models.")

    def _stream_gemini_sync(self, prompt: str) -> list[str]:
        """Collect text deltas (compatibility helper)."""
        return [delta for _model, delta in self._iter_gemini_stream_sync(prompt)]

    async def _run_grounded_generation(
        self,
        feature: str,
        cache_params: dict[str, Any],
        task_prompt: str,
        evidence: dict[str, Any],
        fallback_markdown: str,
        force_refresh: bool = False,
    ) -> GroundedAiResponse:
        cache_key = self._make_cache_key(feature, cache_params)
        if not force_refresh:
            cached = await self._get_cached(cache_key)
            if cached is not None:
                return cached

        full_prompt = (
            f"{task_prompt}\n\n"
            "<VERIFIED_SURVEILLANCE_DATA>\n"
            f"{json.dumps(evidence, separators=(',', ':'), ensure_ascii=False)}\n"
            "</VERIFIED_SURVEILLANCE_DATA>"
        )

        ai_mode = "DETERMINISTIC_GROUNDED_FALLBACK"
        ai_connection_status = "GEMINI_NOT_CONFIGURED"
        gemini_invoked = False
        model_used = self.settings.gemini_model
        notice: str | None = None
        content = fallback_markdown

        if self.settings.has_gemini_api_key:
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(self._invoke_gemini_sync, full_prompt),
                    timeout=self.settings.gemini_request_timeout_seconds,
                )
                if isinstance(result, tuple):
                    content, model_used = result
                else:
                    content = str(result)
                ai_mode = "GEMINI_LIVE"
                ai_connection_status = "GEMINI_CONNECTED"
                gemini_invoked = True
            except asyncio.TimeoutError:
                ai_connection_status = "GEMINI_API_ERROR"
                logger.warning("Gemini invocation timed out for %s", feature)
                notice = (
                    f"Gemini API timed out after {self.settings.gemini_request_timeout_seconds:.0f}s; "
                    "returning deterministic local fallback strictly derived from verified backend analytics."
                )
            except Exception as exc:
                ai_connection_status, _svc_status, safe_reason = classify_gemini_exception(exc)
                logger.warning("Gemini invocation fallback for %s (%s): %s", feature, ai_connection_status, safe_reason)
                notice = (
                    f"{safe_reason}; returning deterministic local fallback strictly derived "
                    "from verified backend analytics."
                )
        else:
            ai_connection_status = "GEMINI_NOT_CONFIGURED"
            notice = (
                "GEMINI_API_KEY is not configured in backend environment (.env); "
                "returning deterministic local fallback strictly derived from verified backend analytics."
            )

        resp = GroundedAiResponse(
            feature=feature,
            ai_mode=ai_mode,  # type: ignore[arg-type]
            ai_connection_status=ai_connection_status,  # type: ignore[arg-type]
            gemini_invoked=gemini_invoked,
            model_used=model_used,
            cache_hit=False,
            cache_key=cache_key,
            generated_at_utc=_utc_now_iso(),
            content_markdown=content,
            notice=notice,
            grounded_evidence=evidence,
        )
        await self._store_cache(resp)
        return resp

    # ------------------------------------------------------------------
    # Feature 1: AI-Generated Surveillance Briefing
    # ------------------------------------------------------------------
    async def build_briefing_context(self, req: BriefingRequest) -> tuple[dict[str, Any], str, str]:
        overview = await self.analytics.get_overview()
        trends = await self.analytics.get_trends(
            source_domain=req.source_domain,
            indicator_code=req.indicator_code,
            who_region_code=req.who_region_code,
            country_code=req.country_code,
        )
        alerts = await self.alerts.list_alerts(
            source_domain=req.source_domain,
            who_region_code=req.who_region_code,
            country_code=req.country_code,
            limit=8,
        )
        evidence = {
            "scope": req.model_dump(),
            "provenance": trends.provenance.model_dump(),
            "yearly_summary": trends.global_yearly_summary[-6:],
            "alert_totals": alerts.severity_counts,
            "top_alerts": [
                {
                    "alert_id": a.alert_id,
                    "country": f"{a.country_name} ({a.country_code})",
                    "region": a.who_region_code,
                    "pathogen": a.pathogen,
                    "antibiotic": a.antibiotic,
                    "latest_year": a.latest_year,
                    "latest_resistance_pct": a.latest_resistance_pct,
                    "trend_slope_pp_per_yr": a.trend_slope_pp_per_yr,
                    "anomaly_z_score": a.anomaly_z_score,
                    "amr_risk_index": a.amr_risk_index,
                    "severity": a.severity,
                    "confidence_tier": a.confidence_tier,
                    "denominator_status": a.denominator_status,
                }
                for a in alerts.alerts[:5]
            ],
            "glass_lab_records_count": overview.glass_lab_records_count,
        }

        latest_yr_row = trends.global_yearly_summary[-1] if trends.global_yearly_summary else {}
        top_lines = [
            f"- **{a['country']}** — {a['pathogen']} / {a['antibiotic']} ({a['latest_year']}): "
            f"**{a['latest_resistance_pct']}%**, Risk Index **{a['amr_risk_index']}** (`{a['severity']}`, `{a['confidence_tier']}`)"
            for a in evidence["top_alerts"]
        ]
        fallback = (
            f"### Verified AMR Surveillance Briefing ({req.source_domain})\n\n"
            f"- **Aggregation Basis**: `{trends.provenance.aggregation_method}` (Isolate denominator present: `{trends.provenance.has_isolate_denominator}`)\n"
            f"- **Latest WHO Publication Date**: `{trends.provenance.latest_who_publication_date or 'N/A'}`\n"
            f"- **Latest Annual Summary**: `{json.dumps(latest_yr_row)}`\n\n"
            f"#### Top Verified Early Warning Signals\n"
            + ("\n".join(top_lines) if top_lines else "- No actionable alerts matched the selected filter scope.")
        )
        task_prompt = (
            "Generate a concise epidemiological surveillance briefing summarizing the current resistance "
            "burden, recent multi-year trajectory, highest-priority early warning alerts, and WHO AWaRe "
            "stewardship priorities strictly from the verified data below."
        )
        return evidence, task_prompt, fallback

    async def generate_briefing(self, req: BriefingRequest) -> GroundedAiResponse:
        evidence, task_prompt, fallback = await self.build_briefing_context(req)
        return await self._run_grounded_generation(
            feature="surveillance_briefing",
            cache_params=req.model_dump(exclude={"force_refresh"}),
            task_prompt=task_prompt,
            evidence=evidence,
            fallback_markdown=fallback,
            force_refresh=req.force_refresh,
        )

    # ------------------------------------------------------------------
    # Feature 2: AMR Trend Explanation
    # ------------------------------------------------------------------
    async def explain_trend(self, req: TrendExplanationRequest) -> GroundedAiResponse:
        trends = await self.analytics.get_trends(
            source_domain=req.source_domain,
            indicator_code=req.indicator_code,
            antibiotic=req.antibiotic,
            country_code=req.country_code,
            who_region_code=req.who_region_code,
        )
        evidence = {
            "scope": req.model_dump(exclude={"force_refresh"}),
            "provenance": trends.provenance.model_dump(),
            "total_observations": trends.total_points,
            "yearly_summary": trends.global_yearly_summary,
            "sample_country_points": [
                p.model_dump() for p in trends.series[-12:]
            ],
        }
        yr_lines = [
            f"- **{y['year']}**: countries=`{y['countries']}`, "
            + (
                f"weighted=`{y['weighted_resistance_pct']}%` (95% CI `{y['wilson_ci95_low_pct']}–{y['wilson_ci95_high_pct']}%`, n=`{y['n_tested_total']}`)"
                if "weighted_resistance_pct" in y
                else f"median=`{y['median_pct']}%` (IQR `{y['q1_pct']}–{y['q3_pct']}%`)"
            )
            for y in trends.global_yearly_summary[-6:]
        ]
        fallback = (
            f"### Verified AMR Trend Analysis ({trends.provenance.source_domain})\n\n"
            f"- **Method**: `{trends.provenance.aggregation_method}`\n"
            f"- **Total Verified Points**: `{trends.total_points}`\n\n"
            f"#### Recent Yearly Trajectory\n"
            + ("\n".join(yr_lines) if yr_lines else "- No observations matched the selected trend filters.")
        )
        task_prompt = (
            "Explain the antimicrobial resistance trend in the verified dataset below. Highlight direction, "
            "inflection years, YoY velocity, regional spread, and statistical reliability (denominators or IQR)."
        )
        return await self._run_grounded_generation(
            feature="trend_explanation",
            cache_params=req.model_dump(exclude={"force_refresh"}),
            task_prompt=task_prompt,
            evidence=evidence,
            fallback_markdown=fallback,
            force_refresh=req.force_refresh,
        )

    # ------------------------------------------------------------------
    # Feature 3: Early Warning Alert Explanation
    # ------------------------------------------------------------------
    async def explain_alert(self, req: AlertExplanationRequest) -> GroundedAiResponse | None:
        detail = await self.alerts.get_alert_detail(req.alert_id)
        if detail is None:
            return None

        a = detail.alert
        evidence = {
            "alert": a.model_dump(),
            "risk_formula_breakdown": detail.risk_formula_breakdown,
            "historical_series": [
                {
                    "year": r.get("year"),
                    "resistance_pct": r.get("resistance_pct"),
                    "n_tested": r.get("n_tested"),
                    "annualized_yoy_delta_pp": r.get("annualized_yoy_delta_pp"),
                }
                for r in detail.historical_series
            ],
        }
        fallback = (
            f"### Verified Early Warning Explanation — `{a.alert_id}`\n\n"
            f"- **Target**: **{a.country_name} ({a.country_code})** | {a.pathogen} — {a.antibiotic} ({a.specimen_type})\n"
            f"- **Severity & Risk Index**: `{a.severity}` | **{a.amr_risk_index} / 100** (`confidence_tier={a.confidence_tier}`)\n"
            f"- **Observed Burden ({a.latest_year})**: **{a.latest_resistance_pct}%** "
            f"(Historical mean: `{a.historical_mean_pct}%`, Slope: `{a.trend_slope_pp_per_yr} pp/yr`, Z-score: `{a.anomaly_z_score}`)\n"
            f"- **Formula Decomposition**: Burden `B={a.subscore_burden_b}`, Trend `T={a.subscore_trend_t}`, "
            f"Anomaly `A={a.subscore_anomaly_a}`, Criticality `C={a.subscore_criticality_c}` "
            f"(WHO BPPL `{a.bppl_priority_tier}`, AWaRe `{a.aware_category}`)\n"
            f"- **Denominator Status**: `{a.denominator_status}`"
            + (f" (`n_tested={a.n_tested_latest}`)" if a.n_tested_latest is not None else "")
            + f"\n- **Trigger Evidence**: {a.trigger_summary}"
        )
        task_prompt = (
            "Provide a clinical & epidemiological explanation for this verified early warning alert, "
            "explaining why the AMR Risk Index triggered, statistical caveats (denominator/history), "
            "and actionable WHO AWaRe antimicrobial stewardship & IPC next steps."
        )
        return await self._run_grounded_generation(
            feature="alert_explanation",
            cache_params={"alert_id": req.alert_id},
            task_prompt=task_prompt,
            evidence=evidence,
            fallback_markdown=fallback,
            force_refresh=req.force_refresh,
        )

    # ------------------------------------------------------------------
    # Feature 4: Natural-Language AMR Copilot
    # ------------------------------------------------------------------
    async def build_copilot_context(self, req: CopilotRequest) -> tuple[dict[str, Any], str, str]:
        q_lower = req.question.lower()
        overview = await self.analytics.get_overview()
        profiles = await self.mongo.get_country_profiles()

        # Dynamically match mentioned country names/ISO-3 codes from verified profiles
        matched_profiles = []
        if req.country_code:
            p = await self.mongo.get_country_profile(req.country_code)
            if p:
                matched_profiles.append(p)
        else:
            for p in profiles:
                cname = str(p.get("country_name") or "").lower()
                ccode = str(p.get("country_code") or "").lower()
                if (cname and len(cname) >= 4 and cname in q_lower) or f" {ccode} " in f" {q_lower} ":
                    matched_profiles.append(p)
                if len(matched_profiles) >= 3:
                    break

        alerts = await self.alerts.list_alerts(
            who_region_code=req.who_region_code,
            country_code=req.country_code or (matched_profiles[0]["country_code"] if len(matched_profiles) == 1 else None),
            limit=8,
        )

        evidence = {
            "user_question": req.question,
            "countries_monitored": overview.countries_monitored,
            "sdg3d2_indicators": [b.model_dump() for b in overview.sdg3d2_indicators],
            "gasp_antibiotic_summaries": [b.model_dump() for b in overview.gasp_antibiotic_summaries],
            "glass_lab_records_count": overview.glass_lab_records_count,
            "alert_summary": overview.alert_summary,
            "matched_country_profiles": matched_profiles,
            "relevant_alerts": [
                {
                    "alert_id": a.alert_id,
                    "country": f"{a.country_name} ({a.country_code})",
                    "source_domain": a.source_domain,
                    "pathogen": a.pathogen,
                    "antibiotic": a.antibiotic,
                    "latest_year": a.latest_year,
                    "latest_resistance_pct": a.latest_resistance_pct,
                    "amr_risk_index": a.amr_risk_index,
                    "severity": a.severity,
                    "confidence_tier": a.confidence_tier,
                }
                for a in alerts.alerts[:6]
            ],
        }

        country_summary = ""
        if matched_profiles:
            lines = [
                f"- **{p['country_name']} ({p['country_code']}, {p['who_region_code']})**: "
                f"Max Risk Index `{p['max_amr_risk_index']}`, Active Alerts `{p['active_alert_count']}` "
                f"(SDG 3.d.2 keys: `{list(p.get('sdg3d2_indicators', {}).keys())}`, "
                f"WHO-GASP antibiotics: `{list(p.get('gasp_surveillance', {}).keys())}`)"
                for p in matched_profiles
            ]
            country_summary = "\n#### Matched Verified Country Profiles\n" + "\n".join(lines) + "\n"

        fallback = (
            f"### AMR-INTEL Grounded Copilot Response\n\n"
            f"**Question**: {req.question}\n\n"
            f"- **Verified Surveillance Scope**: `{overview.countries_monitored}` countries monitored across "
            f"WHO GHO SDG 3.d.2 (`AMR_INFECT_MRSA`, `AMR_INFECT_ECOLI`) and WHO-GASP *N. gonorrhoeae* (`5` antibiotics); "
            f"GLASS Lab exports currently loaded: `{overview.glass_lab_records_count}`.\n"
            f"- **Active Early Warning Queue**: `{overview.alert_summary['total_actionable']}` total alerts "
            f"(`{overview.alert_summary['CRITICAL']}` CRITICAL, `{overview.alert_summary['HIGH']}` HIGH, "
            f"`{overview.alert_summary['ELEVATED']}` ELEVATED).\n"
            f"{country_summary}"
        )
        task_prompt = (
            f"Answer the following epidemiology/surveillance question strictly using the verified backend "
            f"data provided below. Never invent missing statistics.\n\nQuestion: {req.question}"
        )
        return evidence, task_prompt, fallback

    async def ask_copilot(self, req: CopilotRequest) -> GroundedAiResponse:
        evidence, task_prompt, fallback = await self.build_copilot_context(req)
        return await self._run_grounded_generation(
            feature="amr_copilot",
            cache_params=req.model_dump(exclude={"force_refresh"}),
            task_prompt=task_prompt,
            evidence=evidence,
            fallback_markdown=fallback,
            force_refresh=req.force_refresh,
        )

    # ------------------------------------------------------------------
    # Feature 5: Executive Report Generation
    # ------------------------------------------------------------------
    async def generate_executive_report(self, req: ExecutiveReportRequest) -> GroundedAiResponse:
        overview = await self.analytics.get_overview()
        provenance = await self.pipeline.get_dataset_provenance()
        alerts = await self.alerts.list_alerts(who_region_code=req.who_region_code, limit=10)

        evidence = {
            "audience": req.audience,
            "who_region_filter": req.who_region_code or "GLOBAL",
            "countries_monitored": overview.countries_monitored,
            "sdg3d2_indicators": [b.model_dump() for b in overview.sdg3d2_indicators],
            "gasp_antibiotic_summaries": [b.model_dump() for b in overview.gasp_antibiotic_summaries],
            "glass_lab_records_count": overview.glass_lab_records_count,
            "alert_summary": overview.alert_summary,
            "aware_catalog_breakdown": overview.aware_catalog_breakdown,
            "bppl_priority_breakdown": overview.bppl_priority_breakdown,
            "top_alerts": [
                {
                    "alert_id": a.alert_id,
                    "country": f"{a.country_name} ({a.country_code})",
                    "region": a.who_region_code,
                    "pathogen": a.pathogen,
                    "antibiotic": a.antibiotic,
                    "latest_year": a.latest_year,
                    "latest_resistance_pct": a.latest_resistance_pct,
                    "amr_risk_index": a.amr_risk_index,
                    "severity": a.severity,
                    "confidence_tier": a.confidence_tier,
                }
                for a in alerts.alerts[:8]
            ],
            "verified_datasets": [
                {
                    "dataset_id": d["dataset_id"],
                    "source_domain": d["source_domain"],
                    "record_count": d["record_count"],
                    "source_publication_date": d["source_publication_date"],
                }
                for d in provenance.datasets
            ],
        }

        sdg_lines = [
            f"- **{b.indicator_code}** ({b.pathogen}, {b.latest_year}): median **{b.global_median_pct}%** "
            f"(IQR {b.global_q1_pct}–{b.global_q3_pct}%, {b.reporting_countries_latest} countries)"
            for b in overview.sdg3d2_indicators
        ]
        gasp_lines = [
            f"- **{b.antibiotic}** ({b.latest_year}): weighted **{b.global_weighted_pct}%** "
            f"(`n_tested={b.total_tested_isolates_latest:,}` across {b.reporting_countries_latest} countries)"
            for b in overview.gasp_antibiotic_summaries
        ]
        fallback = (
            f"# AMR-INTEL Executive Surveillance Report ({req.audience})\n\n"
            f"**Scope**: `{req.who_region_code or 'GLOBAL'}` | **Countries Monitored**: `{overview.countries_monitored}`\n\n"
            f"## 1. WHO GHO SDG 3.d.2 Bloodstream Indicators (Median / IQR)\n" + "\n".join(sdg_lines) + "\n\n"
            f"## 2. WHO-GASP *N. gonorrhoeae* Surveillance (Denominator-Weighted)\n" + "\n".join(gasp_lines) + "\n\n"
            f"## 3. Early Warning Summary\n"
            f"- Total Actionable Alerts: **{overview.alert_summary['total_actionable']}** "
            f"(`CRITICAL`: {overview.alert_summary['CRITICAL']}, `HIGH`: {overview.alert_summary['HIGH']}, `ELEVATED`: {overview.alert_summary['ELEVATED']})\n"
            f"- WHO GLASS Laboratory Exports Loaded: `{overview.glass_lab_records_count}`\n"
        )
        task_prompt = (
            f"Draft a formal executive AMR surveillance report tailored for `{req.audience}` covering: "
            "1) Executive Summary, 2) WHO GHO SDG 3.d.2 Bloodstream Resistance Overview (explicitly noting median/IQR), "
            "3) WHO-GASP Denominator-Weighted Gonococcal Resistance Overview, 4) Priority Early Warning Hotspots, "
            "and 5) WHO AWaRe Stewardship & Surveillance Recommendations."
        )
        return await self._run_grounded_generation(
            feature="executive_report",
            cache_params=req.model_dump(exclude={"force_refresh"}),
            task_prompt=task_prompt,
            evidence=evidence,
            fallback_markdown=fallback,
            force_refresh=req.force_refresh,
        )

    # ------------------------------------------------------------------
    # Server-Sent Events (SSE) Streaming Support
    # ------------------------------------------------------------------
    async def stream_grounded_response(
        self,
        feature: str,
        cache_params: dict[str, Any],
        task_prompt: str,
        evidence: dict[str, Any],
        fallback_markdown: str,
        force_refresh: bool = False,
    ) -> AsyncIterator[str]:
        """Yield SSE frames (`data: {...}\n\n`) for streaming AI responses."""
        cache_key = self._make_cache_key(feature, cache_params)

        if not force_refresh:
            cached = await self._get_cached(cache_key)
            if cached is not None:
                yield f"data: {json.dumps({'type': 'metadata', 'ai_mode': cached.ai_mode, 'ai_connection_status': cached.ai_connection_status, 'gemini_invoked': cached.gemini_invoked, 'cache_hit': True, 'model_used': cached.model_used, 'cache_key': cache_key, 'notice': cached.notice})}\n\n"
                yield f"data: {json.dumps({'type': 'chunk', 'text': cached.content_markdown})}\n\n"
                yield f"data: {json.dumps({'type': 'done', 'cache_hit': True, 'grounded_evidence': cached.grounded_evidence})}\n\n"
                return

        full_prompt = (
            f"{task_prompt}\n\n"
            "<VERIFIED_SURVEILLANCE_DATA>\n"
            f"{json.dumps(evidence, separators=(',', ':'), ensure_ascii=False)}\n"
            "</VERIFIED_SURVEILLANCE_DATA>"
        )

        ai_mode = "DETERMINISTIC_GROUNDED_FALLBACK"
        ai_connection_status = "GEMINI_NOT_CONFIGURED"
        gemini_invoked = False
        model_used = self.settings.gemini_model
        notice: str | None = None
        assembled: list[str] = []

        if self.settings.has_gemini_api_key:
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

            def _stream_worker() -> None:
                try:
                    for item in self._iter_gemini_stream_sync(full_prompt):
                        if isinstance(item, tuple):
                            used_m, piece = item
                        else:
                            used_m, piece = self.settings.gemini_model, str(item)
                        if piece:
                            loop.call_soon_threadsafe(queue.put_nowait, ("chunk", (used_m, piece)))
                    loop.call_soon_threadsafe(queue.put_nowait, ("end", None))
                except Exception as exc:
                    loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))

            worker = threading.Thread(target=_stream_worker, daemon=True)
            worker.start()

            deadline = time.monotonic() + self.settings.gemini_request_timeout_seconds
            emitted_metadata = False

            try:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise asyncio.TimeoutError()
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=remaining)

                    if kind == "chunk":
                        used_m, piece = payload
                        if not emitted_metadata:
                            ai_mode = "GEMINI_LIVE"
                            ai_connection_status = "GEMINI_CONNECTED"
                            gemini_invoked = True
                            model_used = str(used_m)
                            emitted_metadata = True
                            yield f"data: {json.dumps({'type': 'metadata', 'ai_mode': ai_mode, 'ai_connection_status': ai_connection_status, 'gemini_invoked': True, 'cache_hit': False, 'model_used': model_used, 'cache_key': cache_key, 'notice': None})}\n\n"
                        assembled.append(str(piece))
                        yield f"data: {json.dumps({'type': 'chunk', 'text': str(piece)})}\n\n"
                    elif kind == "error":
                        raise payload
                    elif kind == "end":
                        break
            except asyncio.TimeoutError:
                if not emitted_metadata:
                    ai_connection_status = "GEMINI_API_ERROR"
                    logger.warning("Gemini streaming timed out for %s", feature)
                    notice = (
                        f"Gemini streaming timed out after {self.settings.gemini_request_timeout_seconds:.0f}s; "
                        "streamed deterministic local fallback."
                    )
            except Exception as exc:
                if not emitted_metadata:
                    ai_connection_status, _svc_status, safe_reason = classify_gemini_exception(exc)
                    logger.warning("Gemini streaming fallback for %s (%s): %s", feature, ai_connection_status, safe_reason)
                    notice = f"{safe_reason}; streamed deterministic local fallback."

            if not emitted_metadata:
                if not notice:
                    ai_connection_status = "GEMINI_API_ERROR"
                    notice = "Gemini stream returned empty text; streamed deterministic local fallback."
                fallback_chunks = [part + "\n" for part in fallback_markdown.splitlines()]
                yield f"data: {json.dumps({'type': 'metadata', 'ai_mode': ai_mode, 'ai_connection_status': ai_connection_status, 'gemini_invoked': False, 'cache_hit': False, 'model_used': model_used, 'cache_key': cache_key, 'notice': notice})}\n\n"
                for piece in fallback_chunks:
                    assembled.append(piece)
                    yield f"data: {json.dumps({'type': 'chunk', 'text': piece})}\n\n"
                    await asyncio.sleep(0)
        else:
            ai_connection_status = "GEMINI_NOT_CONFIGURED"
            notice = "GEMINI_API_KEY not configured in .env; streamed deterministic local fallback."
            fallback_chunks = [part + "\n" for part in fallback_markdown.splitlines()]
            yield f"data: {json.dumps({'type': 'metadata', 'ai_mode': ai_mode, 'ai_connection_status': ai_connection_status, 'gemini_invoked': False, 'cache_hit': False, 'model_used': model_used, 'cache_key': cache_key, 'notice': notice})}\n\n"
            for piece in fallback_chunks:
                assembled.append(piece)
                yield f"data: {json.dumps({'type': 'chunk', 'text': piece})}\n\n"
                await asyncio.sleep(0)

        final_text = "".join(assembled).strip()
        resp = GroundedAiResponse(
            feature=feature,
            ai_mode=ai_mode,  # type: ignore[arg-type]
            ai_connection_status=ai_connection_status,  # type: ignore[arg-type]
            gemini_invoked=gemini_invoked,
            model_used=model_used,
            cache_hit=False,
            cache_key=cache_key,
            generated_at_utc=_utc_now_iso(),
            content_markdown=final_text,
            notice=notice,
            grounded_evidence=evidence,
        )
        await self._store_cache(resp)
        yield f"data: {json.dumps({'type': 'done', 'cache_hit': False, 'grounded_evidence': evidence})}\n\n"
