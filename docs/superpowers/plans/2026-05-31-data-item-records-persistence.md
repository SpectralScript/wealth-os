# 通用数据项落库 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 raw snapshot 后的股票投研 adapter 输出落到系统通用数据项表，并更新任务写入统计和 lineage。

**Architecture:** 新增 `DataItemRecord` 作为通用事实存储，使用 `data_item_code + provider_code + key_hash` 做幂等 upsert。`run_stock_research_raw_job` 在原始抓取成功后查找 adapter registry，只有 `target_table == "data_item_records"` 的数据项进入通用落库，核心专表继续保持现有链路。

**Tech Stack:** SQLAlchemy、Alembic、pytest、ruff、mypy。

---

### Task 1: 通用数据项模型和迁移

**Files:**
- Modify: `apps/api/app/models/datahub.py`
- Modify: `apps/api/app/models/__init__.py`
- Create: `apps/api/alembic/versions/20260531_0017_data_item_records.py`
- Test: `apps/api/tests/test_datahub_models.py`

- [x] **Step 1: 写失败测试**

新增测试创建 `DataItemRecord`，断言能持久化 `data_item_code`、`provider_code`、`record_key`、`key_hash`、`values`、`lineage`、`source_hash`、`observed_at`。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_datahub_models.py::test_data_item_record_persists_normalized_generic_data`
Expected: FAIL，因为模型尚不存在。

- [x] **Step 3: 实现模型和迁移**

新增 `data_item_records` 表，并在 `app.models` 导出 `DataItemRecord`。

- [x] **Step 4: 验证**

Run: `uv run pytest tests/test_datahub_models.py`
Expected: PASS。

### Task 2: raw job 标准化落库

**Files:**
- Create: `apps/api/app/datahub/jobs/data_item_records.py`
- Modify: `apps/api/app/datahub/jobs/stock_research_raw.py`
- Test: `apps/api/tests/test_stock_research_raw_job.py`

- [x] **Step 1: 写失败测试**

新增测试：`cn_macro_indicators` raw job 抓取后通过 adapter 写入 `DataItemRecord`，并创建 `DataLineageEvent`，`DataJob.records_inserted` 为 1。再跑同 key 第二次，断言 `records_updated` 为 1。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_stock_research_raw_job.py::test_stock_research_raw_job_persists_adapter_records`
Expected: FAIL，因为通用落库 helper 和 raw job 串联尚不存在。

- [x] **Step 3: 实现 upsert helper**

新增 `stable_json_hash`、`persist_data_item_rows`，负责写入 `DataItemRecord` 和 `DataLineageEvent`。

- [x] **Step 4: 串接 raw job**

`run_stock_research_raw_job` 保存 snapshot 后，若 adapter 存在且目标表是 `data_item_records`，执行 adapter normalize 和 upsert，并更新 inserted/updated/failed 统计。

- [x] **Step 5: 验证**

Run: `uv run pytest tests/test_stock_research_raw_job.py tests/test_stock_research_adapter_job.py tests/test_datahub_models.py`
Expected: PASS。

### Verification

```bash
uv run pytest tests/test_stock_research_raw_job.py tests/test_stock_research_adapter_job.py tests/test_datahub_models.py tests/test_stock_research_catalog.py tests/test_datahub_api.py
uv run ruff check app/models app/datahub tests/test_datahub_models.py tests/test_stock_research_raw_job.py
uv run mypy app/models app/datahub
```
