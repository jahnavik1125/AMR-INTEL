# AMR-INTEL — Epidemiological, Statistical & Data Integrity Methodology

This document establishes the binding scientific, statistical, and engineering rules governing **AMR-INTEL**. Every ingestion script, MapReduce reducer, Spark SQL query, FastAPI endpoint, Gemini prompt, and frontend chart must conform to these specifications.

---

## 1. Official Data Domains & Strict Separation Policy

AMR-INTEL strictly separates datasets by provenance and measurement methodology. **No fabricated or synthetic WHO surveillance records are permitted anywhere in the repository.**

| Domain Key (`source_domain`) | Official Source | Unit of Observation | Has Isolate Denominators (`n_tested`, `n_resistant`)? | Permitted Aggregation |
| :--- | :--- | :--- | :--- | :--- |
| `WHO_GHO_INDICATOR` | WHO Global Health Observatory OData API (`https://ghoapi.azureedge.net/api`) — e.g., `AMR_INFECT_MRSA`, `AMR_INFECT_ECOLI` (SDG 3.d.2) | Country/year reported bloodstream infection resistance percentage (with optional WHO low/high interval & publication timestamp) | **No** (GHO OData publishes percentage estimates, not raw isolate counts) | Country **median & IQR (Q1–Q3)** across countries within the **same indicator code only**; never weighted by fabricated counts |
| `WHO_GLASS_LAB_SURVEILLANCE` | Official WHO GLASS Dashboard exports (`https://worldhealthorg.shinyapps.io/glass-dashboard/`) / official WHO GLASS data releases | Country × Year × Specimen Type × Pathogen × Antibiotic isolate surveillance strata | **Yes** (`n_tested`, `n_resistant` required & validated) | Denominator-weighted pooled resistance $\hat{p} = \frac{\sum r_i}{\sum n_i}$ with Wilson score 95% CI |
| `WHO_REFERENCE_TAXONOMY` | WHO AWaRe 2023 (`WHO/MHP/HPS/EML/2023.04` via WHO IRIS) & WHO BPPL 2024 (`ISBN 978-92-4-009346-1`) | Reference classification lookup tables | N/A (metadata only) | Enrich pathogen priority tier and antibiotic AWaRe class |

### Strict Non-Combination Rules
The analytics layer MUST reject or isolate any aggregation that attempts to combine:
1. `WHO_GHO_INDICATOR` values with `WHO_GLASS_LAB_SURVEILLANCE` isolate records.
2. Distinct GHO indicator codes (e.g., `AMR_INFECT_MRSA` must never be averaged with `AMR_INFECT_ECOLI`).
3. Distinct specimen types (e.g., `Bloodstream` vs. `Urinary Tract` vs. `Stool` vs. `Genital`).
4. Distinct pathogen–antibiotic pairs into a single raw resistance percentage.

---

## 2. Dataset Provenance & Cryptographic Verification

Every file ingested under `data/raw/` is recorded in `data/raw/manifest.json` with:
- `dataset_id` and `source_domain`
- `official_authority` (e.g., `World Health Organization (WHO)`)
- `source_url` (exact official endpoint or documented WHO portal origin)
- `http_status` (for direct API/file fetches) or `import_mode` (for manually downloaded official GLASS CSV/XLSX extracts)
- `sha256` checksum and `byte_size`
- `downloaded_at_utc` (ISO-8601 UTC timestamp)
- `source_publication_date` (preserved verbatim from official WHO metadata / `Date` field / publication reference)
- `record_count` and schema validation outcome

All original WHO metadata fields (such as GHO `Date`, `Id`, `IndicatorCode`, `SpatialDim`, `ParentLocationCode`, `TimeDim`, `Dim1`, `Comments`, `NumericValue`, `Low`, `High`) are preserved verbatim alongside canonical fields.

---

## 3. Statistically Valid Denominator & Uncertainty Formulas

### 3.1 Pooled Weighted Resistance Rate (GLASS Laboratory Records Only)
For any homogeneous stratum $g = (\text{region/scope}, \text{year}, \text{specimen\_type}, \text{pathogen}, \text{antibiotic})$ where individual records $i \in g$ provide verified integer counts $n_i = n_{\text{tested}, i}$ and $r_i = n_{\text{resistant}, i}$ satisfying $0 \le r_i \le n_i$:

$$\hat{p}_g = \frac{\sum_{i \in g} r_i}{\sum_{i \in g} n_i}, \qquad \hat{p}_{g,\%} = 100 \cdot \hat{p}_g, \qquad N_g = \sum_{i \in g} n_i$$

An unweighted average of country percentages is **prohibited** for isolate-level datasets because small-sample countries would disproportionately distort regional rates.

### 3.2 Wilson Score 95% Confidence Interval
Because antimicrobial resistance proportions frequently approach $0\%$ or $100\%$, AMR-INTEL uses the **Wilson score interval** (rather than the normal/Wald approximation) with $z = 1.959964$:

$$\text{CI}_{95\%}(\hat{p}_g) = \frac{\hat{p}_g + \frac{z^2}{2 N_g} \pm z \sqrt{\frac{\hat{p}_g(1 - \hat{p}_g)}{N_g} + \frac{z^2}{4 N_g^2}}}{1 + \frac{z^2}{N_g}}$$

### 3.3 Minimum Denominator Guardrails (CLSI M39 / WHO GLASS Standards)
- **Standard Reliability Threshold**: $N_g \ge 30$ tested isolates (CLSI M39 cumulative antibiogram standard).
- **Low-Denominator Flag**: Strata with $10 \le N_g < 30$ are displayed with `denominator_status = "LOW_DENOMINATOR"` and downgraded in Early Warning confidence.
- **Insufficient-Denominator Flag**: Strata with $N_g < 10$ are flagged `denominator_status = "INSUFFICIENT_DENOMINATOR"` and excluded from automated `CRITICAL` / `HIGH` alert escalation.

### 3.4 WHO GHO Indicator Summary Statistics (No Raw Isolate Denominators)
For `WHO_GHO_INDICATOR` datasets (e.g., `AMR_INFECT_MRSA` and `AMR_INFECT_ECOLI`), WHO GHO publishes country-level proportions (typically national medians or reported percentages) without isolate counts. Accordingly:
- Regional/global rollups report **country count ($k$)**, **median**, **Q1 (25th percentile)**, and **Q3 (75th percentile)**—explicitly tagged `aggregation_method = "country_median_iqr_no_isolate_denominator"`.
- Country-level uncertainty bands use WHO's own published `Low` and `High` fields whenever present (never synthesized).

---

## 4. Mathematical Definition of the AMR Risk Index

The **AMR Risk Index** ($R_s \in [0, 100]$) prioritizes surveillance signals **strictly within a single homogeneous stratum** $s$:
- For GLASS lab data: $s = (\text{country\_or\_region}, \text{specimen\_type}, \text{pathogen}, \text{antibiotic})$
- For WHO GHO indicators: $s = (\text{country\_or\_region}, \text{indicator\_code})$

It is a weighted linear combination of four bounded, auditable sub-scores $B_s, T_s, A_s, C_s \in [0, 1]$:

$$R_s = 100 \times \left(0.40\,B_s + 0.25\,T_s + 0.20\,A_s + 0.15\,C_s\right)$$

### 4.1 Sub-Score Definitions

1. **Resistance Burden ($B_s \in [0, 1]$, weight $0.40$)**  
   Measures current observed resistance percentage $\hat{p}_{s,t}$ in the latest reporting year $t$:
   $$B_s = \operatorname{clip}\left(\frac{\hat{p}_{s,t}}{100.0},\; 0,\; 1\right)$$

2. **Trend Acceleration ($T_s \in [0, 1]$, weight $0.25$)**  
   Let $\beta_s$ be the Ordinary Least Squares (OLS) linear slope (in percentage points per year) over the trailing window of $m \in [3, 5]$ observed years for stratum $s$:
   $$\beta_s = \frac{\sum_{j=1}^{m} (y_j - \bar{y})(\hat{p}_{s,y_j} - \bar{p}_s)}{\sum_{j=1}^{m} (y_j - \bar{y})^2}$$
   Only worsening (positive) trends contribute to risk, saturating at $+10.0$ percentage points/year:
   $$T_s = \begin{cases} \operatorname{clip}\left(\dfrac{\max(0, \beta_s)}{10.0},\; 0,\; 1\right) & \text{if } m \ge 3 \\ 0 & \text{if } m < 3 \text{ (flagged } \texttt{INSUFFICIENT\_HISTORY}\text{)} \end{cases}$$

3. **Statistical Anomaly Signal ($A_s \in [0, 1]$, weight $0.20$)**  
   Let $\mu_{\text{hist}}$ and $\sigma_{\text{hist}}$ be the mean and sample standard deviation of stratum $s$ across prior years $\{y_1, \dots, y_{m-1}\}$ (requiring at least 3 prior years). Using a stability floor of $1.0$ percentage point to prevent division-by-zero on flat baselines:
   $$z_s = \frac{\hat{p}_{s,t} - \mu_{\text{hist}}}{\max(\sigma_{\text{hist}},\; 1.0)}, \qquad A_s = \begin{cases} \operatorname{clip}\left(\dfrac{\max(0, z_s)}{3.0},\; 0,\; 1\right) & \text{if } m - 1 \ge 3 \\ 0 & \text{otherwise} \end{cases}$$

4. **Clinical Criticality Weight ($C_s \in [0, 1]$, weight $0.15$)**  
   Deterministic clinical priority score derived from the official **WHO Bacterial Priority Pathogens List (BPPL) 2024** × **WHO AWaRe 2023** antibiotic class:

| WHO BPPL 2024 Tier | Reserve Antibiotic | Watch Antibiotic | Access Antibiotic | Unmapped / Indicator-Only |
| :--- | :---: | :---: | :---: | :---: |
| **Critical** | `1.00` | `0.95` | `0.80` | `0.90` |
| **High** | `0.90` | `0.75` | `0.60` | `0.75` |
| **Medium** | `0.75` | `0.55` | `0.45` | `0.50` |
| **Other / General** | `0.65` | `0.45` | `0.30` | `0.35` |

### 4.2 Severity & Confidence Classification
- **Severity Tiers**:
  - `CRITICAL`: $R_s \ge 75.0$ (or $\hat{p}_{s,t} \ge 50.0\%$ with $z_s \ge 2.0$ and sufficient denominator)
  - `HIGH`: $55.0 \le R_s < 75.0$
  - `ELEVATED`: $35.0 \le R_s < 55.0$
  - `BASELINE`: $R_s < 35.0$
- **Confidence Tiers**:
  - `HIGH`: Valid denominator ($N_g \ge 30$ for GLASS, or verified WHO GHO record) AND $m \ge 4$ reporting years.
  - `MODERATE`: Valid denominator AND $m = 3$ reporting years.
  - `INSUFFICIENT_HISTORY`: Fewer than 3 reporting years ($T_s = 0, A_s = 0$ explicitly surfaced in UI).
  - `LOW_DENOMINATOR`: GLASS stratum with $10 \le N_g < 30$.

Every API response returning an AMR Risk Index MUST include the exact component values $(B_s, T_s, A_s, C_s, \beta_s, z_s, m, N_g)$ so users and the Gemini AI layer can audit every score.

---

## 5. Gemini API Grounding & Anti-Hallucination Contract

- Gemini receives **structured, pre-computed JSON payloads** directly from verified backend queries (Cassandra / MongoDB / Spark SQL outputs).
- Prompts explicitly forbid inventing statistics, years, sample sizes, or country rates not present in the provided payload.
- Every Gemini briefing echoes the exact `source_domain`, `indicator_code` / `(pathogen, antibiotic, specimen_type)`, `source_publication_date`, and `confidence_tier` from the backend payload.

---

## 6. Honest Service Health Contract

The backend `/api/v1/health` endpoint performs live, bounded-timeout connectivity probes against each configured dependency and reports its **real state**:
- `HEALTHY`: Live connection/ping succeeded (includes measured latency in ms).
- `UNAVAILABLE`: Configured external service unreachable or returned an error (includes concise error reason).
- `LOCAL_FALLBACK`: Explicit local-mode fallback active (`EXECUTION_MODE=local` / `STORAGE_MODE=local`), clearly distinguished from a live cluster connection.
- `NOT_CONFIGURED`: e.g., `GEMINI_API_KEY` not set.

Simulated or hardcoded "all green" cluster telemetry is strictly prohibited.
