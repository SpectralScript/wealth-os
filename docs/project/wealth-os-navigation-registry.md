# WealthOS 最终导航注册表

类型：前端路由与导航契约
状态：当前实现
最后核验：2026-08-14
计划引用更新：2026-09-12
权威代码：`apps/web/src/components/layout/main-navigation.ts`

## 交付结论

`mainNavigationRegistry` 是最终一级信息架构的唯一 typed registry。它固定十一个一级入口的
`key`、中文名称、导航类型、canonical 子页面、所属路径、feature flag、当前可用性、权限、徽标来源、
空态动作及桌面/窄屏行为。`globalNavigationActions` 单独登记 AI 助手，不给 AI 分配页面前缀。

当前代码已创建 `/home` 并删除 `/dashboard`，删除旧 Workflow 产品面，把“投资决策”和“复盘”拆成独立入口。工作台直接打开页面，其余一级入口使用容器按钮：点击只展开或收起二级菜单，不改变 URL，也没有对应根页面。连接入口已经收敛到
`/settings/connections`，`/brokers` 兼容页已经删除，全局操作栏已有 AI 按钮与受控抽屉外壳。
当前侧栏直接消费本注册表，十一个一级入口和全部 canonical 工作区均已建立页面框架；旧版市场、证券、学习、
trading 等一级项和兼容路由已经移除，不另建平行 IA 常量或旧路径解析层。

## 一级入口

| key | 名称 | canonical href | 当前可用性 | 空态动作 | 动作目标 |
| --- | --- | --- | --- | --- | --- |
| `home` | 工作台 | `/home` | `existing` | 开始首次设置 | `/settings/onboarding`（existing） |
| `market` | 行情分析 | `/market/overview` | `existing` | 查看标准数据 | `/data/assets`（existing） |
| `data` | 数据管理 | `/data/assets` | `existing` | 配置外部数据源 | `/data/sources`（existing） |
| `research` | 投资研究 | `/research/projects` | `existing` | 创建研究项目 | `/research/projects/new`（existing） |
| `quant` | 量化分析 | `/quant/projects` | `existing` | 创建量化项目 | `/quant/projects/new`（existing） |
| `portfolio` | 组合管理 | `/portfolio/accounts` | `existing` | 查看标准数据 | `/data/assets`（existing） |
| `risk` | 风险管理 | `/risk/issues` | `existing` | 检查组合与数据要求 | `/portfolio/accounts`（existing） |
| `decisions` | 投资决策 | `/decisions/proposals` | `existing` | 查看风险与建议 | `/risk/issues`（existing） |
| `reviews` | 复盘 | `/reviews/decisions` | `existing` | 查看等待对账事项 | `/decisions/reconciliation`（existing） |
| `tasks` | 任务管理 | `/tasks/attention` | `existing` | 查看日常巡检 | `/home`（existing） |
| `settings` | 设置 | `/settings/onboarding` | `existing` | 开始设置向导 | `/settings/onboarding`（existing） |

`existing` 只表示 canonical 页面框架可解析，不等于领域能力已完成。页面只表达业务可用性，工程排期统一见[开发计划](wealth-os-development-plan.md)；尚未接入 API 的工作区只提供诚实空态和恢复入口，不伪造业务数据或提交动作。
当前没有正式 feature flag，字段保持 `null`。

### 行情分析

| 入口 | 默认视图 | 操作与证据 |
| --- | --- | --- |
| 市场环境 `/market/overview` | 收盘总览 | 看综合状态、宽基快照和七个市场维度。盘中观察独立展示定点快照。趋势与广度、成交与情绪、风险、状态与策略提供逐项证据。 |
| 指数与集合 `/market/indices` | 指数行情 | 查 A 股主要指数和全市场等权指数。集合分析查看行业、主题及风格，行业和主题可直接打开成分。全球市场覆盖股债汇与商品报价、国债收益率与期现结构、央行资产负债表。 |
| 股票与基金 `/market/instruments` | 标的行情 | 按名称或代码查 A 股和场内基金。股票榜单用于查看涨停、跌停、龙虎榜、异动和成交额，自选股组用于按个人组合观察。 |

指数和股票页面的页头提供固定版本入口，可切换到已授权的历史数据。行情研究验证从市场环境的策略机会进入，包含样本外对照、路由模拟、典型实例、模拟收盘快照和识别原理。原 `/market/overview#benchmarks` 指向指数行情，`#dashboard`、`#groups`、`#versions` 和原集合定位链接继续打开相应视图。

指数、A 股与 ETF 共享详情窗和行情停靠栏，成分及榜单可打开详情，股票和基金详情可进入独立行情页。原 `/market` 地址重定向到市场环境。WealthOS 负责凭据、授权、展示与详情交互，WealthQuant 负责行情读取、等权序列、均线、RSI 和价格动量。A 股还可回读已保存的 Dataset 因子，保留原配置的观测范围、单位和可知时间。

股票榜单和 A 股详情可直接加入既有股组，也可新建股组后加入。股组成分与行情联动，换股保留 K 线周期。榜单链接可携带 `board` 和 `day`，股组链接可携带 `group` 和 `member`，方便回到原交易日或成分。市场收盘总览提供同日榜单入口，并标明不同日期或缓存回退的宽基报价。集合表格与强弱图共享排序指标，成交额、广度和持续率按幅度着色。

OS-P01-S09 沿用 `/tasks/runs`，在原工作区内接入本人风险运行控制台；未新增一级导航或 URL 别名。
该入口的提交能力由服务端固定环境及执行启用配置决定，不能由导航可见性推断已准入发布。

## 权限与徽标

十一个入口与 AI action 均要求 `authenticated` 可见性，并通过当前 `(main)` layout 的
`authenticated-layout` 恢复会话。注册表不按 `admin/trader/viewer` 隐藏模块，也不把前端角色数组当作
授权结果；资源读取和动作写入分别声明 `resourceAuthorization: api` 与 `actionAuthorization: api`，
具体 endpoint/use case 继续执行角色、资源所有权、审计和并发检查。

徽标契约只有两种：`none`，或 `server-projection`。工作台、数据、风险、投资决策、任务管理和设置分别
预留 `task-attention-summary`、`data-quality-summary`、`risk-alert-summary`、
`decision-attention-summary`、`task-attention-summary`、`diagnostic-health-summary`；它们全部标记
`planned` 且 authority 为 `server`。在对应领域提供权威投影前，导航不得显示这些数字，
更不能从前端列表长度推算。

## 响应式契约

桌面统一使用 `desktop-workspace` + sidebar，承担完整工作流；窄屏统一使用 `narrow-review` +
navigation sheet，表格降级为保留详情入口的摘要列表。每个入口的 `contentOrder`、主动作位置和
`highRiskBehavior` 与[核心页面状态清单](wealth-os-page-state-catalog.md)逐项一致。

窄屏只调整内容顺序，不删除事实或证据。策略采用、Decision 批准、历史修正、风险例外和敏感授权
继续要求完整证据与显式确认；任务完成不能冒充业务批准，复盘不能改写原 Decision。

## 路径解析与退役策略

`resolveMainNavigation()` 使用十个容器路径前缀和工作台页面识别当前模块；容器路径前缀只用于匹配，不代表页面。按照当前路由策略，
`/dashboard`、`/workflows`、`/learning`、`/brokers` 等旧路径不进入 registry，也不新增 alias、
redirect、compat page 或 fallback。当前代码已物理删除 `/dashboard` 和 `/workflows` 页面及其专属前端实现，并让 `/orders`、`/performance`、
整个 `/trading` 页面前缀及其旧工作流包装层已经删除；旧 trading/review/settings/research workspace 和未知 workspace 直接 404。`/brokers`、`/settings/brokers`、`/settings/identity`、`/settings/accounts` 与 `/learning` 同样已经退役。未来运行证据只由 Task/ProgramRun canonical 页面提供。

## 全局 AI

AI 助手登记为 `global-action` + `overlay`：桌面位置为 `global-header`，窄屏触发器为
`global-trigger`，按钮/抽屉外壳当前为 `existing`，且没有 `href`。抽屉只展示当前页面范围、未发送
数据的隐私边界和后续接入说明，不提供输入框或发送动作；上下文选择、Gateway、引用和候选写入仍按
[开发计划](wealth-os-development-plan.md)中的可选 AI 轮次实现，候选只能在显式确认后形成草稿。

## 验证

```bash
npm run test --workspace web -- src/components/layout/main-navigation-registry.test.ts
python3 scripts/verify_wealth_os_url_migration.py
python3 scripts/verify_wealth_os_page_state_catalog.py
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
```

12 项 registry 契约与 18 项壳层测试验证十个入口的顺序、名称、可用性、key/href 唯一、禁用原因、
registry 直接消费、API 权限权威、服务端徽标来源、空态目标、键盘顺序、可见焦点、选中态、面包屑、
桌面快捷键、移动 Sheet 和抽屉焦点归还。全量 Web 测试、lint、typecheck 与 production build 必须持续通过；
Chrome `1440×900`、`390×844` 负责验证十个入口、工作区深链、无横向溢出、焦点归还和控制台状态。
