-- AMR-INTEL Spark SQL Window Trend Analysis: WHO-GASP Paired Isolate Surveillance
-- Strictly partitioned by (pathogen, antibiotic, country_code).
-- Uses statistically valid denominator-weighted 3-year moving resistance (SUM(r) / SUM(n)).
WITH ordered_gasp AS (
    SELECT
        source_domain,
        indicator_code,
        country_code,
        country_name,
        who_region_code,
        who_region_name,
        year,
        specimen_type,
        pathogen,
        antibiotic_code,
        antibiotic,
        n_tested,
        n_resistant,
        resistance_pct,
        wilson_ci95_low_pct,
        wilson_ci95_high_pct,
        has_isolate_denominator,
        denominator_source,
        denominator_status,
        bppl_priority_tier,
        aware_category,
        who_publication_date,
        LAG(year) OVER (
            PARTITION BY pathogen, antibiotic, country_code
            ORDER BY year ASC
        ) AS prev_year,
        LAG(resistance_pct) OVER (
            PARTITION BY pathogen, antibiotic, country_code
            ORDER BY year ASC
        ) AS prev_resistance_pct,
        SUM(n_resistant) OVER (
            PARTITION BY pathogen, antibiotic, country_code
            ORDER BY year ASC
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS rolling_3yr_resistant_sum,
        SUM(n_tested) OVER (
            PARTITION BY pathogen, antibiotic, country_code
            ORDER BY year ASC
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS rolling_3yr_tested_sum,
        COUNT(*) OVER (
            PARTITION BY pathogen, antibiotic, country_code
        ) AS country_history_years,
        PERCENT_RANK() OVER (
            PARTITION BY pathogen, antibiotic, who_region_code, year
            ORDER BY resistance_pct ASC
        ) AS regional_percentile_rank
    FROM who_gho_gasp_paired
)
SELECT
    source_domain,
    indicator_code,
    country_code,
    country_name,
    who_region_code,
    who_region_name,
    year,
    specimen_type,
    pathogen,
    antibiotic_code,
    antibiotic,
    n_tested,
    n_resistant,
    ROUND(resistance_pct, 4) AS resistance_pct,
    wilson_ci95_low_pct,
    wilson_ci95_high_pct,
    prev_year,
    ROUND(prev_resistance_pct, 4) AS prev_resistance_pct,
    CASE
        WHEN prev_resistance_pct IS NOT NULL AND (year - prev_year) > 0
        THEN ROUND((resistance_pct - prev_resistance_pct) / (year - prev_year), 4)
        ELSE NULL
    END AS annualized_yoy_delta_pp,
    rolling_3yr_tested_sum,
    CASE
        WHEN rolling_3yr_tested_sum > 0
        THEN ROUND(100.0 * rolling_3yr_resistant_sum / rolling_3yr_tested_sum, 4)
        ELSE NULL
    END AS rolling_3yr_weighted_pct,
    country_history_years,
    ROUND(regional_percentile_rank * 100.0, 2) AS regional_percentile_rank,
    has_isolate_denominator,
    denominator_source,
    denominator_status,
    bppl_priority_tier,
    aware_category,
    who_publication_date
FROM ordered_gasp
ORDER BY antibiotic ASC, country_code ASC, year ASC
