-- AMR-INTEL Spark SQL Regional Benchmarks (WHO-GASP Denominator-Weighted)
-- Computes statistically valid regional weighted resistance strictly per
-- (source_domain, who_region_code, year, pathogen, antibiotic).
SELECT
    source_domain,
    indicator_code,
    who_region_code,
    who_region_name,
    year,
    specimen_type,
    pathogen,
    antibiotic,
    COUNT(DISTINCT country_code) AS reporting_countries,
    SUM(n_tested) AS total_tested_isolates,
    SUM(n_resistant) AS total_resistant_isolates,
    ROUND(100.0 * SUM(n_resistant) / SUM(n_tested), 4) AS weighted_resistance_pct,
    CASE
        WHEN SUM(n_tested) >= 30 THEN 'VALID_CLSI_30_PLUS'
        WHEN SUM(n_tested) >= 10 THEN 'LOW_DENOMINATOR_10_TO_29'
        ELSE 'INSUFFICIENT_UNDER_10'
    END AS denominator_status,
    MAX(who_publication_date) AS latest_publication_date
FROM who_gho_gasp_paired
GROUP BY
    source_domain,
    indicator_code,
    who_region_code,
    who_region_name,
    year,
    specimen_type,
    pathogen,
    antibiotic
HAVING SUM(n_tested) > 0
ORDER BY year DESC, antibiotic ASC, weighted_resistance_pct DESC
