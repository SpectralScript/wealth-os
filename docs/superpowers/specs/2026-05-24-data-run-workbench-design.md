# 同步与运行记录运行工作台设计

## 目标

将数据中心的“同步与运行记录”从只读任务表重构为简约、可排障、可处置的运行工作台。用户进入页面后，应能快速判断当前是否有同步任务卡住、最近失败原因是什么、影响了哪些同步数据，并能对失败任务使用原参数重新提交。

首轮重构坚持真实可用优先：所有统计、筛选、详情和重试都来自后端真实任务记录；不做图表大屏、批量导出、任务取消、调度器编辑、WebSocket 实时推送或仅用于展示的假功能。

## 现状问题

当前 `apps/web/src/features/data/data-run-panel.tsx` 只展示最近任务表格，信息密度和操作闭环不足：

- 只能看到 `DataCenter` 初始加载的最近 20 条任务，无法在运行记录页按状态、数据集、数据源、任务类型或关键字继续筛选。
- 任务错误、参数、symbols 和 lineage 被压在同一行或完全不可见，排障时仍需转到后端或数据库。
- 失败任务的重试能力已经在数据源详情里存在，但运行记录页没有直接入口。
- 后端 `GET /api/v1/data/jobs` 返回数组，缺少分页总数和运行摘要，前端无法准确表达“筛选后共多少条”和“当前还有多少失败任务”。
- 页面没有处置队列，失败、运行中、排队任务与已完成任务混在一起，用户需要自行扫描。

## 推荐方案

采用“运行工作台”布局，保留简约表格作为主视图，同时增加四个真实工作流能力：

1. 运行摘要：展示运行中、失败、排队、最近成功任务。
2. 处置队列：只聚焦失败、运行中和排队任务，帮助用户优先处理异常。
3. 可筛选记录：后端过滤、分页，避免只在前端假筛最近 20 条。
4. 任务详情：选中任务后展示参数、错误、symbols、lineage 和重试入口。

首轮不改 `data_jobs` 数据表。耗时、摘要和处置队列都基于现有字段派生。

## 后端设计

### 新增 schema

在 `apps/api/app/schemas/datahub.py` 新增：

- `DataJobSummaryRead`
  - `running_count: int`
  - `failed_count: int`
  - `queued_count: int`
  - `completed_count: int`
  - `latest_success_at: datetime | None`
- `DataJobWorkbenchRead`
  - `items: list[DataJobRead]`
  - `total: int`
  - `summary: DataJobSummaryRead`
  - `limit: int`
  - `offset: int`

### 新增 API

在 `apps/api/app/api/v1/data.py` 新增：

`GET /api/v1/data/jobs/workbench`

查询参数：

- `provider_code?: str`
- `dataset?: str`
- `status_filter?: str`
- `job_type?: str`
- `search?: str`
- `limit: int = 50`，范围 `1..100`
- `offset: int = 0`，最小 `0`

返回：

- `items`：按 `created_at desc` 排序的任务记录。
- `total`：当前过滤条件下的总记录数。
- `summary`：当前过滤条件下的状态摘要。
- `limit` 和 `offset`：方便前端显示分页语义。

搜索范围只覆盖真实有用字段：

- `job_code`
- `dataset`
- `provider_code`
- `error_message`

摘要也使用相同过滤条件，确保用户切换数据集或数据源后看到的是当前范围内的运行状态。

### 保留旧接口

保留现有 `GET /api/v1/data/jobs` 返回数组，继续供数据源详情、初始化后刷新和其他旧调用使用。这样可以降低改动半径，避免一次性迁移所有调用点。

## 前端设计

### 类型与 API client

在 `apps/web/src/types/datahub.ts` 新增：

- `DataJobSummaryRead`
- `DataJobWorkbenchRead`

在 `apps/web/src/lib/api-client.ts` 新增：

- `fetchDataJobWorkbench(accessToken, filters): Promise<DataJobWorkbenchRead>`

过滤参数与后端一致，前端只发送非空字段。

### 状态归属

`DataCenter` 继续负责全局快照加载、重试任务、刷新 overview 和 quality issues。

运行工作台自己的筛选、选中任务、分页 offset 由 `DataRunPanel` 管理。原因是这些状态只服务运行记录页，不应污染数据项和数据源工作区。

`DataCenter` 需要给 `DataRunPanel` 传入：

- `accessToken`
- 初始 `jobs`
- `isReady`
- `retryingJobId`
- `onRetryJob`

`DataRunPanel` 首次渲染可以用初始 `jobs` 形成即时内容，然后调用 `fetchDataJobWorkbench` 获取完整摘要和分页结果。

### 组件拆分

`apps/web/src/features/data/data-run-panel.tsx` 作为组合入口，新增局部组件：

- `RunSummaryStrip`
  - 四个稳定尺寸摘要块：运行中、失败、排队、最近成功。
  - 只显示必要数字和最近成功时间，不引入趋势图。
- `RunAttentionQueue`
  - 从当前 workbench items 中取状态为 `failed`、`running`、`syncing`、`queued` 的任务。
  - 按失败、运行中、排队顺序展示。
  - 点击队列项会选中同一任务并展示详情。
- `RunJobFilters`
  - 使用 `Input` 和 `Select`。
  - 筛选项：关键字、同步数据、数据源、状态、任务类型。
  - 提供“刷新”和“清空筛选”。
- `RunJobTable`
  - 使用项目已有 `Table`。
  - 列：同步数据、状态、数据源、任务类型、耗时、写入/更新/失败、开始时间。
  - 行点击切换详情。
  - 失败行不做夸张颜色，仅用状态标签和轻量背景提示。
- `RunJobDetail`
  - 展示选中任务的基础信息、symbols、params、lineage、错误信息。
  - 失败任务展示“重试”按钮，调用 `onRetryJob`。
  - 无选中任务时展示真实空态。

### 视觉与交互约束

- 页面仍在 `DataWorkspaceFrame` 内，不新增营销式 hero 或装饰图。
- 使用 shadcn-ui 基础组件和 `docs/frontend_ui_guidelines.md` 的约束。
- 业务页面不直接写原生 `<button>`、`<input>`、`<select>`、`<table>`。
- 使用语义 token：`bg-background`、`bg-card`、`bg-muted`、`border-border`、`text-muted-foreground`、`bg-primary`。
- 卡片只用于信息块和详情块，不做多层嵌套卡片。
- 移动端降级为单列：摘要、处置队列、筛选、表格、详情依次排列。

## 重试与刷新流程

失败任务重试复用现有 `handleRetryDataJob(job)`：

1. 前端构造 `retry_${job.job_code}` payload。
2. `execute_now` 由 `isExecuteNowSupported(job.dataset, job.provider_code)` 决定。
3. 调用 `POST /api/v1/data/jobs/run`。
4. 成功后刷新：
   - `fetchDataOverview`
   - `fetchDataJobs({ limit: 20 })`
   - `fetchDataQualityIssues({ statusFilter: "OPEN", limit: 20 })`
   - `DataRunPanel` 当前 workbench 查询
5. toast 明确区分立即完成和重新排队。

首轮不做任务取消，因为现有后端没有 worker 心跳、取消令牌或状态机锁。加入取消按钮会造成“看起来能停，实际上停不了”的误导。

## 错误与空态

- 初始加载失败：沿用 `DataCenter` 顶层错误提示。
- workbench 查询失败：在运行记录区域显示 `Alert`，保留已有初始任务表作为降级内容。
- 无任务：显示“暂无同步记录。”
- 筛选无结果：显示“没有符合筛选条件的同步记录。”并提供清空筛选按钮。
- 无详情选中：显示“选择一条任务查看参数、错误和血缘信息。”

## 测试计划

### 后端测试

扩展 `apps/api/tests/test_datahub_api.py`：

- `test_list_data_job_workbench_returns_summary_and_total`
  - 准备 completed、failed、queued、running 任务。
  - 调用 `/api/v1/data/jobs/workbench`。
  - 断言 `summary`、`total`、`items`、`limit`、`offset`。
- `test_list_data_job_workbench_applies_filters_and_search`
  - 按 `dataset`、`provider_code`、`status_filter`、`job_type`、`search` 查询。
  - 断言只返回匹配任务，摘要也只统计过滤后范围。

### 前端测试

扩展 `apps/web/src/features/data/data-center.test.tsx`：

- “同步与运行记录页面展示运行摘要和处置队列”
  - mock workbench 返回 failed、queued、completed。
  - 断言摘要数字、处置队列和任务表。
- “运行记录筛选调用 workbench API”
  - 修改状态和关键字。
  - 断言 `fetchDataJobWorkbench` 参数。
- “选择任务后展示参数、错误和血缘”
  - 点击失败任务。
  - 断言错误、symbols、params、lineage 可见。
- “运行记录页面可以重试失败任务并刷新工作台”
  - 点击详情里的重试按钮。
  - 断言 `runDataJob` payload 和刷新调用。
- “筛选无结果展示清空筛选入口”
  - mock workbench items 为空且 total 为 0。
  - 断言空态和清空行为。

## 验证命令

实现完成后至少运行：

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py -q
npm run test --workspace web -- apps/web/src/features/data/data-center.test.tsx
npm run lint --workspace web
npm run typecheck --workspace web
```

如果运行记录页视觉结构发生明显变化，还需要通过 Chrome / Use Computer 做图形化验证，至少检查桌面宽度和一个移动宽度，确认没有文本溢出、控件重叠、空白页、错误 overlay 或不可点击的重试入口。

## 非目标

首轮明确不实现：

- 调度器编辑。
- 任务取消。
- WebSocket 或 SSE 实时推送。
- 图表趋势大屏。
- 批量导出。
- 多选批量重试。
- 数据库表结构迁移。

这些能力需要独立 worker、调度模型、取消语义、审计策略和更完整的任务状态机支撑，不能在运行记录页里用按钮或假数据冒充。

## 验收标准

- 用户能在运行记录页看到当前失败、运行中、排队和最近成功状态。
- 用户能按真实后端条件筛选任务，而不是只筛选前端已有 20 条。
- 用户能点选任务查看参数、错误、symbols 和 lineage。
- 用户能从运行记录页直接重试失败任务。
- 重试后相关数据会刷新，toast 给出真实结果或排队状态。
- 后端 workbench 接口有分页总数和摘要。
- 旧的 `GET /api/v1/data/jobs` 调用保持兼容。
- 前后端测试覆盖核心工作流。
