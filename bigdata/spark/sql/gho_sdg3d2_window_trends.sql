-- AMR-INTEL Spark SQL Window Trend Analysis: WHO GHO SDG 3.d.2 Indicators
-- Strictly partitioned by (indicator_code, country_code) — never merges MRSA with E. coli.
WITH ordered_series AS (
    SELECT
        source_domain,
        indicator_code,
        indicator_name,
        country_code,
        country_name,
        who_region_code,
        who_region_name,
        year,
        specimen_type,
        pathogen,
        antibiotic,
        resistance_pct,
        has_isolate_denominator,
        denominator_status,
        bppl_priority_tier,
        aware_category,
        who_publication_date,
        LAG(year) OVER (
            PARTITION BY indicator_code, country_code
            ORDER BY year ASC
        ) AS prev_year,
        LAG(resistance_pct) OVER (
            PARTITION BY indicator_code, country_code
            ORDER BY year ASC
        ) AS prev_resistance_pct,
        AVG(resistance_pct) OVER (
            PARTITION BY indicator_code, country_code
            ORDER BY year ASC
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS rolling_3yr_avg_pct,
        COUNT(*) OVER (
            PARTITION BY indicator_code, country_code
        ) AS country_history_years,
        PERCENT_RANK() OVER (
            PARTITION BY indicator_code, who_region_code, year
            ORDER BY resistance_pct ASC
        ) AS regional_percentile_rank
    FROM who_gho_sdg3d2
)
SELECT
    source_domain,
    indicator_code,
    indicator_name,
    country_code,
    country_name,
    who_region_code,
    who_region_name,
    year,
    specimen_type,
    pathogen,
    antibiotic,
    ROUND(resistance_pct, 4) AS resistance_pct,
    prev_year,
    ROUND(prev_resistance_pct, 4) AS prev_resistance_pct,
    CASE
        WHEN prev_resistance_pct IS NOT NULL AND (year - prev_year) > 0
        THEN ROUND((resistance_pct - prev_resistance_pct) / (year - prev_year), 4)
        ELSE NULL
    END AS annualized_yoy_delta_pp,
    ROUND(rolling_3yr_avg_pct, 4) AS rolling_3yr_avg_pct,
    country_history_years,
    ROUND(regional_percentile_rank * 100.0, 2) AS regional_percentile_rank,
    has_isolate_denominator,
    denominator_status,
    bppl_priority_tier,
    aware_category,
    who_publication_date
FROM ordered_series
ORDER BY indicator_code ASC, country_code ASC, year ASC
