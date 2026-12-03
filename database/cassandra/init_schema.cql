-- ==============================================================================
-- AMR-INTEL — Apache Cassandra 4.1 Keyspace & Time-Series Schema (Phase 2)
--
-- Strictly isolates surveillance data domains into separate wide-column tables:
--   1. gho_indicator_timeseries         (WHO_GHO_INDICATOR — SDG 3.d.2, no isolate counts)
--   2. gasp_surveillance_timeseries     (WHO_GHO_GASP_PAIRED — N. gonorrhoeae with tested counts)
--   3. glass_lab_timeseries             (WHO_GLASS_LAB_SURVEILLANCE — official GLASS lab exports)
--   4. early_warning_alerts_by_severity (Auditable AMR Risk Index alerts)
--   5. pipeline_job_metrics             (Honest Big Data execution telemetry)
-- ==============================================================================

CREATE KEYSPACE IF NOT EXISTS amr_intel
WITH replication = {
    'class': 'SimpleStrategy',
    'replication_factor': 1
};

USE amr_intel;

-- 1. WHO GHO SDG 3.d.2 Indicators (MRSA & E. coli 3GCR — NO raw isolate denominators)
CREATE TABLE IF NOT EXISTS gho_indicator_timeseries (
    indicator_code TEXT,
    year INT,
    country_code TEXT,
    source_domain TEXT,
    indicator_name TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    specimen_type TEXT,
    pathogen TEXT,
    antibiotic TEXT,
    resistance_pct DOUBLE,
    prev_year INT,
    prev_resistance_pct DOUBLE,
    annualized_yoy_delta_pp DOUBLE,
    rolling_3yr_avg_pct DOUBLE,
    regional_percentile_rank DOUBLE,
    has_isolate_denominator BOOLEAN,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    who_publication_date TEXT,
    PRIMARY KEY ((indicator_code), year, country_code)
) WITH CLUSTERING ORDER BY (year DESC, country_code ASC);

-- 2. WHO-GASP Paired Isolate Surveillance (N. gonorrhoeae with verified tested isolate counts)
CREATE TABLE IF NOT EXISTS gasp_surveillance_timeseries (
    pathogen TEXT,
    antibiotic TEXT,
    year INT,
    country_code TEXT,
    source_domain TEXT,
    indicator_code TEXT,
    antibiotic_code TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    specimen_type TEXT,
    n_tested BIGINT,
    n_resistant BIGINT,
    resistance_pct DOUBLE,
    wilson_ci95_low_pct DOUBLE,
    wilson_ci95_high_pct DOUBLE,
    annualized_yoy_delta_pp DOUBLE,
    rolling_3yr_weighted_pct DOUBLE,
    regional_percentile_rank DOUBLE,
    has_isolate_denominator BOOLEAN,
    denominator_source TEXT,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    who_publication_date TEXT,
    PRIMARY KEY ((pathogen, antibiotic), year, country_code)
) WITH CLUSTERING ORDER BY (year DESC, country_code ASC);

-- 3. Official WHO GLASS Laboratory Surveillance Records (strictly separate from GHO/GASP)
CREATE TABLE IF NOT EXISTS glass_lab_timeseries (
    specimen_type TEXT,
    pathogen TEXT,
    antibiotic TEXT,
    year INT,
    country_code TEXT,
    source_domain TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    n_tested BIGINT,
    n_resistant BIGINT,
    resistance_pct DOUBLE,
    wilson_ci95_low_pct DOUBLE,
    wilson_ci95_high_pct DOUBLE,
    has_isolate_denominator BOOLEAN,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    who_publication_date TEXT,
    source_dataset_name TEXT,
    PRIMARY KEY ((specimen_type, pathogen, antibiotic), year, country_code)
) WITH CLUSTERING ORDER BY (year DESC, country_code ASC);

-- 4. Early Warning Alerts & Risk Signals (partitioned by severity and source_domain)
CREATE TABLE IF NOT EXISTS early_warning_alerts_by_severity (
    severity TEXT,
    source_domain TEXT,
    amr_risk_index DOUBLE,
    alert_id TEXT,
    indicator_code TEXT,
    country_code TEXT,
    country_name TEXT,
    who_region_code TEXT,
    who_region_name TEXT,
    specimen_type TEXT,
    pathogen TEXT,
    antibiotic TEXT,
    latest_year INT,
    history_years INT,
    latest_resistance_pct DOUBLE,
    historical_mean_pct DOUBLE,
    historical_std_pct DOUBLE,
    trend_slope_pp_per_yr DOUBLE,
    anomaly_z_score DOUBLE,
    subscore_burden_b DOUBLE,
    subscore_trend_t DOUBLE,
    subscore_anomaly_a DOUBLE,
    subscore_criticality_c DOUBLE,
    confidence_tier TEXT,
    has_isolate_denominator BOOLEAN,
    n_tested_latest BIGINT,
    denominator_status TEXT,
    bppl_priority_tier TEXT,
    aware_category TEXT,
    trigger_summary TEXT,
    who_publication_date TEXT,
    detected_at_utc TEXT,
    PRIMARY KEY ((severity, source_domain), amr_risk_index, alert_id)
) WITH CLUSTERING ORDER BY (amr_risk_index DESC, alert_id ASC);

-- 5. Big Data Pipeline Execution Metrics
CREATE TABLE IF NOT EXISTS pipeline_job_metrics (
    pipeline_stage TEXT,
    run_timestamp TEXT,
    run_id TEXT,
    execution_mode TEXT,
    records_processed BIGINT,
    duration_ms DOUBLE,
    status TEXT,
    details_json TEXT,
    PRIMARY KEY ((pipeline_stage), run_timestamp, run_id)
) WITH CLUSTERING ORDER BY (run_timestamp DESC, run_id ASC);
