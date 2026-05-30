# 股票投研 DataHub Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 AKShare 和 TuShare 中股票及影响股票的宏观、新闻、经济、公告等数据，按系统数据项抽象接入 DataHub，并支持原始数据审计、标准化转换和逐步落库。

**Architecture:** 数据接入分为 `ProviderApiSpec`、`DataItemSpec`、`DataItemAdapterSpec`、raw snapshot 和标准化 job 五层。Provider 只负责获取原始数据；adapter 负责把原始 rows 转换成系统数据项；job 负责审计、lineage、质量状态和目标表写入。

**Tech Stack:** FastAPI、SQLAlchemy、Alembic、pytest、ruff、mypy、TuShare SDK、AKShare。

---

### Task 1: 股票投研数据域目录

**Files:**
- Create: `apps/api/app/datahub/catalog/stock_research.py`
- Create: `apps/api/app/datahub/catalog/__init__.py`
- Modify: `apps/api/app/api/v1/data.py`
- Test: `apps/api/tests/test_stock_research_catalog.py`
- Test: `apps/api/tests/test_datahub_api.py`

- [x] **Step 1: 写失败测试**

测试要求 provider catalog 只返回股票投研域数据项，不返回 `cn_fund_nav`、`cn_bond_rates`、`global_fx_rates` 等非目标域数据。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_stock_research_catalog.py tests/test_datahub_api.py`
Expected: FAIL，因为 catalog 模块和 API 接入尚不存在。

- [x] **Step 3: 实现数据项目录**

新增 `ProviderApiSpec`、`DataItemSpec`，覆盖股票基础、行情、公司财务、指数行业、宏观经济、新闻公告。

- [x] **Step 4: 接入 provider catalog**

`DATASET_CATALOG` 从 `STOCK_RESEARCH_DATA_ITEM_SPECS` 生成；TuShare/AKShare planned capabilities 从 provider API spec 自动生成。

- [x] **Step 5: 验证**

Run: `uv run pytest tests/test_stock_research_catalog.py tests/test_datahub_api.py tests/test_tushare_provider.py tests/test_akshare_provider.py`
Expected: PASS。

### Task 2: 通用 raw fetcher

**Files:**
- Create: `apps/api/app/datahub/raw_fetcher.py`
- Test: `apps/api/tests/test_stock_research_catalog.py`

- [x] **Step 1: 写失败测试**

测试 TuShare `query(api_name, fields=..., **params)` 和 AKShare `getattr(client, api_name)(**params)` 能统一返回 rows。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_stock_research_catalog.py`
Expected: FAIL，因为 `app.datahub.raw_fetcher` 不存在。

- [x] **Step 3: 实现 raw fetcher**

新增 `RawDataRequest`、`RawDataResult`、`fetch_raw_data`，支持 TuShare payload 和 DataFrame-like payload，支持 AKShare list/DataFrame-like payload。

- [x] **Step 4: 验证**

Run: `uv run pytest tests/test_stock_research_catalog.py`
Expected: PASS。

### Task 3: 适配器 registry

**Files:**
- Create: `apps/api/app/datahub/adapters/registry.py`
- Create: `apps/api/app/datahub/adapters/__init__.py`
- Test: `apps/api/tests/test_stock_research_catalog.py`

- [x] **Step 1: 写失败测试**

测试 registry 至少包含现有 5 个 A 股数据项：证券、交易日历、日 K、复权因子、基础财务。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_stock_research_catalog.py`
Expected: FAIL，因为 `app.datahub.adapters.registry` 不存在。

- [x] **Step 3: 实现 registry**

新增 `DataItemAdapterSpec` 和 `STOCK_RESEARCH_ADAPTER_REGISTRY`。

- [x] **Step 4: 验证**

Run: `uv run pytest tests/test_stock_research_catalog.py`
Expected: PASS。

### Task 4: raw snapshot 审计落地

**Files:**
- Create: `apps/api/alembic/versions/20260530_0016_data_raw_snapshots.py`
- Modify: `apps/api/app/models/datahub.py`
- Modify: `apps/api/app/models/__init__.py`
- Modify: `apps/api/app/datahub/raw_fetcher.py`
- Test: `apps/api/tests/test_datahub_models.py`
- Test: `apps/api/tests/test_stock_research_catalog.py`

- [x] **Step 1: 写失败测试**

新增测试：创建 `DataRawSnapshot`，关联 `DataJob`，持久化 provider、api、params、fields、row_count、payload_hash、payload。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_datahub_models.py::test_data_raw_snapshot_persists_raw_fetch_audit`
Expected: FAIL，因为模型不存在。

- [x] **Step 3: 实现模型和迁移**

新增 `DataRawSnapshot` 表，字段包括 `job_id`、`provider_code`、`api_name`、`dataset`、`params`、`fields`、`row_count`、`payload_hash`、`payload`、`created_at`。

- [x] **Step 4: raw fetcher 生成 snapshot 输入**

新增 `RawDataResult.payload_hash` 和 `RawDataResult.to_snapshot_values(dataset)`，为 job runner 提供审计落地数据。

- [x] **Step 5: 验证**

Run: `uv run pytest tests/test_datahub_models.py tests/test_stock_research_catalog.py`
Expected: PASS。

### Task 5: 通用股票投研 raw job runner

**Files:**
- Create: `apps/api/app/datahub/jobs/stock_research_raw.py`
- Test: `apps/api/tests/test_stock_research_raw_job.py`

- [x] **Step 1: 写失败测试**

测试 runner 根据 `DataItemSpec` 和 provider api 调用 raw fetcher，创建 `DataJob`、`DataRawSnapshot`，并返回记录数量。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_stock_research_raw_job.py`
Expected: FAIL，因为 runner 不存在。

- [x] **Step 3: 实现 runner**

新增 `StockResearchRawJobRequest`、`StockResearchRawJobResult`、`run_stock_research_raw_job`。

- [x] **Step 4: 验证**

Run: `uv run pytest tests/test_stock_research_raw_job.py`
Expected: PASS。

### Task 6: 标准化 adapter 执行链路

**Files:**
- Modify: `apps/api/app/datahub/adapters/registry.py`
- Create: `apps/api/app/datahub/adapters/ashare_core.py`
- Modify: `apps/api/app/datahub/jobs/stock_research_raw.py`
- Test: `apps/api/tests/test_stock_research_adapter_job.py`

- [x] **Step 1: 写失败测试**

测试现有 5 个 A 股数据项可以通过 adapter registry 从 raw rows 转为 normalized records。

- [x] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_stock_research_adapter_job.py`
Expected: FAIL，因为 adapter callable 尚未接入。

- [x] **Step 3: 实现 adapter callable**

将现有 TuShare/AKShare normalizer 复用到 registry callable，不复制字段转换逻辑。

- [x] **Step 4: 验证**

Run: `uv run pytest tests/test_stock_research_adapter_job.py tests/test_datahub_api.py`
Expected: PASS。

### Task 7: 分批扩展股票影响数据项

**Files:**
- Modify: `apps/api/app/datahub/catalog/stock_research.py`
- Modify: `apps/api/app/datahub/adapters/registry.py`
- Add tests per data item batch.

- [x] **Batch 1:** A 股每日指标、财报三表、指数行情、指数权重。
- [x] **Batch 2:** 宏观指标：PMI、CPI、PPI、货币供应量、社融、LPR、GDP。
- [x] **Batch 3:** 新闻公告：个股新闻、上市公司公告、财经新闻。
- [x] **Batch 4:** 资金与交易结构：资金流、龙虎榜、大宗交易、沪深港通。

每个 batch 必须先接 raw snapshot，再接 adapter，再接前端可见状态。

### Task 8: 前端数据项管理联动

**Files:**
- Modify: `apps/web/src/features/data/*`
- Test: `apps/web/src/features/data/data-center.test.tsx`

- [x] **Step 1:** 数据项分组改成股票行情、公司与财务、资金与交易结构、指数与行业、宏观经济、新闻公告。
- [x] **Step 2:** planned 数据项展示权限状态和接入进度。
- [x] **Step 3:** 可执行数据项显示立即同步入口；raw-only 数据项显示原始抓取入口。

### Verification

每个 task 完成后至少运行：

```bash
uv run pytest tests/test_stock_research_catalog.py tests/test_datahub_api.py
uv run ruff check app/api/v1/data.py app/datahub tests/test_stock_research_catalog.py tests/test_datahub_api.py
uv run mypy app/api/v1/data.py app/datahub
```

涉及前端时额外运行：

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx
npm run lint --workspace web
npm run typecheck --workspace web
```
