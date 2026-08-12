# WealthOS 近期任务卡

类型：可执行任务队列
状态：维护中
最后核验：2026-08-12
权威范围：近期原子切片、已完成检查点、代码入口、交付物、验证和停止条件

任务顺序来自[开发主计划](wealth-os-development-plan.md)，产品状态来自[需求追踪矩阵](wealth-os-requirement-traceability.md)，产品边界问题来自[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)和[遗留外部执行清单](wealth-os-legacy-execution-inventory.md)，代码事实来自[当前实现映射](wealth-os-implementation-map.md)，模型 owner 来自[事实所有权矩阵](wealth-os-fact-ownership.md)，状态分层来自[状态语义目录](wealth-os-state-semantics.md)，入口迁移来自[URL 迁移清单](wealth-os-url-migration-inventory.md)。未来 Codex 一次默认只领取一张卡。

## 领取规则

1. 重新核验分支和工作区，不覆盖已有改动。
2. 检查前置任务是否 `DONE`；未完成时只做不依赖的只读准备。
3. 在 commentary 中声明任务 ID、目标、非目标、风险和验证方法。
4. 交付物、测试、文档和计划状态全部完成后才标记 `DONE`。
5. 高影响用户决策未确认时标记 `WAITING_HUMAN`，继续其它安全任务。

## CARD-15：P01-G02-T07 实现任务恢复命令规则

- 目标：在 T01/T02 领域状态机和 T04..T06 只读投影之上，实现取消、重试、继续、确认和拒绝的应用层命令规则。
- 前置：CARD-09/CARD-10/CARD-11/CARD-12/CARD-13/CARD-14。
- 交付：逐命令权限、幂等键、不可变审计、expected version/compare-and-swap、重复请求重放、冲突错误和 Task/ProgramRun 分层命令结果；命令不得直接写业务 owner 的结论。
- 关键原则：客户端不能自报 actor 或权限；ProgramRun 重试创建新 run，Task 终态不回拨；确认/拒绝只处置 ConfirmationRequest 并请求业务 owner 写事实。不存在、无权限和并发冲突须使用不泄露的明确契约。
- 验证：覆盖取消竞争、重试预算、幂等重放/冲突、过期版本、重复确认、拒绝理由、审计连续性、命令后 read model 投影和旧 Workflow 命令不可达。

## 完成后的队列维护

- 完成卡片后，从本文件移入“已完成检查点”或替换为下一个满足依赖的任务。
- 同步开发主计划的 CHECKPOINT、需求追踪状态、实现映射、事实所有权矩阵、状态语义目录、URL 迁移清单和当前变更记录。
- 若实际代码使任务范围显著扩大，应拆出新 `Txx` 或决策日志，不把多个目标隐含塞入同一 PR。

## 已完成检查点

### CARD-14：P01-G02-T06 实现任务高级详情

- 状态：DONE（2026-08-12）。
- 交付：[Task/ProgramRun 高级运行详情读模型](wealth-os-task-advanced-detail-read-model.md)、`apps/api/app/application/task_advanced_detail.py` 与 `apps/api/app/schemas/task_advanced_detail.py`；独立投影 runner、domain ref、AutomationPlan、queue/attempt、执行 hash/身份、checkpoint、输入计数、必需产物和 lock version。
- 权限：Task 新增 `VIEW_ADVANCED`；owner 隐式拥有，其他 actor 必须同时显式拥有 `VIEW` 与 `VIEW_ADVANCED`。run owner、普通列表可见性、编辑/转换权限均不能推导高级权限，所有不可见情形返回同一 opaque not-found。
- AutomationPlan：未配置、完整、缺失、受限四态明确；未登记引用默认 missing，restricted 清空 ref，不把引用字符串冒充聚合已存在。
- 脱敏：只公开 `lease_recorded`，不输出 worker/token；敏感输入只给数量，checkpoint 不输出 payload ref，attempt failure 不输出 summary/堆栈/主机，普通详情继续不包含任何高级字段。
- 边界：无数据库、repository、API router、页面或 AutomationPlan 实体，不读取旧运行表、不恢复 Workflow 兼容面，不实现命令。
- 验证：8 项定向测试覆盖普通/高级隔离、独立权限、run owner 不绕过、单/多 attempt、queue、checkpoint、plan 四态、稳定排序、重复 ID、schema extra 和敏感字段零泄露；T01..T06 联合 62 项测试通过，完整 API Ruff、367 个源文件严格 Mypy、pytest `1043 passed, 17 skipped` 绿色；统一 Docker 验证继续通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，测试资源已清理。
- 下一卡：CARD-15 / `P01-G02-T07`。

### CARD-13：P01-G02-T05 实现任务详情骨架

- 状态：DONE（2026-08-12）。
- 交付：[Task/ProgramRun 任务详情读模型](wealth-os-task-detail-read-model.md)、`apps/api/app/application/task_detail.py` 与 `apps/api/app/schemas/task_detail.py`；组合 Task 摘要、自然业务对象、等待原因、稳定倒序时间线、逐次 ProgramRun、输入、产物、finding、日志和失败摘要。
- 权限：Task 不存在、ID 不匹配与无 `VIEW` 权限返回同一 not-found 错误；只有 Task 通过门禁才组合关联运行，run owner 不能绕过 Task 详情权限，HTTP path schema 不接受客户端自报 actor。
- 证据：调用方显式提供 complete/missing/restricted 解析结果，未登记即 missing；受限输入和产物清空稳定引用、URI 与 hash，finding 只公开证据数量和聚合状态，必需产物缺失显式补位。
- 动作与高级边界：仅已有站内导航保留 target；Task command/确认/交接及 ProgramRun 取消/恢复均为无 target 摘要。普通详情不输出 runner、AutomationPlan、queue、lease、fingerprint、幂等、correlation、checkpoint 或内部编排字段。
- 边界：无数据库、repository、API router 或 `/tasks` 页面，不读取旧运行表、不复制业务结果、不恢复 Workflow 兼容面，不把 ProgramRun 成功当作 Task 完成。
- 验证：9 项定向测试覆盖无运行、单/多运行、业务链接、稳定时间线、等待人工、程序失败、输入/产物/finding/日志、缺失/受限脱敏、权限、重复 ID、schema extra 和旧 surface 不可达；T01..T05 联合 54 项测试通过，完整 API Ruff、365 个源文件严格 Mypy、pytest `1035 passed, 17 skipped` 绿色；统一 Docker 验证继续通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，测试资源已清理。
- 下一卡：CARD-14 / `P01-G02-T06`（已完成）。

### CARD-12：P01-G02-T04 实现任务列表读模型

- 状态：DONE（2026-08-12）。
- 交付：[Task/ProgramRun 统一列表读模型](wealth-os-task-list-read-model.md)、`apps/api/app/application/task_list.py` 与 `apps/api/app/schemas/task_list.py`；提供 pending/running/waiting human/blocked/failed/completed/cancelled 七视图、业务对象链接、状态/恢复摘要和未来 HTTP 查询契约。
- 状态边界：Task 与 ProgramRun 使用互斥的 `task_status/program_run_status`，completed/cancelled 视图也不合并来源状态；同一 Task 的多个 ProgramRun 按 run ID 分别展示。
- 权限与分页：Task 必须允许 actor `VIEW`；ProgramRun 仅 owner 或可见关联 Task 可见。owner filter 只收窄结果；keyset cursor 绑定 actor/view/owner，并按 `updated_at DESC, item_key ASC` 稳定翻页。
- 降级：缺失 Task 关联显示 `missing`；actor 无权读取关联 Task 时显示 `restricted` 且不泄露标题、业务 ID/href。ProgramRun 命令只给无 target 摘要，实际权限与幂等留给 T07。
- 边界：无数据库、repository、API router 或 `/tasks` 页面，不读取 Workflow/Job/Data/Research 旧表，不恢复任何兼容面。
- 验证：9 项定向测试覆盖七视图、多运行、权限、owner filter、稳定游标、范围隔离、缺失/受限证据、恢复摘要、空态/schema 负向路径和旧 Workflow surface 不可达；完整 API Ruff、363 个源文件严格 Mypy、pytest `1026 passed, 17 skipped` 通过，统一 Docker 验证继续通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，测试资源已清理。
- 下一卡：CARD-13 / `P01-G02-T05`（已完成）。

### CARD-11：P01-G02-T03 建立旧运行一次性迁移映射

- 状态：DONE（2026-08-12）。
- 用户决策：`DEC-20260812-07` 要求不保留未来不再使用的老旧功能和代码；T03 不建设关联表、运行时 read model、旧详情或导出兼容层。
- 交付：[旧运行模型一次性迁移契约](wealth-os-run-migration-contract.md)与 `apps/api/app/domain/run_migration.py`；固定 WorkflowRun→Task、JobRun→ProgramRun、DataRun→ProgramRun+领域引用、ResearchRun→关联 Job 的唯一 ProgramRun 等映射、证据门槛、状态规则、无双写切换和删除条件。
- 退役：物理删除 Workflow API、service、schema、FastAPI 装配与专属测试，并同步移除 OpenAPI/TypeScript 契约；旧 Workflow ORM/Alembic 表只为后续逐环境一次性审计迁移保留，验证后必须删除。
- 保留：Job 当前仍被研究 Worker/Web 使用，待 ProgramRun 原子切换后删除；DataRun/ResearchRun 继续承担领域运行结果责任，不因名称相近删除。
- 验证：8 项契约测试覆盖 completed、failed、waiting human、cancelled、证据不完整、ResearchRun 去重和旧产品面不存在；本地 SQLite 只读审计未发现 Workflow 表，JobRun/ResearchRun 均为 0 行，但不据此推断其它环境数据可删。
- 下一卡：CARD-12 / `P01-G02-T04`（已完成）。

### CARD-10：P01-G02-T02 定义 ProgramRun 领域契约

- 状态：DONE（2026-08-12）。
- 交付：[ProgramRun 领域契约 ADR](wealth-os-program-run-domain-contract.md)、`apps/api/app/domain/program_run.py` 和 `apps/api/app/schemas/program_run.py`；建立 runner/domain run ref、版本化 input refs、确定性 fingerprint、幂等 resolver、queue/hashed lease、五态、progress、log/artifact/finding、attempt、checkpoint、cancel/retry/correlation 与 automation plan ref。
- 恢复：retryable attempt 在预算内追加新 attempt；ProgramRun 终态不可回拨，失败/取消后创建带 `retry_of_run_id`、新 idempotency key 的新 run。取消意图与 Worker 确认分离，通过 lock version 决定取消/成功竞争。
- 边界：不合并 Job/Data/Research/Workflow 表，不保存原始 lease token，不把领域细状态并入五态，不让 ProgramRun 拥有 Task 状态或业务结果。本卡没有数据库迁移、repository、API、Worker 双写或 `/tasks` 页面。
- 验证：15 项领域测试覆盖幂等创建/冲突、hashed lease、证据/checkpoint、重试 attempt、预算耗尽、取消竞争、产物完整性、终态恢复和 schema 负向路径；全量 Ruff、363 个源文件严格 Mypy、114 项相关回归、完整 API `1013 passed, 17 skipped`、状态语义、事实所有权和能力清单门禁通过。
- 下一卡：CARD-11 / `P01-G02-T03`（已完成）。

### CARD-09：P01-G02-T01 定义 Task 领域契约

- 状态：DONE（2026-08-12）。
- 交付：[Task 领域契约 ADR](wealth-os-task-domain-contract.md)、`apps/api/app/domain/task.py` 和 `apps/api/app/schemas/task.py`；建立独立 frozen Task、显式 actor 权限、六态转换表、trigger/业务引用、owner/priority/due/remind、等待原因、唯一下一动作、Task 关系、连续时间线与恢复动作。
- 边界：Task 不包含业务结果、程序状态或进度；不复用 WorkflowTask、WorkflowRun、JobRun 或数据域 TaskStatus，也不为旧状态增加兼容字段。本卡没有数据库迁移、repository、API、双写或 `/tasks` 页面。
- 验证：13 项领域测试覆盖正常转换、人工等待、数据阻塞、确认、外部交接、恢复、取消权限、终态不可重开/修改、关系/提醒/schema 负向路径；定向 Ruff、严格 Mypy，以及状态语义、事实所有权、需求/能力清单门禁通过。
- 下一卡：CARD-10 / `P01-G02-T02`。

### CARD-30：P01-G01-T07 完成导航可访问性与窄屏验收

- 状态：DONE（2026-08-12）。
- 交付：侧栏直接消费最终 typed registry，统一渲染十个最终一级入口；已有入口使用 canonical href 和 `aria-current`，planned 的量化分析/任务管理为可聚焦、可解释、无 href 的 `aria-disabled` 按钮。面包屑避免根页面重复，Sidebar Trigger 声明展开关系，移动 Sheet 和 AI 抽屉关闭后归还焦点。
- 退役：移除市场、证券、学习、系统等过渡一级身份；市场/证券有效能力并入投资研究二级入口，系统改为设置。按 `DEC-20260812-03/05/06` 物理删除不再进入最终架构的 `/learning` 聚合页，不提供兼容跳转。
- 边界：没有创建 `/quant` 或 `/tasks`，没有实现 Task/ProgramRun、QuantProject 或 AI 输入能力；当前旧工作区中的有效研究、量化、组合与风险能力继续保留，等待对应阶段迁 canonical 子路由。
- 验证：12 项 registry 与 18 项壳层定向测试、Web 57 个文件/287 项测试、lint、typecheck、production build、URL/能力/遗留执行清单及项目 policy 通过。Chrome `1440×900`、`390×844` 验证键盘顺序、2px 可见焦点环、选中态、面包屑、Sheet/AI 焦点归还、零横向溢出、planned/退役路径 404 和控制台零 warn/error。

### CARD-31：P01-G01-T06 收敛连接管理与全局 AI 入口

- 状态：DONE（2026-08-12）。
- 交付：新增 `/settings/connections` 工作区，已有数据源仍回到数据管理维护 Source 事实，Zotero/Obsidian、AI/工具连接明确为后续能力；全局操作栏新增 AI 按钮与右侧抽屉，只展示当前页面范围、隐私边界和后续接入说明。
- 退役：删除 `/brokers` redirect、无效 settings 动态 alias、设置概览中的 broker 连接/实盘/安全门展示，并从设置 API 投影移除 broker 状态依赖；旧路径不提供兼容层。
- 边界：未实现 Connection 公共契约、授权/凭证、同步或 AI Gateway/输入/候选写入；没有删除离线账单、数据 Source、外部事实或历史数据库记录。
- 验证：Web 57 个文件/277 项测试、lint、typecheck/build，设置 API 与 OpenAPI 类型契约 43 项定向测试、Ruff/Mypy、项目 policy 和 diff 检查通过；Chrome 桌面与 `390×844` 覆盖连接入口、AI 抽屉、焦点归还、无横向溢出、四个旧路径 404 和控制台无 warn/error。

### CARD-29：P01-G01-T05 拆分投资决策与复盘

- 状态：DONE（2026-08-12）。
- 用户决策：`DEC-20260812-06` 要求删除不再使用的功能且不保留兼容性；继续以 `DEC-20260812-05` 的“最终架构未来是否使用”判断保留范围。
- 交付：新增 `/decisions` canonical 页面与独立“投资决策”一级入口，复盘保持 `/reviews` 独立入口；把已发生外部事实迁入决策只读展示，继续保留未来会用于 AdjustmentProposal/Decision 的再平衡建议与风险能力。物理删除 `/orders`、`/performance`、旧计划/模拟执行面板和 Web 订单 mutation client，并让 plans/execution/records、无效 alias 与未知 workspace 直接 404。
- 验证：Web 56 个文件/276 项测试、lint、typecheck、production build，API 工作台定向测试，URL/能力/状态/页面状态/执行边界/遗留来源机器清单和 diff 检查通过；Chrome 覆盖桌面 `1440×900`、窄屏 `390×844`、决策/复盘入口分离、决策到复盘跳转、旧 URL 404、无横向溢出及控制台错误；图形化检查发现并修复了空表头在窄屏逐字压缩的问题。
- 边界：未删除 Order/Trade 数据库事实、后端历史读取、审计记录或合法只读导入；正式 Decision/DecisionItem/ExternalFactImport/ReconciliationIssue 仍由 P05 实施。本卡不把旧 OrderPlan UI 作为目标能力保留。

### CARD-28：P01-G01-T04 移除不进入最终架构的工作流前端

- 状态：DONE（2026-08-12）。
- 用户决策：`DEC-20260812-05` 规定未来新架构要使用的功能保留、不再使用则删除；该决策不恢复 `DEC-20260812-04` 已禁止的旧路径兼容层。
- 交付：从过渡侧栏和每日投资操作删除工作流入口；物理删除 `/workflows` route、WorkflowCenter、首页 WorkflowRun 聚合、Web client/type 和专属测试。工作台继续使用最终会保留的业务决策流程，待办直接进入原业务对象；学习页旧发起链接改到复盘改进行动。
- 验证：API 工作台 9 项定向测试、Web 56 个文件/275 项测试、lint、顺序 typecheck、production build、URL/页面状态/能力/状态语义门禁、全项目 policy 和 diff 检查通过；Chrome 桌面 `1440×900` 与窄屏 `390×844` 均无“工作流”文案、链接或横向溢出，移动侧栏无旧入口，工作台业务链接可恢复，`/workflows` 原 URL 直接显示 404，且控制台无 warn/error。
- 边界：`/tasks`、Task 与 ProgramRun 尚未上线，因此不生成计划死链或伪造替代能力。WorkflowRun 后端事实、模型/API/服务和审计记录只作为 P01-G02 迁移输入暂留；本卡不推断历史数据可删除。

### CARD-27：P01-G01-T03 创建 `/home` 壳层并退役 `/dashboard`

- 状态：DONE（2026-08-12）。
- 用户决策：`DEC-20260812-04` 取代原兼容方案；新架构不为老旧无效路径新增 alias、redirect、compat page 或 fallback。
- 交付：使用现有可信 dashboard projection 创建 `/home`，把导航 registry、当前工作台入口、品牌、认证默认落点、注册完成和返回链接统一切到 `/home`；`home` 改为 `existing`，Task 空态可安全返回工作台；删除 `/dashboard` 页面和 registry 的全部 `legacyAliases`。
- 验证：旧路径解析契约明确返回 `null`，`/dashboard` 图形化验收为 404；`/home` 通过直接刷新、注册后恢复、桌面 `1440×900`、窄屏 `390×844`、控制台、恢复动作、移动侧栏和键盘焦点检查。API dashboard 9 项定向测试、Web 57 个文件/279 项测试、lint、typecheck、production build 和全项目 policy 通过；浏览器 READY 数据受隔离 SQLite 旧 schema 限制，由 dashboard 组件测试补齐。
- 边界：复用当前投影，不伪造尚未存在的 Task/通知数据，不提前实现 P02 工作台五状态；其它过渡 route 由对应 canonical 切片直接退役，本卡不批量删除尚无替代能力的页面。

### CARD-25：P01-G01-T02 完善导航项页面与响应式契约

- 状态：DONE（2026-08-12）。
- 交付：十个入口逐项补齐统一登录可见性、API 资源/动作授权、服务端徽标投影或 `none`、空态动作及目标可用性、桌面/窄屏内容顺序、高风险限制和计划项禁用原因；AI 保持无 href 的 `global-action/overlay`。
- 验证：11 项 typed tests 直接对照页面状态 JSON，证明权限不靠隐藏 UI、徽标不由前端计算、空态不会生成计划死链、窄屏内容和证据不丢失；URL/页面状态/执行边界门禁、Web 57 个文件/279 项测试、lint、typecheck、production build 和全项目 policy 通过。
- 边界：未新增 route、Link、组件或样式，未切换当前壳层，未实现 Task/ProgramRun 或 AI；因此没有生产 UI 变化，不伪造 Chrome 图形化验收。下一卡为 CARD-27/T03。

### CARD-08：P01-G01-T01 定义最终导航注册表

- 状态：DONE（2026-08-12）。
- 交付：[最终导航注册表](wealth-os-navigation-registry.md)、十个最终一级入口的 typed registry、无 href 的全局 AI action、最长路径优先的 canonical/legacy alias 解析器和 7 项 Vitest 契约测试。
- 验证：当时验证 key/canonical href 唯一、“工作流/学习/券商”不进入最终一级项及旧 alias 只解析不渲染；`DEC-20260812-04` 已在 T03 删除 alias 支持，当前契约改为旧路径拒绝解析。URL 与页面状态校验、Web lint/typecheck、57 个文件/275 项测试通过。
- 边界：未切换当前壳层、未创建 `/home`、`/quant`、`/decisions`、`/tasks`，也未实现 AI 触发器；没有生产 UI 变化，因此不伪造 Chrome 图形化验收。下一卡为 CARD-25/T02。

### CARD-26：P00-G02-T07 物理移除 PaperBroker 与真实券商连接器

- 状态：DONE（2026-08-12）。
- 交付：物理删除 PaperBroker、真实券商 HTTP/账户快照 connector、凭证仓、准入/安全门、FX 外部提交编排、broker Worker/beat、专属 UI/client/test 和外部 adapter 注入端口；订单契约收窄为 `simulated/sandbox`。
- 保护：保留 IBKR Flex/Futu 离线文件解析、broker statement、手工外部事实、对账、成交/费用/公司行动；未删除 schema、secret、备份或 Docker volume。
- 验证：只读数据审计为零行；执行边界外部写相关类别均为 0；policy 及 Docker full 通过 API Ruff/Mypy/pytest、Web 56 文件/268 测试、lint/typecheck/build，测试资源已清理。

### CARD-24：P00-G04-T05 建立备份恢复与本地演练基线

- 状态：DONE（2026-08-12）。
- 交付：[PostgreSQL 备份恢复基线](wealth-os-backup-restore-baseline.md)、custom dump、严格不可变 manifest/checksum/TOC、retention/权限/失败语义、保护性隔离恢复、verified receipt、快速负向测试和 CI 完整演练入口。
- 验证：真实 Compose 空库升级到 `20260809_0116`，3 行合成数据备份后从同一 dump 连续恢复两个新库；两次 revision、用户表数、行数和内容 hash 一致。损坏文件、源库误用、已有目标、major 不兼容、缺确认、重复写和部分失败清理均有门禁，资源已清理。
- 边界：未连接 production、未覆盖已有数据库、未删除备份；PostgreSQL dump 不包含对象存储、配置/secret、Redis、cluster role/grant 或 Git 镜像，相关完整系统恢复仍由 P07-G02 完成。
- 后续决策：CARD-24 完成后由 `DEC-20260812-03` 新增的 CARD-26 已完成，P00-G02 与 P00 已再次关闭。

### CARD-23：P00-G04-T04 建立最小 CI 必过集合

- 状态：DONE（2026-08-12）。
- 交付：[最小 CI 与耗时基线](wealth-os-ci-baseline.md)、机器 CI policy、`wealth-os-ci` 五个入口、PR/main 三层 required 门禁、周度/手工 arm64 全栈与外部 S3 扩展、精确 JUnit skip 和 npm audit fail-closed 校验。
- 验证：CI YAML/policy、16 项项目契约、负向 advisory/到期/skip、CLI、Compose 和 Web 门禁通过；linux/arm64 统一 full `465.82s` 返回 0，API/SDK `1,068 passed/2 skipped`、Web 319/319、Next.js build、成功/失败资源清理全部通过。
- 依赖处置：非破坏性 `npm audit fix` 更新 27 个传递包并把实时 41 项收敛为当前 9 个 vulnerability package/10 个根 advisory；剩余项有 owner、严重度上限和 `2026-09-15` 复审期限。JWT 测试值补足 32 字符，Web 容器/CI 固定 npm 11.12.1；未执行 breaking major 升级。
- 边界：本机 linux/amd64 仿真两次因 Docker Hub metadata `DeadlineExceeded` 未完成，未伪造 Qlib amd64 本地通过；native amd64 required job 强制安装并执行 Qlib。外部 S3 只由配置受保护 secret 的扩展 job 验收，缺 secret 直接失败。T04 当时未实施备份恢复，已由 CARD-24/T05 完成并新增第六个 CI 模式。

### CARD-22：P00-G04-T03 记录全栈运行基线

- 状态：DONE（2026-08-12）。
- 交付：[全栈运行验证基线](wealth-os-full-stack-validation-baseline.md)、API test 完整仓库上下文、PostgreSQL 历史/current schema 门禁修复、Workflow `public` schema 可逆迁移修复和 Web 跨时区稳定断言。
- 验证：`./scripts/wealth-os test verify` 在 Docker Desktop linux/arm64 完整返回 0，总耗时 `532.49s`；16 项项目门禁、Ruff、Mypy 387 文件、API/SDK 1,070 collected（1,068 passed/2 skipped）、Web 58 文件/319 测试、Next.js build、环境清理、CLI 和四环境 Compose 全部通过。宿主 Web lint/typecheck/test/build 分别为 `3.46s/1.28s/12.47s/13.63s`。
- 边界：2 个 skip 是外部 S3 环境与 arm64 Qlib 的显式平台条件；14 个 npm audit 告警、test JWT secret warning、npm 版本矩阵和 skip 策略交由 CARD-23/T04。本卡未执行 production 现场或浏览器 UI 验收，也未设计 CI/备份。

### CARD-06：P00-G04-T02 恢复 API 工程基线

- 状态：DONE（2026-08-11）。
- 交付：[API 工程绿色基线](wealth-os-api-engineering-baseline.md)、两个最小代码修复、三个测试清单 archive 路径修复、API test Docker COPY 修复、Workflow 动态编号断言及可复现 uv 环境恢复说明。
- 根因：项目 venv 是合规 Python `3.12.11` 且 lockfile 已含 PyArrow；pytest 缺包是假象，实际为 24 个 console-script shebang 指向已搬迁的旧仓库。根目录 Mypy 还未加载 API 配置，把缺失类型误报扩成 38 文件/69 错误。
- 验证：冻结 lockfile 原地重装 156 个包后旧 shebang 为 0；API+SDK Ruff 0 error、Mypy 387 文件 0 issue、pytest `1,053 passed, 17 skipped in 196.37s`。没有更改依赖声明、lockfile 或检查规则。
- 边界：17 个 skip 是既有显式平台/条件跳过，交由 T04 登记；T02 未运行或宣称 Web、Docker build、Compose 全栈和 production 绿色，下一卡为 CARD-22/T03。

### CARD-21：P00-G04-T01 记录工程基线与 CLI 入口

- 状态：DONE（2026-08-11）。
- 交付：[工程基线快照](wealth-os-engineering-baseline.md)、机器 JSON、持续校验器和 8 项定向测试；完整记录任务开始前分支/HEAD、58 个修改、104 个未跟踪条目、宿主与容器工具链、API/SDK/Web 直接依赖解算及 11 个声明文件 hash。
- 覆盖：Git 和宿主版本只作时间点证据，不门禁未来工作树；依赖、容器和 CLI 是持续契约。`scripts/wealth-os` 是四环境、15 命令的主入口；`scripts/wealth-quant` 仅为带弃用提示、固定旧 project prefix 的参数转发器。
- 验证：校验器与定向测试证明快照排序/唯一性/计数/hash 自洽、声明文件漂移失败、主/兼容入口契约和宿主版本差距显式；新增代码 Ruff/Mypy、8 项隔离测试、16 个项目机器校验、CLI/Compose shell 测试和 `git diff --check` 通过。
- 边界：宿主 Python `3.9.6` 不满足项目 `>=3.12`，npm `11.16.0` 与声明 `11.12.1` 不完全一致；API Ruff 复现 1 个 `I001`，当前不完整 uv 环境令 Mypy 报告 38 文件/69 错误且普通 pytest 在全局 conftest 缺 `pyarrow` 时中断。本卡不修复环境或宣称全量绿色，T02 必须先恢复依赖再区分代码缺陷。

### CARD-20：P00-G03-T06 建立核心页面代表性状态清单

- 状态：DONE（2026-08-11）。
- 交付：[核心页面代表性状态清单](wealth-os-page-state-catalog.md)、十个一级入口与全局 AI 的 77 个页面状态、桌面 `1440×900`/窄屏 `390×844` 契约、shadcn/ui 组件和可访问性边界、五条跨模块旅程、机器 hash 清单、校验器和 Vitest。
- 覆盖：每个表面统一具有加载、空、正常、等待人工、阻断、失败和恢复状态；桌面/窄屏保留相同事实与证据，只调整顺序和动作位置；计划 route 明确为 `PLANNED`，AI 保持全局 action；T01..T05 fixture 均被页面状态或旅程使用。
- 验证：14 项 Web 测试覆盖最终 IA、当前可用性、77 个状态、动作、响应式等价、viewport、窄屏表格、组件 allowlist、可访问性、需求 owner、旅程、永久产品边界和 manifest SHA-256；Python 校验器已接入统一 verify，Web typecheck 与 ESLint 通过。
- 边界：未新增或修改生产 route、组件、样式或 API，因此本切片不启动浏览器图形化测试；后续生产 UI 必须按清单在 Chrome 覆盖两个 viewport 和七类状态。

### CARD-19：P00-G03-T05 建立决策与复盘代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[决策与复盘代表性样本](wealth-os-decision-review-fixture.md)、冻结组合/风险快照、2 份建议/4 个建议项、1 批准/1 拒绝 Decision、1 条手工执行、2 条只读外部事实、人工对账、3 类重算、1 次复盘、1 个改进行动、6 个分层 Task、机器 hash 清单、校验器和定向测试。
- 覆盖：建议逐项接受/推迟/拒绝；Decision 显式经过 `WAITING_HUMAN`；批准只导出手工清单，拒绝不产生行动或执行；模糊外部事实等待人工且不应用；对账差异人工接受后才重算；复盘按原决策时间冻结当时可知证据。
- 验证：14 项定向测试覆盖只读重复验证、hash 漂移、更新 hash 后的语义篡改、快照/风险、等待/拒绝、人工批准、零 broker 请求/订单、模糊事实阻断、精确对账、重算、复盘、改进行动和 Task/业务/ProgramRun 状态分层；校验器已接入统一 verify。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：未新增生产 Decision/Review 模型、API、数据库迁移、Worker、外部连接或页面；历史 broker/order 对账没有扩展，正式风险—决策—手工事实由 P05 实施，统一复盘由 P06-G01 实施。

### CARD-18：P00-G03-T04 建立量化项目代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[量化项目代表性样本](wealth-os-quant-project-fixture.md)、PIT 数据快照、禁网执行环境、2 个候选策略版本、5 个 run/6 个 attempt、3 份统一指标结果、4 条比较、机器 hash 清单、校验器和定向测试。
- 覆盖：三成功、一不可重试输入失败和一取消；Worker 心跳丢失后复用冻结输入恢复并复现基线 hash；策略比较只允许版本、代码 hash 和 lookback 不同，失败/取消因无完整结果禁止比较；收益较高也不得自动排名、采用策略或创建订单。
- 验证：12 项定向测试覆盖只读重复验证、hash 漂移、更新 hash 后的语义篡改、快照/环境冻结、策略差异、失败分类、取消证据、恢复确定性、精确指标差值、不可比较路径和人工决策边界；校验器已接入统一 verify。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：未新增生产量化模型/API、数据库迁移、Worker、真实行情连接、自动晋级或页面；正式对象、实验工作区和生命周期分别留给 P04-G01/G02/G03。

### CARD-17：P00-G03-T03 建立研究项目代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[研究项目代表性样本](wealth-os-research-project-fixture.md)、2 个 Zotero 引用、2 个 Obsidian 链接、5 条正反证据、3 个连续假设版本、人工确认结论、活动与追溯期望、机器 hash 清单、校验器和定向测试。
- 覆盖：外部材料只保留稳定引用和定位，不托管正文；证据固定三条支持和两条反对并保留双时间；反方证据驱动假设两次收窄；一个 stale Obsidian 链接不破坏关系；结论保留适用范围、失效条件和人工确认，但不创建投资决定或组合事实。
- 验证：9 项定向测试覆盖只读重复验证、hash 漂移、更新 hash 后的语义篡改、外部引用边界、正反证据、假设版本、当时可知时间、连接降级和结论边界；校验器已接入统一 verify。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：未新增生产研究模型/API、数据库迁移、连接授权、外部同步或页面；正式领域、体验和连接分别留给 P03-G01/G02/G03。

### CARD-16：P00-G03-T02 建立导入失败与恢复样本

- 状态：DONE（2026-08-11）。
- 交付：[导入失败与恢复样本](wealth-os-import-failure-fixtures.md)、八个稳定失败场景、八份修复 CSV、一份双日 HKD/CNY 冻结汇率证据、机器场景清单、内外部 hash 清单、校验器和定向 parser 测试。
- 覆盖：缺列在批次前拒绝；重复行、未知证券、错误时区、汇率缺失、现金/数量不守恒进入 `blocked`；部分失败固定两条可审查行和一条拒绝行，但整批禁止部分应用。失败证据不可原地修改，修复后使用新幂等键重导并先进入 `review`。
- 验证：11 项 T02 测试与 14 项 T01 回归共同证明异常 finding/severity/row 稳定、八组恢复无 blocking、汇率证据冻结、hash 漂移失败且重复校验只读；静态校验已接入统一 verify。当时的 `pyarrow` 与 Dockerfile 历史清单路径阻断现已由 CARD-06 关闭。
- 边界：未新增生产 route、数据库迁移、外部连接或真实数据；完整预检—映射—预览—幂等写入—回滚 UI 仍由 P02-G02 实施。

### CARD-07：P00-G03-T01 建立可信组合代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[可信组合代表性样本](wealth-os-representative-portfolio-fixture.md)、完全合成的 fixture 目录、标准化预期、金额守恒表、`CC0-1.0` 许可说明、hash 校验器和定向测试。
- 覆盖：3 个账户、CNY/HKD/USD、股票/ETF/基金/手工资产、6 个证券身份、9 个有来源成本批次、现金、费用/税、公司行动和带双时间/证据/人工确认的手工外部事实；另附 8 个异常变体。
- 验证：三份单币种 CSV 可由现有 parser 读取且无 blocking finding；14 项隔离测试固定标准化结果、异常 finding code、文件 hash 和重复运行不改写行为。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：现有 parser 不虚构 lot，也不支持多账户原子 onboarding；目标契约明确登记到 P02-G02。本切片未使用真实账户数据，未新增生产导入 route 或外部连接。

### CARD-15：P00-G02-T06 形成遗留执行与数据最终处置清单

- 状态：DONE（2026-08-11）。
- 交付：[最终处置清单](wealth-os-legacy-execution-disposition.md)及机器清单、逐表/状态/外键/源码校验器、SQLite 只读审计器和脱敏 fixture 测试；26 张表归为 `KEEP` 9、`ISOLATE` 1、`MIGRATE` 14、`DELETE_CANDIDATE` 2，另有 28 个源码路径逐项分类。
- 验证：当前 Compose 无容器；本地 SQLite 26 张跟踪表中存在 18 张、共 0 行，非 simulated 活动订单和危险 FX submission 均为 0；校验器覆盖 7 组数据、28 个源码路径、13 条状态规则、全部 ORM 外键、6 类保留策略与 9 张受保护依赖表。
- 边界：未启动已停止的旧项目 PostgreSQL 数据卷，未读取 secret，未修改数据库、旧源码、迁移或历史文件；任何物理销毁必须另行取得用户对精确对象和窗口的明确批准。

### CARD-14：P00-G02-T05 关闭真实外部写入口

- 状态：DONE（2026-08-11）。
- 交付：移除 brokers/真实 FX/转单公开 route、broker Celery registry、Compose 服务、IBKR target、公开配置和生产 Web 写入口；订单批准/撤销限定 simulated/sandbox。
- 验证：OpenAPI/route、Celery、四环境 Compose、CLI、边界门禁、305 项 Web 测试和 Next build 通过；未发起任何外部券商请求。
- 边界：旧源码、历史表和数据未删除；Docker daemon 不可用，目标环境运行态与 active/unknown submission 留待 CARD-15 只读核验。

### CARD-02：P00-G02-T04 建立产品边界架构门禁

- 状态：DONE（2026-08-11）。
- 交付：`scripts/verify_wealth_os_execution_boundaries.py`、[执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)和 `test_product_boundary_architecture.py`，并接入统一 verify。
- 验证：12 类 138 个当前 surface 精确归类；17 项测试证明新增 route、外部 HTTP 写、adapter、调度、Compose 默认服务、公开配置、Web 写入口/navigation 或 broker SDK import 会失败，且直接识别 `.post(...)`、task registry 和 profile 语义。
- 边界：冻结遗留项只允许减少；合法离线事实、模拟、只读和内部决策项不得被误删。本切片未关闭现有入口，T05 仍须先核验运行态再默认关闭。

### CARD-01：P00-G02-T03 盘点历史外部写路径

- 状态：DONE（2026-08-11）。
- 交付：[遗留外部执行路径与数据处置清单](wealth-os-legacy-execution-inventory.md)和 `scripts/verify_wealth_os_legacy_execution_inventory.py`。
- 验证：25 条调用路径逐项具有入口、调用方、外部副作用、数据表、调度/配置、测试、生产可达性和处置；T04 刷新后的 5 组来源快照覆盖 51 个 API 生产文件、17 个 Web 生产文件、11 个运行配置文件、56 个测试/fixture/allowlist 和 19 个迁移文件。
- 关键事实：完整 IBKR FX 写链条件可达；基础 Compose 默认启动 broker Worker/Scheduler；Worker 处理既有 active FX submission 时不复核 live 开关。默认股票 adapter 只有内存 paper，QMT/PTrade 仍是 unavailable 只读壳，IBKR Flex/Futu OpenD 为离线解析。
- 边界：未删除代码、修改数据库、关闭路由或调用外部券商；当前工作区未发现已配置 endpoint/token，Docker daemon 不可用，因此运行容器与 active submission 仍须在 T05 前只读核验。

### CARD-13：P00-G02-T02 修正残余产品边界冲突

- 状态：DONE（2026-08-11）。
- 交付：修正数据平台的条件式真实交易与交易消费者口径、部署手册的交易准入语义，并把 IBKR/Futu 的“交易接入”和 `paper/live` 明确为遗留页面/离线来源证据；刷新[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)的来源快照和状态。
- 验证：BND-001..003、005..007 均为 `RESOLVED`，13 份文档快照一致，当前没有 `OPEN` 的直接冲突或文档歧义。
- 边界：未修改业务代码、Compose、路由或数据库；BND-004 历史运行暴露仍由 CARD-01 证明和处置。

### CARD-05：P00-G01-T05 URL 迁移与兼容清单

- 状态：DONE（2026-08-11）。
- 交付：[URL 迁移与兼容清单](wealth-os-url-migration-inventory.md)和 `scripts/verify_wealth_os_url_migration.py`。
- 验证：42 个页面、39 个主导航路径、28 个 workspace/alias、23 个深链根路径、52 个路由消费者和 60 个字面量生产文件均有目标、兼容/退役策略和后续任务。
- 边界：未移动 route、修改导航或新增 redirect；计划 URL 明确标记 `PLANNED`，历史 broker/order/execution 入口只登记只读恢复和退役方向。

### CARD-04：P00-G01-T04 状态语义与枚举冲突矩阵

- 状态：DONE（2026-08-11）。
- 交付：[状态语义目录与枚举冲突矩阵](wealth-os-state-semantics.md)和 `scripts/verify_wealth_os_state_semantics.py`。
- 验证：7 个目标状态层分别具有转换、终态和恢复动作；78 个 Python 枚举、7 个 API Literal、96 个 ORM 状态字段、135 个 schema 投影字段和 27 个 Web status-bearing 文件无遗漏登记。
- 边界：未批量修改 enum/string、数据库或历史值；目标枚举仅作为后续 Task、ProgramRun、Connection 和业务聚合契约基线。

### CARD-03：P00-G01-T03 事实所有权与当前模型处置矩阵

- 状态：DONE（2026-08-11）。
- 交付：[事实所有权与当前模型处置矩阵](wealth-os-fact-ownership.md)和实现映射中的模型级摘要。
- 验证：12 个目标事实组具有唯一 owner；43 项映射覆盖 140 个当前 ORM 类，无遗漏或重复；Decision、Connection、AI、Task 和 ProgramRun 明确标记缺失。
- 边界：未创建表、未迁移或删除数据；Paper/券商/订单混合记录仅登记临时只读保管和分类迁移方向。
