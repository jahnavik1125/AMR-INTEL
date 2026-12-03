"""
AMR-INTEL — Surveillance Analytics Service (Phase 3)

Combines verified Cassandra time-series, MongoDB catalogs/profiles, Spark SQL
Parquet analytics, and MapReduce rollups while strictly enforcing non-combination
of incompatible surveillance domains and statistically valid denominator math.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from backend.app.repositories.cassandra_repo import CassandraRepository
from backend.app.repositories.mongo_repo import MongoRepository
from backend.app.repositories.spark_sql_repo import SparkSqlRepository
from backend.app.schemas.common import ProvenanceNote
from backend.app.schemas.overview import IndicatorOverviewBlock, OverviewResponse
from backend.app.schemas.surveillance import (
    AnomaliesResponse,
    AnomalyRecord,
    ComparisonResponse,
    GeoCountryDatum,
    GeoResponse,
    HeatmapCell,
    HeatmapResponse,
    TrendPoint,
    TrendsResponse,
)

Z_95 = 1.959963984540054


def _percentile(sorted_vals: list[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _wilson_ci_95(resistant: int, tested: int) -> tuple[float, float]:
    if tested <= 0:
        return 0.0, 0.0
    p = resistant / tested
    z2 = Z_95 * Z_95
    denom = 1.0 + z2 / tested
    center = (p + z2 / (2.0 * tested)) / denom
    half = (Z_95 * math.sqrt((p * (1.0 - p)) / tested + z2 / (4.0 * tested * tested))) / denom
    return round(max(0.0, (center - half) * 100.0), 4), round(min(100.0, (center + half) * 100.0), 4)


def _denom_status(n_tested: int) -> str:
    if n_tested >= 30:
        return "VALID_CLSI_30_PLUS"
    if n_tested >= 10:
        return "LOW_DENOMINATOR_10_TO_29"
    return "INSUFFICIENT_UNDER_10"


class AnalyticsService:
    def __init__(
        self,
        cass_repo: CassandraRepository | None = None,
        mongo_repo: MongoRepository | None = None,
        spark_repo: SparkSqlRepository | None = None,
    ) -> None:
        self.cass = cass_repo or CassandraRepository()
        self.mongo = mongo_repo or MongoRepository()
        self.spark = spark_repo or SparkSqlRepository()

    async def get_overview(self) -> OverviewResponse:
        gho_rows = await self.cass.get_all_gho_rows()
        gasp_rows = await self.cass.get_all_gasp_rows()
        glass_rows = await self.cass.get_glass_lab_timeseries()
        alerts = await self.mongo.list_alert_investigations()
        countries = await self.mongo.get_country_profiles()
        aware = await self.mongo.get_aware_catalog()
        pathogens = await self.mongo.get_pathogen_catalog()

        # 1. Strictly separated WHO GHO SDG 3.d.2 indicator summaries (Median/IQR only)
        sdg_blocks: list[IndicatorOverviewBlock] = []
        by_ind: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in gho_rows:
            by_ind[r["indicator_code"]].append(r)

        for code, rows in sorted(by_ind.items()):
            latest_yr = max(r["year"] for r in rows)
            latest_rows = [r for r in rows if r["year"] == latest_yr]
            vals = sorted(float(r["resistance_pct"]) for r in latest_rows)
            sample = latest_rows[0]
            sdg_blocks.append(
                IndicatorOverviewBlock(
                    source_domain="WHO_GHO_INDICATOR",
                    indicator_code=code,
                    indicator_name=str(sample.get("indicator_name") or code),
                    pathogen=str(sample["pathogen"]),
                    antibiotic=str(sample["antibiotic"]),
                    specimen_type=str(sample["specimen_type"]),
                    aggregation_method="country_median_iqr_no_isolate_denominator",
                    has_isolate_denominator=False,
                    latest_year=latest_yr,
                    reporting_countries_latest=len({r["country_code"] for r in latest_rows}),
                    total_observations=len(rows),
                    global_median_pct=round(_percentile(vals, 0.50), 2),
                    global_q1_pct=round(_percentile(vals, 0.25), 2),
                    global_q3_pct=round(_percentile(vals, 0.75), 2),
                    latest_who_publication_date=max(
                        str(r.get("who_publication_date") or "") for r in rows
                    ),
                )
            )

        # 2. Strictly separated WHO-GASP N. gonorrhoeae summaries (Denominator-weighted)
        gasp_blocks: list[IndicatorOverviewBlock] = []
        by_ab: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in gasp_rows:
            by_ab[r["antibiotic"]].append(r)

        for ab, rows in sorted(by_ab.items()):
            latest_yr = max(r["year"] for r in rows)
            latest_rows = [r for r in rows if r["year"] == latest_yr]
            tot_n = sum(int(r["n_tested"]) for r in latest_rows)
            tot_r = sum(int(r["n_resistant"]) for r in latest_rows)
            sample = latest_rows[0]
            gasp_blocks.append(
                IndicatorOverviewBlock(
                    source_domain="WHO_GHO_GASP_PAIRED",
                    indicator_code=str(sample["indicator_code"]),
                    indicator_name=f"WHO-GASP N. gonorrhoeae — {ab}",
                    pathogen="Neisseria gonorrhoeae",
                    antibiotic=ab,
                    specimen_type=str(sample["specimen_type"]),
                    aggregation_method="denominator_weighted_pooled_rate",
                    has_isolate_denominator=True,
                    latest_year=latest_yr,
                    reporting_countries_latest=len({r["country_code"] for r in latest_rows}),
                    total_observations=len(rows),
                    global_weighted_pct=round(100.0 * tot_r / tot_n, 2) if tot_n > 0 else None,
                    total_tested_isolates_latest=tot_n,
                    latest_who_publication_date=max(
                        str(r.get("who_publication_date") or "") for r in rows
                    ),
                )
            )

        sev_counts = Counter(a.get("severity", "UNKNOWN") for a in alerts)
        aware_counts = Counter(d.get("aware_category", "Unknown") for d in aware)
        bppl_counts = Counter(p.get("priority_tier", "OTHER") for p in pathogens)

        top_critical = [
            {
                "alert_id": a["alert_id"],
                "severity": a["severity"],
                "amr_risk_index": a["amr_risk_index"],
                "source_domain": a["source_domain"],
                "country_code": a["country_code"],
                "country_name": a["country_name"],
                "who_region_code": a["who_region_code"],
                "pathogen": a["pathogen"],
                "antibiotic": a["antibiotic"],
                "latest_year": a["latest_year"],
                "latest_resistance_pct": a["latest_resistance_pct"],
                "trend_slope_pp_per_yr": a.get("trend_slope_pp_per_yr"),
                "anomaly_z_score": a.get("anomaly_z_score"),
                "confidence_tier": a["confidence_tier"],
                "triage_status": a.get("triage_status", "OPEN"),
            }
            for a in alerts
            if a.get("severity") in ("CRITICAL", "HIGH")
        ][:8]

        return OverviewResponse(
            generated_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            countries_monitored=len(countries),
            sdg3d2_indicators=sdg_blocks,
            gasp_antibiotic_summaries=gasp_blocks,
            glass_lab_records_count=len(glass_rows),
            glass_lab_notice=(
                "Verified WHO GLASS laboratory isolate exports loaded."
                if glass_rows
                else "0 WHO GLASS lab exports imported yet (no synthetic records fabricated; use data/scripts/import_glass_lab.py to import official GLASS Dashboard CSV exports)."
            ),
            alert_summary={
                "total_actionable": len(alerts),
                "CRITICAL": sev_counts.get("CRITICAL", 0),
                "HIGH": sev_counts.get("HIGH", 0),
                "ELEVATED": sev_counts.get("ELEVATED", 0),
                "OPEN": sum(1 for a in alerts if a.get("triage_status", "OPEN") == "OPEN"),
            },
            aware_catalog_breakdown=dict(aware_counts),
            bppl_priority_breakdown=dict(bppl_counts),
            top_critical_alerts=top_critical,
        )

    async def get_trends(
        self,
        source_domain: str = "WHO_GHO_INDICATOR",
        indicator_code: str | None = None,
        antibiotic: str | None = None,
        country_code: str | None = None,
        who_region_code: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> TrendsResponse:
        if source_domain == "WHO_GHO_INDICATOR":
            code = (indicator_code or "AMR_INFECT_ECOLI").upper()
            rows = await self.cass.get_gho_timeseries(
                indicator_code=code,
                country_code=country_code,
                who_region_code=who_region_code,
                year_from=year_from,
                year_to=year_to,
            )
            series = [
                TrendPoint(
                    year=int(r["year"]),
                    country_code=r["country_code"],
                    country_name=r["country_name"],
                    who_region_code=r["who_region_code"],
                    who_region_name=r["who_region_name"],
                    source_domain="WHO_GHO_INDICATOR",
                    indicator_code=r["indicator_code"],
                    pathogen=r["pathogen"],
                    antibiotic=r["antibiotic"],
                    specimen_type=r["specimen_type"],
                    resistance_pct=float(r["resistance_pct"]),
                    rolling_3yr_pct=r.get("rolling_3yr_avg_pct"),
                    annualized_yoy_delta_pp=r.get("annualized_yoy_delta_pp"),
                    regional_percentile_rank=r.get("regional_percentile_rank"),
                    has_isolate_denominator=False,
                    denominator_status=r["denominator_status"],
                    who_publication_date=r.get("who_publication_date"),
                )
                for r in rows
            ]

            # Build strictly non-fabricated yearly median/IQR summary from filtered rows
            by_yr: dict[int, list[float]] = defaultdict(list)
            for p in series:
                by_yr[p.year].append(p.resistance_pct)
            yearly = []
            for yr in sorted(by_yr):
                sv = sorted(by_yr[yr])
                yearly.append(
                    {
                        "year": yr,
                        "countries": len(sv),
                        "median_pct": round(_percentile(sv, 0.50), 2),
                        "q1_pct": round(_percentile(sv, 0.25), 2),
                        "q3_pct": round(_percentile(sv, 0.75), 2),
                        "aggregation_method": "country_median_iqr_no_isolate_denominator",
                    }
                )

            pub_date = max((p.who_publication_date or "" for p in series), default=None) or None
            return TrendsResponse(
                provenance=ProvenanceNote(
                    source_domain="WHO_GHO_INDICATOR",
                    aggregation_method="country_median_iqr_no_isolate_denominator",
                    has_isolate_denominator=False,
                    note=f"Strictly isolated to WHO GHO indicator {code}. Country medians & IQR reported (no raw isolate counts in WHO GHO OData).",
                    latest_who_publication_date=pub_date,
                ),
                filters_applied={
                    "source_domain": source_domain,
                    "indicator_code": code,
                    "country_code": country_code,
                    "who_region_code": who_region_code,
                    "year_from": year_from,
                    "year_to": year_to,
                },
                total_points=len(series),
                series=series,
                global_yearly_summary=yearly,
            )

        if source_domain == "WHO_GHO_GASP_PAIRED":
            ab = antibiotic or "Ciprofloxacin"
            rows = await self.cass.get_gasp_timeseries(
                antibiotic=ab,
                country_code=country_code,
                who_region_code=who_region_code,
                year_from=year_from,
                year_to=year_to,
            )
            series = [
                TrendPoint(
                    year=int(r["year"]),
                    country_code=r["country_code"],
                    country_name=r["country_name"],
                    who_region_code=r["who_region_code"],
                    who_region_name=r["who_region_name"],
                    source_domain="WHO_GHO_GASP_PAIRED",
                    indicator_code=r["indicator_code"],
                    pathogen=r["pathogen"],
                    antibiotic=r["antibiotic"],
                    specimen_type=r["specimen_type"],
                    resistance_pct=float(r["resistance_pct"]),
                    rolling_3yr_pct=r.get("rolling_3yr_weighted_pct"),
                    annualized_yoy_delta_pp=r.get("annualized_yoy_delta_pp"),
                    regional_percentile_rank=r.get("regional_percentile_rank"),
                    has_isolate_denominator=True,
                    n_tested=int(r["n_tested"]),
                    n_resistant=int(r["n_resistant"]),
                    wilson_ci95_low_pct=float(r["wilson_ci95_low_pct"]),
                    wilson_ci95_high_pct=float(r["wilson_ci95_high_pct"]),
                    denominator_status=r["denominator_status"],
                    who_publication_date=r.get("who_publication_date"),
                )
                for r in rows
            ]

            by_yr_counts: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
            for p in series:
                by_yr_counts[p.year][0] += int(p.n_tested or 0)
                by_yr_counts[p.year][1] += int(p.n_resistant or 0)
                by_yr_counts[p.year][2] += 1
            yearly = []
            for yr in sorted(by_yr_counts):
                nt, nr, cnt = by_yr_counts[yr]
                lo, hi = _wilson_ci_95(nr, nt)
                yearly.append(
                    {
                        "year": yr,
                        "countries": cnt,
                        "n_tested_total": nt,
                        "n_resistant_total": nr,
                        "weighted_resistance_pct": round(100.0 * nr / nt, 2) if nt > 0 else 0.0,
                        "wilson_ci95_low_pct": lo,
                        "wilson_ci95_high_pct": hi,
                        "denominator_status": _denom_status(nt),
                        "aggregation_method": "denominator_weighted_pooled_rate",
                    }
                )

            pub_date = max((p.who_publication_date or "" for p in series), default=None) or None
            return TrendsResponse(
                provenance=ProvenanceNote(
                    source_domain="WHO_GHO_GASP_PAIRED",
                    aggregation_method="denominator_weighted_pooled_rate",
                    has_isolate_denominator=True,
                    note=f"WHO-GASP N. gonorrhoeae ({ab}) paired with official GASP_ISOLATESTESTED_NUMBER denominators.",
                    latest_who_publication_date=pub_date,
                ),
                filters_applied={
                    "source_domain": source_domain,
                    "antibiotic": ab,
                    "country_code": country_code,
                    "who_region_code": who_region_code,
                    "year_from": year_from,
                    "year_to": year_to,
                },
                total_points=len(series),
                series=series,
                global_yearly_summary=yearly,
            )

        # WHO_GLASS_LAB_SURVEILLANCE (never fabricated)
        glass_rows = await self.cass.get_glass_lab_timeseries(
            antibiotic=antibiotic, country_code=country_code
        )
        return TrendsResponse(
            provenance=ProvenanceNote(
                source_domain="WHO_GLASS_LAB_SURVEILLANCE",
                aggregation_method="denominator_weighted_pooled_rate",
                has_isolate_denominator=True,
                note="Official WHO GLASS laboratory isolate dataset (0 records unless imported via import_glass_lab.py).",
            ),
            filters_applied={"source_domain": source_domain, "antibiotic": antibiotic, "country_code": country_code},
            total_points=len(glass_rows),
            series=[],
            global_yearly_summary=[],
        )

    async def get_geo(
        self,
        source_domain: str = "WHO_GHO_INDICATOR",
        indicator_code: str = "AMR_INFECT_ECOLI",
        antibiotic: str = "Ciprofloxacin",
        year: int | None = None,
    ) -> GeoResponse:
        signals = await self.spark.read_early_warning_signals()
        if source_domain == "WHO_GHO_INDICATOR":
            code = indicator_code.upper()
            rows = await self.cass.get_gho_timeseries(indicator_code=code)
            sig_lookup = {
                s["country_code"]: s
                for s in signals
                if s["source_domain"] == "WHO_GHO_INDICATOR" and s["indicator_code"] == code
            }
            label = code
            agg_method = "country_median_iqr_no_isolate_denominator"
            has_denom = False
        else:
            rows = await self.cass.get_gasp_timeseries(antibiotic=antibiotic)
            sig_lookup = {
                s["country_code"]: s
                for s in signals
                if s["source_domain"] == "WHO_GHO_GASP_PAIRED"
                and s["antibiotic"].lower() == antibiotic.lower()
            }
            label = f"WHO-GASP N. gonorrhoeae ({antibiotic})"
            agg_method = "denominator_weighted_pooled_rate"
            has_denom = True

        # Pick requested year or each country's latest available year within this single stratum
        selected_by_country: dict[str, dict[str, Any]] = {}
        for r in rows:
            if year is not None and int(r["year"]) != year:
                continue
            cc = r["country_code"]
            if cc not in selected_by_country or int(r["year"]) > int(selected_by_country[cc]["year"]):
                selected_by_country[cc] = r

        countries: list[GeoCountryDatum] = []
        reg_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for cc, r in sorted(selected_by_country.items()):
            sig = sig_lookup.get(cc)
            datum = GeoCountryDatum(
                country_code=cc,
                country_name=r["country_name"],
                who_region_code=r["who_region_code"],
                who_region_name=r["who_region_name"],
                year=int(r["year"]),
                resistance_pct=float(r["resistance_pct"]),
                amr_risk_index=float(sig["amr_risk_index"]) if sig else None,
                severity=str(sig["severity"]) if sig else None,
                has_isolate_denominator=has_denom,
                n_tested=int(r["n_tested"]) if has_denom and r.get("n_tested") is not None else None,
                wilson_ci95_low_pct=float(r["wilson_ci95_low_pct"]) if has_denom else None,
                wilson_ci95_high_pct=float(r["wilson_ci95_high_pct"]) if has_denom else None,
                denominator_status=r["denominator_status"],
                who_publication_date=r.get("who_publication_date"),
            )
            countries.append(datum)
            reg_buckets[r["who_region_code"]].append(r)

        regional_summary = []
        for reg_code, rlist in sorted(reg_buckets.items()):
            reg_name = rlist[0]["who_region_name"]
            if has_denom:
                nt = sum(int(x["n_tested"]) for x in rlist)
                nr = sum(int(x["n_resistant"]) for x in rlist)
                lo, hi = _wilson_ci_95(nr, nt)
                regional_summary.append(
                    {
                        "who_region_code": reg_code,
                        "who_region_name": reg_name,
                        "countries": len(rlist),
                        "n_tested_total": nt,
                        "n_resistant_total": nr,
                        "weighted_resistance_pct": round(100.0 * nr / nt, 2) if nt else 0.0,
                        "wilson_ci95_low_pct": lo,
                        "wilson_ci95_high_pct": hi,
                        "denominator_status": _denom_status(nt),
                    }
                )
            else:
                vals = sorted(float(x["resistance_pct"]) for x in rlist)
                regional_summary.append(
                    {
                        "who_region_code": reg_code,
                        "who_region_name": reg_name,
                        "countries": len(rlist),
                        "median_resistance_pct": round(_percentile(vals, 0.50), 2),
                        "q1_resistance_pct": round(_percentile(vals, 0.25), 2),
                        "q3_resistance_pct": round(_percentile(vals, 0.75), 2),
                    }
                )

        pub = max((c.who_publication_date or "" for c in countries), default=None) or None
        return GeoResponse(
            provenance=ProvenanceNote(
                source_domain=source_domain,
                aggregation_method=agg_method,
                has_isolate_denominator=has_denom,
                note=f"Homogeneous geographic view for {label}. Incompatible indicators are never mixed.",
                latest_who_publication_date=pub,
            ),
            indicator_or_stratum=label,
            year_filter=year,
            countries_count=len(countries),
            countries=countries,
            regional_summary=regional_summary,
        )

    async def get_comparisons(
        self,
        source_domain: str = "WHO_GHO_GASP_PAIRED",
        group_by: str = "antibiotic",
        indicator_code: str = "AMR_INFECT_ECOLI",
        who_region_code: str | None = None,
        year: int | None = None,
    ) -> ComparisonResponse:
        if source_domain == "WHO_GHO_GASP_PAIRED":
            rows = await self.cass.get_all_gasp_rows()
            if who_region_code:
                rows = [r for r in rows if r["who_region_code"] == who_region_code.upper()]
            if year is not None:
                rows = [r for r in rows if int(r["year"]) == year]

            key_col = "antibiotic" if group_by == "antibiotic" else ("who_region_code" if group_by == "region" else "country_code")
            buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in rows:
                buckets[str(r[key_col])].append(r)

            items = []
            for k, grp in sorted(buckets.items()):
                nt = sum(int(x["n_tested"]) for x in grp)
                nr = sum(int(x["n_resistant"]) for x in grp)
                lo, hi = _wilson_ci_95(nr, nt)
                items.append(
                    {
                        "group_key": k,
                        "label": grp[0].get("who_region_name") if key_col == "who_region_code" else (grp[0].get("country_name") if key_col == "country_code" else k),
                        "pathogen": "Neisseria gonorrhoeae",
                        "aware_category": grp[0].get("aware_category"),
                        "observations": len(grp),
                        "countries": len({x["country_code"] for x in grp}),
                        "n_tested_total": nt,
                        "n_resistant_total": nr,
                        "weighted_resistance_pct": round(100.0 * nr / nt, 2) if nt else 0.0,
                        "wilson_ci95_low_pct": lo,
                        "wilson_ci95_high_pct": hi,
                        "denominator_status": _denom_status(nt),
                    }
                )
            items.sort(key=lambda x: x["weighted_resistance_pct"], reverse=True)
            return ComparisonResponse(
                provenance=ProvenanceNote(
                    source_domain="WHO_GHO_GASP_PAIRED",
                    aggregation_method="denominator_weighted_pooled_rate",
                    has_isolate_denominator=True,
                    note="Denominator-weighted comparison strictly within WHO-GASP N. gonorrhoeae surveillance.",
                ),
                group_by=group_by,
                year_filter=year,
                items=items[:60],
            )

        # WHO_GHO_INDICATOR comparison (by region or country within ONE indicator_code)
        code = indicator_code.upper()
        rows = await self.cass.get_gho_timeseries(
            indicator_code=code,
            who_region_code=who_region_code,
            year_from=year,
            year_to=year,
        )
        key_col = "who_region_code" if group_by != "country" else "country_code"
        buckets = defaultdict(list)
        for r in rows:
            buckets[str(r[key_col])].append(r)

        items = []
        for k, grp in sorted(buckets.items()):
            vals = sorted(float(x["resistance_pct"]) for x in grp)
            items.append(
                {
                    "group_key": k,
                    "label": grp[0]["who_region_name"] if key_col == "who_region_code" else grp[0]["country_name"],
                    "indicator_code": code,
                    "pathogen": grp[0]["pathogen"],
                    "antibiotic": grp[0]["antibiotic"],
                    "observations": len(grp),
                    "countries": len({x["country_code"] for x in grp}),
                    "median_resistance_pct": round(_percentile(vals, 0.50), 2),
                    "q1_resistance_pct": round(_percentile(vals, 0.25), 2),
                    "q3_resistance_pct": round(_percentile(vals, 0.75), 2),
                }
            )
        items.sort(key=lambda x: x["median_resistance_pct"], reverse=True)
        return ComparisonResponse(
            provenance=ProvenanceNote(
                source_domain="WHO_GHO_INDICATOR",
                aggregation_method="country_median_iqr_no_isolate_denominator",
                has_isolate_denominator=False,
                note=f"Country median/IQR comparison strictly within single WHO GHO indicator {code}.",
            ),
            group_by=group_by,
            year_filter=year,
            items=items[:60],
        )

    async def get_heatmap(
        self,
        source_domain: str = "WHO_GHO_GASP_PAIRED",
        indicator_code: str = "AMR_INFECT_ECOLI",
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> HeatmapResponse:
        if source_domain == "WHO_GHO_GASP_PAIRED":
            rows = await self.cass.get_all_gasp_rows()
            if year_from is not None:
                rows = [r for r in rows if int(r["year"]) >= year_from]
            if year_to is not None:
                rows = [r for r in rows if int(r["year"]) <= year_to]

            grid: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
            row_keys_set: set[str] = set()
            col_keys_set: set[str] = set()

            for r in rows:
                rk = str(r["who_region_code"])
                ck = str(r["antibiotic"])
                row_keys_set.add(rk)
                col_keys_set.add(ck)
                grid[(rk, ck)][0] += int(r["n_tested"])
                grid[(rk, ck)][1] += int(r["n_resistant"])
                grid[(rk, ck)][2] += 1

            cells = []
            for (rk, ck), (nt, nr, cnt) in sorted(grid.items()):
                lo, hi = _wilson_ci_95(nr, nt)
                cells.append(
                    HeatmapCell(
                        row_key=rk,
                        col_key=ck,
                        value_pct=round(100.0 * nr / nt, 2) if nt else 0.0,
                        observations=cnt,
                        n_tested_total=nt,
                        wilson_ci95_low_pct=lo,
                        wilson_ci95_high_pct=hi,
                        denominator_status=_denom_status(nt),
                    )
                )

            return HeatmapResponse(
                provenance=ProvenanceNote(
                    source_domain="WHO_GHO_GASP_PAIRED",
                    aggregation_method="denominator_weighted_pooled_rate",
                    has_isolate_denominator=True,
                    note="WHO Region x Antibiotic denominator-weighted resistance matrix for N. gonorrhoeae (WHO-GASP).",
                ),
                row_dimension="who_region_code",
                col_dimension="antibiotic",
                rows=sorted(row_keys_set),
                cols=sorted(col_keys_set),
                cells=cells,
            )

        # WHO_GHO_INDICATOR heatmap: WHO Region x Year median resistance for one indicator
        code = indicator_code.upper()
        rows = await self.cass.get_gho_timeseries(
            indicator_code=code, year_from=year_from, year_to=year_to
        )
        grid_vals: dict[tuple[str, str], list[float]] = defaultdict(list)
        row_keys_set = set()
        col_keys_set = set()
        for r in rows:
            rk = str(r["who_region_code"])
            ck = str(r["year"])
            row_keys_set.add(rk)
            col_keys_set.add(ck)
            grid_vals[(rk, ck)].append(float(r["resistance_pct"]))

        cells = []
        for (rk, ck), vals in sorted(grid_vals.items()):
            sv = sorted(vals)
            q1 = _percentile(sv, 0.25)
            med = _percentile(sv, 0.50)
            q3 = _percentile(sv, 0.75)
            cells.append(
                HeatmapCell(
                    row_key=rk,
                    col_key=ck,
                    value_pct=round(med, 2),
                    observations=len(sv),
                    iqr_pct=round(q3 - q1, 2),
                    denominator_status="NO_ISOLATE_DENOMINATOR",
                )
            )

        return HeatmapResponse(
            provenance=ProvenanceNote(
                source_domain="WHO_GHO_INDICATOR",
                aggregation_method="country_median_iqr_no_isolate_denominator",
                has_isolate_denominator=False,
                note=f"WHO Region x Year median resistance matrix strictly for WHO GHO indicator {code}.",
            ),
            row_dimension="who_region_code",
            col_dimension="year",
            rows=sorted(row_keys_set),
            cols=sorted(col_keys_set),
            cells=cells,
        )

    async def get_anomalies(
        self,
        source_domain: str | None = None,
        severity: str | None = None,
        who_region_code: str | None = None,
        min_z_score: float | None = None,
        min_risk_index: float | None = None,
        limit: int = 100,
    ) -> AnomaliesResponse:
        signals = await self.spark.read_early_warning_signals()
        filtered = []
        for s in signals:
            if source_domain and s.get("source_domain") != source_domain:
                continue
            if severity and s.get("severity") != severity.upper():
                continue
            if who_region_code and s.get("who_region_code") != who_region_code.upper():
                continue
            if min_z_score is not None:
                z = s.get("anomaly_z_score")
                if z is None or float(z) < min_z_score:
                    continue
            if min_risk_index is not None and float(s.get("amr_risk_index", 0)) < min_risk_index:
                continue
            filtered.append(AnomalyRecord(**s))

        filtered.sort(key=lambda a: (a.amr_risk_index, a.anomaly_z_score or -99.0), reverse=True)
        return AnomaliesResponse(
            total_evaluated=len(signals),
            returned_count=len(filtered[:limit]),
            filters_applied={
                "source_domain": source_domain,
                "severity": severity,
                "who_region_code": who_region_code,
                "min_z_score": min_z_score,
                "min_risk_index": min_risk_index,
            },
            anomalies=filtered[:limit],
        )

    async def get_catalogs(self) -> dict[str, Any]:
        pathogens = await self.mongo.get_pathogen_catalog()
        aware = await self.mongo.get_aware_catalog()
        countries = await self.mongo.get_country_profiles()
        return {
            "pathogen_catalog_count": len(pathogens),
            "antibiotic_aware_catalog_count": len(aware),
            "country_profiles_count": len(countries),
            "pathogens": pathogens,
            "antibiotics_aware": aware,
            "countries": countries,
        }
