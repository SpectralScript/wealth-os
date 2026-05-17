# DataHub 控制面重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“数据”模块升级为以 dataset 为主轴的 DataHub 控制面，统一数据源、同步任务、质量问题和数据状态展示。

**Architecture:** 后端新增 `/api/v1/data/overview` 聚合契约，基于 provider、source selection、job、quality issue 计算 dataset 状态。前端拆分 `DataCenter` 为概览、数据源路由、同步任务、质量队列等小组件，继续使用现有 shadcn-ui 基础组件和语义 token。

**Tech Stack:** FastAPI、SQLAlchemy、Pydantic、Next.js、React、TypeScript、Tailwind CSS、shadcn-ui、pytest、Vitest。

---

### Task 1: 后端 DataHub Overview

**Files:**
- Modify: `apps/api/app/schemas/datahub.py`
- Modify: `apps/api/app/api/v1/data.py`
- Test: `apps/api/tests/test_datahub_api.py`

- [ ] 写失败测试：`GET /api/v1/data/overview` 返回 dataset 状态、主源/备用源、最近任务、开放质量问题数量。
- [ ] 实现 Pydantic overview schema。
- [ ] 实现后端聚合函数和 API 路由。
- [ ] 运行 `uv run --project apps/api pytest apps/api/tests/test_datahub_api.py -q`。

### Task 2: 前端 DataHub 类型与 API Client

**Files:**
- Modify: `apps/web/src/types/datahub.ts`
- Modify: `apps/web/src/lib/api-client.ts`
- Test: `apps/web/src/features/data/data-center.test.tsx`

- [ ] 写失败测试：数据中心加载 overview，并展示“DataHub 控制面”和 dataset 状态矩阵。
- [ ] 新增 `DataOverviewRead` 类型。
- [ ] 新增 `fetchDataOverview` API client。
- [ ] 运行目标前端测试确认 red/green。

### Task 3: 前端组件切分

**Files:**
- Create: `apps/web/src/features/data/data-format.ts`
- Create: `apps/web/src/features/data/data-overview-panel.tsx`
- Create: `apps/web/src/features/data/data-source-panel.tsx`
- Create: `apps/web/src/features/data/data-sync-panel.tsx`
- Create: `apps/web/src/features/data/data-quality-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.tsx`
- Modify: `apps/web/src/app/(main)/data/data-workflow.tsx`

- [ ] 提取状态、数据集、问题、任务文案格式化逻辑。
- [ ] 用 `Table`、`Card`、`Button`、`Select`、`Input`、`Alert` 组合控制台 UI。
- [ ] 将旧“行情维护”页签替换为新的 DataHub 质量/任务视图，不再读取旧 `market-data` 前端组件。
- [ ] 运行 `npm test -- data-center.test.tsx workflow-centers.test.tsx --run`。

### Task 4: 验证与收尾

**Files:**
- Modify as needed from previous tasks.

- [ ] 运行 API 目标测试。
- [ ] 运行 Web 目标测试。
- [ ] 运行 `npm run typecheck` 和必要 lint。
- [ ] 检查 `git diff --check`。
