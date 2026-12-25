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

### 2026-12-25：Phase 0 Day 1 — Windows WSL2、Docker Desktop 与 Git 换行符环境配置
- **Date**: 2026-12-25
- **Symptom**:
  1. 首次运行 `wsl --install -d Ubuntu` 并重启电脑后，没有自动弹出 Ubuntu 安装窗口；创建 Linux 用户时输入纯数字不合规。
  2. 首次执行 `git add .` 时，终端对多个文件刷屏提示 `LF will be replaced by CRLF`。
- **Root Cause**:
  1. 首次安装命令只装完了 WSL 引擎（3.0.5）并启用了 `VirtualMachinePlatform` 虚拟机组件，未下载 Ubuntu 镜像就要求重启；此外 Linux 用户名规范要求必须以小写英文字母开头。
  2. Windows 版 Git 默认开启 `core.autocrlf=true`，会在检出时把标准的 `LF` 换行符转为 Windows 的 `CRLF`，容易导致后续 Docker 容器内的 Linux 脚本运行报错。
- **Fix & Verification**:
  1. 重启后通过 `wsl --status` 确认默认版本已为 `2`，重新执行 `wsl --install -d Ubuntu` 完成 Ubuntu 初始化；安装 Docker Desktop 时选择 **Per-user + WSL 2** 后端，验证 `docker --version`（`29.10.2`）与 `docker compose version`（`v5.8.1`）均正常输出。
  2. 执行 `git config --global core.autocrlf input` 统一保持 `LF` 换行符，并成功将初始仓库推送至 GitHub `main` 分支。
- **Interview Takeaway**: 在 Windows 上做容器化数据工程开发时，尽早统一 WSL2 后端与 Git `LF` 换行符配置，可以避免“本机正常、Linux 容器里报错”的隐蔽环境问题。
