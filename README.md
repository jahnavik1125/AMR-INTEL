# AMR-INTEL

**Big Data Analytics Platform for Antimicrobial Resistance (AMR) Surveillance, Trend Detection & Early Warning**

AMR-INTEL is a full-stack distributed analytics platform integrating verified **World Health Organization (WHO)** surveillance datasets across **Hadoop HDFS**, **MapReduce**, **Apache Spark & Spark SQL**, **Apache Cassandra**, **MongoDB**, **Python FastAPI**, **Google Gemini API**, and an animated **React + TypeScript + Tailwind CSS** clinical command center.

---

## Core Scientific & Engineering Principles

1. **Zero Fabricated Data**: Every WHO dataset is downloaded directly from official WHO endpoints (`ghoapi.azureedge.net`, `iris.who.int`) or imported from verified official WHO GLASS exports, hashed (`SHA-256`), and recorded in `data/raw/manifest.json`.
2. **Strict Indicator Separation**: WHO GHO SDG 3.d.2 indicators (`WHO_GHO_INDICATOR`) and WHO GLASS laboratory isolate records (`WHO_GLASS_LAB_SURVEILLANCE`) are stored and analyzed separately—incompatible indicators are never merged.
3. **Statistically Valid Denominators**: Pooled resistance rates use denominator weighting ($\sum r_i / \sum n_i$) with Wilson score 95% confidence intervals and CLSI M39 ($N \ge 30$) reliability flags; GHO indicators without isolate counts use country median/IQR.
4. **Auditable AMR Risk Index**: Fully defined and documented in [docs/METHODOLOGY.md](docs/METHODOLOGY.md).
5. **Grounded AI & Honest Health Checks**: Gemini explanations consume verified backend analytics only; health endpoints report actual live connectivity or explicit `LOCAL_FALLBACK` status.

---

## Docker Compose Profiles (Memory-Optimized for Student Laptops)

Copy `.env.example` to `.env`, then start only the profile you need:

```powershell
# Core databases only (~1.5 GB RAM ceiling: MongoDB + Cassandra)
docker compose --profile core up -d

# Big Data compute & storage only (~2.6 GB RAM ceiling: HDFS NameNode/DataNode + Spark Master/Worker)
docker compose --profile bigdata up -d

# Full distributed stack (~4.1 GB RAM ceiling)
docker compose --profile full up -d
```

For lightweight development without running every container, set `EXECUTION_MODE=local` and `STORAGE_MODE=local` in `.env`.

---

## Phase 1 Quickstart (Official WHO Data Ingestion & Verification)

```powershell
# 1. Fetch verified official WHO GHO SDG 3.d.2 indicators + WHO AWaRe 2023 taxonomy
python data/scripts/fetch_who_data.py

# 2. Independently verify SHA-256 checksums, JSON schemas, publication dates & domain isolation
python data/scripts/verify_datasets.py

# 3. Run complete Phase 1 verification suite on Windows
powershell -ExecutionPolicy Bypass -File scripts/verify_phase1.ps1
```

---

## Five-Phase Build Roadmap

- **Phase 1 (Current)**: Repository architecture, memory-optimized Docker profiles, formal statistical/Risk Index methodology, and verified official WHO data ingestion & auditing foundation.
- **Phase 2**: Hadoop HDFS ingestion, MapReduce batch aggregation, PySpark & Spark SQL trend/early-warning engine, Cassandra & MongoDB schemas and dual-sink export (with local-mode fallback).
- **Phase 3**: Async FastAPI backend, real service health probes, Spark SQL explorer endpoints, and grounded Gemini API epidemiological intelligence service.
- **Phase 4**: Animated Dark Clinical Command Center (with Light Clinical Mode toggle) in React + TypeScript + Tailwind CSS.
- **Phase 5**: End-to-end integration testing, performance verification, and full dashboard walkthrough.
