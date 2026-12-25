# AutoGuard: Automotive Safety AI Data Lakehouse & Diagnostic Copilot

**AutoGuard** is an end-to-end **AI Data Engineering + AI Application Engineering** platform built on official, daily-updated U.S. NHTSA Office of Defects Investigation (ODI) open datasets (2.2M+ vehicle owner complaints, safety recalls, and engineering investigations).

## Architecture Overview

1. **`AutoGuard-Lake` (AI Data Engineering & Statistical Early Warning)**
   - **Incremental Ingestion**: Daily checksum-verified ingestion with explicit schema-contract validation (handling NHTSA's April 30, 2026 51-column schema update).
   - **Data Quality & PII Governance**: Quarantine table for anomalous records (`YEARTXT=9999`, extreme mileage, inverted dates) and deterministic PII/VIN redaction (including `VEHICLE_OPERATOR` stripping).
   - **Dimensional Warehouse (`dbt` + PostgreSQL 16)**: Splits multi-component complaints (`ODINO` vs `COMPDESC`) into fact + bridge tables to prevent crash/injury double-counting, partitioned by failure year.
   - **Hash-Based Incremental AI Indexing**: `pgvector` HNSW + PostgreSQL `tsvector` dual index with `text_sha256` change detection to avoid redundant embeddings.
   - **Statistical Recall Early Warning**: EWMA/CUSUM control charts + Empirical Bayes shrinkage (EBGM) backtested against historical official NHTSA recall campaigns.

2. **`AutoGuard-Copilot` (Controlled Diagnostic Agent & Statistical Evaluation)**
   - **FastAPI + LangGraph**: Controlled state-machine agent routing between Hybrid Search (RRF + Rerank), least-privilege read-only Text-to-SQL (`sqlglot` AST guard + `readonly_agent` role), and statistical early-warning signals.
   - **Citation & Grounding Guardrail**: Verifies every cited `ODINO` / `CAMPNO` against retrieved context before returning structured diagnostics.
   - **Statistical Eval & Observability**: Langfuse tracing, golden evaluation benchmark, ablation studies with Paired Bootstrap 95% confidence intervals and McNemar significance testing.

## Quickstart (Phase 0)

```powershell
# 1. Copy environment template
Copy-Item .env.example .env

# 2. Install Python 3.12 environment & dependencies via uv
uv sync --extra dev

# 3. Run unit tests
uv run pytest

# 4. Download NHTSA datasets ("quick" = 2025-2026 ~48MB; "mvp" = 2020-2026)
uv run python -m pipelines.ingestion.download_nhtsa --scope quick

# 5. Generate real NHTSA Data Quality Profiling Report
uv run python -m pipelines.ingestion.profile_nhtsa --scope quick

# 6. Start PostgreSQL 16 + pgvector (requires Docker Desktop)
docker compose up -d
```

## Official Data Sources & Compliance

- NHTSA ODI Flat Files (`https://static.nhtsa.gov/odi/ffdd/`): Public domain U.S. Federal Government safety records (`CMPL.txt`, `RCL.txt`, `INV.txt` archived under `docs/nhtsa_schemas/`).
- PII columns (`VEHICLE_OPERATOR`, `DEALER_TEL`, full `VIN`) and embedded personal identifiers in free-text narratives are stripped/redacted prior to AI indexing.
