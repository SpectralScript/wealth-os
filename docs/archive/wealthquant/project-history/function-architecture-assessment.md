# 当前前后端功能架构评估

类型：专项评估
状态：已完成，结论持续复核
核验日期：2026-07-21
核验范围：`apps/web/src/app`、`apps/web/src/features`、`apps/web/src/lib`、`apps/api/app/api/v1`、`apps/api/app/application`、`apps/api/app/services`、`apps/api/app/models`、`apps/api/app/workers` 与现有设计文档

> 本文是本次代码核验快照，不替代[当前状态](../../../project/status.md)和[路线图](roadmap.md)。长期功能边界以[系统功能架构](../../../overview/system-function-architecture.md)为准。
>
> 2026-07-30 补充：本文的 DataHub、旧 `api-client.ts`、旧 route/model 和公告归档
> 表描述均为 G8 前历史快照；相关实现已在 `DM-54..DM-57` 删除，不能作为当前代码或
> 运维入口。当前数据模块事实以[G8 发布准入记录](../data-platform-transition/data-module-g8-acceptance.md)为准。

## 评估方法

沿“导航入口 -> 工作区 -> typed client -> API route -> service -> model/worker”追踪功能，按六项标准判断：

1. 用户任务是否形成完整闭环。
2. 功能是否具有唯一事实所有者。
3. 前端、API、领域服务和 Worker 的职责是否匹配。
4. 跨域依赖是否通过版本、快照、ID 和门禁显式连接。
5. 失败、恢复、幂等、权限和审计是否完整。
6. 模块规模和依赖方向是否支持后续演进。

本次只做架构与功能分布分析，不把文件行数等同于代码质量；行数仅用于定位需要进一步拆分的责任聚集点。

## 当前规模快照

| 观察项 | 代码事实 | 结论 |
| --- | --- | --- |
| 用户信息架构 | 今日总览 + 研究、交易、复盘、数据、设置，共 25 个工作区 | 一级划分符合个人投资工作流 |
| Next.js 主路由 | `app/(main)` 下 30 个 `page.tsx`，其中多个为兼容重定向或工作区复用 | 新旧路径并存但用户入口已基本收敛 |
| 后端协议 | 29 个 V1 route 模块、191 个 HTTP 操作 | 领域覆盖完整，资源命名较分散 |
| 后端业务实现 | 62 个 service 文件、21 个 model 文件、25 个 application 模块 | 主要工作区查询、核心交易写用例与 Worker 编排已具备应用边界 |
| 前端契约 | `api-client.ts` 已收敛为纯兼容 facade，全部生产 feature 直接依赖领域 client | 前端 client 按能力域拆分已完成，后续重点转向大型工作区和契约生成 |
| 异步执行 | Data、Research、Broker、绩效和策略健康任务已有独立入口 | 高风险和长任务已开始从 API 进程分离 |

## 功能分布评价

| 维度 | 评价 | 依据 |
| --- | --- | --- |
| 产品功能完整性 | 良好 | 数据、研究、目标、再平衡、风控、执行、对账、绩效和复盘形成 L2 闭环 |
| 用户侧功能划分 | 合理 | 导航按日常决策任务组织，旧资源页已转向兼容入口 |
| 后端领域完整性 | 良好 | 关键事实具备独立 model、service、状态和审计证据 |
| 前后端职责分配 | 良好并持续收敛 | 六类工作区由后端投影装配，再平衡、订单、绩效、公司行动和任务控制由 application 用例持有事务 |
| 查询装配 | 良好 | dashboard、research、trading、settings、reviews、data 均有带版本、缓存键、时点和 findings 的有界投影 |
| 代码可演进性 | 持续改善 | 大型 route、工作区和统一 client 已拆分，重型领域 service 与全域任务体验仍需继续收敛 |
| 安全与失败语义 | 良好 | `BLOCK`、人工理由、幂等、对账、凭证隔离和真实交易默认关闭较完整 |

## 已经合理的设计

### 用户入口按工作流而非资源表组织

研究、交易、复盘、数据和设置已经成为稳定一级入口。`markets`、`instruments`、`strategies`、`portfolio`、`orders` 等旧页面通过重定向进入工作区，说明信息架构已从“功能列表”转向“任务中心”。

### 交易主链具备清晰门禁

`Signal -> TargetPortfolio -> RebalanceProposal -> RiskCheck -> OrderPlan -> Order/Trade` 已在模型、服务和页面中显式存在。策略不直接创建券商订单，风险、人工审批、幂等、对账和安全开关均有后端约束，功能分布符合风险优先原则。

### 工作区查询聚合已有良好起点

- `/dashboard/overview` 在同一 `as_of` 下生成六阶段权威决策工作流。
- `/research/overview` 一次返回研究首屏有界集合，深链信号由显式参数补入，标的画像和市场详情按需读取。
- `/trading/overview` 组合账户、持仓、计划、订单、成交、风险、券商和待办。
- `/settings/overview` 组合身份、会话、账户、券商和系统状态。
- `/reviews/overview`、`/data/overview` 分别承接复盘和数据概览。

这些 read model 证明“用户工作区查询”和“领域写命令”可以分离，后续无需引入独立 BFF 服务。

### 高风险和长任务开始隔离

Research Worker、Data Worker、Broker Worker、Scheduler、Sandbox Gateway 和 `JobRun` 已形成任务平面。API 主要负责接受命令和查询状态，研究代码与券商连接的隔离方向正确。

公告 PDF 归档进一步验证了该边界：DataHub/Research 同步事务只形成轻量研究投影，独立 Data Worker 承担外部网络与对象存储副作用，`DataJob` 记录任务面，`SourceDocumentArchive` 记录按 evidence version 的领域证据。Worker 仅调度应用服务，不直接拼装 ORM 或 HTTP 规则。

正文提取延续同一职责划分：`SourceDocumentExtraction` 按归档与解析器版本拥有派生证据，Data Worker 只编排归档、提取和重试，`pdf_text_runner` 在无业务 secret 的受限子进程中处理不可信 PDF；新闻查询只读取当前完成版本。基础检索显式限制 500 条候选，避免把数据库包含匹配误认为可扩展搜索架构，后续 OCR、索引和相关性排序应作为独立能力演进。

## 主要结构问题

### A1：权威工作流状态已完成后端收敛

`internal-dashboard.tsx` 已改为只读取 `GET /api/v1/dashboard/overview`。六阶段 `completed / action / waiting / blocked`、当前步骤、证据、优先队列和恢复动作由 `application/dashboard_projection.py` 统一生成，前端原工作流模块仅保留类型兼容，不再执行状态推导。

已落实的边界：

- route 只做鉴权、参数和响应映射，应用投影装配领域只读状态。
- 首页加载失败明确为投影不可用，不把局部失败伪装成已完成或空数据。
- 架构测试阻止首页重新依赖统一资源 client 或恢复浏览器端跨域状态机。

### A2：研究首屏已聚合，交易载荷仍需继续裁剪

研究中心已由最多 9 次初始资源请求收敛为一次 `GET /api/v1/research/overview`。投影固定返回 8 个候选标的、8 条新闻、8 条活跃信号、5 条策略运行和 5 条回测，并保留 `as_of`、`findings` 与标的分页元数据；市场详情、标的画像、关联事件和信号仍在用户选择后按需读取。交易概览仍一次返回多个工作区所需的大集合，载荷范围有继续按工作区裁剪的空间。

剩余影响：

- 交易子工作区可能获取未使用明细。
- 不同工作区的缓存键和局部 findings 语义尚未完全统一。

后续优化：按真实首屏消费字段裁剪交易 read model，并逐步统一缓存键和局部 findings；详情与长列表继续使用资源 API。

### A3：API 协议层包含较多应用和领域职责

`apps/api/app/api/v1/data.py` 已由约 4,530 行降至约 3,890 行，仍在 route 文件内维护数据项目录、provider 能力和聚合投影。provider 管理、数据维度 source selection、overview/dimensions 输入查询、质量问题、通用记录与血缘查询、任务列表/工作台、任务创建/立即执行、A 股 bootstrap、GICS 和 ETF 正式导入已迁入 application 模块；对应写 route 只保留鉴权、参数、目录依赖注入和 HTTP 错误映射。

影响：

- 协议变化、目录变化和执行变化集中在同一文件。
- 应用事务和失败语义难以独立测试。
- 后续迁移异步任务时容易继续复制逻辑。

优化：继续保持 `/api/v1/data/*` URL 不变，把 catalog、overview/dimensions 投影、bootstrap 和任务执行依次迁入 application service；已迁移的 provider、source selection、overview 输入、job 查询、正式导入、quality 与 record/lineage 边界由依赖测试防止回流。

### A4：核心服务和前端面板责任聚集

当前显著聚集点包括：

- `services/rebalance.py` 约 3,600 行，覆盖目标、建议、FX、审批、订单转换、成本、分配和多类风险证据。
- `services/reviews.py` 约 2,300 行，覆盖日常记录、绩效分析、XIRR、日度重建和复盘概览。
- `trading-rebalance-panel.tsx` 已由约 4,550 行降至约 2,950 行；默认政策与表单模型、目标风险证据、建议审批和换汇复核已拆为独立模块，剩余主体仍聚集目标/政策/风险预算命令编排和大型表单。
- `research-strategy-panel.tsx` 约 3,700 行。
- `lib/api-client.ts` 已从约 2,300 行降至约 180 行纯 re-export；所有请求实现均已迁入领域 client。

问题不在行数本身，而在同一模块同时承担“用例编排、计算规则、持久化、展示状态和格式化”。

优化：按用例和稳定业务对象拆分，不按视觉小组件机械拆分。优先抽离纯规则、命令 handler、查询装配器、领域 client、表单模型和独立工作区。

### A5：Schema diff 已建立，生成类型兼容层仍待完成

全量 OpenAPI 路径、参数、请求体、响应、鉴权和 component schema 已生成规范化基线，变化会在 CI 形成可审查 diff；同一 schema 自动生成 `openapi.generated.ts`，Dashboard、News、Research、Trading、Data、Review、Settings、Rebalance 和 Order 共 54 个领域友好投影对象由字段兼容门禁约束。所有生产 feature 已直接依赖领域 client，旧统一入口成为无实现的纯兼容 facade。领域 client 继续保留友好参数、错误映射与部署兼容回退。

影响：

- 生成 schema 已消除底层类型手工复制，领域 facade 仍需谨慎处理部署期间 optional 字段和兼容回退。
- 新类型必须先进入生成层与字段兼容门禁，不能只修改单个 feature 的本地声明。

优化：先将 client 按能力域拆分并保留兼容导出，再引入 OpenAPI schema diff 和生成类型；手写层只保留业务友好的参数、错误映射和制品解压。

### A6：异步任务控制面已形成统一基线

研究任务已使用 `JobRun` 恢复、进度、取消和制品；用户创建的 DataHub 排队、立即执行及 A 股 bootstrap 任务也已将 `DataJob` 领域状态关联到统一执行记录，并在数据运行工作台复用进度、失败原因、取消和重试入口。

`JobRun` 的列表、详情和取消副作用已收敛到 application 用例；HTTP route 不再直接控制数据库、Gateway 和队列。数据任务投影按执行所有者过滤，公共 `DataJob` 不会泄露其他用户的执行详情。

所有 Celery `*tasks.py` 已禁止直接导入 model/service 或提交事务，Data、Research、策略健康、Broker 和绩效任务都只调 application 用例。当前风控、订单和部分报告操作是同步领域命令或内部维护任务，不伪装成可取消的用户长任务；后续一旦异步化，必须直接接入 `JobRun`，不得新增平行控制面。

优化：领域运行对象继续保存业务状态，`JobRun` 统一承接执行状态。前端复用任务进度、取消、失败恢复和运行历史组件，不把 `JobRun` 当成领域事实。

### A7：外围证券引用仍有历史兼容边界

核心行情、研究快照、订单、成交和持仓已使用永久 `instrument_id`；自选股、新闻和部分信号仍主要使用 `market + symbol`。

优化：按数据来源可信度渐进补齐永久身份引用。历史显示代码保留为快照字段，不能用当前 ticker 反写历史事实。

## 优化后的职责分布

| 场景 | Web | 应用查询/命令 | 领域能力 | Worker/适配器 |
| --- | --- | --- | --- | --- |
| 今日任务 | 展示步骤和恢复动作 | 生成统一工作流投影 | 各域提供只读状态 | 无 |
| 研究运行 | 编辑、提交、看进度和证据 | 创建任务、复核、晋级 | 策略生命周期与质量规则 | 隔离执行、制品生成 |
| 再平衡 | 编辑目标、比较方案、人工审批 | 保存目标、计算/审批/转换建议 | 政策、成本、风险和分配规则 | 组合/风险长计算 |
| 订单执行 | 确认、跟踪和处置异常 | 幂等提交、撤单、事件摄取和对账 | 订单与安全状态机 | Broker connector |
| 绩效复盘 | 选择区间、查看归因、记录行动 | 查询分析、触发重建、保存复盘 | 账本、核算和归因规则 | 日终报告任务 |
| 数据治理 | 配置、触发、查看质量和血缘 | 目录查询、配置、任务和问题处置 | point-in-time 与质量规则 | provider、adapter、Data Worker |

## 推荐实施顺序

详细计划写入[路线图](roadmap.md)，建议按以下依赖推进：

1. 冻结功能归属：维护能力地图、工作区清单、事实所有者和依赖规则。
2. 先拆无行为变化的边界：领域 client、工作区组件、DataHub route。
3. 建立后端工作流投影：先替换今日总览的跨域前端推导。
4. 建立工作区 read model：优先研究和交易，再扩展数据、复盘和设置。
5. 拆核心应用用例：再平衡、绩效、订单与公司行动按命令和纯规则收敛。
6. 建立契约与依赖门禁：OpenAPI diff、生成类型、模块依赖检查。
7. 统一任务体验：数据、风险、执行和报告接入一致的执行状态查询。

## 本轮代码落地

- 今日总览和研究中心分别使用一个权威应用层 read model，两个 route 均有薄适配器架构守卫。
- Research 前端完整迁入 Research、Market 和 Data 领域 client，不再直接依赖统一 `api-client.ts`；旧入口以 re-export 保持兼容，架构测试阻止工作区依赖回流。
- Data 前端完整迁入 Data 领域 client，覆盖概览、目录、provider、启动引导、同步任务、质量问题、记录查询、GICS 和 ETF 持仓受控导入；架构测试阻止工作区依赖回流。
- Review 前端完整迁入 Review 领域 client，并通过 Portfolio 与 Trading 领域查询读取组合和成交；统一入口不再保存复盘、绩效、账本快照、组合列表或成交列表的重复实现。
- Settings 前端按事实所有者使用 Settings、Auth、Portfolio、Market Data、Broker、Broker Statement、Corporate Action 与 Research client；Auth 生产组件也已完整迁移，架构测试同时阻止两个功能区回流统一入口。
- Trading 前端完整迁入 Trading、Rebalance、FX Conversion、Risk、Optimization、Corporate Action、Broker、Portfolio 与 Research client；公开健康和行情入口迁入 Platform client。全局架构测试禁止任何生产 feature 依赖兼容 facade。
- DataHub 的 provider 列表、配置保存与健康检查，任务列表/工作台聚合、GICS 和 ETF 正式导入已下沉到 application 层，应用用例持有查询、事务、脱敏和 read model 装配；连同此前的 quality、record/lineage，共 14 个 route 受无 ORM 查询、提交或刷新守卫保护。
- 数据维度 source selection 的主备源重排、旧源禁用、provider 注册和返回装配已下沉到 application；provider/dataset/维度静态目录由 `datahub/catalog/control_plane.py` 持有，overview 与 dimensions 的 ORM 查询、状态/SLA/质量聚合和 read model 投影由 application query 持有。HTTP route 不再引用投影 helper，当前无 ORM/事务回流守卫覆盖 17 个 DataHub route。
- 公告/新闻研究投影已由独立 application 用例承接：DataHub job 只传递已持久化 record ID，研究用例负责 `SourceDocument`、`NewsArticle` 与证券关联的幂等装配；DataHub 继续拥有原始三时态事实，Research 只保存可追溯投影。架构守卫禁止 job 重新直接构造研究 ORM。
- 宏观与资金流研究证据由独立 application read model 承接；HTTP route 只处理认证和查询参数，前端领域 client 只在“数据证据”工作区按需请求。DataHub 保持三时态事实所有权，Research 不复制或改写原始记录，也不在字段口径未统一时跨 provider 推导结论。
- 归档 PDF 正文由版本化 extraction 派生实体承接，解析子进程与应用凭证隔离；新闻 route 只增加有界 `q` 参数，研究事件工作区通过 Research 领域 client 展示检索结果和提取证据。
- Settings overview 已由 application query 统一装配账户、会话、Broker 和系统状态；Rebalance route 已统一委托 application command/query，事务提交、service 输入转换和 schema 投影由用例层持有。
- Data 与 Review 新增按当前子工作区裁剪的首屏投影；六类工作区聚合响应统一携带版本、稳定缓存键、`as_of` 和局部 findings，首屏聚合请求预算均不超过两个。
- Order、Review/Performance、Corporate Action 和 `JobRun` route 已统一委托 application command/query；事务、schema 投影、取消副作用和底层 service 输入不再留在 HTTP 层，并由 AST 架构测试防止回流。
- Data、Research、策略健康、Broker 和绩效 Celery task 已全部通过 application 用例执行，Worker 不再直接导入 ORM model、领域 service 或提交事务。
- Research 初始加载不再调用市场、证券、自选股、新闻、策略、信号、运行和回测资源端点。
- 策略与回测的 ORM 到 schema 映射从 route 下沉为共享 projection，资源接口与聚合接口复用同一字段口径。
- 信号和策略运行补齐当前用户私有策略隔离，同时保留系统内置策略可见；深链参数不能读取其它用户的私有信号。
- 全量 OpenAPI schema diff、自动生成 TypeScript schema 与 54 个核心领域字段兼容测试已建立，架构依赖测试覆盖 HTTP 层、应用层、Worker 和前端初始请求预算。

## 可量化验收指标

- 今日总览初始状态由一个后端工作流投影提供，前端不再定义跨域阻断规则。
- 每个工作区首屏至多依赖两个聚合查询；详情和分页列表不计入首屏预算。
- 新增 route 不直接导入 ORM model、provider 或数值引擎；迁移模块由依赖测试保证。
- 每个写用例标注事实所有者、事务边界、幂等策略、权限和审计事件。
- OpenAPI 变化在 CI 中生成可审查 diff，前端类型与当前 schema 一致。
- 核心工作流测试同时覆盖成功、等待、阻断、局部失败和恢复。
- 拆分前后相同输入的状态、金额、哈希、审计和 HTTP 契约保持一致。

## 本次结论

当前功能方向和用户侧一级划分总体合理，不需要重做产品导航，也不需要微服务化。最科学的优化路径是保留现有模块化单体、数据库事实和资源命令 API，把优化重点放在：

- 由后端统一跨域工作流状态；
- 以工作区 read model 降低前端扇出和契约耦合；
- 将协议层、应用编排、领域规则和外部适配器分离；
- 按能力域拆分前端 client 与大型工作区；
- 用契约、依赖和工作流测试防止边界再次漂移。
