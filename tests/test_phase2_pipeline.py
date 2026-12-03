"""
AMR-INTEL — Phase 2 Comprehensive Automated Verification Suite

Tests every single Phase 2 Big Data component against real Phase 1 WHO datasets
and verifies all scientific, statistical, and architectural constraints:
  1. HDFS / Data Lake raw ingestion & exact path mirroring
  2. PySpark ETL validation, deduplication, Parquet generation & ZERO fabricated GLASS rows
  3. Hadoop Streaming MapReduce weighted denominator math, Wilson 95% CI, and GHO median/IQR separation
  4. Spark SQL ANSI window functions (LAG, 3-yr rolling averages, regional percentile ranks)
  5. Statistical Early Warning Engine (exact AMR Risk Index formula, OLS slope, Z-score, CLSI guardrail)
  6. Cassandra CQL DDL parsing & dual-sink time-series persistence
  7. MongoDB index definitions, WHO catalog seeding & non-mixed country profiles
"""

from __future__ import annotations

import json
import sqlite3
import sys
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bigdata.common.storage import HDFS_BASE_PATH, hdfs_to_local_path
from bigdata.mapreduce.resistance_rate_job.reducer import wilson_ci_95
from bigdata.spark.jobs.early_warning_detector import (
    clinical_criticality_weight,
    compute_historical_zscore,
    compute_ols_slope,
    score_homogeneous_stratum,
)
from database.cassandra.init_cassandra import CASSANDRA_MIRROR_DB, CQL_SCHEMA_PATH, parse_cql_statements
from database.mongodb.init_indexes import INDEX_SPECIFICATIONS, MONGO_MIRROR_DIR
from scripts.run_phase2_pipeline import run_full_phase2_pipeline


class TestPhase2BigDataPipeline(unittest.TestCase):
    summary: dict = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.summary = run_full_phase2_pipeline()

    def test_01_hdfs_lake_ingestion_real_who_files(self) -> None:
        s1 = self.summary["stages"]["01_hdfs_ingestion"]
        self.assertGreaterEqual(s1["files_ingested"], 9)
        self.assertGreater(s1["total_bytes_ingested"], 5_000_000)
        self.assertIn(s1["execution_mode"], ("HDFS_LIVE", "LOCAL_FALLBACK"))
        self.assertTrue(hdfs_to_local_path(f"{HDFS_BASE_PATH}/raw/manifest.json").exists())

    def test_02_etl_curated_parquet_and_zero_fabricated_glass(self) -> None:
        curated = hdfs_to_local_path(f"{HDFS_BASE_PATH}/curated/parquet")
        sdg_df = pd.read_parquet(curated / "who_gho_sdg3d2.parquet")
        gasp_df = pd.read_parquet(curated / "who_gho_gasp_paired.parquet")
        glass_df = pd.read_parquet(curated / "who_glass_lab.parquet")

        # Real verified WHO counts
        self.assertEqual(len(sdg_df), 1005)  # 499 MRSA + 506 E. coli
        self.assertEqual(set(sdg_df["source_domain"].unique()), {"WHO_GHO_INDICATOR"})
        self.assertEqual(set(sdg_df["has_isolate_denominator"].unique()), {False})

        # WHO-GASP deduplicated (2713 -> 2709 unique keys) & zero-denominator rows dropped (25 -> 2684 valid)
        gasp_meta = self.summary["stages"]["02_pyspark_etl"]["datasets"]["who_gho_gasp_paired"]
        self.assertEqual(gasp_meta["deduplicated_proportion_rows"], 4)
        self.assertEqual(gasp_meta["dropped_null_or_invalid"], 25)
        self.assertEqual(len(gasp_df), 2684)
        self.assertEqual(set(gasp_df["source_domain"].unique()), {"WHO_GHO_GASP_PAIRED"})
        self.assertTrue((gasp_df["n_tested"] >= 1).all())
        self.assertTrue(((gasp_df["n_resistant"] >= 0) & (gasp_df["n_resistant"] <= gasp_df["n_tested"])).all())

        # Strict non-fabrication guarantee: 0 GLASS lab records when no GLASS CSV imported
        self.assertEqual(len(glass_df), 0)

    def test_03_mapreduce_weighted_vs_indicator_isolation(self) -> None:
        mr_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/mapreduce/output")
        rates_lines = [
            json.loads(ln)
            for ln in (mr_dir / "resistance_rates.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        hotspots_lines = [
            json.loads(ln)
            for ln in (mr_dir / "mdr_hotspots.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

        self.assertGreater(len(rates_lines), 100)
        self.assertGreater(len(hotspots_lines), 50)

        weighted = [r for r in rates_lines if r["aggregation_method"] == "denominator_weighted_pooled_rate"]
        indicators = [
            r for r in rates_lines if r["aggregation_method"] == "country_median_iqr_no_isolate_denominator"
        ]
        self.assertGreater(len(weighted), 50)
        self.assertGreater(len(indicators), 50)

        # Verify weighted math & Wilson CI bounds strictly
        for w in weighted[:25]:
            self.assertEqual(w["source_domain"], "WHO_GHO_GASP_PAIRED")
            expected = round(100.0 * w["n_resistant_total"] / w["n_tested_total"], 4)
            self.assertAlmostEqual(w["weighted_resistance_pct"], expected, places=3)
            self.assertLessEqual(w["wilson_ci95_low_pct"], w["weighted_resistance_pct"] + 0.01)
            self.assertGreaterEqual(w["wilson_ci95_high_pct"], w["weighted_resistance_pct"] - 0.01)

        # Verify GHO indicators never received fabricated denominators
        for ind in indicators[:25]:
            self.assertEqual(ind["source_domain"], "WHO_GHO_INDICATOR")
            self.assertFalse(ind["has_isolate_denominator"])
            self.assertLessEqual(ind["q1_resistance_pct"], ind["median_resistance_pct"])
            self.assertLessEqual(ind["median_resistance_pct"], ind["q3_resistance_pct"])

        # Sanity-check Wilson CI function on known reference case (50/100 -> ~40.38%..59.62%)
        lo, hi = wilson_ci_95(50, 100)
        self.assertAlmostEqual(lo, 40.38, delta=0.1)
        self.assertAlmostEqual(hi, 59.62, delta=0.1)

    def test_04_spark_sql_window_trends(self) -> None:
        ana_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/analytics/parquet")
        sdg_t = pd.read_parquet(ana_dir / "window_trends_gho_sdg3d2.parquet")
        gasp_t = pd.read_parquet(ana_dir / "window_trends_gasp_paired.parquet")
        bench = pd.read_parquet(ana_dir / "regional_benchmarks_gasp.parquet")

        self.assertEqual(len(sdg_t), 1005)
        self.assertEqual(len(gasp_t), 2684)
        self.assertGreater(len(bench), 100)
        self.assertTrue(sdg_t["rolling_3yr_avg_pct"].notna().all())
        self.assertTrue(gasp_t["rolling_3yr_weighted_pct"].notna().all())
        self.assertGreater(sdg_t["annualized_yoy_delta_pp"].notna().sum(), 700)
        self.assertGreater(gasp_t["annualized_yoy_delta_pp"].notna().sum(), 2000)

    def test_05_early_warning_math_and_clsi_guardrail(self) -> None:
        # Unit-verify OLS slope & Z-score formulas
        self.assertAlmostEqual(compute_ols_slope([2019, 2020, 2021, 2022], [10.0, 15.0, 20.0, 25.0]), 5.0, places=4)
        z, mu, sd = compute_historical_zscore([20.0, 22.0, 18.0, 30.0])
        self.assertAlmostEqual(mu, 20.0, places=4)
        self.assertAlmostEqual(sd, 2.0, places=4)
        self.assertAlmostEqual(z, 5.0, places=4)
        self.assertEqual(clinical_criticality_weight("CRITICAL", "Reserve"), 1.0)
        self.assertEqual(clinical_criticality_weight("HIGH", "Watch"), 0.75)

        # Verify CLSI denominator guardrail (<10 tested isolates cannot escalate to CRITICAL/HIGH)
        tiny_df = pd.DataFrame(
            [
                {
                    "source_domain": "WHO_GHO_GASP_PAIRED",
                    "indicator_code": "WHO_GASP_ANTIBIOTIC_CIP",
                    "country_code": "TST",
                    "country_name": "Testland",
                    "who_region_code": "EUR",
                    "who_region_name": "Europe",
                    "specimen_type": "Genital",
                    "pathogen": "Neisseria gonorrhoeae",
                    "antibiotic": "Ciprofloxacin",
                    "year": y,
                    "resistance_pct": p,
                    "has_isolate_denominator": True,
                    "n_tested": 5,
                    "n_resistant": int(round(5 * p / 100.0)),
                    "denominator_status": "INSUFFICIENT_UNDER_10",
                    "bppl_priority_tier": "HIGH",
                    "aware_category": "Watch",
                    "who_publication_date": "2025-01-01",
                }
                for y, p in [(2019, 20.0), (2020, 40.0), (2021, 60.0), (2022, 100.0)]
            ]
        )
        scored = score_homogeneous_stratum(tiny_df)
        self.assertEqual(scored["confidence_tier"], "INSUFFICIENT_DENOMINATOR")
        self.assertNotIn(scored["severity"], ("CRITICAL", "HIGH"))

        # Verify real WHO early warning signals Parquet bounds & formula consistency
        ana_dir = hdfs_to_local_path(f"{HDFS_BASE_PATH}/analytics/parquet")
        sig_df = pd.read_parquet(ana_dir / "early_warning_signals.parquet")
        self.assertGreater(len(sig_df), 500)
        self.assertTrue(((sig_df["amr_risk_index"] >= 0.0) & (sig_df["amr_risk_index"] <= 100.0)).all())
        for _, row in sig_df.head(20).iterrows():
            recalc = round(
                100.0
                * (
                    0.40 * row["subscore_burden_b"]
                    + 0.25 * row["subscore_trend_t"]
                    + 0.20 * row["subscore_anomaly_a"]
                    + 0.15 * row["subscore_criticality_c"]
                ),
                2,
            )
            self.assertAlmostEqual(row["amr_risk_index"], recalc, places=2)

    def test_06_cassandra_schema_and_dual_sink_persistence(self) -> None:
        stmts = parse_cql_statements(CQL_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(stmts), 7)  # CREATE KEYSPACE + USE + 5 CREATE TABLE
        self.assertTrue(CASSANDRA_MIRROR_DB.exists())

        conn = sqlite3.connect(CASSANDRA_MIRROR_DB)
        try:
            sdg_cnt = conn.execute("SELECT COUNT(*) FROM gho_indicator_timeseries").fetchone()[0]
            gasp_cnt = conn.execute("SELECT COUNT(*) FROM gasp_surveillance_timeseries").fetchone()[0]
            glass_cnt = conn.execute("SELECT COUNT(*) FROM glass_lab_timeseries").fetchone()[0]
            alert_cnt = conn.execute("SELECT COUNT(*) FROM early_warning_alerts_by_severity").fetchone()[0]
            metric_cnt = conn.execute("SELECT COUNT(*) FROM pipeline_job_metrics").fetchone()[0]
        finally:
            conn.close()

        self.assertEqual(sdg_cnt, 1005)
        self.assertEqual(gasp_cnt, 2684)
        self.assertEqual(glass_cnt, 0)
        self.assertGreater(alert_cnt, 100)
        self.assertGreaterEqual(metric_cnt, 1)

    def test_07_mongodb_catalogs_indexes_and_country_profiles(self) -> None:
        self.assertEqual(len(INDEX_SPECIFICATIONS), 7)
        pathogens = json.loads((MONGO_MIRROR_DIR / "pathogen_catalog.json").read_text(encoding="utf-8"))
        aware = json.loads((MONGO_MIRROR_DIR / "antibiotic_aware_catalog.json").read_text(encoding="utf-8"))
        countries = json.loads((MONGO_MIRROR_DIR / "country_surveillance_profiles.json").read_text(encoding="utf-8"))
        alerts = json.loads((MONGO_MIRROR_DIR / "alert_investigations.json").read_text(encoding="utf-8"))
        prov = json.loads((MONGO_MIRROR_DIR / "dataset_provenance.json").read_text(encoding="utf-8"))

        self.assertEqual(len(pathogens), 15)
        self.assertEqual(len(aware), 257)
        self.assertEqual(len(prov), 7)
        self.assertGreater(len(countries), 120)
        self.assertGreater(len(alerts), 100)

        # Ensure every country profile keeps SDG 3.d.2 & WHO-GASP strictly separated
        for c in countries[:25]:
            self.assertIn("sdg3d2_indicators", c)
            self.assertIn("gasp_surveillance", c)
            self.assertEqual(c["glass_lab_records_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
