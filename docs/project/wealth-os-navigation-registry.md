# WealthOS 信息架构与领域路由

类型：前端路由与导航契约
状态：当前实现
最后核验：2026-11-29
界面导航：`apps/web/src/components/layout/workbench-navigation.ts`
领域路径：`apps/web/src/components/layout/main-navigation.ts`

## 界面导航

侧栏按用户当前要完成的事情组织。工作台直达常用流程，八个工作区分组一次展开一个，每组直接显示两个到五个二级页面。页头「查找页面」按名称、策略代码与用途搜索当前可用工作区，支持 `Cmd+K` 和 `Ctrl+K`。同一份目录确定侧栏、搜索结果、详情页所属位置和父级链接。

| 入口 | 可用工作区与主要动线 |
| --- | --- |
| 工作台 | 进入日常研究、市场驾驶舱、策略看板、研究项目、券商流水、账单核对、持仓和复盘。风险、数据和运行入口放在同页维护区域。 |
| 市场行情 | 市场驾驶舱、板块与指数、股票与ETF、异动监测、我的自选。政策资金监测位于市场驾驶舱。 |
| 投资研究 | 日常研究、策略看板、研究项目、策略路由、研究训练。 |
| 量化验证 | 因子目录、实验与回测、策略版本、市场状态验证。 |
| 组合与账本 | 组合账户、真实持仓、券商流水、账单核对、估值与绩效。 |
| 风险管理 | 风险暴露与情景、风控模拟、风险例外。 |
| 决策与复盘 | 调整建议、决策记录、决策复盘。 |
| 数据管理 | 标准数据、数据源。 |
| 运行与任务 | 运行概览、运行待办、程序运行、定期任务通知、查找运行。 |

研究项目的材料、证据、假设和事件属于项目内视图，原地址可以直接打开，也可以通过页头查找。项目详情的章节与跨工作区动作分开。策略目录的 A–F 卡片直接打开子策略，进页后可快速定位策略条件、跟踪标的、关联项目和账本。

## 界面盘点与调整

| 盘点项 | 核对结果与处置 |
| --- | --- |
| 入口组织 | 按上表调整一级菜单归属。32 个二级页面各归一组，详情、比较、创建等入口沿用工作区内部链接或页头搜索。 |
| 工作台和运行 | 原首页将运行健康、因子策略结果、失败、周期异常置于首屏。完整运行工作台迁至 `/tasks/overview`，程序运行和计划原链接继续有效。 |
| 研究项目 | 材料、证据、假设及事件四个页面读取同一份项目列表并定位不同项目章节，现收在项目内视图。独立量化实验继续通过实验入口访问。 |
| 空壳与重复控件 | 移除每页重复的三个快捷入口与全局 AI 空抽屉。对照各真实路由的分支代码，未接入的量化项目、模型评估、制品、旧观察清单、组合目标、风险事项与警报、周期复盘、结果归因、改进行动和设置页从主导航与搜索撤下。现有预留地址继续解析，部分页面引导至可用的策略跟踪、实际估值、数据源或运行健康。 |
| 受保护动线 | 公共概览、登录注册、认证恢复、动态详情、行情停靠栏、导入与人工确认、账户所有权、固定版本与文件下载继续通过既有页面和 API 契约执行。 |

## 领域路由

`mainNavigationRegistry` 固定领域的 `key`、canonical 地址、权限、徽标来源和历史页面状态契约。前端工作区分组仅决定发现方式。页面、路径前缀、既有预留地址与深链来源逐项见 [canonical URL 清单](wealth-os-url-migration-inventory.md)。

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
| 市场驾驶舱 `/market/overview` | 收盘总览 | 看综合状态、宽基快照和七个市场维度。盘中观察独立展示定点快照。趋势与广度、成交与情绪、风险、状态与策略提供逐项证据。 |
| 异动监测 `/market/anomalies` | 盘后监测 | 按交易日、标的范围和异动类型查看结果。沪深 A 股个股与板块各用一套规则。板块包括市场、行业、题材和自定义板块，支持单独筛选各类，并提供相对全市场轮动和可核验成分的涨跌分化。结果可打开标的行情，规则和证据可点击查看。盘中监测为预留标签。 |
| 聚类板块 `/market/indices/clusters` | 最新盘后快照 | 位于「板块与指数」，原地址 `/market/clusters` 跳转至此。按交易日、行业、题材、近期强弱和成员数查找沪深 A 股联动群组，按股票名称或代码定位归组结果。聚类列表和成员表支持全量列排序、每页条数与跳页。详情提供成员变化、超额收益对比和相似度，成员可直接打开行情。 |
| 板块与指数 `/market/indices` | 市场板块 · A 股指数 | 依次提供市场板块、行业板块、题材板块、聚类板块和自定义板块。市场、行业、题材及自定义板块可打开正式或自编指数行情，同一详情内切换成分。目录排除北交所发布的宽基及已核验全部成分为北交所股票的板块。混合板块保留原成分与权重，点击北交所成分显示「暂不支持北交所股票」。A 股指数按综合与大盘基准、跨市场宽基、交易所与板块宽基筛选，并单列全市场等权指数。红利、成长等风格对照位于「风格比较」。全球市场覆盖股债汇与商品报价、国债收益率与期现结构、央行资产负债表。 |
| 股票与ETF `/market/instruments` | 股票 | 按名称或代码分别查沪深 A 股、ETF 和其他场内基金。股票榜单用于查看涨停、跌停、龙虎榜、异动和成交额。 |
| 我的自选 `/market/watchlist` | 全部 | 查看已收藏的证券、指数和板块。 |

指数和股票页面的页头提供固定版本入口，可切换到已授权的历史数据。行情研究验证从市场驾驶舱的策略机会进入，包含样本外对照、路由模拟、典型实例、模拟收盘快照和识别原理。原 `/market/overview#benchmarks` 指向指数行情，`#dashboard`、`#groups`、`#versions` 和原集合定位链接继续打开相应视图。

指数、A 股与 ETF 共享详情窗和行情停靠栏，成分及榜单可打开详情，股票和基金详情可进入独立行情页。原 `/market` 地址重定向到市场驾驶舱。WealthOS 负责凭据、授权、展示与详情交互，WealthQuant 负责行情读取、等权序列、均线、RSI 和价格动量。A 股还可回读已保存的 Dataset 因子，保留原配置的观测范围、单位和可知时间。

股票榜单和 A 股详情可直接加入既有股组，也可新建股组后加入。股组成分与行情联动，换股保留 K 线周期。榜单链接可携带 `board` 和 `day`，股组链接可携带 `group` 和 `member`，方便回到原交易日或成分。市场收盘总览提供同日榜单入口，并标明不同日期或缓存回退的宽基报价。集合表格与强弱图共享排序指标，成交额、广度和持续率按幅度着色。

OS-P01-S09 沿用 `/tasks/runs`，在原工作区内接入本人风险运行控制台；未新增一级导航或 URL 别名。
该入口的提交能力由服务端固定环境及执行启用配置决定。

## 权限与徽标

界面工作区均要求 `authenticated` 可见性，并通过当前 `(main)` layout 的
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

## AI 页面状态契约

历史验收清单保留全局 AI 表面的预留契约。当前壳层已移除仅展示说明的抽屉，真实的受控 AI 工作流继续遵循 Gateway、权限和人工处置契约。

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

领域注册表测试维持已登记的权限、空态和状态契约。壳层测试覆盖分组、当前页、详情定位和移动 Sheet。
2026-11-29 用无界面 Chrome 巡检生产构建的 53 个可用入口，覆盖 13 个子策略看板。桌面通过直接访问核对页面标题与横向布局，窄屏验证打开和关闭导航、焦点归还、跳转关闭及首页与券商流水的横向布局。专项验证使用隔离账户，覆盖搜索子策略、策略跟踪后立项、项目证据深链刷新、保留账户的流水对账与持仓跳转、运行概览与控制台回链。证券类型筛选、历史行业归属、手工流水的证券预填和分红表单均通过。回测版本链下载与原冻结样本逐字段一致。

本次一级菜单重组在桌面 Chrome 检查分组、单组展开和风控深链。在 390 × 844 的无界面 Chrome 逐组核对全部 32 个二级链接，验证对账跳转、焦点恢复及市场状态验证的搜索归属。
