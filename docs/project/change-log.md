# 当前变更记录

类型：动态历史
状态：维护中
最后核验：2026-08-12
权威范围：采用最终 WealthOS 产品基线后的重要已完成变化

本文只记录当前 WealthOS 阶段的已完成变化。此前 WealthQuant 与数据平台建设的完整记录见[历史变更记录](../archive/wealthquant/project-history/change-log.md)。未来计划写入[开发主计划](wealth-os-development-plan.md)，当前事实写入[当前状态](status.md)。

## 2026-08-12：完成 P01-G02-T06 Task/ProgramRun 高级运行详情

- 新建[Task/ProgramRun 高级运行详情读模型](wealth-os-task-advanced-detail-read-model.md)、`app/application/task_advanced_detail.py` 与 `app/schemas/task_advanced_detail.py`，独立投影 runner、domain ref、AutomationPlan、queue/attempt、配置/环境/fingerprint、幂等/correlation、checkpoint、输入计数、必需产物和 lock version。
- Task 新增 `VIEW_ADVANCED`：owner 隐式拥有，其他 actor 必须同时显式获得普通 `VIEW` 与高级权限；run owner、普通列表可见、编辑/转换权限均不能绕过，所有不可见情形使用同一 opaque not-found。
- AutomationPlan 使用 not configured/complete/missing/restricted 四态；未登记引用默认 missing，restricted 清空 ref。高级响应不输出 lease worker/token、敏感输入引用、checkpoint payload locator、内部错误正文、产物 URI 或日志正文；普通 T05 schema 继续不包含任何高级字段。
- 本卡无数据库、repository、API router、页面或 AutomationPlan 实体，不读取旧运行表、不恢复 Workflow 兼容面，也不实现取消/重试/确认命令。8 项定向测试及 T01..T06 联合 62 项测试通过；完整 API Ruff、367 个源文件严格 Mypy、pytest `1043 passed, 17 skipped` 绿色，能力清单增至 71 项规则/290 个文件，状态目录增至 139 个 schema 状态字段。统一 Docker 验证进一步通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，测试容器、network 与 volumes 已清理。下一任务为 `P01-G02-T07`。

## 2026-08-12：完成 P01-G02-T05 Task/ProgramRun 任务详情读模型

- 新建[Task/ProgramRun 任务详情读模型](wealth-os-task-detail-read-model.md)、`app/application/task_detail.py` 与 `app/schemas/task_detail.py`，以一个可见 Task 为根组合自然业务对象、等待原因、稳定时间线及其逐次 ProgramRun，不读取旧运行表或复制业务结论。
- 普通详情展示独立 Task/ProgramRun 状态、进度、attempt 次数、冻结输入、产物、finding、最新五条日志和最近失败；ProgramRun 成功不改变 Task 状态，同一 Task 的多次运行按更新时间与 run ID 稳定展示。
- Task 不存在、ID 不匹配和无 `VIEW` 权限返回相同 not-found；run owner 不能绕过 Task 根权限。证据解析必须显式给出 complete/missing/restricted，未登记默认 missing，受限输入/产物及 finding 引用均脱敏。
- 只有已有站内导航保留 target；Task command/确认/交接和 ProgramRun 取消/恢复仅输出无 target 摘要。普通响应不包含 runner、AutomationPlan、queue、lease、fingerprint、幂等、correlation、checkpoint 和内部编排字段，留待 T06 高级详情。
- 本卡无数据库、repository、API router 或 `/tasks` 页面，不恢复 Workflow 详情/导出/alias。9 项定向测试及 T01..T05 联合 54 项测试通过；完整 API Ruff、365 个源文件严格 Mypy、pytest `1035 passed, 17 skipped` 绿色，能力清单增至 70 项规则/289 个文件，状态目录增至 136 个 schema 状态字段。统一 Docker 验证进一步通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，测试容器、network 与 volumes 已清理。下一任务为 `P01-G02-T06`。

## 2026-08-12：完成 P01-G02-T04 Task/ProgramRun 统一列表读模型

- 新建[Task/ProgramRun 统一列表读模型](wealth-os-task-list-read-model.md)、`app/application/task_list.py` 与 `app/schemas/task_list.py`，直接消费目标 Task/ProgramRun，提供 pending、running、waiting human、blocked、failed、completed、cancelled 七类只读视图。
- 列表项以互斥的 `task_status/program_run_status` 保持状态层，completed/cancelled 也不合并来源状态；同一 Task 的多个 ProgramRun 按稳定 run ID 分别展示，不折叠或只保留最近一次。
- Task 必须显式允许 actor `VIEW`；ProgramRun 仅 owner 或可见关联 Task 可见，owner filter 只能继续收窄结果。actor 拥有 run 但无权查看关联 Task 时，不泄露 Task 标题、业务 ID 或 href；缺失/受限证据分别标记 `missing/restricted`。
- 列表按 `updated_at DESC, item_key ASC` 稳定排序，keyset cursor 绑定 actor、view 与 owner filter；损坏、跨 actor 或跨筛选游标失败关闭。ProgramRun 的取消/恢复只输出无 target 命令摘要，实际权限、幂等和并发仍由 T07 实现。
- 本切片无数据库、repository、API router 或 `/tasks` 页面，不读取旧 Workflow/Job/Data/Research 表，也未恢复任何旧兼容面。9 项定向测试覆盖七视图、多运行、权限、分页、范围隔离、证据降级、恢复摘要、空态/schema 负向路径和 Workflow 不可达。
- 完整 API Ruff、363 个源文件严格 Mypy、pytest `1026 passed, 17 skipped` 均通过；需求、288 文件能力清单、事实所有权、132 个 schema 状态字段和差异门禁同步绿色。统一 Docker 验证进一步通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，测试容器、network 与 volumes 已清理。下一任务为 `P01-G02-T05`。

## 2026-08-12：完成 P01-G02-T03 旧运行一次性迁移映射

- 按 `DEC-20260812-07` 不建设旧运行兼容层；新建[旧运行模型一次性迁移契约](wealth-os-run-migration-contract.md)与 `app/domain/run_migration.py`，固定 WorkflowRun→Task、JobRun→ProgramRun、DataRun→ProgramRun+领域引用、ResearchRun→关联 Job 的唯一 ProgramRun。
- 迁移计划显式携带 owner、runner、版本化输入、配置/环境 hash、幂等与 failure 证据；历史输入缺少版本/hash 时列入 `missing_evidence` 并失败关闭，不使用 payload/input hash 伪造快照。completed Workflow 与 rejected 业务结果保持分层，waiting human 必须有等待原因，timeout/quality blocked 保留细态而不扩展 ProgramRun 五态。
- 物理删除 `api/v1/workflows.py`、`services/workflows.py`、`schemas/workflow.py`、专属 API 测试和 FastAPI router/tag 装配；OpenAPI 清单与 Web 生成类型同步删除旧契约，不提供旧详情、导出、read model、redirect、alias 或双写。
- Workflow ORM 与既有 Alembic migration 只为逐环境一次性数据审计/迁移保留，完成逐行核验与恢复演练后必须删除。Job 当前仍被研究 Worker/Web 使用，待 ProgramRun 原子切换后删除；DataRun/ResearchRun 继续拥有领域结果，不因名称相近删除。
- 本地 SQLite 只读审计未发现 Workflow 表，`apps/api/wealth_quant.db` 的 JobRun/ResearchRun 均为 0 行；该证据不代表其它环境，本卡未写库、删表或删除历史数据。
- 8 项迁移契约测试覆盖 completed、failed、waiting human、cancelled、证据不完整、ResearchRun 去重、未知状态和旧产品面不存在。API 严格 Mypy 覆盖 361 个源文件，宿主完整 pytest `1017 passed, 17 skipped`；统一 Docker 验证进一步通过 API/SDK、Web 57 个文件/287 项测试和 Next.js production build，OpenAPI、状态/事实/能力/需求及全项目 policy 门禁通过，测试容器、network 与 volumes 已清理。下一任务为 `P01-G02-T04`。

## 2026-08-12：完成 P01-G02-T02 ProgramRun 领域契约

- 新建[ProgramRun 领域契约 ADR](wealth-os-program-run-domain-contract.md)与独立 `app/domain/program_run.py`：冻结 runner/domain run ref、版本化输入快照、configuration/environment hash、确定性 fingerprint、幂等身份、correlation ID 与 AutomationPlan 引用。
- 建立 `QUEUED / RUNNING / SUCCEEDED / FAILED / CANCELLED` 五态与独立 attempt 生命周期；queue、hashed lease/heartbeat、progress、连续日志、artifact/finding、hash 链 checkpoint 和 failure 均为不可变运行证据。
- retryable attempt 失败在预算内追加新 attempt；不可重试或停止重试进入 `FAILED`。终态不回拨，恢复创建具有新 idempotency key 和 `retry_of_run_id` 的新 ProgramRun。取消请求与实际终止分两步，并通过 expected lock version 解决取消/成功竞争。
- 成功前必须具备全部 required verified artifacts；ProgramRun 不拥有 Task 状态、业务批准/拒绝或领域结果，也不把 DataRun/ResearchRun 的质量、发布、评审等细状态并入五态。
- 新建禁止额外字段的 `app/schemas/program_run.py` 读契约和创建命令。15 项领域测试覆盖幂等复用/冲突、hashed lease、运行证据/checkpoint、自动重试、预算耗尽、取消竞争、产物门槛、终态恢复和 schema 负向路径；全量 Ruff、363 个源文件严格 Mypy、114 项相关回归、完整 API `1013 passed, 17 skipped` 与状态/事实/能力机器门禁通过。
- 本切片没有合并旧表，没有迁移、repository、API、Worker 双写、OpenAPI 或 `/tasks` 页面；JobRun、WorkflowRun、DataRun/TaskRun/Attempt 与 ResearchRun 继续作为 T03 的只读迁移输入。下一任务为 `P01-G02-T03`。

## 2026-08-12：完成 P01-G02-T01 Task 领域契约

- 新建[Task 领域契约 ADR](wealth-os-task-domain-contract.md)与独立 `app/domain/task.py`：冻结 trigger、业务对象稳定引用、owner/显式权限、priority、due/remind、唯一下一动作、Task 关系、连续时间线和结构化等待/恢复上下文。
- 建立 `OPEN / IN_REVIEW / WAITING_HUMAN / BLOCKED / COMPLETED / CANCELLED` 六态状态机；人工输入/外部交接与数据、业务、程序、权限阻断分开，等待/阻塞只能显式恢复到 `OPEN`，终态不可重开或修改。
- 新建禁止额外字段的 `app/schemas/task.py` 读契约和转换命令。Task 明确不拥有业务批准/拒绝结论，也不接受 `queued/running/succeeded/failed`、进度、日志或产物等 ProgramRun 事实。
- 13 项领域测试覆盖正常转换、等待、阻塞、确认、外部交接、恢复、取消权限、终态不可变、关系/提醒/schema 负向路径；定向 Ruff、严格 Mypy 和状态语义/事实所有权/需求/能力机器门禁通过。
- 本切片没有迁移、repository、API、双写、`/tasks` 页面或旧状态兼容字段；WorkflowRun、WorkflowTask、JobRun 与数据域 Task 仅保留为 T03 的历史映射输入。下一任务为 `P01-G02-T02`。

## 2026-08-12：完成 P01-G01-T07 最终导航可访问性与窄屏收口

- 当前侧栏改为直接消费最终 typed registry，按工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理、设置渲染十个一级入口；市场、证券、学习、系统不再作为平行一级身份。
- 已上线入口使用 canonical href 和 `aria-current`；planned 的量化分析/任务管理保持可键盘聚焦、可读取禁用原因且无 href。有效市场/证券能力归入投资研究二级入口，当前量化旧工作区只用于上下文归属，不冒充 `/quant` 页面。
- 面包屑根页不再重复，BreadcrumbLink 增加可见焦点；Sidebar Trigger 声明展开关系，移动 Sheet 通过 Escape 或导航关闭后归还焦点，全局 AI 抽屉同样完成焦点归还契约。
- 按既有产品决策删除不再进入最终架构的 `/learning` 聚合页，不提供 redirect、alias、compat page 或 fallback；`/quant`、`/tasks`、`/learning` 均以原路径返回 404。
- 12 项 registry 与 18 项壳层定向测试、Web 57 个文件/287 项测试、lint、typecheck、production build、URL/能力/遗留执行清单和项目 policy 通过。Chrome `1440×900`、`390×844` 验证 2px 键盘焦点环、选中态、面包屑、Sheet/AI 焦点归还、零横向溢出及控制台零 warn/error。P01-G01 至此 DONE，下一任务为 `P01-G02-T01`。

## 2026-08-12：完成 P01-G01-T06 连接与全局 AI 入口收敛

- 新增 `/settings/connections` 工作区，将外部数据源、知识连接、AI/工具连接统一放入设置入口；现有 Source 配置仍由数据管理拥有，未来 Connection 契约负责授权、范围、健康与诊断，不复制事实。
- 在所有认证页面的全局操作栏新增 AI 按钮与右侧抽屉。当前抽屉只展示页面范围、未发送数据的隐私提示和后续接入边界，不提供输入、Gateway、引用或候选写入。
- 删除 `/brokers` 兼容 redirect 和无效 settings alias；设置概览/API 不再读取或展示旧 broker 连接、实盘开关或安全门。离线账单、数据 Source、外部事实和合法历史记录继续保留。
- URL、能力、页面状态、遗留执行快照与导航文档同步收敛；`/brokers`、`/settings/brokers`、`/settings/identity` 和 `/settings/accounts` 直接 404。
- Web 57 个文件/277 项测试、lint、typecheck 和 production build 通过；设置 API 与 OpenAPI 类型契约 43 项定向测试、Ruff/Mypy、全项目 policy 和 diff 检查通过。Chrome 以桌面和 `390×844` 验证连接页、AI 抽屉、焦点归还、无横向溢出、四个旧路径 404 与控制台无 warn/error。

## 2026-08-12：完成 P01-G01-T05 投资决策与复盘拆分

- 按 `DEC-20260812-05/06` 以未来架构用途判断保留范围：新增 `/decisions` canonical 页面和独立“投资决策”一级入口，“复盘”保持 `/reviews` 独立入口；当前决策页复用已发生外部事实的只读投影，并保留未来 Decision 会使用的再平衡建议与风险入口。
- 物理删除 `/orders`、`/performance`、订单计划与模拟执行面板、Web 订单 mutation client 及不再使用的类型；清除内部 `/trading/plans`、`/trading/execution`、`/trading/records` 深链和 `portfolio` alias。旧 URL、无效 trading/review workspace 不 redirect、不 fallback，直接 404。
- Dashboard、研究信号、组合、风险、设置和复盘中仍有效的业务动作全部迁到 `/decisions`；外部事实保持只读，未恢复券商连接、自动执行或订单写入，也未删除 Order/Trade 数据库事实、后端历史读取和审计记录。
- URL 门禁现覆盖 40 个页面、41 个主导航路径、22 个 workspace/alias、22 个深链根路径；能力清单覆盖 288 个文件，执行边界收敛为 55 个已归类 surface。Web 56 个文件/276 项测试、lint、typecheck、production build、API 工作台定向测试、项目机器门禁和 Chrome 桌面/窄屏/404 验收通过；图形化检查发现并修复了空成交表头在窄屏逐字压缩的问题。

## 2026-08-12：完成 P01-G01-T04 旧 Workflow 前端退役

- 按用户澄清后的 `DEC-20260812-05`，以“最终新架构未来是否继续使用”为保留标准：从侧栏和每日操作删除“工作流”，物理删除旧 `/workflows` route、WorkflowCenter、首页 WorkflowRun 聚合、Web API client/type 和专属测试；学习页旧发起链接改到复盘改进行动，不生成尚未上线的 `/tasks` 死链。
- 工作台继续保留未来会使用的业务决策流程与服务端优先处理队列；这些待办直接进入数据、风险、组合、研究和复盘等事实 owner。`/workflows` 不提供 redirect、alias、compat page 或 fallback，直接返回 404。
- WorkflowRun 数据库事实、服务端模型/API/服务和审计记录未随 UI 删除；它们仅作为 P01-G02 Task/ProgramRun 映射与合法历史迁移输入暂留，后续依据最终引用和数据审计处置。
- API 工作台 9 项定向测试与 Web 56 个文件/275 项测试通过；Web lint、顺序执行的 typecheck、production build、全项目 policy 和 diff 检查均为绿色。URL 门禁确认 41 个页面、43 个主导航路径和 23 个深链根路径，production build 路由表不含 `/workflows`。
- Chrome 在真实 development 环境以桌面 `1440×900` 和窄屏 `390×844` 验证工作台无“工作流”文案、链接或横向溢出，移动侧栏同样无旧入口，业务恢复链接可用；直接访问 `/workflows` 保持原 URL 并显示 404，控制台无 warn/error。

## 2026-08-12：完成 P01-G01-T03 `/home` 壳层与旧工作台路径退役

- 按用户新增的 `DEC-20260812-04` 取消旧路径兼容方案：新建 `/home` 并复用现有可信 dashboard projection，物理删除 `/dashboard` 页面，不提供 redirect、alias、compat page 或 fallback。
- 最终 registry 只解析 canonical path；`home` 改为 `existing`，Task 空态返回 `/home`。当前壳层工作台项、品牌、认证默认落点、注册完成和业务返回链接全部切到 `/home`；服务端投影中的工作台锚点同步改为 `/home#investment-workflow`。
- 页面状态 fixture、URL 迁移清单、实现映射、任务卡和开发计划同步更新；`/dashboard` 源码删除可由 Git 恢复，本切片未修改数据库、业务事实或外部状态。其它过渡 route 不在本卡批量删除，将在 canonical 替代能力完成的对应切片直接退役。
- API dashboard 9 项定向测试通过；Web 57 个文件/279 项测试、lint、typecheck、production build 与全项目 policy 通过，URL 门禁为 42 个页面/44 个导航路径/24 个深链根路径。Chrome 验证注册后与直接刷新均落在 `/home`，桌面 `1440×900` 和窄屏 `390×844` 非空且无控制台 warn/error，重试、移动侧栏和键盘焦点可用，`/dashboard` 保持原 URL 并返回 404；隔离 QA 数据库缺少新版 Data Platform 表，因此真实浏览器验证的是显式失败/恢复态，READY 态由 dashboard 组件测试覆盖。

## 2026-08-12：完成 P01-G01-T02 导航页面与响应式契约

- 十个最终入口逐项补齐统一登录可见性、API 资源/动作授权、服务端徽标投影或 `none`、空态动作及目标可用性、桌面/窄屏内容顺序、高风险限制和计划项禁用原因；前端角色或列表长度不成为权限/徽标事实来源。
- 空态、桌面 `desktop-workspace`、窄屏 `narrow-review` 与页面状态清单逐项一致；计划入口和五个尚未创建的空态 route 保持 disabled。AI 继续是没有 href 的 `global-action/overlay`，其上下文选择器同样为计划状态。
- 定向测试从 7 项扩展到 11 项并直接对照冻结 JSON；URL 清单现覆盖 42 个页面、48 个主导航路径、24 个 workspace/alias、27 个深链根路径。执行边界继续为 65 个已归类 surface；Web 57 个文件/279 项测试、lint、typecheck、production build 与全项目 policy 通过，没有新增 page、Link、API client、写动作或外部装配。
- 本切片未修改生产 UI、route、数据库或外部状态，因此不执行/伪造 Chrome 图形化验收。下一任务为 `P01-G01-T03`。

## 2026-08-12：完成 P01-G01-T01 最终导航注册表

- 在 `main-navigation.ts` 建立唯一 typed 最终 IA：工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理和设置；AI 单独登记为没有页面 href 的全局 action。
- 注册表逐项固定 canonical href、页面类型、路径、feature flag、`existing/planned`、窄屏行为、徽标来源和旧 alias。解析器按最长路径处理研究/量化与组合/风险/决策的旧混合 workspace；工作流、学习和券商不进入最终一级项。
- 新增 7 项契约测试并同步 URL 迁移清单。URL 校验覆盖 42 个页面、43 个主导航路径、24 个 workspace/alias、27 个深链根路径；页面状态清单、Web lint/typecheck 与 57 个文件/275 项测试通过。
- 本切片未切换当前壳层、未创建四个 `planned` route、未实现 AI UI，也没有数据库或外部状态变化；因此没有生产 UI 变化，不伪造 Chrome 图形化验收。下一任务为 `P01-G01-T02`。

## 2026-08-12：完成 P00 review 与物理删除收尾

- 完成 `P00-G02-T07`：精确删除 PaperBroker、IBKR/QMT/PTrade HTTP/快照 connector、broker 凭证/准入/安全门、FX 自动提交、Worker/beat、专属 Web UI/client 和测试，并移除订单服务的外部 adapter 注入端口。
- 订单批准契约收窄为唯一 `simulated/sandbox`；OpenAPI 清单与 TypeScript 生成类型已同步。IBKR Flex、Futu 离线解析、broker statement、手工外部事实、对账、成交/费用/公司行动保持受保护。
- 未执行 schema、secret、备份或 Docker volume 删除。当前 SQLite 只读审计相关表为零行；另一个已停止旧项目的数据卷仍保持隔离，不纳入源码删除授权。
- `./scripts/wealth-os-ci policy` 与 Docker `./scripts/wealth-os-ci full` 通过；API Ruff/Mypy/pytest 100%，Web 56 个测试文件/268 项测试、lint、typecheck 和 Next.js production build 通过，测试容器/网络/volume 已清理。P00 四个目标组全部 COMPLETE，下一任务为 `P01-G01-T01`。

## 2026-08-12：确认 P00 三项个人决策

- 用户确认“学习”并入任务、复盘和 Obsidian 连接，不保留一级导航或只读聚合页。
- 用户确认 PaperBroker 直接退役，不再作为模拟分析执行 adapter 保留；模拟分析应使用无订单副作用的确定性计算或 fixture。
- 用户确认真实券商 connector 无需迁移历史数据并批准直接物理删除。开发计划新增 `DEC-20260812-03` 与 `P00-G02-T07`/CARD-26，精确删除任务提前到 P01 之前。
- 此决策保留 IBKR Flex/Futu 离线文件解析、broker statement 导入、手工外部事实、对账及合法历史事实。概括性 connector 删除授权不自动扩大到任意表、secret 或 Docker volume；若精确范围触及这些对象，零行/无引用和 T05 备份恢复门禁必须通过，否则停止数据删除。

## 2026-08-12：完成 P00-G04-T05 PostgreSQL 备份恢复基线

- 将 PostgreSQL 备份从可覆盖的 gzip plain SQL 改为 custom dump 与严格 v1 manifest；exclusive create、`0600`、SHA-256、TOC fingerprint、PostgreSQL/Alembic/表数量元数据及外部显式删除的 retention class 均已固定。
- 恢复默认只创建不存在的新隔离数据库，要求 `CONFIRM_RESTORE=restore:<target>`；在写库前阻断损坏备份、TOC 漂移、源库误用、受保护/已有目标和 PostgreSQL major 不兼容。脚本不 drop 已有库，部分失败只清理本次新建目标，成功后核验表数/revision 并写不可覆盖 receipt。
- 新增快速 fake Docker 负向测试和真实 Compose 演练。真实演练把空库升级到 `20260809_0116`，写入 3 行合成数据，备份约 885 KB，并从同一备份连续恢复两个目标；两次恢复的 migration revision、用户表数、合成行数与内容 hash 均一致，成功/失败后容器、网络和 volume 已清理。
- `wealth-os-ci` 新增 `backup` 模式；快速恢复测试进入每次变更的 policy，周度/手工 `backup-rehearsal` 在 linux/amd64 执行完整演练并由 extended summary fail-closed 汇总。
- PostgreSQL dump 明确不包含对象存储、配置/secret、Redis、cluster role/grant 或对应 Git 镜像；T05 未连接 production、未覆盖现有数据库、未删除备份，也未执行 P01 领域迁移。P00-G04 与 P00 阶段至此完成，下一任务为 `P01-G01-T01`。

## 2026-08-12：完成 P00-G04-T04 最小 CI 与耗时基线

- 新增[最小 CI 与耗时基线](wealth-os-ci-baseline.md)及机器 policy，把旧单一 Docker job 拆为 policy、amd64 API/SDK、amd64 Web 三个 required job，以及周度/手工 arm64 full 与外部 S3 扩展；两个 summary 都拒绝 failure/cancelled/skipped，workflow 不含 `continue-on-error`。
- 新增统一 `scripts/wealth-os-ci` 和校验器：16 项项目契约、CLI/Compose、Ruff/Mypy/pytest、Web/build/audit 共享精确入口；pytest JUnit 只允许外部 S3 与 arm64 Qlib 两个条件 skip，未知/缺失/原因漂移都失败。负向 fixture 证明未知 advisory、到期登记和未知 skip 返回非零。
- T03 的 14 项 npm 告警在实时库复核时一度变为 41 项；非破坏性 `npm audit fix` 更新 27 个传递包并将当前 JSON 收敛为 9 个 vulnerability package/10 个根 advisory。剩余 breaking 风险按 package/source/严重度 fail-closed，复审截止 `2026-09-15`，未执行 `--force` 或跨 major 升级。
- Next.js 从 `15.5.18` 更新到 `15.5.23`；Web 容器与 CI 固定 Node 22/npm 11.12.1；test JWT 值补足 32 字符。uv/npm lockfile 缓存、cold/warm 预算和 job timeout 已冻结。
- 最终 linux/arm64 `./scripts/wealth-os-ci full` 在 `465.82s` 返回 0：API/SDK 1,070 collected（1,068 passed/2 精确登记 skip）、Mypy 387 文件、Web 58 文件/319 测试、Next.js build 和资源清理通过；policy `4.67s`，宿主 Web 约 `28s`。成功和配置缺失失败路径后测试容器、卷、网络均为 0。
- Docker Desktop 的 linux/amd64 仿真两次因 Docker Hub 基础镜像 metadata `DeadlineExceeded` 未完成，未宣称本地 Qlib amd64 通过；原生 amd64 required job 必须安装 `qlib-native` 并实际执行。外部 S3 扩展缺任一受保护 secret 会失败而非 skip。数据库备份恢复仍留给 P00-G04-T05。

## 2026-08-12：完成 P00-G04-T03 全栈运行验证基线

- 新增[全栈运行验证基线](wealth-os-full-stack-validation-baseline.md)，记录 Docker Desktop linux/arm64、宿主工具链、逐命令耗时、通过/跳过/失败计数、宿主/容器差异、清理结果和可复现命令。
- API test stage 改为复制经 `.dockerignore` 过滤的完整仓库上下文，使依赖 `scripts/`、项目清单、Web 契约与 infra 的 API 测试可在容器收集；production stage、依赖声明和 lockfile 未变。
- PostgreSQL 实库门禁区分 `0111` 历史 schema 与当前 ORM 字段，并让当前并发测试运行在 head；Workflow `0116` 在 PostgreSQL 升降级时显式固定 `public` search path，定向 head→`0115`→head 回归 2/2 通过。
- Web 缓存日期测试改为复用产品 formatter，不再把 Asia/Shanghai 显示值写死到 UTC 容器；没有修改生产 UI，因此未伪造 Chrome 图形化验收。
- 最终 `./scripts/wealth-os test verify` 完整返回 0，总耗时 `532.49s`：16 项项目门禁、API/SDK 1,070 collected（1,068 passed/2 skipped）、Mypy 387 文件、Web 58 文件/319 测试、Next.js build、测试资源清理、CLI 和四环境 Compose 全部通过；宿主 Web lint/typecheck/test/build 分别耗时 `3.46s/1.28s/12.47s/13.63s`。
- 外部 S3 与 arm64 Qlib 两个显式 skip、npm audit 14 个告警、test JWT secret warning 和 npm 平台差异已交接 `P00-G04-T04`，未静默忽略或越界自动升级。

## 2026-08-11：完成 P00-G04-T02 API 工程绿色基线恢复

- 新增[API 工程绿色基线](wealth-os-api-engineering-baseline.md)，把初始 Ruff 1 项、Mypy 38 文件/69 项和 pytest 缺 PyArrow 从表象拆成代码、命令口径和本地环境三类根因。
- 发现 `apps/api/.venv` 已是 Python `3.12.11` 且 PyArrow `25.0.0` 在 lockfile 与 site-packages 中存在；真正问题是仓库搬迁后 24 个 console script 的 shebang 仍跳向旧 `wealth-quant` 路径。按冻结 lockfile 重装 156 个包后旧入口清零，没有更改 `pyproject.toml`、`uv.lock` 或依赖版本。
- 修复数据基础设施 import 排序；在 Prometheus `metrics_payload()` 边界显式固定 `bytes` 返回，关闭唯一真实 Mypy `no-any-return`，不新增 ignore 或放宽 strict 配置。
- 将三组数据切换/架构测试和 API test Docker target 的历史清单路径改向 archive 唯一文件，未在 current docs 恢复重复副本；Workflow API 测试改验稳定 run number 格式，不再硬编码 2026-08-09，也未改变生产编号逻辑。
- API 与数据 SDK 全量 Ruff 通过，Mypy 387 个源码文件无问题，pytest `1,053 passed, 17 skipped in 196.37s`；17 个条件 skip 保留给 T04 的 CI 平台矩阵登记。Web、Docker build 与 Compose 全链路仍由 T03 统一验证。

## 2026-08-11：完成 P00-G04-T01 工程基线快照与 CLI 契约

- 新增[工程基线快照](wealth-os-engineering-baseline.md)及机器清单，在不清理或暂存既有工作树的前提下记录 `codex/scaffold-wealth-os`、HEAD，以及 T01 开始前 58 个修改和 104 个未跟踪条目；全部 162 个路径具有稳定排序、归属、计数和 SHA-256。
- 明确 Git/宿主版本属于时间点证据，校验器不会要求未来 dirty worktree 与旧快照相等；依赖/容器/CLI 的 11 个声明文件 hash 属于持续契约，合理升级时必须显式刷新。
- 记录 Python `>=3.12` 与 `python:3.12-slim`、Web `node:22-slim`、根 `npm@11.12.1`，并冻结 API/SDK/Web 直接依赖解算；宿主 Python `3.9.6` 不满足声明、npm `11.16.0` 不完全匹配的事实已交接给 T02。
- 确认 `scripts/wealth-os` 为四环境、15 命令的唯一主入口；`scripts/wealth-quant` 仅输出弃用提示、保留旧 Compose project prefix 并转发参数。新增校验器已置于统一 verify 第一项；新增代码 Ruff/Mypy、8 项隔离测试、16 个机器校验、CLI/Compose shell 测试和 `git diff --check` 通过。
- 诊断性交接复现 API Ruff 1 个 `I001`、当前不完整 uv 环境下 Mypy 38 文件/69 错误，以及普通 pytest 在全局 conftest 缺 `pyarrow` 时中断；这些不被冒充为本切片回归，也不在 T01 中越界修复。
- 本切片不修复 API 环境/代码阻断、不宣称全量绿色，也未启动服务、部署或更改数据；T02..T05 继续恢复测试基线、记录全量运行、建立 CI 集合和备份恢复点。

## 2026-08-11：完成 P00-G03-T06 核心页面代表性状态清单

- 新增[核心页面代表性状态清单](wealth-os-page-state-catalog.md)，把最终十个一级入口和全局 AI 抽屉冻结为 11 个表面、77 个正式页面状态；计划 `/home`、`/quant`、`/decisions`、`/tasks` 明确不冒充当前已上线能力。
- 每个表面统一覆盖加载、空、正常、等待人工、阻断、失败和恢复，并具有中文标题、稳定主动作、T01..T05 证据和可验证结果；工作台优先回答现在先看什么、下一步做什么和从哪里恢复。
- 桌面 `1440×900` 承担完整工作流，窄屏 `390×844` 优先摘要、提醒和低风险确认；两端保留相同事实与关键证据，只调整顺序、密度和动作位置，表格降级为摘要列表与可访问详情。
- 冻结 shadcn/ui 组件 allowlist、七类状态 pattern、44px 触控目标、键盘/焦点/非颜色状态等可访问性要求，并禁止前端权威计算、状态越权、AI 候选自动落事实和 Decision 创建 broker 订单。
- 五条跨模块旅程覆盖空系统到可信组合、研究连接降级、量化失败恢复/比较、风险到人工决策/复盘和平台诊断恢复；新增校验器并接入统一 verify，14 项 Vitest、Web typecheck、ESLint 和 Python 静态检查通过。本切片未修改生产 UI，因此没有伪造浏览器验收结果。

## 2026-08-11：完成 P00-G03-T05 决策与复盘代表性样本

- 新增[决策与复盘代表性样本](wealth-os-decision-review-fixture.md)，以完全合成事实冻结组合/风险快照、建议逐项处置、人工 Decision、外部手工执行、只读事实导入、人工对账、重算和当时可知复盘。
- 两份建议的四个建议项覆盖接受、推迟和拒绝；一份 Decision 在人工检查证据、冲突和未知项后批准，另一份明确拒绝且没有 DecisionItem、行动清单或执行记录。
- 批准 Decision 仅导出屏幕/CSV 手工清单，不生成订单或 broker 请求；一条外部事实经用户匹配后追加交易事实，另一条模糊事实保持 `WAITING_HUMAN/not_applied` 并阻断在对账前。
- 主路径由用户解决价格/费用差异后才触发组合、绩效和风险重算；Review 按原决策时间冻结当时可知快照，记录有效做法、费用估计错误和开放改进 Task，不改写原 Decision。
- 新增决策复盘 fixture 校验器并接入统一 verify；14 项定向测试覆盖稳定 hash、语义篡改、风险、等待/拒绝、人工状态、零外部写、对账差值、重算、复盘与状态分层。本切片未新增生产模型、API、迁移、Worker、外部连接或页面。

## 2026-08-11：完成 P00-G03-T04 量化项目代表性样本

- 新增[量化项目代表性样本](wealth-os-quant-project-fixture.md)，以完全合成数据冻结量化项目、PIT 数据快照、禁网执行环境、两个候选策略版本、五个运行、六个 attempt、三份结果和四条比较关系。
- 生命周期精确覆盖三成功、一不可重试输入失败和一取消；失败保留分类、可重试性、诊断制品和恢复动作，取消保留请求时间、原因和未提交结果证据。
- Worker 心跳丢失运行在 attempt 2 复用相同 input fingerprint 后成功，并与基线产生相同 result hash；challenger 比较只允许策略版本、代码 hash 和 lookback 不同，其余快照、环境、区间、universe、基准、费用、滑点、日历和 seed 必须一致。
- 结果统一收益、风险、基准、换手、费用和交易数指标；失败/取消因没有完整结果禁止比较，收益较高也不得自动排名、采用策略、写入投资决定或创建订单。
- 新增量化 fixture 校验器并接入统一 verify；12 项定向测试覆盖稳定 hash、语义篡改、快照/环境、策略版本、失败/取消/恢复、确定性复现、比较差值和人工决策边界。本切片未新增生产模型、API、迁移、Worker、真实行情连接或页面。

## 2026-08-11：完成 P00-G03-T03 研究项目代表性样本

- 新增[研究项目代表性样本](wealth-os-research-project-fixture.md)，以合成证券为主对象，冻结项目问题、范围、时间点、外部材料、证据、假设、结论和活动关系。
- 两个 Zotero 引用只保存条目/附件 key、书目元数据、URI、页码、hash 和健康状态；两个 Obsidian 链接只保存合成 vault 引用、相对路径、URI、heading、block ID、hash 和健康状态，不托管外部正文或绝对路径。
- 五条证据精确覆盖三条支持和两条反对并保留强度、可信度、双时间和来源定位；三个连续假设版本证明反方证据驱动前提收窄，当前版本具有验证标准、反证条件和人工批准记录。
- 结论同时追溯全部正反证据、四个材料引用和当前假设版本，保留人工确认、适用范围及失效条件；一个 stale Obsidian 链接仍保留研究关系，结论明确不自动创建投资决定或组合事实。
- 新增研究 fixture 校验器并接入统一 verify；9 项定向测试覆盖 hash/语义漂移、外部边界、证据方向、假设变化、当时可知时间、连接降级、人工结论和只读重复验证。本切片未新增生产模型、API、迁移或真实连接。

## 2026-08-11：完成 P00-G03-T02 导入失败与恢复样本

- 新增[导入失败与恢复样本](wealth-os-import-failure-fixtures.md)，复用 T01 冻结的八个异常源，并以稳定场景 ID 记录表头、逐行引用、业务语义、外部证据和守恒预检期望。
- 明确失败关闭语义：缺列在批次创建前拒绝；其它 blocking finding 令整批进入 `blocked`；部分失败的两条可解析行只可审查，一条失败行被拒绝，任何行都不得部分物化。
- 新增八份修复 CSV 和两日 HKD/CNY 冻结汇率证据；失败批次不可原地修改，修复必须使用新幂等键和新源文件 hash 重导，通过后也只进入 `review` 并等待人工显式应用。
- 新增机器场景清单、内外部 SHA-256 清单和校验器并接入统一 verify；11 项 T02 定向测试与 14 项 T01 回归证明失败 finding/行号稳定、八组恢复无 blocking、hash 漂移失败且重复校验只读。
- 本切片未新增生产 route、数据库迁移、外部连接或真实数据；完整用户界面和幂等写入/回滚旅程仍属于 P02-G02。

## 2026-08-11：完成 P00-G03-T01 可信组合代表性样本

- 新增[可信组合代表性样本](wealth-os-representative-portfolio-fixture.md)及完全合成、无个人信息、`CC0-1.0` 的 fixture：3 个账户覆盖 CNY/HKD/USD，6 个证券身份覆盖股票、ETF、基金和手工资产，并包含 9 个有来源成本批次。
- 三份现有历史账单 CSV 覆盖完整日终现金/持仓、买卖、入金/出金、佣金、税、其它费用和一次公司行动；标准化预期固定计数、关键字段、金额/数量守恒和期末 `475875.4000 CNY` 合成估值。
- 按任务卡附带缺列、重复行、未知证券、错误时区、缺失汇率、现金/数量不守恒和部分失败 8 个异常变体；当时把完整失败导入与恢复旅程交由 T02，现已由上方 T02 记录闭合。
- 新增 fixture 校验器并接入统一 verify；14 项测试证明三份账单可由现有 parser 无阻断读取，异常按稳定 finding code 失败关闭，hash 漂移会失败且重复校验不改写文件。
- `initial-portfolio.json` 明确登记当前 parser 不处理的多账户原子 onboarding、documented opening lot 和手工外部事实目标契约到 P02-G02；本切片未修改生产 route、数据库或真实数据。
- 十个项目清单/架构校验器、Ruff、Mypy、14 项 `--noconftest` 定向测试、CLI 测试和 `git diff --check` 通过；当时普通 pytest 的 `pyarrow` 环境阻断现已由 CARD-06/P00-G04-T02 关闭。

## 2026-08-11：完成 P00-G02-T06 遗留执行与数据最终处置

- 新增[最终处置清单](wealth-os-legacy-execution-disposition.md)和机器可读 JSON，将 LEG-DATA-001..007 的 26 张表逐表归为 `KEEP` 9、`ISOLATE` 1、`MIGRATE` 14、`DELETE_CANDIDATE` 2，并为 28 个源码路径逐项分类，覆盖 13 条状态规则、ORM 外键、写/读入口、6 类保留策略、备份和回滚。
- 新增最终处置校验器并接入统一 verify；新增 SQLite `mode=ro` 审计器和脱敏 fixture 测试，只汇总表计数、危险状态及 credential key version，不输出 secret 或原始 payload。
- 只读现场核验确认当前 Compose 无容器，本地 SQLite 26 张跟踪表中存在 18 张且共 0 行；发现另一已停止旧项目的 PostgreSQL 数据卷后保持隔离，未启动、读取或修改。
- 本切片未删除 connector、表、列、行、迁移、密文、备份或历史文件；删除候选只有在核对、恢复演练、保留检查、观察期和用户对精确对象的单独批准后才可销毁。

## 2026-08-11：完成 P00-G02-T05 关闭真实外部写入口

- 移除 brokers router、真实 FX submit/confirm、再平衡转单 API，订单批准与撤销只允许 simulated/sandbox；同步 OpenAPI 清单与 TypeScript 类型。
- 清空 broker Celery registry/beat，移除 Compose Worker/Scheduler、IBKR Docker target、CLI 健康检查和四环境 broker 配置；旧 connector/service 源码与历史表保留待 T06。
- 生产 Web 只装配组合、持仓、建议、风险、历史和内部账户工作区；移除订单计划/执行、券商凭证/准入、真实 FX 提交/确认与转单动作。
- 执行边界当前 95 个 surface 均已归类；CLI/Compose、API 定向测试、Web 305 项测试和 Next build 通过。Docker daemon 不可用，目标环境运行态与数据状态留待 T06 只读核验。

## 2026-08-11：完成 P00-G02-T04 外部执行架构门禁

- 新增 `scripts/verify_wealth_os_execution_boundaries.py` 与[执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)，按生产 route 装配、API mutation、外部 HTTP 写、adapter 定义/调用/默认选择、Celery registry、Compose service/profile、公开配置、Web mutation/navigation 和 broker SDK import 共 12 类扫描。
- 将当前 138 个 surface 精确归为 `LEGACY_FROZEN`、离线事实、模拟、只读或内部决策；冻结遗留项允许在 T05 中减少但禁止新增或重新启用，合法项消失时要求先更新迁移设计，错误信息为中文。
- 新增 17 项架构测试，对 12 类未登记 surface 分别做内存受控注入，并直接验证 route decorator、`request(method=...)`、`.post(...)`、Celery task name、Compose profile 和 Web mutation 的语义识别；扩展测试补获 `ibkr_agent.py` 两处原有直接 POST 并纳入冻结清单。
- 门禁已接入 `./scripts/wealth-os test verify`；T03 来源快照同步刷新为 51 个 API 生产文件、17 个 Web 生产文件、11 个运行配置文件、56 个测试/fixture/allowlist 和 19 个迁移文件，共 154 个。本切片未关闭现有 UI/API/Worker/Scheduler/Compose/config，BND-004 仍由 T05/T06 继续处置。
- 新门禁、既有架构边界和数据切换边界联合回归 50 项通过；八个校验器、CLI、四环境 Compose config、Ruff 和 `git diff --check` 通过。统一 verify 在沙箱内外均通过全部前置门禁，随后因 Docker daemon 未运行停在 test image build，容器内 API/Web 全量回归未执行。

## 2026-08-11：完成 P00-G02-T03 遗留外部执行调用图

- 新增[遗留外部执行路径与数据处置清单](wealth-os-legacy-execution-inventory.md)，用 25 条调用路径逐项登记入口、调用方、外部副作用、内部数据表、调度/配置、测试、生产可达性和“保留/迁移/隔离/删除候选”。
- 证明完整 IBKR FX 写链条件可达：基础 Compose 默认启动 broker Worker/Scheduler，15 秒任务可消费 active FX submission，并通过 connector 向 IBKR Client Portal 发订单/确认 POST；Worker 处理既有记录时不复核 live 开关。
- 区分三类不同事实：股票 `BrokerAdapter` 默认只装配内存 paper，QMT/PTrade 只是 unavailable 只读快照壳；IBKR Flex/Futu OpenD 是合法离线文件解析；历史成交、账单、公司行动和对账事实须迁移保留，不能随执行能力删除。
- 新增 `scripts/verify_wealth_os_legacy_execution_inventory.py` 并接入统一 verify；T03 完成时以 5 组聚合快照覆盖 51 个 API 生产文件、17 个 Web 生产文件、11 个运行配置文件、54 个测试/fixture 和 19 个迁移文件，T04 纳入新架构测试与 allowlist 后刷新为 56 个、总计 154 个。本切片未删除代码、修改数据库、关闭入口或调用券商；当前工作区未发现已配置 endpoint/token，Docker daemon 不可用，运行容器与 active submission 留待 T05 前只读核验。
- 新校验器 Ruff/format、七个文档/代码清单校验、CLI 测试、四环境 Compose 配置测试和 `git diff --check` 均通过；统一 `./scripts/wealth-os test verify` 在沙箱内外均通过全部前置校验，随后因 Docker daemon 未运行而停在 test image build，未执行容器内 API/Web 全量回归。

## 2026-08-11：完成 P00-G02-T02 产品边界口径修正

- 数据平台永久排除券商写接口和自动下单，将 production Release 限定为人工投资决策、组合/风险确定性计算和已发生外部事实核验的数据质量准入，并把“交易阻断”改为“生产级数据准入阻断”。
- 部署手册把策略健康 `blocked` 解释为暂停研究采用和人工决策输入资格；历史 live admission 只保留为待 T03 审计的迁移数据，不再表述为产品交易准入。
- IBKR/Futu 手册明确“设置 → 交易接入”是当前遗留页面、最终迁往数据导入或组合外部事实入口；`historical_import/paper/live` 仅为离线文件来源证据，不能选择 connector、凭证、路由、调度或订单模式。
- 刷新[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)的 13 份来源快照；BND-001..003、005..007 已解决，BND-004 继续由 T03..T06 处理。本切片未修改业务代码、Compose、路由或数据库。

## 2026-08-11：完成 P00-G02-T01 产品边界逐份审计

- 新增[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)，逐份通读产品边界、平台总览、功能架构、系统架构、领域模型和 `docs/operations/` 全部 8 份 Markdown，共覆盖 13 份、1,634 行。
- 按“直接冲突、歧义术语、历史运行暴露、历史证据、外部手工例外、现有门禁”区分上下文，记录 10 项冲突/控制；确认模拟研究、外部手工导出、只读历史事实导入、人工确认和对账仍属于合法产品边界。
- 审计发现 `data-platform.md` 的条件式真实交易口径与永久非目标直接冲突，另有 5 项歧义口径，因此纠正旧检查点：T01 标记完成，`P00-G02-T02` 重新打开并成为下一任务；本切片未越界修改被审计文档或运行代码。
- 新增 `scripts/verify_wealth_os_product_boundaries.py` 并接入 `./scripts/wealth-os test verify`，校验 13 份来源的精确集合、SHA-256、行数、结论、冲突双向关联、分类、状态和后续稳定任务。

## 2026-08-11：完成 P00-G01-T05 URL 迁移与兼容清单

- 新增[URL 迁移与兼容清单](wealth-os-url-migration-inventory.md)，为当前 42 个 App Router 页面逐项登记当前行为、目标 URL、可用性、页面类型、事实模块、兼容/退役策略、观察期、测试和删除/实现任务。
- 明确 `/dashboard -> /home`、`/workflows -> /tasks`，并把研究/量化、组合/风险/决策/复盘、设置/连接/账户和历史 broker/order/execution workspace 按事实 owner 分流；`PLANNED` 目标不冒充当前已上线页面。
- 覆盖 `main-navigation.ts` 的 39 个路径、workflow definitions 的 28 个 workspace/alias、生产代码的 23 个深链根路径、52 个路由消费者和 60 个内部字面量生产文件；定义 query、hash、动态 ID、登录 `next`、未知 workspace 和退役入口的恢复规则。
- 新增 `scripts/verify_wealth_os_url_migration.py` 并接入 `./scripts/wealth-os test verify`；本切片未移动 route、修改导航、新增 redirect 或重新开放历史外部写能力。

## 2026-08-11：完成 P00-G01-T04 状态语义与枚举冲突矩阵

- 新增[状态语义目录与枚举冲突矩阵](wealth-os-state-semantics.md)，分别定义对象治理、Task、ProgramRun、业务、确认、连接和数据质量 7 个目标状态层的允许转换、终态、恢复动作、owner 和迁移风险。
- 登记当前 78 个 Python `Enum/StrEnum`、7 个 Pydantic `Literal` 状态、96 个 ORM `status/*_status` 字段、135 个 schema 投影字段和 27 个 Web status-bearing 类型/API 文件；明确 51 个分类枚举不是状态。
- 新增 `scripts/verify_wealth_os_state_semantics.py` 并接入 `./scripts/wealth-os test verify`，阻止源码新增状态符号、裸字符串字段或前端映射后未登记；门禁同时修正了旧 Python 3.9 AST 抽取遗漏的 13 个数据平台 ORM 字段。
- 记录 `open/pending/running/failed/approved/blocked` 等同名不同义，以及 completed/complete/committed/published/succeeded/passed 等不同名近义的处置；未修改运行时枚举、数据库值或历史状态。

## 2026-08-11：完成 P00-G01-T03 事实所有权与模型处置矩阵

- 新增[事实所有权与当前模型处置矩阵](wealth-os-fact-ownership.md)，为数据、研究、量化、组合、风险、决策、复盘、Task、ProgramRun、Connection、AI 和平台公共事实登记唯一 owner、写入口和允许的只读投影。
- 以 43 项模型映射覆盖 140 个当前 SQLAlchemy ORM 类，逐项记录重叠事实、处置、当前写入口、只读投影和迁移任务；Decision、Task、ProgramRun、Connection、AI 均明确标记缺失。
- 新增 `scripts/verify_wealth_os_fact_ownership.py` 并接入 `./scripts/wealth-os test verify`，阻止新增 ORM 类未归类、同一类重复归类、目标聚合多 owner 或用相邻旧模型冒充缺失目标。
- T03 审计发现并回补 `StandardDataCacheEntryModel` 的 T02 路径覆盖，当前能力基线由 298 校正为 299 个文件；未创建表、迁移数据或执行删除。

## 2026-08-11：完成 P00-G01-T02 当前能力处置映射

- 新增[当前能力处置清单](wealth-os-current-capability-inventory.md)，用 69 项互斥规则逐项覆盖 42 个页面、31 个 API/route 入口文件、126 个应用服务文件、56 个模型/领域模型文件、17 个任务运行文件和 27 个运维文件。
- 每项能力均回链正式需求 ID，并指定“复用/改造/退役/待定”之一；其中复用 16 项、改造 43 项、退役 8 项、待定 2 项，退役分类不构成立即删除授权。
- 新增 `scripts/verify_wealth_os_implementation_map.py`，校验路径无漏登、无重复归类、能力 ID 唯一、处置合法且需求引用存在，并接入 `./scripts/wealth-os test verify` 前置门禁。

## 2026-08-11：补强 P00-G01-T01 需求台账验收

- 为 HOME、DATA、RES、QNT、PTF、RSK、DEC、REV、AI、CONN、TASK、SYS 建立统一登记索引，逐命名空间记录产品来源、当前代码证据、需求负责人和需求数。
- 新增 `scripts/verify_wealth_os_requirements.py`，在仓库内固定校验 12 个命名空间、129 个唯一需求 ID、状态、优先级、负责人、代码证据和主要任务，并接入 `./scripts/wealth-os test verify` 的前置门禁。
- 使用 `--source-root` 对照 `50_WealthOS/20_功能设计` 的 12 份权威产品文件，确认 ID、标题和优先级无遗漏、无多余、无漂移。

## 2026-08-11：建立 WealthOS 开发主计划

- 以 `WealthAtlas/50_WealthOS` 为核心产品依据，对照当前 API、Web、模型、任务、数据平台和运维代码。
- 将建设拆分为 `P00..P07` 八个阶段、稳定目标组和可由未来 Codex 逐项完成的原子任务。
- 建立个人意见决策日志、阶段检查点、Definition of Ready/Done 和交接协议。
- 明确最终产品永久排除券商登录、券商写接口和自动下单；历史相关能力进入冻结、审计、隔离和退役范围。

## 2026-08-11：重建 WealthOS 文档体系

- 以产品、架构、开发、运维、参考、项目和历史七种职责重建导航和权威来源。
- 重写平台总览、产品边界、投资工作流、功能架构、系统架构、领域模型、API 导航和量化技术边界。
- 将旧路线、旧架构、已完成的数据平台实施证据、券商/自动交易方案和旧设计图归入只读档案。
- 保留仍与代码一致的数据平台、导入、开发、测试、部署、备份和发布资料，并标记后续边界清理入口。

## 2026-08-11：增强开发计划的工程可执行性

- 将 `50_WealthOS/20_功能设计` 中的 129 项需求逐项映射到当前成熟度、开发阶段和主要任务，并以可重复执行的校验器确认无遗漏或多余 ID。
- 建立当前实现映射，记录 29 个 API router 模块（30 次注册）、42 个 Web 页面、9 个前端 feature、主要领域模型、测试规模和历史 broker/order 隔离锚点。
- 为 34 个目标组补齐主要需求、依赖、代码入口和退出制品，更新当前十二个建议实施切片。
- 增加十二张近期任务卡，明确每个切片的首读资料、代码入口、交付物、验证、非目标和停止条件。
