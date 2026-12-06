# AMR-INTEL

**Big Data Analytics, Statistical Early Warning & Evidence-Grounded AI Platform for Global Antimicrobial Resistance (AMR) Surveillance**

---

## Live Demo

AMR-INTEL is **publicly deployed on Render** and open for interactive exploration—no local setup required.

**Live Website:** [https://amr-intel-web.onrender.com](https://amr-intel-web.onrender.com)

| Public Service | Live URL | Purpose |
| :--- | :--- | :--- |
| **Live Web Application** | [https://amr-intel-web.onrender.com](https://amr-intel-web.onrender.com) | Cinematic 3D Globe Landing Page & Full Clinical Surveillance Command Center |
| **Public Backend API** | [https://amr-intel-api.onrender.com](https://amr-intel-api.onrender.com) | FastAPI REST & Server-Sent Events (SSE) Analytics Service (28 routes) |
| **Live Service Health Probe** | [https://amr-intel-api.onrender.com/api/v1/health](https://amr-intel-api.onrender.com/api/v1/health) | Real-time dependency telemetry & Gemini connectivity status |
| **Interactive API Docs** | [https://amr-intel-api.onrender.com/docs](https://amr-intel-api.onrender.com/docs) | Swagger / OpenAPI 3.1 interactive endpoint explorer |

### How to Explore the Live Application

1. Open **[https://amr-intel-web.onrender.com](https://amr-intel-web.onrender.com)** to view the cinematic **Digital Earth** landing page.
2. Click **`ENTER AMR-INTEL`** to transition into the **Command Overview** dashboard (interactive global resistance choropleth map, KPI summaries, and top critical early warnings).
3. Use the left navigation bar to explore **Surveillance** (multi-year trends, heatmaps, anomaly scatter plots), **Early Warnings** (193 auditable alerts with mathematical decomposition modals and triage controls), **Architecture** (6-stage Big Data pipeline telemetry & interactive Spark SQL Explorer), and **AI Copilot**.
4. **Access Gemini Copilot**: Click **`Copilot`** in the top command bar from any screen to open the slide-over drawer, or open the **AI Copilot** Studio page to generate live evidence-grounded surveillance briefings, trend explanations, alert analyses, and streaming Q&A.

> **Note on Render Free Tier:** The backend runs on Render's Free tier (`512 MB RAM`). If the API container has spun down after inactivity, the first request may take ~30–50 seconds to wake up before responding normally.

---

## Public Deployment Status

AMR-INTEL enforces **honest live service probing** via `/api/v1/health`—disconnected or fallback services are never misrepresented as live cloud clusters.

| Component | Public Render Cloud Status | Local Docker (`--profile full`) Status | Details |
| :--- | :--- | :--- | :--- |
| **Frontend SPA (`amr-intel-web`)** | **Deployed & Live** | Live (`http://localhost:5173`) | Render Static Site built with Vite 6 (`VITE_API_BASE_URL` wired to public API) |
| **FastAPI Backend (`amr-intel-api`)** | **Deployed & Live (`HEALTHY`)** | Live (`http://localhost:8000`) | Docker Web Service with WHO datasets pre-baked at build time (`PREBUILD_WHO_DATA=1`) |
| **Google Gemini AI** | **Live Generation Verified (`GEMINI_CONNECTED` / `GEMINI_LIVE`)** | Live when key configured | Official `google-genai` SDK (`gemini-3.5-flash-lite` primary + 4-model failover) |
| **MongoDB 7.0** | **`LOCAL_FALLBACK`** | Live container (`:27017`) | Served via pre-baked JSON document mirror (`mongodb_mirror/`) on Render Free |
| **Apache Cassandra 4.1** | **`LOCAL_FALLBACK`** | Live container (`:9042`) | Served via pre-baked SQLite time-series mirror (`cassandra_mirror.db`) on Render Free |
| **Hadoop HDFS 3.3.6** | **`LOCAL_FALLBACK`** | Live NameNode + DataNode | Served via pre-baked local HDFS zone mirror (`.local_data/hdfs/`) on Render Free |
| **Apache Spark 3.5.3 / Spark SQL** | **`LOCAL_FALLBACK`** | Live Master + Worker | Schema-identical PyArrow Parquet + SQLite ANSI window engine on Render Free |

---

## Project Overview

### Problem Statement

Global antimicrobial resistance surveillance data published by the World Health Organization (WHO) is fragmented across separate OData JSON APIs, Excel workbooks, and reporting methodologies. WHO Global Health Observatory (GHO) SDG 3.d.2 bloodstream indicators publish national resistance percentages without raw isolate counts, whereas WHO-GASP gonococcal surveillance separates resistance proportions and tested isolate counts across distinct endpoints, and WHO AWaRe / BPPL 2024 clinical taxonomies reside in separate reference files. Naive aggregation across incompatible domains produces statistically invalid results. Public health analysts need a scalable Big Data platform that integrates verified WHO datasets under strict domain isolation, detects multi-year resistance trends and anomalies quantitatively, and provides evidence-grounded decision support.

### Key Features

- **Strict Data Domain Isolation & Zero Fabrication**: Cryptographically verified (`SHA-256`) official WHO datasets with `WHO_GHO_INDICATOR`, `WHO_GHO_GASP_PAIRED`, `WHO_GLASS_LAB_SURVEILLANCE`, and `WHO_REFERENCE_TAXONOMY` strictly separated across storage, analytics, APIs, and AI prompts.
- **Six-Stage Big Data Pipeline**: Layered HDFS data lake, PySpark/PyArrow Parquet ETL, two Hadoop Streaming MapReduce jobs (with an associative combiner cutting shuffle volume by `67.44%`), Spark SQL ANSI window functions (`LAG`, 3-year moving averages/weighted rates, `PERCENT_RANK`), and dual-sink Cassandra + MongoDB export.
- **Auditable Statistical Early Warning Engine**: Evaluates `645` homogeneous strata across `135` countries using a bounded 0–100 **AMR Risk Index** (`0.40 Burden + 0.25 OLS Slope + 0.20 Historical Z-Score + 0.15 BPPL × AWaRe Criticality`), emitting `193` actionable alerts (`22` CRITICAL, `29` HIGH, `142` ELEVATED) and `48` statistical anomalies (`Z >= 2.0`) governed by CLSI M39 minimum-denominator guardrails (`n_tested < 10` capped at `ELEVATED`).
- **Evidence-Grounded Gemini AI Studio & Streaming Copilot**: Powered by the official `google-genai` SDK (Interactions API v1) with structured `<VERIFIED_SURVEILLANCE_DATA>` grounding, real-time incremental SSE streaming, automatic failover (`gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.6-flash` → `gemini-4-hydrogen`), strict non-caching of error fallbacks, and transparent UI status badges (`GEMINI LIVE`, `CACHED RESPONSE`, `DETERMINISTIC FALLBACK`, `GEMINI API ERROR`).
- **Interactive Clinical Command Center**: Animated Dark Clinical Command Center (with Light Clinical Mode toggle) featuring a 3D Digital Earth landing page, D3-Geo Natural Earth world map, Recharts trend & anomaly analytics, region × antibiotic heatmap, interactive Spark SQL Explorer, alert triage audit workflow, and Live Service Probes panel.
- **Production Hardening**: Proxy-safe per-IP AI rate limiting (`HTTP 429` + `Retry-After`), MongoDB URI & API-key secret redaction across health responses and logs, restrictive CORS allowlist (`allow_credentials=False`), SSE anti-buffering headers, and frontend `AbortController` timeouts.

---

## Verified Official Dataset Sources

All raw files are hashed in `data/raw/manifest.json` with verbatim WHO publication timestamps.

| Dataset | Official Source | Domain (`source_domain`) | Raw / Curated Records | Denominator Policy |
| :--- | :--- | :--- | :--- | :--- |
| **SDG 3.d.2 MRSA** (`AMR_INFECT_MRSA`) | WHO GHO OData API | `WHO_GHO_INDICATOR` | `499` / `499` (2016–2023) | Percentage-only; country median & IQR |
| **SDG 3.d.2 *E. coli* 3GCR** (`AMR_INFECT_ECOLI`) | WHO GHO OData API | `WHO_GHO_INDICATOR` | `506` / `506` (2016–2023) | Percentage-only; country median & IQR |
| **WHO-GASP DS/R Proportion** + **Tested Isolates** | WHO GHO / WHO-GASP | `WHO_GHO_GASP_PAIRED` | `2,713` raw each → `2,684` cleaned paired (`4` dups, `25` zero-tested removed) | `1,147,352` tested isolates; weighted pooling + Wilson 95% CI |
| **WHO AWaRe 2023** (`EML/2023.04`) | WHO IRIS (`10665/371093`) | `WHO_REFERENCE_TAXONOMY` | `257` (`87` Access, `141` Watch, `29` Reserve) | Clinical stewardship lookup |
| **WHO BPPL 2024** (`ISBN 978-92-4-009346-1`) | WHO Publication | `WHO_REFERENCE_TAXONOMY` | `15` (`4` CRITICAL, `7` HIGH, `4` MEDIUM) | Clinical priority weighting |
| **WHO Country Dimensions & Indicator Catalog** | WHO GHO OData API | `WHO_REFERENCE_TAXONOMY` | `234` countries + `7` indicators | ISO-3 & WHO region enrichment |
| **WHO GLASS Laboratory Surveillance** | WHO GLASS Dashboard (manual import) | `WHO_GLASS_LAB_SURVEILLANCE` | **`0` records** (isolated import slot & 20-col Parquet schema) | Zero synthetic records fabricated |

---

## Technology Stack

- **Big Data Storage & Columnar Format**: Apache Hadoop HDFS `3.3.6`, Apache PyArrow `>=18.0.0`, Apache Parquet (Snappy)
- **Distributed Processing**: Hadoop Streaming MapReduce (Python mapper/combiner/reducer), Apache Spark `3.5.3`, PySpark, Spark SQL (ANSI window functions)
- **Polyglot NoSQL Databases**: Apache Cassandra `4.1` (5 wide-column time-series & alert tables) and MongoDB `7.0` (7 indexed document collections, 17 indexes), plus transparent local SQLite/JSON mirrors
- **Backend & Security**: Python `3.12+`, FastAPI `>=0.115.0`, Uvicorn, Pydantic v2, Motor, PyMongo, `cassandra-driver`, HTTPX
- **Generative AI**: Google Gemini API via official `google-genai` SDK (`>=3.5.0`, Interactions API v1)
- **Frontend & Visualization**: React `19`, TypeScript `5.7`, Vite `6.1`, Tailwind CSS `3.4`, Framer Motion `12.4`, D3-Geo `3.1`, TopoJSON / World-Atlas, Recharts `2.15`, Vitest `3.0`
- **Containerization & Cloud Deployment**: Docker, Multi-profile Docker Compose, Render (`render.yaml` Blueprint), GitHub

---

## System Architecture

```text
Official WHO APIs (GHO OData, WHO-GASP, WHO IRIS AWaRe 2023, WHO BPPL 2024)
        │  [fetch_who_data.py + verify_datasets.py -> SHA-256 manifest.json]
        ▼
Hadoop HDFS 3.3.6 Data Lake (/amr_intel/{raw, curated, mapreduce, analytics})
        │  (Local Mirror: .local_data/hdfs/)
        ├──► PySpark / PyArrow ETL ──► Curated Parquet (1,005 SDG + 2,684 GASP + 0 GLASS)
        ├──► Hadoop MapReduce      ──► Resistance Rates (510 strata) & MDR Hotspots (204)
        ├──► Spark SQL Window Jobs ──► LAG, 3-Yr MA/Weighted Rates, 326 Regional Benchmarks
        └──► Early Warning Engine  ──► 645 Strata Scored -> 193 Alerts & 48 Anomalies
                │
                ├──► Apache Cassandra 4.1 (5 Time-Series & Alert Tables / SQLite Mirror)
                └──► MongoDB 7.0          (7 Indexed Collections / JSON Mirror)
                        │
                        ▼
             FastAPI Backend (28 REST & SSE Routes, Rate Limit, CORS, Live Probes)
                ├──► Google Gemini API (google-genai SDK, Evidence Grounded, 4-Model Failover)
                └──► React 19 + TypeScript + D3-Geo + Recharts Clinical Command Center
```

For full mathematical equations, denominator rules, and scientific invariants, see [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

---

## Core Scientific & Engineering Principles

1. **Zero Fabricated Data**: Every WHO dataset is downloaded directly from official WHO endpoints (`ghoapi.azureedge.net`, `iris.who.int`) or imported from verified official WHO GLASS exports, hashed (`SHA-256`), and recorded in `data/raw/manifest.json`.
2. **Strict Indicator Separation**: WHO GHO SDG 3.d.2 indicators (`WHO_GHO_INDICATOR`), WHO-GASP paired records (`WHO_GHO_GASP_PAIRED`), and WHO GLASS laboratory isolate records (`WHO_GLASS_LAB_SURVEILLANCE`) are stored and analyzed separately—incompatible indicators are never merged.
3. **Statistically Valid Denominators**: Pooled resistance rates use denominator weighting ($\sum r_i / \sum n_i$) with Wilson score 95% confidence intervals and CLSI M39 ($N \ge 30$) reliability flags; GHO indicators without isolate counts use country median/IQR.
4. **Auditable AMR Risk Index**: Fully defined and documented in [docs/METHODOLOGY.md](docs/METHODOLOGY.md).
5. **Grounded AI & Honest Health Checks**: Gemini explanations consume verified backend analytics only; health endpoints report actual live connectivity or explicit `LOCAL_FALLBACK` status.

---

## Local Development & Docker Compose Profiles

Copy `.env.example` to `.env` (never commit `.env` or API keys), then run either lightweight local mode or containerized Docker Compose profiles:

```powershell
# Core databases + backend + frontend (~1.5 GB RAM ceiling)
docker compose --profile core up -d

# Big Data compute & storage only (~2.6 GB RAM ceiling: HDFS NameNode/DataNode + Spark Master/Worker)
docker compose --profile bigdata up -d

# Full distributed 8-container stack (~4.1 GB RAM ceiling)
docker compose --profile full up -d
```

For lightweight local development without Docker containers, keep `EXECUTION_MODE=local` and `STORAGE_MODE=local` in `.env`:

```powershell
# 1. Fetch & cryptographically verify official WHO datasets
python data/scripts/fetch_who_data.py
python data/scripts/verify_datasets.py

# 2. Run the full 6-stage Big Data pipeline (ETL, MapReduce, Spark SQL, Early Warning, DB Export)
python scripts/run_phase2_pipeline.py

# 3. Start FastAPI backend & React frontend locally
uvicorn backend.app.main:app --reload --port 8000
npm --prefix frontend run dev

# 4. Run automated verification suites (backend + production hardening + frontend)
python -m unittest tests.test_phase2_pipeline tests.test_phase3_backend tests.test_production_hardening -v
npm --prefix frontend test
```

---

## Build Milestones

- **Phase 1 (Completed)**: Repository architecture, memory-optimized Docker profiles, formal statistical/Risk Index methodology, and verified official WHO data ingestion & SHA-256 auditing.
- **Phase 2 (Completed)**: Hadoop HDFS ingestion, MapReduce batch aggregation, PySpark & Spark SQL trend/early-warning engine, Cassandra & MongoDB schemas, and dual-sink export (with local-mode fallback).
- **Phase 3 (Completed)**: Async FastAPI backend (28 routes), live service health probes, Spark SQL explorer endpoints, and evidence-grounded Gemini AI service with SSE streaming.
- **Phase 4 (Completed & Deployed)**: Cinematic 3D Digital Earth landing page, animated Dark/Light Clinical Command Center in React + TypeScript + Tailwind CSS, live Docker infrastructure verification, production hardening, and public Render cloud deployment with verified live Gemini generation.
