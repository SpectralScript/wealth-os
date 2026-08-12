# WealthOS URL 迁移与退役清单

类型：路由迁移契约与入口审计台账
状态：维护中
最后核验：2026-08-12
任务：`P00-G01-T05`、`P01-G01-T01/T03/T04/T05/T06`

本文把当前 App Router 页面、一级导航、workspace、快捷入口和代码深链映射到最终 WealthOS 信息架构。目标模块来自[平台总览](../overview/wealth-os-platform.md)，当前代码事实来自[实现映射](wealth-os-implementation-map.md)，任务顺序来自[开发主计划](wealth-os-development-plan.md)。

本文持续登记当前路由事实与 canonical 迁移目标。表中的 `PLANNED` 明确表示目标 route 尚不存在；实施必须由对应后续任务完成并通过构建和 Chrome 图形化验收。`DEC-20260812-04` 规定不再为老旧无效路径新增兼容层。

## 迁移不变量

1. 最终一级入口固定为工作台 `/home`、数据管理 `/data`、投资研究 `/research`、量化分析 `/quant`、组合管理 `/portfolio`、风险管理 `/risk`、投资决策 `/decisions`、复盘 `/reviews`、任务管理 `/tasks` 和设置 `/settings`；AI 是全局 action，不拥有页面前缀。
2. canonical 替代能力就绪后，同一切片先迁内部链接和测试，再删除旧 route；替代能力未就绪时延后整体切换，不新增 alias、redirect、compat page 或 fallback。
3. 当前仓库已有 redirect 只作为待退役事实登记，不能复制到新架构；query、hash、动态标识和登录 `next` 只在 canonical 页面内保持稳定。
4. 目标 route 存在不等于目标能力完成；`EXISTING` 只表示当前可解析，`PLANNED` 表示后续创建，`RETIREMENT` 表示仅提供恢复入口或历史只读去向。
5. `/trading/*` 和 `/research/*` 当前承载多个事实模块，必须按 workspace 分流，不能整段前缀一跳了之。
6. `/brokers`、`/orders` 和交易执行 workspace 不迁成新的券商写入口；可证明的历史事实只读迁入投资决策/组合事实或历史档案。
7. 未知 workspace、未知动态 ID 和失效深链必须显示可恢复页面或回到所属模块列表，不能静默回首页。

## 策略、观察期与测试代码

| 代码 | 含义 |
| --- | --- |
| `KEEP` | canonical URL 不变；保持直接刷新、权限和参数测试 |
| `REBUILD_IN_PLACE` | URL 保持但目标页面/详情尚需重建；当前 fallback 保留到新页面完成 |
| `SERVER_REDIRECT` | 当前仍存在的遗留服务端 redirect；对应 canonical 能力完成后直接删除，不再新增 |
| `COMPAT_DISPATCH` | 当前仍存在的遗留分流逻辑；完成事实归属迁移后直接删除，不再新增 |
| `RETIRE_WITH_RECOVERY` | 不保留原能力，只提供解释、历史导出和合法目标入口；不得自动转到高影响动作 |
| `OBS-0` | canonical route，无旧入口删除观察期 |
| `OBS-30` | 活动日志启用后至少 2 个稳定版本且 30 天无未处理旧入口命中 |
| `OBS-90` | 认证、设置、历史事实或外部书签至少 3 个稳定版本且 90 天无未处理命中 |
| `OBS-DECISION` | 必须先确认历史保留/导出决策、完成数据分类和恢复演练，不按天数自动删除 |
| `TEST-KEEP` | Next build、直接刷新、鉴权、404/unknown ID 和 canonical link |
| `TEST-REDIRECT` | 仅用于尚待迁移的现有 redirect 基线；退役切片改验旧 URL 为 404 |
| `TEST-SPLIT` | 每个已知 workspace 的 canonical 归属、未知 workspace 和所属模块恢复入口 |
| `TEST-AUTH` | 登录 `next` 编解码、开放重定向防护与 canonical 默认落点 |
| `TEST-RETIRE` | 退役说明、历史只读/导出入口、无外部写动作、返回目标模块 |

## 当前页面逐项迁移

当前 40 个 `page.tsx` 必须各出现一次。`当前行为`依据 route 文件和 `legacy-redirects.ts`；目标可用性不代表业务成熟度。

| ID | 当前 URL | 当前 page 文件 | 当前行为 | 目标 URL | 目标可用性 | 页面类型 | 事实模块 | 策略 | 观察 | 测试 | 删除/实现任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| URL-PAGE-001 | `/` | `apps/web/src/app/page.tsx` | 公开平台概览 | `/` | EXISTING | PUBLIC | PLATFORM | KEEP | OBS-0 | TEST-KEEP | P01-G01-T02 仅调整公开/登录后边界 |
| URL-PAGE-002 | `/login` | `apps/web/src/app/(auth)/login/page.tsx` | 登录 | `/login` | EXISTING | AUTH | PLATFORM | KEEP | OBS-0 | TEST-AUTH | P01-G03-T05 |
| URL-PAGE-003 | `/register` | `apps/web/src/app/(auth)/register/page.tsx` | 注册 | `/register` | EXISTING | AUTH | PLATFORM | KEEP | OBS-0 | TEST-AUTH | P01-G03-T05 |
| URL-PAGE-004 | `/home` | `apps/web/src/app/(main)/home/page.tsx` | 工作台壳层 | `/home` | EXISTING | OVERVIEW | HOME | KEEP | OBS-0 | TEST-KEEP | P01-G01-T03 复用可信 dashboard projection；P02-G04 完成最终五状态工作台 |
| URL-PAGE-006 | `/data` | `apps/web/src/app/(main)/data/page.tsx` | redirect 到 `/data/assets` | `/data` | EXISTING | OVERVIEW | DATA | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P02-G05-T05 建数据管理总览后移除内部 redirect |
| URL-PAGE-007 | `/data/access` | `apps/web/src/app/(main)/data/access/page.tsx` | 数据访问与查询证据 | `/data/access` | EXISTING | WORKSPACE | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T05 |
| URL-PAGE-008 | `/data/assets` | `apps/web/src/app/(main)/data/assets/page.tsx` | 数据资产列表/管理 | `/data/assets` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T01/T05 |
| URL-PAGE-009 | `/data/assets/[assetKey]` | `apps/web/src/app/(main)/data/assets/[assetKey]/page.tsx` | redirect 到 `/data/assets?item=...` | `/data/assets/[assetKey]` | EXISTING | DETAIL | DATA | REBUILD_IN_PLACE | OBS-30 | TEST-REDIRECT | P02-G05-T05 重建详情后保留旧 query 深链 |
| URL-PAGE-010 | `/data/automations` | `apps/web/src/app/(main)/data/automations/page.tsx` | 自动化策略列表 | `/data/automations` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T05 |
| URL-PAGE-011 | `/data/automations/[policyKey]` | `apps/web/src/app/(main)/data/automations/[policyKey]/page.tsx` | 自动化详情 | `/data/automations/[policyKey]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T05 |
| URL-PAGE-012 | `/data/quality` | `apps/web/src/app/(main)/data/quality/page.tsx` | 质量问题列表 | `/data/quality` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T03/T04 |
| URL-PAGE-013 | `/data/quality/[issueId]` | `apps/web/src/app/(main)/data/quality/[issueId]/page.tsx` | 质量问题详情 | `/data/quality/[issueId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T03/T04 |
| URL-PAGE-014 | `/data/runs` | `apps/web/src/app/(main)/data/runs/page.tsx` | 数据运行列表 | `/data/runs` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T02/T05 |
| URL-PAGE-015 | `/data/runs/[runId]` | `apps/web/src/app/(main)/data/runs/[runId]/page.tsx` | 数据运行详情 | `/data/runs/[runId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T02/T05 |
| URL-PAGE-016 | `/data/snapshots` | `apps/web/src/app/(main)/data/snapshots/page.tsx` | Snapshot/Release 列表 | `/data/snapshots` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T01/T02 |
| URL-PAGE-017 | `/data/snapshots/[snapshotId]` | `apps/web/src/app/(main)/data/snapshots/[snapshotId]/page.tsx` | Snapshot 详情 | `/data/snapshots/[snapshotId]` | EXISTING | DETAIL | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T01/T02 |
| URL-PAGE-018 | `/data/sources` | `apps/web/src/app/(main)/data/sources/page.tsx` | Source 列表 | `/data/sources` | EXISTING | LIST | DATA | KEEP | OBS-0 | TEST-KEEP | P02-G05-T01、P03-G03-T01 |
| URL-PAGE-019 | `/data/sources/[sourceId]` | `apps/web/src/app/(main)/data/sources/[sourceId]/page.tsx` | 当前无详情，redirect 列表 | `/data/sources/[sourceId]` | EXISTING | DETAIL | DATA | REBUILD_IN_PLACE | OBS-30 | TEST-REDIRECT | P02-G05-T05 重建详情并保留未知 ID 恢复 |
| URL-PAGE-020 | `/research` | `apps/web/src/app/(main)/research/page.tsx` | 当前研究 overview | `/research` | EXISTING | OVERVIEW | RESEARCH | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P03-G02-T01/T02 |
| URL-PAGE-021 | `/research/[workspace]` | `apps/web/src/app/(main)/research/[workspace]/page.tsx` | 研究与量化混合 workspace host | 见 `URL-WS-RESEARCH` | MIXED | WORKSPACE | RESEARCH/QUANT | COMPAT_DISPATCH | OBS-90 | TEST-SPLIT | P03-G02、P04-G02、P01-G01-T05 |
| URL-PAGE-022 | `/markets` | `apps/web/src/app/(main)/markets/page.tsx` | redirect `/research/market-rules` | `/research/market-rules` | EXISTING | COMPAT_REDIRECT | RESEARCH | SERVER_REDIRECT | OBS-30 | TEST-REDIRECT | P03-G02-T06 后申请删除 |
| URL-PAGE-023 | `/news` | `apps/web/src/app/(main)/news/page.tsx` | redirect `/research/event-radar` | `/research/events` | PLANNED | COMPAT_REDIRECT | RESEARCH | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P03-G02-T03/T06 |
| URL-PAGE-024 | `/instruments` | `apps/web/src/app/(main)/instruments/page.tsx` | redirect `/research/instrument-pool` | `/research/instruments` | PLANNED | COMPAT_REDIRECT | RESEARCH | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P03-G02-T02/T06 |
| URL-PAGE-025 | `/instruments/[marketCode]/[symbol]` | `apps/web/src/app/(main)/instruments/[marketCode]/[symbol]/page.tsx` | 证券详情 | `/research/instruments/[marketCode]/[symbol]` | PLANNED | DETAIL | RESEARCH | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P03-G02-T02/T06 |
| URL-PAGE-026 | `/watchlists` | `apps/web/src/app/(main)/watchlists/page.tsx` | redirect `/research/instrument-pool` | `/research/watchlists` | PLANNED | COMPAT_REDIRECT | RESEARCH | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P03-G02-T02/T06 |
| URL-PAGE-027 | `/strategies` | `apps/web/src/app/(main)/strategies/page.tsx` | redirect `/research/strategy-validation` | `/quant/strategies` | PLANNED | COMPAT_REDIRECT | QUANT | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P04-G02-T01、P04-G04-T01 |
| URL-PAGE-028 | `/backtests` | `apps/web/src/app/(main)/backtests/page.tsx` | redirect `/research/strategy-validation` | `/quant/backtests` | PLANNED | COMPAT_REDIRECT | QUANT | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P04-G02-T01/T02、P04-G04-T01 |
| URL-PAGE-029 | `/portfolio` | `apps/web/src/app/(main)/portfolio/page.tsx` | redirect `/trading/positions` | `/portfolio` | EXISTING | OVERVIEW | PORTFOLIO | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P05-G01-T01 建 canonical 页面后移除反向 redirect |
| URL-PAGE-031 | `/risk` | `apps/web/src/app/(main)/risk/page.tsx` | redirect `/trading/risk` | `/risk` | EXISTING | OVERVIEW | RISK | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P05-G02-T01 建 canonical 页面后移除反向 redirect |
| URL-PAGE-033 | `/trading` | `apps/web/src/app/(main)/trading/page.tsx` | 当前 trading overview | `/portfolio` | EXISTING | COMPAT_DISPATCH | PORTFOLIO/DECISION/RISK | COMPAT_DISPATCH | OBS-90 | TEST-SPLIT | P05-G01/G02/G03，P01-G01-T05 |
| URL-PAGE-034 | `/trading/[workspace]` | `apps/web/src/app/(main)/trading/[workspace]/page.tsx` | 组合、决策、执行与风险混合 workspace | 见 `URL-WS-TRADING` | MIXED | WORKSPACE | PORTFOLIO/DECISION/RISK/LEGACY | COMPAT_DISPATCH | OBS-DECISION | TEST-SPLIT | P05-G01..G05、P00-G02 |
| URL-PAGE-035 | `/reviews` | `apps/web/src/app/(main)/reviews/page.tsx` | 复盘 overview | `/reviews` | EXISTING | OVERVIEW | REVIEW | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P06-G01-T01/T02 |
| URL-PAGE-036 | `/reviews/[workspace]` | `apps/web/src/app/(main)/reviews/[workspace]/page.tsx` | 复盘 workspace | 见 `URL-WS-REVIEWS` | EXISTING | WORKSPACE | REVIEW | COMPAT_DISPATCH | OBS-30 | TEST-SPLIT | P06-G01 |
| URL-PAGE-038 | `/settings` | `apps/web/src/app/(main)/settings/page.tsx` | 设置 overview | `/settings` | EXISTING | OVERVIEW | SETTINGS | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P03-G03-T01、P07-G03 |
| URL-PAGE-039 | `/settings/[workspace]` | `apps/web/src/app/(main)/settings/[workspace]/page.tsx` | 账户安全、连接、组合账户与系统 workspace | 见 `URL-WS-SETTINGS` | MIXED | WORKSPACE | SETTINGS/PORTFOLIO | COMPAT_DISPATCH | OBS-DECISION | TEST-SPLIT | P01-G01-T06、P03-G03、P07-G02/G03 |
| URL-PAGE-040 | `/settings/sessions` | `apps/web/src/app/(main)/settings/sessions/page.tsx` | redirect `/settings/account-security` | `/settings/security/sessions` | PLANNED | COMPAT_REDIRECT | SETTINGS | SERVER_REDIRECT | OBS-90 | TEST-AUTH | P01-G03-T05、P07-G03-T03 |
| URL-PAGE-041 | `/system` | `apps/web/src/app/(main)/system/page.tsx` | redirect `/settings/system` | `/settings/system` | EXISTING | COMPAT_REDIRECT | SETTINGS | SERVER_REDIRECT | OBS-90 | TEST-REDIRECT | P07-G02/G03 后申请删除 |
| URL-PAGE-043 | `/decisions` | `apps/web/src/app/(main)/decisions/page.tsx` | 投资决策入口，当前提供只读外部事实并链接有效建议/风险能力 | `/decisions` | EXISTING | OVERVIEW | DECISION | REBUILD_IN_PLACE | OBS-0 | TEST-KEEP | P01-G01-T05 建 canonical 壳层；P05-G03/G04/G05 补正式建议、Decision 与对账 |

## 动态 workspace 分流

未知值不能套用第一个 tab 后静默展示。canonical 页面应说明识别结果和恢复去向；不得新建旧 URL 兼容页面。

| ID | 当前具体 URL/alias | 目标 URL | 所属模块 | 目标可用性 | 处置 |
| --- | --- | --- | --- | --- | --- |
| URL-WS-RESEARCH-01 | `/research/overview` | `/research` | RESEARCH | EXISTING | 兼容 redirect，保留 query/hash |
| URL-WS-RESEARCH-02 | `/research/market-rules` | `/research/market-rules` | RESEARCH | EXISTING | KEEP |
| URL-WS-RESEARCH-03 | `/research/data-context` | `/research/evidence` | RESEARCH | PLANNED | 等 Evidence 页面存在后 redirect |
| URL-WS-RESEARCH-04 | `/research/instrument-pool` | `/research/watchlists` | RESEARCH | PLANNED | 拆证券详情与观察清单，默认到 watchlists |
| URL-WS-RESEARCH-05 | `/research/event-radar` | `/research/events` | RESEARCH | PLANNED | 迁事件/资料入口 |
| URL-WS-RESEARCH-06 | `/research/signal-desk` | `/quant/signals` | QUANT | PLANNED | 从研究前缀迁量化模块 |
| URL-WS-RESEARCH-07 | `/research/strategy-validation` | `/quant/strategies` | QUANT | PLANNED | 策略、实验、回测由量化模块分子路由 |
| URL-WS-RESEARCH-08 | `/research/[unknown]` | `/research` 的未知 workspace 恢复页 | RESEARCH | PLANNED | 不静默 fallback，不丢原值 |
| URL-WS-TRADING-01 | `/trading/overview` | `/portfolio` | PORTFOLIO | EXISTING | 兼容分流总览 |
| URL-WS-TRADING-02 | `/trading/positions` | `/portfolio/positions` | PORTFOLIO | PLANNED | 迁账户与持仓；未声明的旧 alias 直接 404 |
| URL-WS-TRADING-03 | `/trading/rebalance` | `/decisions/proposals`（目标政策另链 `/portfolio/targets`） | DECISION/PORTFOLIO | PLANNED | 必须按事实 owner 拆页面 |
| URL-WS-TRADING-07 | `/trading/risk` | `/risk` | RISK | EXISTING | 风险页面独立一级模块 |
| URL-WS-TRADING-08 | `/trading/[unknown]` | `/portfolio` 的未知 workspace 恢复页 | PORTFOLIO | PLANNED | 不静默 fallback，不进入执行页 |
| URL-WS-REVIEWS-01 | `/reviews/overview` | `/reviews` | REVIEW | EXISTING | 兼容 redirect |
| URL-WS-REVIEWS-02 | `/reviews/journal` | `/reviews/journal` | REVIEW | EXISTING | KEEP |
| URL-WS-REVIEWS-03 | `/reviews/trades` | `/reviews/trades` | REVIEW | EXISTING | KEEP；交易事实只读引用 |
| URL-WS-REVIEWS-04 | `/reviews/performance` | `/reviews/performance` | REVIEW | EXISTING | KEEP；权威绩效另在 `/portfolio/performance` |
| URL-WS-REVIEWS-05 | `/reviews/[unknown]` | `/reviews` 的未知 workspace 恢复页 | REVIEW | PLANNED | 不静默 fallback |
| URL-WS-SETTINGS-01 | `/settings/overview` | `/settings` | SETTINGS | EXISTING | 兼容 redirect |
| URL-WS-SETTINGS-02 | `/settings/account-security` | `/settings/security` | SETTINGS | PLANNED | 身份、角色与安全设置；不保留 `/settings/identity` 动态 alias |
| URL-WS-SETTINGS-04 | `/settings/trading-access` | `/portfolio/accounts` | PORTFOLIO | PLANNED | T05 已去除券商登录/凭证/准入，只保留 WealthOS 内部账本账户 |
| URL-WS-SETTINGS-06 | `/settings/system` | `/settings/system` | SETTINGS | EXISTING | KEEP |
| URL-WS-SETTINGS-07 | `/settings/[unknown]` | `/settings` 的未知 workspace 恢复页 | SETTINGS | PLANNED | 不静默 fallback |
| URL-WS-SETTINGS-08 | `/settings/connections` | `/settings/connections` | SETTINGS | EXISTING | T06 建立统一入口与边界；Connection 列表、授权和健康由 P03-G03 实现 |

## 一级导航和快捷入口

下表覆盖 `main-navigation.ts` 的当前内部路径。T07 后一级入口身份、顺序、可用性和 canonical href 直接来自最终 registry；仍在旧工作区实现的有效能力只作为二级入口或当前路径归属，不恢复过渡一级项。

| ID | 当前导航 key | 当前 href/path/tab 字面量 | 最终一级入口与子路由 | 处置 |
| --- | --- | --- | --- | --- |
| URL-NAV-001 | public | `/` | `/` | 保留公开入口；登录后默认改 `/home` |
| URL-NAV-002 | home | `/home` | `/home` | T03 已切换为“工作台”；不登记或解析 `/dashboard` |
| URL-NAV-004 | data | `/data`、`/data/assets` | 一级 `/data` | 数据源与标准数据作为二级入口；其余工作区 href 由统一定义生成 |
| URL-NAV-005 | research | `/research`、`/research/overview`、`/research/market-rules`、`/research/data-context`、`/research/instrument-pool`、`/research/event-radar` | `/research`、`/research/evidence`、`/research/instruments`、`/research/events` | 市场与证券能力并入投资研究，不再保留独立一级项 |
| URL-NAV-006 | research-current-detail | `/instruments`、`/watchlists` | `/research/instruments`、`/research/watchlists` | 当前有效详情能力归投资研究，后续切 canonical 路径 |
| URL-NAV-007 | quant | `/quant`、`/research/signal-desk`、`/research/strategy-validation` | `/quant`、`/quant/signals`、`/quant/strategies` | 一级项保持 planned/disabled；旧工作区只用于当前上下文归属 |
| URL-NAV-008 | portfolio | `/portfolio`、`/trading/overview`、`/trading/positions`、`/trading/rebalance` | `/portfolio`、`/portfolio/positions`、`/portfolio/targets`；建议另到 `/decisions/proposals` | 去除 trading 前缀并按 owner 拆分 |
| URL-NAV-009 | risk | `/risk`、`/trading/risk` | `/risk` | 建真正 canonical risk 页面 |
| URL-NAV-010 | decisions/reviews | `/decisions`、`/reviews`、`/reviews/journal` | 一级 `/decisions` 与 `/reviews`；绩效事实 `/portfolio/performance` | T05 已拆成两个一级入口；其余复盘 workspace href 由统一定义生成 |
| URL-NAV-012 | settings | `/settings` | `/settings`、`/settings/system` | 一级 label 为“设置”；工作区 href 由统一定义生成 |
| URL-NAV-013 | final-registry | `/home`、`/data`、`/research`、`/quant`、`/portfolio`、`/risk`、`/decisions`、`/reviews`、`/tasks`、`/settings`、`/data/imports/new`、`/decisions/reconciliation`、`/quant/projects/new`、`/research/projects/new`、`/settings/onboarding` | 十个最终一级入口与五项计划空态动作 | `P01-G01-T03` 后 typed registry 只解析 canonical path；`planned` 入口和空态动作保持禁用，不再登记旧 alias |

T04 已从 `dailyActionItems` 和全部排序中删除 `/workflows`，并物理删除旧 route 与专属前端实现；在 `/tasks` 尚未上线时不生成计划死链，当前只保留 `/data/assets`、`/trading/risk`、`/reviews/journal` 三项有效恢复入口。未来运行证据由 Task/ProgramRun canonical 页面重新实现。

## 代码深链根路径

生产 TS/TSX 中的内部 Link、`router.push/replace`、`redirect` 和 route action 字面量按首段归类。query、hash 和模板参数继承该首段规则；具体 workspace 以分流表优先。

| ID | 当前根路径 | 目标根路径/处置 |
| --- | --- | --- |
| URL-LINK-001 | `/` | 保持公开入口；不得用它吞掉其它未登记根路径 |
| URL-LINK-002 | `/login` | KEEP；保留安全 `next` |
| URL-LINK-003 | `/register` | KEEP；注册成功默认 `/home` |
| URL-LINK-006 | `/data` | `/data`，保持 query/hash/动态 ID |
| URL-LINK-007 | `/research` | 按 `URL-WS-RESEARCH` 分到 `/research` 或 `/quant` |
| URL-LINK-008 | `/trading` | 按 `URL-WS-TRADING` 分到 `/portfolio`、`/risk`、`/decisions` 或退役恢复 |
| URL-LINK-009 | `/reviews` | `/reviews`，按 workspace 保留 |
| URL-LINK-010 | `/settings` | 按 `URL-WS-SETTINGS` 分到 `/settings` 或 `/portfolio/accounts` |
| URL-LINK-015 | `/instruments` | `/research/instruments` |
| URL-LINK-016 | `/watchlists` | `/research/watchlists` |
| URL-LINK-017 | `/portfolio` | `/portfolio`，先解除当前反向 redirect |
| URL-LINK-018 | `/risk` | `/risk`，先解除当前反向 redirect |
| URL-LINK-026 | `/home` | 最终工作台 canonical root；T03 已上线壳层并成为认证默认落点 |
| URL-LINK-027 | `/tasks` | 最终任务管理 canonical root；页面仍为 `PLANNED` |
| URL-LINK-028 | `/quant` | 最终量化分析 canonical root；页面仍为 `PLANNED` |
| URL-LINK-029 | `/decisions` | 最终投资决策 canonical root；T05 已上线只读外部事实壳层 |

动态 href 风险：Dashboard API 的 `action_href`/`signal_action_href`、decision trace 和 action model 可返回运行时字符串。迁移前必须把服务端 href 改为 typed route key + params，或经过最终导航 registry 解析；前端遇到未知/外部 URL 必须拒绝内部跳转并显示诊断，不能直接信任字符串。

## 路由消费者与字面量生产者覆盖规则

校验器扫描非测试 TS/TSX 的 `<Link>`、`router.push/replace`、Next `redirect`，并另行扫描含内部 route 字面量的 action/href 生产者。当前 47 个路由消费者和 56 个内部字面量生产文件必须分别被下列互斥规则覆盖。

| ID | 路径规则 | 所属层 | 迁移责任 |
| --- | --- | --- | --- |
| URL-SRC-001 | `apps/web/src/app/**` | App Router | route 文件、服务端 redirect、参数保留 |
| URL-SRC-002 | `apps/web/src/components/layout/**` | 导航/布局 | 一级入口、快捷入口、登录恢复、workspace 返回 |
| URL-SRC-003 | `apps/web/src/components/ui/**` | 通用 UI | 只消费经校验的 href，不拥有目标路由 |
| URL-SRC-004 | `apps/web/src/features/auth/**` | 认证 | `next` 安全与默认 `/home` |
| URL-SRC-005 | `apps/web/src/features/dashboard/**` | 工作台 | action href 改 typed route，不继续输出旧前缀 |
| URL-SRC-006 | `apps/web/src/features/data-platform/**` | 数据 | 保留动态 ID/query 与详情恢复 |
| URL-SRC-007 | `apps/web/src/features/market/**` | 研究/证券 | 迁 `/research/instruments/*` |
| URL-SRC-008 | `apps/web/src/features/research/**` | 研究/量化 | 按事实模块拆 `/research` 与 `/quant` |
| URL-SRC-009 | `apps/web/src/features/review/**` | 复盘 | 保留 review 深链，外部事实只读引用 |
| URL-SRC-010 | `apps/web/src/features/settings/**` | 设置/连接 | 拆安全、连接、账户与历史 broker |
| URL-SRC-011 | `apps/web/src/features/trading/**` | 组合/风险/决策/历史 | 按 owner 拆分，禁止新执行入口 |
| URL-SRC-012 | `apps/web/src/lib/**` | route builder | 输出 typed route key/params，不拼接未登记 URL |
| URL-SRC-013 | `apps/web/src/features/decisions/**` | 投资决策 | 承载 canonical 决策入口与只读外部事实，不恢复旧执行动作 |

## 参数与删除顺序

| 场景 | 必须保留 | 禁止 |
| --- | --- | --- |
| 登录 `next` | pathname + query；迁移解析后再跳目标 URL | `//host`、外部 scheme、未经校验的服务端 href |
| 列表筛选 | 已知 query key、分页、排序、选中对象 | 丢 query 后默认为“全部”并造成误操作 |
| 动态详情 | 稳定 ID；新旧 ID 不同则保存显式映射 | 猜测 ID、把未知对象跳首页 |
| hash 锚点 | 计划、订单、交易和复盘的定位；若目标模型拆分则提供对象映射 | redirect 后静默丢 hash |
| workspace alias | 本文列出的 alias 和原 workspace 值 | 未知值自动使用第一个 tab |
| retired route | 原因、历史读取/导出、合法替代入口、反馈/诊断 | 隐藏 404、循环 redirect、重新开放券商写能力 |

实施顺序：先建立 typed 最终导航 registry（P01-G01-T01）和活动事件；再创建目标壳层；随后迁内部链接、API action route 和测试；目标能力就绪后直接删除对应旧 page、alias 和 redirect，不创建新的兼容入口。任何阶段发现目标能力未就绪，只保留当前实现并延后切换，不能用双向跳转或 fallback 掩盖缺失能力。

## 自动校验

- `python3 scripts/verify_wealth_os_url_migration.py`：检查 38 个页面逐项登记且 URL 与文件一致、31 个主导航路径、20 个 workspace/alias、16 个代码深链根路径，以及 47 个路由消费者和 56 个字面量生产文件无遗漏或重复。
- `./scripts/wealth-os test verify`：先执行 URL 清单门禁，再进入既有 API/Web/Compose 验证。
- 后续实际修改 route 或 UI 时，必须按[测试指南](../development/testing.md)运行 Next build，并使用 Chrome 验证桌面/窄屏、直接刷新、登录恢复、query/hash、unknown workspace、旧深链和键盘焦点。
