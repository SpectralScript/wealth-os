# 数据项管理工作台重构设计

## 背景

当前“数据项管理”已经具备可检索、可筛选、可切换来源、可执行同步和可处理质量问题的基础能力，不再是单纯展示页。但现有实现仍有几个明显问题：

- 页面信息密度偏高，数据项详情把状态、来源、同步、质量、任务、字段映射全部铺开，用户很难快速判断下一步。
- 筛选能力主要在前端基于 overview 快照完成，后端 `/api/v1/data/dimensions` 虽有查询能力，但还没有完全成为真实工作台数据入口。
- `apps/web/src/features/data/data-item-panel.tsx` 已超过 1200 行，数据项列表、详情、同步表单、质量面板和技术映射耦合在一起，后续迭代风险偏高。
- “下一步动作”已有雏形，但仍主要由前端根据状态推断，后端没有输出稳定的行动语义。
- 来源切换、同步、质量处理已经真实调用接口，但操作后的局部状态刷新和证据呈现还可以更一致。

这次重构不追求大而全的后台管理系统，也不新增低效展示模块。目标是把数据项管理收敛成真正可用的工作台：用户能快速定位需要处理的数据项，知道下一步该做什么，并在操作后看到真实证据。

## 目标

1. 让用户进入数据项管理后，优先看到需要处理的数据项，而不是被技术细节淹没。
2. 围绕单个数据项形成闭环：状态诊断、来源选择、同步执行、质量处理、最近证据。
3. 保持界面简约：默认只展示高频操作和关键证据，低频技术信息折叠或下沉。
4. 强化后端工作台数据语义，避免前端重复推断业务状态。
5. 拆分前端大文件，让数据项模块可维护、可测试、可逐步扩展。
6. 保证所有功能都调用真实接口，不做假按钮、假状态或纯静态展示。

## 非目标

- 不新增数据项创建、删除、批量编辑能力。当前数据项仍来自后端 catalog。
- 不新增复杂仪表盘、图表或宽泛监控页。
- 不引入新的 UI 组件体系，继续使用 shadcn-ui 和 `apps/web/src/components/ui`。
- 不重写 DataHub 数据模型，也不新增数据库表。
- 不把数据项拆成多个独立页面；本轮仍保持一个工作台内完成核心闭环。

## 推荐方案

采用渐进式工作台重构：保留现有 API 和真实操作链路，在此基础上重排信息架构、补齐后端行动摘要、拆分前端组件，并把筛选语义逐步迁到服务端。

相比新建分页明细接口或拆成多个页面，这个方案风险最低，也最符合当前数据项规模。它能在不破坏已有来源切换、同步和质量处理能力的前提下，把页面从“能力堆叠”改成“任务驱动”。

## 用户体验设计

### 页面结构

数据项管理保留“两栏工作台”：

- 左侧为数据项队列。
- 右侧为当前数据项详情和操作区。

顶部只保留 4 个可点击摘要：

- 全部数据项
- 需处理
- 未配置
- 有质量问题

点击摘要会同步更新筛选条件。默认优先显示需处理数据项；如果没有需处理项，则显示全部数据项。

### 左侧数据项队列

左侧清单默认只展示高频判断所需信息：

- 数据项名称
- 数据类型
- 可用状态
- 主数据源
- 最新数据日期或最近同步时间
- 质量问题数量

筛选区保留：

- 搜索数据项
- 数据类型
- 可用状态

以下筛选放入“更多筛选”区域，默认收起或弱化：

- 重要级别
- 质量状态
- 问题类型

空结果状态必须提供“清空筛选”操作，并恢复到默认队列。

### 右侧详情区

右侧按使用频率重排，而不是按技术对象堆叠。

1. 状态诊断
   - 展示当前状态、状态原因、后端推荐动作和推荐原因。
   - 如果无法同步或无法切换来源，直接给出原因。

2. 来源与健康
   - 展示当前主源、备选来源、来源健康状态。
   - 来源选择仍使用真实 `PUT /api/v1/data/dimensions/{dimension_code}/source-selections`。
   - 保存后刷新数据项摘要、关联同步数据和手动同步默认值。

3. 同步操作
   - 一个数据项可能关联多个 dataset，但默认不一次性展开多个大表单。
   - 先选择要同步的数据集，再展示对应同步参数。
   - 执行方式根据 provider 能力自动判断“立即执行”或“排队任务”。
   - 提交后刷新 overview、jobs、quality issues，并在最近证据中展示结果。

4. 质量问题
   - 展示关联待处理质量问题。
   - 支持标记已处理。
   - 处理后刷新数据项健康摘要和质量问题列表。

5. 最近证据
   - 展示最近任务、写入统计、错误信息、最新数据日期。
   - 用户无需跳转即可判断操作是否生效。

6. 技术详情
   - 字段与来源映射保留，但下沉为技术详情区域。
   - 默认只展示摘要，避免淹没日常操作。

## 后端设计

### 数据项行动摘要

扩展 `DataDimensionItemRead`，新增稳定的工作台字段：

- `recommended_action`
- `recommended_action_label`
- `recommended_action_reason`
- `can_sync`
- `sync_disabled_reason`
- `source_health_summary`

推荐动作由后端基于数据项状态、主源、质量问题、最近任务和数据源健康统一计算。前端只负责展示，不重复实现业务判断。

推荐动作枚举建议：

- `configure_source`
- `check_source`
- `sync`
- `resolve_quality_issue`
- `review_latest_job`
- `none`

### 筛选语义

增强 `/api/v1/data/dimensions`：

- `status_filter=attention` 表示 `blocked`、`degraded`、`failed`、`stale`。
- `quality_status=with_issues` 返回有开放质量问题的数据项。
- `quality_status=blocking` 返回阻断性质量问题或失败状态数据项。
- `quality_status=clean` 返回无开放质量问题的数据项。
- 保留 `q`、`category`、`importance`、`issue_type`。

响应结构继续兼容现有 `categories`，并新增摘要：

- `total_count`
- `filtered_count`
- `status_counts`

这样前端可以在数据项规模变大后直接按需加载目录，而不是依赖 overview 快照完成所有筛选。

### 聚合性能

优化构建维度 catalog 时的索引：

- `dataset_by_code`
- `jobs_by_dataset`
- `latest_job_by_dimension`
- `issues_by_dataset`
- `selections_by_dataset`
- `health_by_provider`

避免在每个数据项中反复扫描 jobs、issues 和 selections。

### 来源选择防护

保存数据项来源时，后端校验 provider 是否覆盖当前数据项关联 dataset。非法 provider 返回中文错误，避免前端保存出不可执行配置。

## 前端设计

### 文件拆分

将 `data-item-panel.tsx` 拆分为更小的模块：

- `data-item-workbench.tsx`：数据项工作台容器，管理选中项和筛选状态。
- `data-item-filters.tsx`：筛选控件和摘要入口。
- `data-item-list.tsx`：左侧数据项队列。
- `data-item-detail.tsx`：右侧详情框架。
- `data-item-sync-form.tsx`：单个 dataset 的同步表单。
- `data-item-quality-panel.tsx`：质量问题诊断和处理。
- `data-item-technical-details.tsx`：字段和 provider mapping。
- `data-item-model.ts`：纯函数，包括筛选、状态计数、默认选中项、行动展示文案。

拆分后，页面层继续组合 shadcn-ui 组件，不在业务文件里手写原生表单控件。

### 状态管理

第一阶段继续使用 `DataCenter` 统一加载：

- overview
- providers
- provider catalog
- jobs
- quality issues

数据项工作台内部只管理 UI 状态：

- query
- category
- status
- more filters
- selected item
- selected dataset for sync

操作成功后的刷新由 `DataCenter` 统一完成，避免子组件直接知道多个接口的刷新顺序。

### 可访问性和响应式

- 搜索、筛选、来源选择、同步表单都必须有稳定 `id` 和中文 `aria-label`。
- 窄屏下两栏自动堆叠，数据项队列在上，详情在下。
- 所有按钮文案必须在容器内稳定显示，不能依赖超宽屏。
- 状态标签、质量问题描述和任务错误信息允许换行，不遮挡后续内容。

## 真实功能闭环

### 来源切换

1. 用户在右侧选择数据源。
2. 前端调用来源保存接口。
3. 后端校验 provider 覆盖能力并保存映射。
4. 前端刷新 overview。
5. 工作台更新主源、同步数据和推荐动作。

### 手动同步

1. 用户选择关联 dataset。
2. 前端按 provider 能力给出执行方式。
3. 用户提交同步任务。
4. 后端真实执行或创建排队任务。
5. 前端刷新 overview、jobs、quality issues。
6. 右侧最近证据展示任务结果。

### 质量处理

1. 用户查看质量问题。
2. 用户标记问题已处理。
3. 前端调用质量处理接口。
4. 前端刷新 overview 和 quality issues。
5. 数据项状态、质量计数和推荐动作同步更新。

## 测试方案

### 后端测试

覆盖以下行为：

- `/api/v1/data/dimensions?status_filter=attention` 返回所有需处理状态。
- `/api/v1/data/dimensions` 返回 `total_count`、`filtered_count`、`status_counts`。
- 数据项行动摘要在未配置、质量问题、失败任务、可用状态下分别正确。
- 数据项来源保存拒绝不支持关联 dataset 的 provider。
- 聚合索引重构后现有 overview 测试保持通过。

### 前端测试

覆盖以下行为：

- 默认进入数据项管理时优先选中需处理项。
- 顶部摘要点击后更新队列。
- 搜索和筛选能切换当前选中项，并在空结果时清空。
- 来源保存成功后调用刷新并展示新主源。
- 同步表单只展示当前选中 dataset，提交后刷新证据。
- 质量问题标记已处理后刷新质量状态。
- 技术详情默认下沉，不阻塞核心操作。

### 验证命令

后端：

```bash
uv run pytest tests/test_datahub_api.py -q
```

前端：

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
```

图形化检查按项目指令使用 Chrome 或 Use Computer 完成，不使用其他浏览器自动化方式。

## 交付步骤

1. 后端补齐数据项行动摘要、attention 筛选、计数摘要和来源能力防护。
2. 前端新增数据项模型纯函数和测试，先稳定筛选、计数和默认选中逻辑。
3. 拆分数据项工作台组件，保持现有行为测试通过。
4. 重排右侧详情，收敛默认展示，增加单 dataset 同步体验。
5. 打通操作后刷新闭环，补齐成功和失败提示。
6. 运行后端、前端、构建和图形化验证。

## 自检

- 没有新增与目标无关的复杂功能。
- 所有操作都对应现有或明确扩展的真实接口。
- 前端重构不切换 UI 体系。
- 后端不新增表，不破坏现有 DataHub catalog。
- 技术详情被保留，但不会抢占日常操作路径。
- 方案可以按阶段落地，每一阶段都能独立测试和回滚。
