# WealthOS canonical URL 清单

类型：路由契约与入口审计台账
状态：维护中
最后核验：2026-11-29（导航重组与工作区全量核对）
计划引用更新：2026-09-12

本文登记当前可解析的 URL。市场根入口 `/market` 指向 `/market/overview`。已退役的历史路径不在清单内；实施顺序与每轮范围统一见[WealthOS 开发计划](wealth-os-development-plan.md)，工程编号不属于产品信息架构或投资管理工作流。

## 路由不变量

1. `/home` 是投资工作台，`/tasks/overview` 是运行概览；`/data`、`/research`、`/quant`、`/portfolio`、`/risk`、`/decisions`、`/reviews`、`/tasks`、`/settings` 只作为领域路径前缀，不对应页面。
2. `foundation-modules.ts` 登记事实模块的工作区。用户可见分组由 `workbench-navigation.ts` 复用既有路径定义。
3. 未知 workspace 直接返回 404；已知页面提供所属模块和开发路线恢复入口，不静默 fallback。
4. 页面框架存在不代表业务能力完成。页面只表达产品业务状态，不把工程阶段渲染成投资流程、进度或状态，也不显示虚构投资数据。
5. 新功能直接落到本文登记的 canonical URL；不得新增旧路径 redirect、alias 或兼容组件。

## 策略与测试代码

| 代码 | 含义 |
| --- | --- |
| `KEEP` | 当前 canonical URL；保持直接刷新、鉴权、参数与恢复测试 |
| `REBUILD_IN_PLACE` | URL 保持，页面内容在对应阶段纵向替换 |
| `SERVER_REDIRECT` | 旧入口由服务端跳转到所属工作区 |
| `COMPAT_DISPATCH` | 仅供校验器识别；当前清单不得使用 |
| `RETIRE_WITH_RECOVERY` | 仅用于必须保留的历史只读恢复页；当前清单不得使用 |
| `OBS-0` | canonical route，无兼容观察期 |
| `OBS-30` / `OBS-90` / `OBS-DECISION` | 历史策略代码；当前清单不得使用 |
| `TEST-KEEP` | Next build、直接刷新、鉴权、404/unknown ID、canonical link |
| `TEST-SPLIT` / `TEST-AUTH` / `TEST-REDIRECT` / `TEST-RETIRE` | 专项测试代码 |

## 当前页面

当前 `page.tsx` 各出现一次。市场根入口保留既有服务端跳转。

| ID | 当前 URL | 当前 page 文件 | 当前行为 | 目标 URL | 目标可用性 | 页面类型 | 事实模块 | 策略 | 观察 | 测试 | 删除/实现任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| URL-PAGE-001 | `/` | `apps/web/src/app/page.tsx` | 公开平台概览 | `/` | EXISTING | PUBLIC | PLATFORM | KEEP | OBS-0 | TEST-KEEP | 保持公开边界 |
| URL-PAGE-002 | `/login` | `apps/web/src/app/(auth)/login/page.tsx` | 登录 | `/login` | EXISTING | AUTH | PLATFORM | KEEP | OBS-0 | TEST-AUTH | 安全加固 |
| URL-PAGE-003 | `/register` | `apps/web/src/app/(auth)/register/page.tsx` | 注册 | `/register` | EXISTING | AUTH | PLATFORM | KEEP | OBS-0 | TEST-AUTH | 安全加固 |
| URL-PAGE-004 | `/home` | `apps/web/src/app/(main)/home/page.tsx` | 日常投资入口、账户跟踪与复盘 | `/home` | EXISTING | OVERVIEW | HOME | KEEP | OBS-0 | TEST-KEEP | 入口回链工作区 |
| URL-PAGE-007 | `/data/assets` | `apps/web/src/app/(main)/data/assets/page.tsx` | 标准数据列表 | `/data/assets` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-018 | `/data/sources` | `apps/web/src/app/(main)/data/sources/page.tsx` | 数据来源列表 | `/data/sources` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-021 | `/research/[workspace]` | `apps/web/src/app/(main)/research/[workspace]/page.tsx` | 研究项目、材料引用及其余研究工作区框架 | `/research/[workspace]` | EXISTING | WORKSPACE | RESEARCH | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-022 | `/research/projects/new` | `apps/web/src/app/(main)/research/projects/new/page.tsx` | 研究项目创建 | `/research/projects/new` | EXISTING | WORKSPACE | RESEARCH | KEEP | OBS-0 | TEST-KEEP | 接入创建契约 |
| URL-PAGE-043 | `/research/projects/[projectId]` | `apps/web/src/app/(main)/research/projects/[projectId]/page.tsx` | 本人研究项目、引用、假设、证据、结论及事件候选详情 | `/research/projects/[projectId]` | EXISTING | DETAIL | RESEARCH | KEEP | OBS-0 | TEST-KEEP | OS-P07-S01 |
| URL-PAGE-023 | `/research/instruments/[marketCode]/[symbol]` | `apps/web/src/app/(main)/research/instruments/[marketCode]/[symbol]/page.tsx` | 证券详情 | `/research/instruments/[marketCode]/[symbol]` | EXISTING | DETAIL | RESEARCH | KEEP | OBS-0 | TEST-KEEP | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-025 | `/quant/[workspace]` | `apps/web/src/app/(main)/quant/[workspace]/page.tsx` | 量化工作区框架 | `/quant/[workspace]` | EXISTING | WORKSPACE | QUANT | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-026 | `/quant/projects/new` | `apps/web/src/app/(main)/quant/projects/new/page.tsx` | 量化项目创建框架 | `/quant/projects/new` | EXISTING | WORKSPACE | QUANT | KEEP | OBS-0 | TEST-KEEP | 接入创建契约 |
| URL-PAGE-039 | `/quant/factors` | `apps/web/src/app/(main)/quant/factors/page.tsx` | 因子目录 | `/quant/factors` | EXISTING | LIST | QUANT | KEEP | OBS-0 | TEST-KEEP | OS-P03-S01 |
| URL-PAGE-040 | `/quant/factors/[name]` | `apps/web/src/app/(main)/quant/factors/[name]/page.tsx` | 公开因子定义与依赖 | `/quant/factors/[name]` | EXISTING | DETAIL | QUANT | KEEP | OBS-0 | TEST-KEEP | OS-P03-S01 |
| URL-PAGE-041 | `/quant/factors/compare` | `apps/web/src/app/(main)/quant/factors/compare/page.tsx` | 固定因子评估比较与本人筛选 | `/quant/factors/compare` | EXISTING | DETAIL | QUANT | KEEP | OBS-0 | TEST-KEEP | OS-P03-S06 |
| URL-PAGE-042 | `/quant/strategies` | `apps/web/src/app/(main)/quant/strategies/page.tsx` | 受管制品、本人固定策略版本及执行申请 | `/quant/strategies` | EXISTING | DETAIL | QUANT | KEEP | OBS-0 | TEST-KEEP | OS-P04-S01 |
| URL-PAGE-028 | `/portfolio/[workspace]` | `apps/web/src/app/(main)/portfolio/[workspace]/page.tsx` | 真实账户、期初、持仓、固定估值及其余组合工作区 | `/portfolio/[workspace]` | EXISTING | WORKSPACE | PORTFOLIO | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-030 | `/risk/[workspace]` | `apps/web/src/app/(main)/risk/[workspace]/page.tsx` | 风险工作区框架 | `/risk/[workspace]` | EXISTING | WORKSPACE | RISK | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-032 | `/decisions/[workspace]` | `apps/web/src/app/(main)/decisions/[workspace]/page.tsx` | 调整建议、正式决定以及外部事实与对账 | `/decisions/[workspace]` | EXISTING | WORKSPACE | DECISION | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-034 | `/reviews/[workspace]` | `apps/web/src/app/(main)/reviews/[workspace]/page.tsx` | 决定结果核验、归因证据与其余复盘工作区框架 | `/reviews/[workspace]` | EXISTING | WORKSPACE | REVIEW | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |
| URL-PAGE-036 | `/tasks/[workspace]` | `apps/web/src/app/(main)/tasks/[workspace]/page.tsx` | 运行控制台、待办、周期通知与检索 | `/tasks/[workspace]` | EXISTING | WORKSPACE | TASK | KEEP | OBS-0 | TEST-SPLIT | P01-S09 接入 `/tasks/runs`，P08-S02 接入 `/tasks/attention`、`/tasks/notifications` 和 `/tasks/search` |
| URL-PAGE-038 | `/settings/[workspace]` | `apps/web/src/app/(main)/settings/[workspace]/page.tsx` | 设置工作区框架 | `/settings/[workspace]` | EXISTING | WORKSPACE | SETTINGS | KEEP | OBS-0 | TEST-SPLIT | 见[开发计划](wealth-os-development-plan.md) |

| URL-PAGE-044 | `/market` | `apps/web/src/app/(main)/market/page.tsx` | 市场根入口转到市场环境 | `/market/overview` | EXISTING | WORKSPACE | MARKET | SERVER_REDIRECT | OBS-0 | TEST-REDIRECT | 核对现有入口和深链 |
| URL-PAGE-045 | `/market/overview` | `apps/web/src/app/(main)/market/overview/page.tsx` | 收盘市场状态、主线、广度和风险 | `/market/overview` | EXISTING | OVERVIEW | MARKET | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-046 | `/market/indices` | `apps/web/src/app/(main)/market/indices/page.tsx` | 指数、行业、主题、风格及全球市场 | `/market/indices` | EXISTING | WORKSPACE | MARKET | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-047 | `/market/instruments` | `apps/web/src/app/(main)/market/instruments/page.tsx` | 股票、ETF、榜单与自选股组 | `/market/instruments` | EXISTING | WORKSPACE | MARKET | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-048 | `/market/policy-capital` | `apps/web/src/app/(main)/market/policy-capital/page.tsx` | 旧政策资金入口转到市场环境的监测页签 | `/market/overview#policy-capital` | EXISTING | WORKSPACE | MARKET | SERVER_REDIRECT | OBS-0 | TEST-REDIRECT | 核对旧链接和新页签 |
| URL-PAGE-049 | `/market/validation` | `apps/web/src/app/(main)/market/validation/page.tsx` | 市场状态样本外验证和实例 | `/market/validation` | EXISTING | WORKSPACE | MARKET | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-050 | `/research/daily` | `apps/web/src/app/(main)/research/daily/page.tsx` | 每日市场证据、策略路由、机会与处置 | `/research/daily` | EXISTING | WORKSPACE | RESEARCH | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-051 | `/research/instruments` | `apps/web/src/app/(main)/research/instruments/page.tsx` | 证券类型、代码筛选与资料入口 | `/research/instruments` | EXISTING | LIST | RESEARCH | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-052 | `/research/training` | `apps/web/src/app/(main)/research/training/page.tsx` | 训练、历史盲测和案例 | `/research/training` | EXISTING | WORKSPACE | RESEARCH | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-053 | `/quant/factors/research` | `apps/web/src/app/(main)/quant/factors/research/page.tsx` | 因子研究、证据和健康度 | `/quant/factors/research` | EXISTING | WORKSPACE | QUANT | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-054 | `/quant/strategy-boards` | `apps/web/src/app/(main)/quant/strategy-boards/page.tsx` | A–F 策略看板目录 | `/quant/strategy-boards` | EXISTING | LIST | QUANT | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-055 | `/quant/strategy-boards/[strategy]` | `apps/web/src/app/(main)/quant/strategy-boards/[strategy]/page.tsx` | 子策略条件、自定义跟踪、指标与研究立项 | `/quant/strategy-boards/[strategy]` | EXISTING | DETAIL | QUANT | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-056 | `/tasks/runs` | `apps/web/src/app/(main)/tasks/runs/page.tsx` | 程序运行、固定结果和版本链 | `/tasks/runs` | EXISTING | WORKSPACE | TASK | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |
| URL-PAGE-057 | `/tasks/overview` | `apps/web/src/app/(main)/tasks/overview/page.tsx` | 运行健康、保存结果、近期失败与周期异常 | `/tasks/overview` | EXISTING | OVERVIEW | TASK | KEEP | OBS-0 | TEST-KEEP | 核对现有入口和深链 |

## canonical workspace

| ID | 当前具体 URL/alias | 目标 URL | 所属模块 | 目标可用性 | 处置 |
| --- | --- | --- | --- | --- | --- |
| URL-WS-RESEARCH-01 | `/research/projects`、`/research/materials`、`/research/evidence`、`/research/hypotheses`、`/research/events`、`/research/watchlists`、`/research/instruments`、`/research/daily`、`/research/training` | 同当前 URL | RESEARCH | EXISTING | KEEP |
| URL-WS-RESEARCH-02 | `/research/[unknown]` | 404 与所属模块恢复 | RESEARCH | EXISTING | 不静默 fallback |
| URL-WS-QUANT-01 | `/quant/projects`、`/quant/factors`、`/quant/strategies`、`/quant/experiments`、`/quant/models`、`/quant/artifacts`、`/quant/routing`、`/quant/strategy-boards` | 同当前 URL | QUANT | EXISTING | KEEP |
| URL-WS-QUANT-02 | `/quant/[unknown]` | 404 与所属模块恢复 | QUANT | EXISTING | 不静默 fallback |
| URL-WS-PORTFOLIO-01 | `/portfolio/accounts`、`/portfolio/positions`、`/portfolio/targets`、`/portfolio/performance` | 同当前 URL | PORTFOLIO | EXISTING | KEEP |
| URL-WS-PORTFOLIO-02 | `/portfolio/[unknown]` | 404 与所属模块恢复 | PORTFOLIO | EXISTING | 不静默 fallback |
| URL-WS-RISK-01 | `/risk/issues`、`/risk/alerts`、`/risk/exposures`、`/risk/exceptions`、`/risk/simulations` | 同当前 URL | RISK | EXISTING | KEEP |
| URL-WS-RISK-02 | `/risk/[unknown]` | 404 与所属模块恢复 | RISK | EXISTING | 不静默 fallback |
| URL-WS-DECISIONS-01 | `/decisions/proposals`、`/decisions/records`、`/decisions/external-facts`、`/decisions/reconciliation` | 同当前 URL | DECISION | EXISTING | KEEP |
| URL-WS-DECISIONS-02 | `/decisions/[unknown]` | 404 与所属模块恢复 | DECISION | EXISTING | 不静默 fallback |
| URL-WS-REVIEWS-01 | `/reviews/decisions`、`/reviews/periodic`、`/reviews/attribution`、`/reviews/actions` | 同当前 URL | REVIEW | EXISTING | KEEP |
| URL-WS-REVIEWS-02 | `/reviews/[unknown]` | 404 与所属模块恢复 | REVIEW | EXISTING | 不静默 fallback |
| URL-WS-TASKS-01 | `/tasks/attention`、`/tasks/runs`、`/tasks/notifications`、`/tasks/search` | 同当前 URL | TASK | EXISTING | KEEP |
| URL-WS-TASKS-02 | `/tasks/[unknown]` | 404 与所属模块恢复 | TASK | EXISTING | 不静默 fallback |
| URL-WS-SETTINGS-01 | `/settings/onboarding`、`/settings/security`、`/settings/connections`、`/settings/preferences`、`/settings/backups`、`/settings/activity`、`/settings/system` | 同当前 URL | SETTINGS | EXISTING | KEEP |
| URL-WS-SETTINGS-02 | `/settings/[unknown]` | 404 与所属模块恢复 | SETTINGS | EXISTING | 不静默 fallback |

## 领域路由与恢复入口

下表精确覆盖 `main-navigation.ts` 中的内部路径字面量。

| ID | 当前导航 key | 当前 href/path/tab 字面量 | 最终一级入口与子路由 | 处置 |
| --- | --- | --- | --- | --- |
| URL-NAV-001 | authenticated-home | `/home` | 认证工作台 | KEEP |
| URL-NAV-002 | domain-containers | `/market`、`/data`、`/research`、`/quant`、`/portfolio`、`/risk`、`/decisions`、`/reviews`、`/tasks`、`/settings` | 一级容器的路径匹配前缀，无页面 href | KEEP |
| URL-NAV-003 | data-actions | `/data/assets`、`/data/sources` | 标准数据与外部数据源 | KEEP |
| URL-NAV-004 | creation-actions | `/research/projects/new`、`/quant/projects/new` | 研究与量化创建入口 | KEEP |
| URL-NAV-005 | decision-review-actions | `/decisions/reconciliation`、`/reviews/decisions` | 对账与决定复盘 | KEEP |
| URL-NAV-006 | settings-actions | `/settings/onboarding` | 首次设置 | KEEP |
| URL-NAV-007 | container-defaults | `/research/projects`、`/quant/projects`、`/portfolio/accounts`、`/risk/issues`、`/decisions/proposals`、`/tasks/attention` | 容器对应的 canonical 子页面 | KEEP |
| URL-NAV-008 | market-workspaces | `/market/overview`、`/market/indices`、`/market/instruments` | 市场与证券工作区 | KEEP |

## 代码深链根路径

| ID | 当前根路径 | 目标根路径/处置 |
| --- | --- | --- |
| URL-LINK-001 | `/` | 公开入口 |
| URL-LINK-002 | `/login` | 登录与安全 next |
| URL-LINK-003 | `/register` | 注册 |
| URL-LINK-004 | `/home` | 工作台 |
| URL-LINK-005 | `/data` | 数据管理 |
| URL-LINK-006 | `/research` | 投资研究 |
| URL-LINK-007 | `/quant` | 量化分析 |
| URL-LINK-008 | `/portfolio` | 组合管理 |
| URL-LINK-009 | `/risk` | 风险管理 |
| URL-LINK-010 | `/decisions` | 投资决策 |
| URL-LINK-011 | `/reviews` | 复盘 |
| URL-LINK-012 | `/tasks` | 任务管理 |
| URL-LINK-013 | `/settings` | 设置 |
| URL-LINK-014 | `/market` | 市场行情与验证 |

## 路由消费者与字面量生产者覆盖规则

| ID | 路径规则 | 所属层 | 迁移责任 |
| --- | --- | --- | --- |
| URL-SRC-002 | `apps/web/src/components/layout/**` | 导航与布局 | 统一注册表、上下文与恢复入口 |
| URL-SRC-003 | `apps/web/src/components/ui/**` | 通用 UI | 只消费经过校验的 href |
| URL-SRC-004 | `apps/web/src/features/auth/**` | 认证 | next 安全与默认 `/home` |
| URL-SRC-005 | `apps/web/src/features/dashboard/**` | 工作台 | 输出 canonical 业务入口 |
| URL-SRC-006 | `apps/web/src/features/data-platform/**` | 数据 | 只使用标准数据与外部数据源 canonical 路由 |
| URL-SRC-007 | `apps/web/src/features/foundation/**` | 基础框架 | 模块目录、空态与开发路线 |
| URL-SRC-008 | `apps/web/src/features/market/**` | 证券详情 | 使用 `/research/instruments/*` |
| URL-SRC-009 | `apps/web/src/features/research/**` | 研究 | 使用研究或量化 canonical 路由 |
| URL-SRC-010 | `apps/web/src/features/review/**` | 复盘 | 使用决定、周期与归因路由 |
| URL-SRC-011 | `apps/web/src/features/settings/**` | 设置 | 安全、连接和账户按 owner 分流 |
| URL-SRC-012 | `apps/web/src/features/trading/**` | 组合能力组件 | 只链接组合、风险与决策 canonical 页面 |
| URL-SRC-013 | `apps/web/src/features/decisions/**` | 投资决策 | 建议、决定与外部事实 |
| URL-SRC-014 | `apps/web/src/lib/**` | route builder | 输出已登记的根路径与参数 |
| URL-SRC-015 | `apps/web/src/features/program-runs/**` | 风险运行控制台 | `/tasks/runs?runId=...#run-detail` 本人详情、重试来源与状态/游标参数；不新增旧路径兼容 |
| URL-SRC-016 | `apps/web/src/features/factors/**` | 因子目录 | 使用因子目录、定义和 `/quant/factors/compare` 深链，数据检查进入标准数据页 |
| URL-SRC-017 | `apps/web/src/features/strategies/**` | 策略目录与申请 | 无固定 Dataset 时进入标准数据输入，固定申请的运行进入 `/tasks/runs` 深链 |
| URL-SRC-018 | `apps/web/src/features/model-experiments/**` | 模型实验 | 使用 `/quant/experiments?experimentId=...` 本人规格深链与标准数据输入入口 |
| URL-SRC-019 | `apps/web/src/features/portfolio/**` | 组合基线 | 账户与持仓使用本人组合、账户及期初版本深链 |
| URL-SRC-020 | `apps/web/src/features/risk/**` | 组合风险 | 固定风险记录、估值与运行引用、本人例外回读 |
| URL-SRC-021 | `apps/web/src/features/run-workbench/**` | 运行工作台 | 使用原运行控制台、系统诊断、因子与策略目录、本人计划深链 |
| URL-SRC-022 | `apps/web/src/features/run-tasks/**` | 运行待办与检索 | 使用任务工作区原路由、本人运行 `runId` 与计划 `plan` 深链 |
| URL-SRC-023 | `apps/web/src/app/(main)/market/page.tsx` | 市场入口 | 市场根入口直达市场环境 |
| URL-SRC-024 | `apps/web/src/app/(main)/quant/projects/new/page.tsx` | 量化项目旧深链 | 提供当前可用实验入口 |
| URL-SRC-025 | `apps/web/src/app/not-found.tsx` | 全局未找到 | 恢复至公开入口或工作台 |
| URL-SRC-026 | `apps/web/src/app/(main)/tasks/overview/page.tsx` | 运行概览 | 回链原运行控制台、因子目录与策略版本 |
| URL-SRC-027 | `apps/web/src/app/(main)/market/policy-capital/page.tsx` | 市场环境 | 政策资金旧入口跳转到市场环境页签 |

`/tasks/runs` 使用 `runId` 选中本人运行，`status` 筛选五态，`before` 为服务端分页游标；直接刷新保持选择。
已有 `runStatus` 深链参数继续读取并在重新筛选时规范成 `status`。其他 `object` 领域尚未接入时显示明确说明，
不把风险运行冒充研究、回测或业务任务。未知或其他用户的 `runId` 返回同一不可访问状态；详情和事件均由 API 授权。

## 自动校验

- `python3 scripts/verify_wealth_os_url_migration.py`：检查页面、导航、workspace、代码深链和路由来源无遗漏或重复。
- `npm run build --workspace web`：验证所有 App Router 页面可构建。
- 图形化测试按[测试指南](../development/testing.md)使用 Chrome 验证桌面、窄屏、直接刷新、unknown workspace 与键盘焦点。
