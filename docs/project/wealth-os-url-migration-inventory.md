# WealthOS canonical URL 清单

类型：路由契约与入口审计台账
状态：维护中
最后核验：2026-08-13

本文只登记当前可解析的 canonical URL。历史 redirect、alias、compat page 与已经删除的页面不再保留；开发计划以 [WealthOS 开发计划](wealth-os-development-plan.md) 的 R01–R07 为唯一工程阶段轨道，但这些编号不属于产品信息架构或投资管理工作流。

## 路由不变量

1. 一级入口固定为 `/home`、`/data`、`/research`、`/quant`、`/portfolio`、`/risk`、`/decisions`、`/reviews`、`/tasks`、`/settings`。
2. `foundation-modules.ts` 是模块、工作区、阶段与 canonical href 的唯一前端定义；不再建立第二套 workspace 轨道。
3. 未知 workspace 直接返回 404；已知页面提供所属模块和开发路线恢复入口，不静默 fallback。
4. 页面框架存在不代表业务能力完成。页面只表达产品业务状态，不把 R01–R07 工程阶段渲染成投资流程、进度或状态，也不显示虚构投资数据。
5. 新功能直接落到本文登记的 canonical URL；不得新增旧路径 redirect、alias 或兼容组件。

## 策略与测试代码

| 代码 | 含义 |
| --- | --- |
| `KEEP` | 当前 canonical URL；保持直接刷新、鉴权、参数与恢复测试 |
| `REBUILD_IN_PLACE` | URL 保持，页面内容在对应阶段纵向替换 |
| `SERVER_REDIRECT` | 仅供校验器识别；当前清单不得使用 |
| `COMPAT_DISPATCH` | 仅供校验器识别；当前清单不得使用 |
| `RETIRE_WITH_RECOVERY` | 仅用于必须保留的历史只读恢复页；当前清单不得使用 |
| `OBS-0` | canonical route，无兼容观察期 |
| `OBS-30` / `OBS-90` / `OBS-DECISION` | 历史策略代码；当前清单不得使用 |
| `TEST-KEEP` | Next build、直接刷新、鉴权、404/unknown ID、canonical link |
| `TEST-SPLIT` / `TEST-AUTH` / `TEST-REDIRECT` / `TEST-RETIRE` | 专项测试代码 |

## 当前页面

当前 38 个 `page.tsx` 各出现一次。全部页面均为当前 canonical 页面。

| ID | 当前 URL | 当前 page 文件 | 当前行为 | 目标 URL | 目标可用性 | 页面类型 | 事实模块 | 策略 | 观察 | 测试 | 删除/实现任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| URL-PAGE-001 | `/` | `apps/web/src/app/page.tsx` | 公开平台概览 | `/` | EXISTING | PUBLIC | PLATFORM | KEEP | OBS-0 | TEST-KEEP | 保持公开边界 |
| URL-PAGE-002 | `/login` | `apps/web/src/app/(auth)/login/page.tsx` | 登录 | `/login` | EXISTING | AUTH | PLATFORM | KEEP | OBS-0 | TEST-AUTH | R06 安全加固 |
| URL-PAGE-003 | `/register` | `apps/web/src/app/(auth)/register/page.tsx` | 注册 | `/register` | EXISTING | AUTH | PLATFORM | KEEP | OBS-0 | TEST-AUTH | R06 安全加固 |
| URL-PAGE-004 | `/home` | `apps/web/src/app/(main)/home/page.tsx` | 完整模块目录与投资管理闭环 | `/home` | EXISTING | OVERVIEW | HOME | KEEP | OBS-0 | TEST-KEEP | R05 接入真实 projection |
| URL-PAGE-005 | `/data` | `apps/web/src/app/(main)/data/page.tsx` | 数据模块总览 | `/data` | EXISTING | OVERVIEW | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-006 | `/data/access` | `apps/web/src/app/(main)/data/access/page.tsx` | 数据访问证据 | `/data/access` | EXISTING | WORKSPACE | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-007 | `/data/assets` | `apps/web/src/app/(main)/data/assets/page.tsx` | 标准数据列表 | `/data/assets` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-008 | `/data/assets/[assetKey]` | `apps/web/src/app/(main)/data/assets/[assetKey]/page.tsx` | 标准数据详情 | `/data/assets/[assetKey]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-009 | `/data/automations` | `apps/web/src/app/(main)/data/automations/page.tsx` | 数据自动化列表 | `/data/automations` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-010 | `/data/automations/[policyKey]` | `apps/web/src/app/(main)/data/automations/[policyKey]/page.tsx` | 自动化详情 | `/data/automations/[policyKey]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-011 | `/data/imports/new` | `apps/web/src/app/(main)/data/imports/new/page.tsx` | 统一离线导入框架 | `/data/imports/new` | EXISTING | WORKSPACE | DATA | KEEP | OBS-0 | TEST-KEEP | R01、R04 接入导入契约 |
| URL-PAGE-012 | `/data/quality` | `apps/web/src/app/(main)/data/quality/page.tsx` | 数据质量列表 | `/data/quality` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-013 | `/data/quality/[issueId]` | `apps/web/src/app/(main)/data/quality/[issueId]/page.tsx` | 数据质量详情 | `/data/quality/[issueId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-014 | `/data/runs` | `apps/web/src/app/(main)/data/runs/page.tsx` | 数据运行列表 | `/data/runs` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-015 | `/data/runs/[runId]` | `apps/web/src/app/(main)/data/runs/[runId]/page.tsx` | 数据运行详情 | `/data/runs/[runId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-016 | `/data/snapshots` | `apps/web/src/app/(main)/data/snapshots/page.tsx` | Snapshot 与 Release 列表 | `/data/snapshots` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-017 | `/data/snapshots/[snapshotId]` | `apps/web/src/app/(main)/data/snapshots/[snapshotId]/page.tsx` | Snapshot 详情 | `/data/snapshots/[snapshotId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-018 | `/data/sources` | `apps/web/src/app/(main)/data/sources/page.tsx` | 数据来源列表 | `/data/sources` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-019 | `/data/sources/[sourceId]` | `apps/web/src/app/(main)/data/sources/[sourceId]/page.tsx` | 数据来源详情 | `/data/sources/[sourceId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | R01 |
| URL-PAGE-020 | `/research` | `apps/web/src/app/(main)/research/page.tsx` | 投资研究模块目录 | `/research` | EXISTING | OVERVIEW | RESEARCH | KEEP | OBS-0 | TEST-KEEP | R03 |
| URL-PAGE-021 | `/research/[workspace]` | `apps/web/src/app/(main)/research/[workspace]/page.tsx` | 研究工作区框架 | `/research/[workspace]` | EXISTING | WORKSPACE | RESEARCH | KEEP | OBS-0 | TEST-SPLIT | R03 |
| URL-PAGE-022 | `/research/projects/new` | `apps/web/src/app/(main)/research/projects/new/page.tsx` | 研究项目创建框架 | `/research/projects/new` | EXISTING | WORKSPACE | RESEARCH | KEEP | OBS-0 | TEST-KEEP | R03 接入创建契约 |
| URL-PAGE-023 | `/research/instruments/[marketCode]/[symbol]` | `apps/web/src/app/(main)/research/instruments/[marketCode]/[symbol]/page.tsx` | 证券详情 | `/research/instruments/[marketCode]/[symbol]` | EXISTING | DETAIL | RESEARCH | KEEP | OBS-0 | TEST-KEEP | R03 |
| URL-PAGE-024 | `/quant` | `apps/web/src/app/(main)/quant/page.tsx` | 量化分析模块目录 | `/quant` | EXISTING | OVERVIEW | QUANT | KEEP | OBS-0 | TEST-KEEP | R02 |
| URL-PAGE-025 | `/quant/[workspace]` | `apps/web/src/app/(main)/quant/[workspace]/page.tsx` | 量化工作区框架 | `/quant/[workspace]` | EXISTING | WORKSPACE | QUANT | KEEP | OBS-0 | TEST-SPLIT | R02 |
| URL-PAGE-026 | `/quant/projects/new` | `apps/web/src/app/(main)/quant/projects/new/page.tsx` | 量化项目创建框架 | `/quant/projects/new` | EXISTING | WORKSPACE | QUANT | KEEP | OBS-0 | TEST-KEEP | R02 接入创建契约 |
| URL-PAGE-027 | `/portfolio` | `apps/web/src/app/(main)/portfolio/page.tsx` | 组合管理模块目录 | `/portfolio` | EXISTING | OVERVIEW | PORTFOLIO | KEEP | OBS-0 | TEST-KEEP | R04 |
| URL-PAGE-028 | `/portfolio/[workspace]` | `apps/web/src/app/(main)/portfolio/[workspace]/page.tsx` | 组合工作区框架 | `/portfolio/[workspace]` | EXISTING | WORKSPACE | PORTFOLIO | KEEP | OBS-0 | TEST-SPLIT | R04 |
| URL-PAGE-029 | `/risk` | `apps/web/src/app/(main)/risk/page.tsx` | 风险管理模块目录 | `/risk` | EXISTING | OVERVIEW | RISK | KEEP | OBS-0 | TEST-KEEP | R04 |
| URL-PAGE-030 | `/risk/[workspace]` | `apps/web/src/app/(main)/risk/[workspace]/page.tsx` | 风险工作区框架 | `/risk/[workspace]` | EXISTING | WORKSPACE | RISK | KEEP | OBS-0 | TEST-SPLIT | R04 |
| URL-PAGE-031 | `/decisions` | `apps/web/src/app/(main)/decisions/page.tsx` | 投资决策模块目录 | `/decisions` | EXISTING | OVERVIEW | DECISION | KEEP | OBS-0 | TEST-KEEP | R04 |
| URL-PAGE-032 | `/decisions/[workspace]` | `apps/web/src/app/(main)/decisions/[workspace]/page.tsx` | 决策工作区框架 | `/decisions/[workspace]` | EXISTING | WORKSPACE | DECISION | KEEP | OBS-0 | TEST-SPLIT | R04 |
| URL-PAGE-033 | `/reviews` | `apps/web/src/app/(main)/reviews/page.tsx` | 复盘模块目录 | `/reviews` | EXISTING | OVERVIEW | REVIEW | KEEP | OBS-0 | TEST-KEEP | R05 |
| URL-PAGE-034 | `/reviews/[workspace]` | `apps/web/src/app/(main)/reviews/[workspace]/page.tsx` | 复盘工作区框架 | `/reviews/[workspace]` | EXISTING | WORKSPACE | REVIEW | KEEP | OBS-0 | TEST-SPLIT | R05 |
| URL-PAGE-035 | `/tasks` | `apps/web/src/app/(main)/tasks/page.tsx` | 任务管理模块目录 | `/tasks` | EXISTING | OVERVIEW | TASK | KEEP | OBS-0 | TEST-KEEP | R06 |
| URL-PAGE-036 | `/tasks/[workspace]` | `apps/web/src/app/(main)/tasks/[workspace]/page.tsx` | 任务工作区框架 | `/tasks/[workspace]` | EXISTING | WORKSPACE | TASK | KEEP | OBS-0 | TEST-SPLIT | R06 |
| URL-PAGE-037 | `/settings` | `apps/web/src/app/(main)/settings/page.tsx` | 设置模块目录 | `/settings` | EXISTING | OVERVIEW | SETTINGS | KEEP | OBS-0 | TEST-KEEP | R01、R07 |
| URL-PAGE-038 | `/settings/[workspace]` | `apps/web/src/app/(main)/settings/[workspace]/page.tsx` | 设置工作区框架 | `/settings/[workspace]` | EXISTING | WORKSPACE | SETTINGS | KEEP | OBS-0 | TEST-SPLIT | R01、R07 |

## canonical workspace

| ID | 当前具体 URL/alias | 目标 URL | 所属模块 | 目标可用性 | 处置 |
| --- | --- | --- | --- | --- | --- |
| URL-WS-RESEARCH-01 | `/research/projects`、`/research/materials`、`/research/evidence`、`/research/hypotheses`、`/research/events`、`/research/watchlists`、`/research/instruments` | 同当前 URL | RESEARCH | EXISTING | KEEP |
| URL-WS-RESEARCH-02 | `/research/[unknown]` | 404 与所属模块恢复 | RESEARCH | EXISTING | 不静默 fallback |
| URL-WS-QUANT-01 | `/quant/projects`、`/quant/experiments`、`/quant/models`、`/quant/artifacts` | 同当前 URL | QUANT | EXISTING | KEEP |
| URL-WS-QUANT-02 | `/quant/[unknown]` | 404 与所属模块恢复 | QUANT | EXISTING | 不静默 fallback |
| URL-WS-PORTFOLIO-01 | `/portfolio/accounts`、`/portfolio/positions`、`/portfolio/targets`、`/portfolio/performance` | 同当前 URL | PORTFOLIO | EXISTING | KEEP |
| URL-WS-PORTFOLIO-02 | `/portfolio/[unknown]` | 404 与所属模块恢复 | PORTFOLIO | EXISTING | 不静默 fallback |
| URL-WS-RISK-01 | `/risk/issues`、`/risk/alerts`、`/risk/exposures`、`/risk/exceptions` | 同当前 URL | RISK | EXISTING | KEEP |
| URL-WS-RISK-02 | `/risk/[unknown]` | 404 与所属模块恢复 | RISK | EXISTING | 不静默 fallback |
| URL-WS-DECISIONS-01 | `/decisions/proposals`、`/decisions/records`、`/decisions/external-facts`、`/decisions/reconciliation` | 同当前 URL | DECISION | EXISTING | KEEP |
| URL-WS-DECISIONS-02 | `/decisions/[unknown]` | 404 与所属模块恢复 | DECISION | EXISTING | 不静默 fallback |
| URL-WS-REVIEWS-01 | `/reviews/decisions`、`/reviews/periodic`、`/reviews/attribution`、`/reviews/actions` | 同当前 URL | REVIEW | EXISTING | KEEP |
| URL-WS-REVIEWS-02 | `/reviews/[unknown]` | 404 与所属模块恢复 | REVIEW | EXISTING | 不静默 fallback |
| URL-WS-TASKS-01 | `/tasks/attention`、`/tasks/runs`、`/tasks/notifications`、`/tasks/search` | 同当前 URL | TASK | EXISTING | KEEP |
| URL-WS-TASKS-02 | `/tasks/[unknown]` | 404 与所属模块恢复 | TASK | EXISTING | 不静默 fallback |
| URL-WS-SETTINGS-01 | `/settings/onboarding`、`/settings/security`、`/settings/connections`、`/settings/preferences`、`/settings/backups`、`/settings/activity`、`/settings/system` | 同当前 URL | SETTINGS | EXISTING | KEEP |
| URL-WS-SETTINGS-02 | `/settings/[unknown]` | 404 与所属模块恢复 | SETTINGS | EXISTING | 不静默 fallback |

## 一级导航和快捷入口

下表精确覆盖 `main-navigation.ts` 中的内部路径字面量。

| ID | 当前导航 key | 当前 href/path/tab 字面量 | 最终一级入口与子路由 | 处置 |
| --- | --- | --- | --- | --- |
| URL-NAV-001 | public-auth-home | `/`、`/home` | 公开入口与认证工作台 | KEEP |
| URL-NAV-002 | primary | `/data`、`/research`、`/quant`、`/portfolio`、`/risk`、`/decisions`、`/reviews`、`/tasks`、`/settings` | 十个一级入口 | KEEP |
| URL-NAV-003 | data-actions | `/data/assets`、`/data/imports/new` | 数据核验与导入 | KEEP |
| URL-NAV-004 | creation-actions | `/research/projects/new`、`/quant/projects/new` | 研究与量化创建入口 | KEEP |
| URL-NAV-005 | decision-review-actions | `/decisions/reconciliation`、`/reviews/decisions` | 对账与决定复盘 | KEEP |
| URL-NAV-006 | settings-actions | `/settings/onboarding` | 首次设置 | KEEP |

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

## 路由消费者与字面量生产者覆盖规则

| ID | 路径规则 | 所属层 | 迁移责任 |
| --- | --- | --- | --- |
| URL-SRC-001 | `apps/web/src/app/(main)/**` | 页面 | 只消费 canonical href |
| URL-SRC-002 | `apps/web/src/components/layout/**` | 导航与布局 | 统一注册表、上下文与恢复入口 |
| URL-SRC-003 | `apps/web/src/components/ui/**` | 通用 UI | 只消费经过校验的 href |
| URL-SRC-004 | `apps/web/src/features/auth/**` | 认证 | next 安全与默认 `/home` |
| URL-SRC-005 | `apps/web/src/features/dashboard/**` | 工作台 | 输出 canonical 业务入口 |
| URL-SRC-006 | `apps/web/src/features/data-platform/**` | 数据 | 保持动态 ID、query 与详情恢复 |
| URL-SRC-007 | `apps/web/src/features/foundation/**` | 基础框架 | 模块目录、空态与开发路线 |
| URL-SRC-008 | `apps/web/src/features/market/**` | 证券详情 | 使用 `/research/instruments/*` |
| URL-SRC-009 | `apps/web/src/features/research/**` | 研究 | 使用研究或量化 canonical 路由 |
| URL-SRC-010 | `apps/web/src/features/review/**` | 复盘 | 使用决定、周期与归因路由 |
| URL-SRC-011 | `apps/web/src/features/settings/**` | 设置 | 安全、连接和账户按 owner 分流 |
| URL-SRC-012 | `apps/web/src/features/trading/**` | 组合能力组件 | 只链接组合、风险与决策 canonical 页面 |
| URL-SRC-013 | `apps/web/src/features/decisions/**` | 投资决策 | 建议、决定与外部事实 |
| URL-SRC-014 | `apps/web/src/lib/**` | route builder | 输出已登记的根路径与参数 |

## 自动校验

- `python3 scripts/verify_wealth_os_url_migration.py`：检查页面、导航、workspace、代码深链和路由来源无遗漏或重复。
- `npm run build --workspace web`：验证所有 App Router 页面可构建。
- 图形化测试按[测试指南](../development/testing.md)使用 Chrome 验证桌面、窄屏、直接刷新、unknown workspace 与键盘焦点。
