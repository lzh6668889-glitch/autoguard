# AutoGuard Architecture Decision Records (ADR) & Debug Log

> Maintain this log throughout all 45 days. Every engineering trade-off and production bug you diagnose here becomes authentic technical-interview material.

---

## ADR-001: Unified PostgreSQL 16 + `pgvector` Store for Warehouse & Hybrid RAG

- **Date**: 2026-12-24
- **Status**: Accepted
- **Context**: AutoGuard requires both structured dimensional modeling (dbt + SQL analytics + Text-to-SQL) and unstructured Hybrid Search (dense vector + lexical search with strict metadata pre-filtering).
- **Decision**: Use a single `pgvector/pgvector:pg16` PostgreSQL instance with dedicated schemas (`raw`, `quarantine`, `staging`, `core`, `mart`, `ai`) and HNSW + GIN (`tsvector`) indexes instead of running a separate vector database (e.g., Milvus/Qdrant).
- **Trade-offs**:
  - *Pros*: Zero cross-database sync drift between structured metadata and embeddings, transactional consistency, lower operational overhead on a single developer machine, standard SQL filtering.
  - *Cons*: At >50M–100M vectors or high-QPS multi-tenant vector workloads, dedicated vector engines (Qdrant/Milvus/Elasticsearch) scale out more easily. We will document this scale-out boundary clearly.

## ADR-002: Explicit 51-Column NHTSA Schema Contract & `ODINO` Fact/Bridge Split

- **Date**: 2026-12-24
- **Status**: Accepted
- **Context**: Inspection of official NHTSA `CMPL.txt` (updated April 30, 2026) revealed two critical real-world data engineering hazards:
  1. **Schema Drift**: NHTSA added Field #50 (`STATE_OF_INCIDENT`) and Field #51 (`VEHICLE_OPERATOR` — a PII column containing operator names) on April 30, 2026. Legacy 49-column parsers fail or misalign columns.
  2. **Grain Duplication**: `ODINO` repeats across multiple rows when a single complaint involves multiple components, while `CMPLID` is an updateable sequence ID.
- **Decision**:
  1. Enforce strict column-count validation (51 for `CMPL`, 29 for `RCL`, 11 for `INV`) at ingestion time; fail fast on unexpected schema drift.
  2. Drop `VEHICLE_OPERATOR` and `DEALER_TEL` before staging/indexing, and run regex PII redaction on `CDESCR`.
  3. Model `core.fct_complaint_case` at 1 row per `ODINO` and `core.bridge_complaint_component` at 1 row per `(ODINO, COMPDESC)` so crash/injury/fire counts are never double-counted.

---

## Debug & Troubleshooting Log

### Template (copy for every real bug you solve)
- **Date**: YYYY-MM-DD
- **Symptom**:
- **Root Cause**:
- **Fix & Verification**:
- **Interview Takeaway**:
