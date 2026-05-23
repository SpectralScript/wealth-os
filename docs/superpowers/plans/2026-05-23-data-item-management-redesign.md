# 数据项管理彻底重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“数据项管理”从分散展示重构为能检索、诊断、切换来源、按需同步和追踪质量的真实工作台。

**Architecture:** 后端继续基于现有 DataHub catalog、provider、selection、job、quality issue 表，不新增数据库表；先在 `/api/v1/data/overview` 和 `/api/v1/data/dimensions` 中补齐数据项级可用性摘要。前端保留 `DataCenter` 数据加载模型，把 `DataOverviewPanel` 重构为“左侧数据项清单 + 右侧操作详情”的工作台，并复用现有 shadcn-ui 基础组件和同步接口。

**Tech Stack:** FastAPI、SQLAlchemy、Pydantic、pytest、Next.js、React、TypeScript、Vitest、Testing Library、shadcn-ui、Tailwind semantic tokens。

---

### Task 1: 后端输出数据项级工作台字段

**Files:**
- Modify: `apps/api/app/schemas/datahub.py`
- Modify: `apps/api/app/api/v1/data.py`
- Modify: `apps/api/tests/test_datahub_api.py`

- [x] **Step 1: Write failing API test**

在 `test_data_overview_groups_dataset_status_sources_jobs_and_quality` 中断言 `price_volume` 返回：

```python
assert price_volume["status"] == "degraded"
assert price_volume["status_reason"] == "存在待处理质量问题。"
assert price_volume["dataset_codes"] == ["cn_a_daily_bars", "hk_daily_bars", "us_daily_bars"]
assert "A 股日 K 数据" in price_volume["dataset_names"]
assert price_volume["open_quality_issue_count"] == 1
assert price_volume["latest_job"]["status"] == "completed"
assert price_volume["primary_provider_code"] == "tushare"
assert price_volume["fallback_provider_names"] == ["AKShare"]
```

- [x] **Step 2: Verify RED**

Run: `uv run pytest tests/test_datahub_api.py::test_data_overview_groups_dataset_status_sources_jobs_and_quality -q`

Expected: FAIL，当前 `DataDimensionItemRead` 没有数据项级状态、数据集映射和最近任务字段。

- [x] **Step 3: Extend schema**

给 `DataDimensionItemRead` 增加：

```python
status: str = "not_configured"
status_reason: str = "尚未选择主数据源。"
dataset_codes: list[str] = Field(default_factory=list)
dataset_names: list[str] = Field(default_factory=list)
primary_provider_code: str | None = None
primary_provider_name: str | None = None
fallback_provider_codes: list[str] = Field(default_factory=list)
fallback_provider_names: list[str] = Field(default_factory=list)
latest_job: "DataJobRead | None" = None
open_quality_issue_count: int = 0
```

- [x] **Step 4: Populate fields**

在 `build_dimension_catalog` 保留 `datasets`，构造 `dataset_by_code`，并把 `open_issues` 传入 `build_dimension_item`。`build_dimension_item` 从关联 dataset 聚合最差状态、主备来源、最近任务、质量问题数和 dataset 名称。

- [x] **Step 5: Verify GREEN**

Run: `uv run pytest tests/test_datahub_api.py::test_data_overview_groups_dataset_status_sources_jobs_and_quality -q`

Expected: PASS。

### Task 2: 前端数据项工作台信息架构

**Files:**
- Modify: `apps/web/src/types/datahub.ts`
- Modify: `apps/web/src/features/data/data-overview-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [x] **Step 1: Write failing UI test**

更新默认数据项管理测试，要求页面提供：

```tsx
expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
expect(screen.getByRole("combobox", { name: "数据类型" })).toBeTruthy();
expect(screen.getByRole("combobox", { name: "可用状态" })).toBeTruthy();
expect(screen.getByRole("button", { name: /价格成交量/ })).toBeTruthy();
expect(screen.getByRole("heading", { name: "价格成交量" })).toBeTruthy();
expect(screen.getByRole("combobox", { name: "价格成交量数据源" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "关联同步数据" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "字段与来源映射" })).toBeTruthy();
```

- [x] **Step 2: Verify RED**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "默认展示按两级数据类型组织的数据项管理页面"`

Expected: FAIL，当前页面没有搜索筛选和右侧详情工作台。

- [x] **Step 3: Update TypeScript types**

同步 `DataDimensionItemRead` 新增字段，保持字段名与后端一致。

- [x] **Step 4: Rebuild `DataOverviewPanel`**

实现：
- 顶部摘要：数据项、可用、降级/失败、质量问题。
- 左侧工具栏：搜索输入、数据类型筛选、状态筛选。
- 左侧清单：按数据项显示状态、数据类型、主源、最近更新、质量问题。
- 右侧详情：状态解释、主键、更新频率、数据源选择、关联同步数据、按需同步表单、schema 字段、provider mapping。
- 保留真实操作：`onSourceChange`、`onManualSyncChange`、`onRunDataJob`。

- [x] **Step 5: Verify GREEN**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "默认展示按两级数据类型组织的数据项管理页面"`

Expected: PASS。

### Task 3: 数据项检索、筛选和切换来源可用性

**Files:**
- Modify: `apps/web/src/features/data/data-overview-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [x] **Step 1: Add failing tests**

新增测试：
- 搜索“财务”后只突出财务指标，右侧切到“财务指标”。
- 状态筛选“降级/失败”后保留“价格成交量”并隐藏可用项。
- 切换“价格成交量数据源”为 AKShare 时调用 `saveDataDimensionSourceSelections`。

- [x] **Step 2: Verify RED**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据项管理"`

Expected: 新增用例 FAIL。

- [x] **Step 3: Implement interactions**

用局部 state 管理 `query`、`categoryFilter`、`statusFilter`、`selectedItemCode`，筛选结果变化时保持已选项存在；否则切到第一条结果。来源选择继续调用现有 `onSourceChange`。

- [x] **Step 4: Verify GREEN**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据项管理"`

Expected: PASS。

### Task 4: 后端查询优化

**Files:**
- Modify: `apps/api/app/api/v1/data.py`
- Modify: `apps/api/tests/test_datahub_api.py`
- Modify: `apps/web/src/lib/api-client.ts`

- [x] **Step 1: Add API filters**

给 `/api/v1/data/dimensions` 增加可选参数：
- `q`
- `category`
- `status_filter`
- `importance`

过滤在构建 catalog 后执行，返回结构仍为分类树。

- [x] **Step 2: Add tests**

验证 `q=财务` 只返回包含“财务”的数据项，`category=stock_market` 只返回股票行情分类，`status_filter=degraded` 只返回降级数据项。

- [x] **Step 3: Wire client**

扩展 `fetchDataDimensions` filters 参数。当前前端第一阶段可继续使用 overview 一次性快照，后续数据项规模增大时切换为按需查询。

- [x] **Step 4: Verify**

Run:

```bash
uv run pytest tests/test_datahub_api.py -q
npm run test --workspace web -- src/features/data/data-center.test.tsx
```

Expected: PASS。

### Task 5: 全链路验证和视觉检查

**Files:**
- Modify only if checks reveal issues.

- [x] **Step 1: Backend verification**

Run:

```bash
uv run pytest tests/test_datahub_api.py tests/test_datahub_models.py -q
```

- [x] **Step 2: Frontend verification**

Run:

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
```

- [x] **Step 3: Build and diff checks**

Run:

```bash
npm run build --workspace web
git diff --check
```

- [ ] **Step 4: Chrome visual smoke**

按项目指令使用 Chrome 或 Use Computer 打开本地 `/data`，检查桌面和窄屏下数据项清单、详情区、表单和状态标签不重叠，核心交互可以点击。

当前状态：已启动本地 dev server 并尝试通过 Use Computer 读取 Google Chrome 窗口，但本机图形自动化返回 `Computer Use server error -10005: cgWindowNotFound`。随后按项目要求改用 Chrome 插件验证，本地 `localhost:3000` 和 `localhost:3002` 均被 Chrome 安全策略拒绝访问，暂未完成视觉烟测。本轮未启动新的 dev server，也未停止既有本地进程。

### 补充增强：数据项详情质量问题联动

- [x] 在 `DataCenter` 将已加载的待处理质量问题传入数据项工作台。
- [x] 在当前数据项详情中按 `dataset_codes` 过滤并展示真实质量问题线索。
- [x] 增加 UI 测试覆盖质量问题描述、标的代码和严重级别展示。

### 补充增强：重要级别筛选

- [x] 抽出 `data-dimension-filters`，让数据项扁平化、关键词、分类、状态和重要级别筛选具备独立测试覆盖。
- [x] 在数据项工作台左侧加入“重要级别”筛选，支持按“核心”“重要”等 catalog 实际取值收窄数据项。
- [x] 清空筛选时同步重置搜索、数据类型、可用状态和重要级别，避免空结果恢复不完整。
- [x] 增加 UI 测试覆盖选择“重要”后只展示并切换到“财务指标”。

### 补充增强：质量能力融合到数据项

- [x] 移除独立“质量监控”导航入口，质量问题不再作为单独模块暴露。
- [x] 旧 `quality` workspace 兼容落到“数据项管理”，旧行情维护重定向指向 `/data?tab=overview`。
- [x] 数据项工作台增加“质量状态”筛选，支持直接定位有质量问题、阻断/失败问题或无质量问题的数据项。
- [x] 数据项工作台增加“问题类型”筛选，基于 `quality_summary.issue_types` 直接定位数据滞后、缺少交易日等具体质量问题。
- [x] 删除独立质量面板，质量问题通过数据项状态、列表筛选、详情诊断和下一步动作完成闭环。
- [x] 后端为每个数据项输出 `quality_summary`，聚合开放问题数、最严重级别、问题类型、影响数据集、影响标的、最新问题日期、建议处置和阻断标记。
- [x] 数据项详情新增“质量诊断”，直接消费 `quality_summary` 展示推荐处置和影响范围。
- [x] 数据项详情支持直接将质量问题标记为已处理，处理后刷新数据项健康摘要和待处理问题列表。
- [x] `/api/v1/data/dimensions` 支持 `quality_status` 和 `issue_type` 查询参数，服务端即可按质量状态和问题类型返回数据项目录。
- [x] 前端 `fetchDataDimensions` 支持传入 `qualityStatus` 和 `issueType`，为后续按需加载数据项目录保留真实接口能力。

## Self-Review

- Spec coverage: 搜索、筛选、详情、来源切换、按需同步、质量判断、后端字段和验证均有任务覆盖。
- Placeholder scan: no TBD/TODO placeholders.
- Type consistency: 后端 `DataDimensionItemRead` 新增字段与前端 `DataDimensionItemRead` 类型保持同名。
