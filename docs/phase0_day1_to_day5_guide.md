# Phase 0（Day 1–5）逐日实操与靶向学习指南

> **阶段目标**：5 天内把 **Git + Linux/终端 + Python 工程化 + Docker + PostgreSQL (`pgvector`)** 的最小工程地基打牢，拉取真实 NHTSA 2026 官方数据并完成第一份《真实数据质量探查报告》，为 Day 6 启动 `AutoGuard-Lake` 数仓建模做好 100% 准备。
>
> **本机实测状态**（已检测）：Windows + **23.7 GB 内存** + **D 盘 166.3 GB 可用** + `git 2.52` + `uv 0.12.2`（已自动配置 Python 3.12 虚拟环境）。唯一待装软件：**Docker Desktop（推荐开启 WSL2 后端）**；待配项：**Git 全局用户名/邮箱**。

---

## Day 1：补齐 Docker + Git 规范工作流（约 6 小时）

### 1. 环境补齐（1.5 小时）
- **配置 Git 身份**（当前为空，首次提交前必须配置）：
  ```powershell
  git config --global user.name "YourName"
  git config --global user.email "your_email@example.com"
  ```
- **安装 Docker Desktop（Windows）**：
  1. 前往官网安装 Docker Desktop，安装时勾选 **Use WSL 2 instead of Hyper-V**。
  2. 如系统提示缺少 WSL2 Ubuntu，可在管理员 PowerShell 运行 `wsl --install -d Ubuntu` 并重启电脑。
  3. 重启后打开 Docker Desktop，在终端执行 `docker --version` 与 `docker compose version` 确认正常返回。
- **GitHub 建仓并完成首次推送**：
  1. 在 GitHub 新建仓库 `autoguard`（建议先设为 Public 或 Private，记得**不要**勾选 Add README/gitignore，避免冲突）。
  2. 在 `d:\实习项目\autoguard` 下检查状态并做首次规范提交：
     ```powershell
     git status
     git add .
     git commit -m "chore: initialize AutoGuard Phase 0 repo scaffold"
     git remote add origin https://github.com/<你的用户名>/autoguard.git
     git push -u origin main
     ```

### 2. 靶向学习与实操练习（4.5 小时）
- **Git 核心练习**（不要只背命令，直接在仓库里练一遍）：
  1. 创建新分支：`git checkout -b docs/day1-practice`
  2. 在 `docs/adr_and_debug_log.md` 末尾新增一条今天的真实环境安装记录（哪怕只是一条报错或配置记录）。
  3. 提交并切回主干合并：`git add` → `git commit -m "docs: add day 1 setup log"` → `git checkout main` → `git merge docs/day1-practice` → `git branch -d docs/day1-practice`。
- **Linux / 终端高频 10 条命令**（如果在 WSL2 Ubuntu 中操作更佳）：`pwd`, `ls -la`, `cd`, `cat`/`head`/`tail`, `grep`, `mkdir -p`, `cp`/`mv`, `env`/`export`, `ps aux`, `curl -I`。

**Day 1 验收标准**：`docker compose version` 正常输出，GitHub 仓库已有第一次规范 Commit。

---

## Day 2：Python 工程化通关 + 精读骨架代码（约 6–7 小时）

> **防 Vibe Coding 核心原则**：项目里现在一共只有 3 个核心 Python 文件，共不到 350 行。今天请**逐行读懂每一行**，建立“工程代码 vs 笔记本脚本”的清晰体感。

### 1. 逐文件精读清单（3 小时）
按顺序阅读并在笔记里回答括号中的问题：
1. `pyproject.toml`（为什么锁 `>=3.12,<3.13`？`dependencies` 和 `optional-dependencies.dev` 的区别？`ruff` 做什么用？）
2. `pipelines/ingestion/schemas.py`（为什么要把 51 列写成不可变 `tuple`？`@dataclass(frozen=True)` 有什么好处？正则 `redact_narrative_pii` 为什么返回 `(cleaned, counts)` 元组？）
3. `pipelines/ingestion/download_nhtsa.py`（为什么先写入 `.part` 临时文件再 `replace`？`tenacity` 指数退避重试有什么作用？`manifest.json` 如何实现幂等跳过？）
4. `pipelines/ingestion/profile_nhtsa.py`（为什么 Polars 读 Tab 分隔文件必须设 `quote_char=None` 和 `infer_schema_length=0`？）

### 2. 独立动手编码练习（3–4 小时）
不开 AI 一键覆盖，自己动手改 2 处小功能并用 `pytest` 与 `ruff` 验证：
1. **练习 A**：打开 `tests/test_schemas_and_pii.py`，自己补充 3 个新单元测试：
   - 测试 `get_expected_columns("invalid")` 会正确抛出 `ValueError`；
   - 测试一条包含 2 个电话号码的投诉文本，验证 `counts["phone"] == 2`；
   - 测试不含 I/O/Q 的 17 位 VIN 与包含字母 `O` 的 17 位普通编码（验证合法 VIN 正则边界）。
2. **练习 B**：在终端反复运行：
   ```powershell
   uv run ruff check .
   uv run pytest -v
   ```
   尝试故意破坏一下缩进或加一个未使用的 `import os`，看 `ruff` 如何报错并用 `uv run ruff check --fix .` 修复。
3. 把今天新增的测试提交到分支再合并到 `main`（Commit 示例：`test: add schema and PII edge-case unit tests`）。

**Day 2 验收标准**：能脱离文档口头讲清上述 4 个文件的作用，且你自己写的 3 个新测试全部 `PASSED`。

---

## Day 3：下载真实 NHTSA 数据 + 生成第一份数据质量报告（约 6 小时）

### 1. 运行下载与幂等验证（1.5 小时）
```powershell
# 第一次下载 quick 范围（2025-2026 投诉约 48MB + 2010至今召回 + 全部调查）
uv run python -m pipelines.ingestion.download_nhtsa --scope quick

# 立刻再跑一次，观察是否全部显示 SKIPPED (unchanged)
uv run python -m pipelines.ingestion.download_nhtsa --scope quick
```
打开 `data/raw/nhtsa/manifest.json`，观察记录的 `sha256`、`last_modified` 和字节数。

### 2. 生成真实数据质量报告与深度探查（4.5 小时）
```powershell
uv run python -m pipelines.ingestion.profile_nhtsa --scope quick
```
打开生成的 `docs/nhtsa_data_quality_report.md`，重点观察以下 5 个真实生产数据现象（这些都是未来简历和面试的核心素材！）：
1. **Polars 解析几十万行耗时仅几秒**——顺手记录下它与你熟悉的 Pandas 速度差异。
2. **`Multi-Component Extra Rows` 占比**：用 Python/Polars 交互式挑出 3 个真实的重复 `ODINO`，打印它们的多行记录，亲眼看看“如果不拆事实表+桥接表，`INJURED` 或 `CRASH` 会怎么被重复加倍”。
3. **`YEARTXT = 9999`、极端里程、日期倒挂**的具体真实样本。
4. **`VEHICLE_OPERATOR`（2026 年 4 月新增第 51 列 PII）** 与文本内真实匹配到的 Email/Phone/VIN 样本（注意：查看时不要把真实个人隐私提交到 Git！）。
5. **召回表 `DO_NOT_DRIVE = Y` / `PARK_OUTSIDE = Y`** 对应哪些真实高危车型与部件。

**Day 3 验收标准**：仓库中成功生成真实的 `docs/nhtsa_data_quality_report.md`，并把你亲手探查到的 3 个数据坑记录进 `docs/adr_and_debug_log.md`。

---

## Day 4：容器化 PostgreSQL 16 + `pgvector` 与 SQL 进阶热身（约 6–7 小时）

### 1. 一键拉起数据库容器并验证安全权限（2 小时）
```powershell
# 启动 PostgreSQL 16 + pgvector 容器
docker compose up -d

# 检查容器健康状态（应显示 healthy）
docker compose ps

# 用管理员身份进入 psql，验证扩展和 6 个分层 Schema
docker exec -it autoguard-postgres psql -U autoguard_admin -d autoguard -c "\dx" -c "\dn"
```
**核心安全实验（必做！）**：测试我们为 Text-to-SQL 准备的最小权限角色 `readonly_agent`：
```powershell
# 尝试用 readonly_agent 建表——必须被拒绝（permission denied）！
docker exec -it autoguard-postgres psql -U readonly_agent -d autoguard -c "CREATE TABLE mart.hack_test(id int);"

# 查看该角色的强制超时配置——必须显示 5s！
docker exec -it autoguard-postgres psql -U readonly_agent -d autoguard -c "SHOW statement_timeout;"
```
记住今天这个实验：以后面试官问你“怎么防止 Text-to-SQL 删库或拖垮生产库”，这就是你第一层数据库级防线！

### 2. SQL 核心技能靶向热身（4–5 小时）
重点演练接下来 Phase 1（dbt 建模与调优）立刻要用到的 4 组 PostgreSQL 技能：
1. **CTE 与窗口函数**：`ROW_NUMBER() OVER (PARTITION BY odino ORDER BY ...)` 去重、`COUNT(*) OVER (...)`、`LAG/LEAD` 计算月环比。
2. **PostgreSQL 范围分区（Range Partitioning）** 与 **复合索引** 语法。
3. **`EXPLAIN (ANALYZE, BUFFERS)`** 读法：识别 `Seq Scan`（全表扫描）vs `Index Scan` / `Bitmap Index Scan` 与分区裁剪（Partition Pruning）。
4. **`pg_trgm` 与 `tsvector`** 全文检索基础语法预览。

**Day 4 验收标准**：`autoguard-postgres` 健康运行，亲手验证 `readonly_agent` 无法写入且受 5s 超时保护。

---

## Day 5：拉取完整 MVP 数据 + Phase 0 验收 + 首次英文复盘（约 5–6 小时）

### 1. 升级拉取 MVP 完整数据集（2020–2026 近 7 年全量）
```powershell
uv run python -m pipelines.ingestion.download_nhtsa --scope mvp
uv run python -m pipelines.ingestion.profile_nhtsa --scope mvp
```
对比 `quick`（2025–2026）与 `mvp`（2020–2026）的真实总行数、Polars 解析速度、多部件重复占比和召回战役总数，把最终 `docs/nhtsa_data_quality_report.md` 提交到 Git！

### 2. Phase 0 总验收清单（全部打勾后进入 Phase 1）
- [ ] Git 全局身份已配置，GitHub 远程仓库已有 ≥ 3 次清晰规范的 Commit
- [ ] `uv run ruff check .` 与 `uv run pytest -v` 全部零错误通过
- [ ] `docker compose ps` 中 `autoguard-postgres` 为 `healthy`
- [ ] `data/raw/nhtsa/` 下已成功落盘 `mvp` 全部 4 个官方压缩包及 `manifest.json`（且 `.gitignore` 确保未提交大文件到 Git）
- [ ] `docs/nhtsa_data_quality_report.md` 已记录真实数据体量与质量基线
- [ ] `docs/adr_and_debug_log.md` 至少记录了 2 条你自己亲手解决的环境/数据问题

### 3. 首次 5 分钟英文口述复盘（外企面试提前热身）
对着手机录音或自言自语 5 分钟，尝试用英文回答这两个真实外企面试问题：
1. *"Why did you choose PostgreSQL with pgvector instead of a standalone vector database for your project?"*（参考 `ADR-001`）
2. *"Tell me about a real data quality or schema issue you discovered when profiling the NHTSA dataset."*（参考 `ADR-002`：April 2026 51-column schema drift, `VEHICLE_OPERATOR` PII column, and `ODINO` multi-component grain duplication）

---

> 完成 Phase 0（或任何一天遇到卡壳报错）时，直接把报错或进度发给我，我们立即无缝启动 **Phase 1（Day 6–14）：Polars 批量增量入库 + Quarantine 脏数据隔离 + dbt 分层数仓与分区调优 + Airflow 编排**！
