# 数据模块真实 TuShare 可用性 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让“数据”模块的概览、数据源、同步编排、任务记录和质量问题围绕真实 DataHub/TuShare 执行路径可用，而不只是前端展示。

**Architecture:** 后端以 `/api/v1/data/jobs/run` 为统一任务入口，`execute_now=true` 时对 TuShare 支持的数据集直接调用 provider 并写入数据库；不支持立即执行的数据源保留排队任务。前端根据后端目录、数据项目状态和 provider 健康状态选择默认数据源与执行方式，并展示真实任务结果。

**Tech Stack:** FastAPI、SQLAlchemy、TuShare SDK、Next.js、React、Vitest、pytest。

---

### Task 1: 锁定后端真实执行契约

**Files:**
- Modify: `apps/api/tests/test_datahub_api.py`
- Modify: `apps/api/app/api/v1/data.py`

- [x] **Step 1: 运行现有后端数据模块测试**

Run: `uv run pytest tests/test_datahub_api.py tests/test_datahub_ashare_master_job.py tests/test_tushare_provider.py`
Expected: PASS，作为改动前基线。

- [x] **Step 2: 为 TuShare A 股五类数据补齐立即执行 API 测试**

在 `test_datahub_api.py` 增加覆盖 `cn_a_trade_calendar`、`cn_a_adj_factors`、`cn_a_finance_basic` 的 API 层测试，确认 `/data/jobs/run` 会调用真实 provider 适配器、写入目标表和 lineage。

- [x] **Step 3: 运行新增测试确认失败或覆盖缺口**

Run: `uv run pytest tests/test_datahub_api.py`
Expected: 新增断言暴露未覆盖的后端行为，或验证现有实现已经满足契约。

- [x] **Step 4: 补齐后端实现**

按测试结果修改 `run_execute_now_job`、payload 校验或状态返回，确保 TuShare 支持的数据集均能立即执行。

### Task 2: 让前端同步编排严格绑定真实执行能力

**Files:**
- Modify: `apps/web/src/features/data/data-format.ts`
- Modify: `apps/web/src/features/data/data-center.tsx`
- Modify: `apps/web/src/features/data/data-sync-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [x] **Step 1: 运行现有前端数据模块测试**

Run: `npm run test --workspace web -- data-center.test.tsx`
Expected: PASS，作为改动前基线。

- [x] **Step 2: 增加前端契约测试**

覆盖选择不同数据项目时自动选择主源、切换非 TuShare 数据源时降级为排队任务、TuShare 支持数据集使用 `execute_now=true`。

- [x] **Step 3: 修改前端状态与提交逻辑**

确保表单 payload 的 `dataset`、`provider_code`、`execute_now`、`params` 与后端真实执行契约一致；按钮文案和禁用态反映真实可执行状态。

### Task 3: 验证数据模块端到端可用性

**Files:**
- Verify: `apps/api/tests/*`
- Verify: `apps/web/src/features/data/*`

- [x] **Step 1: 运行目标测试**

Run: `uv run pytest tests/test_datahub_api.py tests/test_datahub_ashare_master_job.py tests/test_tushare_provider.py`
Run: `npm run test --workspace web -- data-center.test.tsx`

- [x] **Step 2: 运行前端质量门禁**

Run: `npm run lint --workspace web`
Run: `npm run typecheck --workspace web`

- [x] **Step 3: 必要时通过 Chrome 做图形化检查**

如果改动影响页面布局或交互，启动本地服务并用 Chrome 插件打开数据模块，检查同步编排、数据源和任务记录页面可交互且无明显重叠。
