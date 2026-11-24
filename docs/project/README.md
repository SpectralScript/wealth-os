# 当前状态与工程契约

类型：动态文档导航
状态：维护中
最后核验：2026-11-24（OS-P04-S08 策略 MVP 验收）

本目录以当前开发计划、代码状态、实现映射和架构契约为主。仍被自动门禁读取的 M0—M6 文档作为已关闭
迁移与交付证据保留；其旧版本、当时状态和回滚步骤不得解释为当前运行指引。开发路线只使用
`OS-Pxx` 大阶段与 `OS-Pxx-Sxx` 开发轮次；每轮对应一次 Codex 开发，issue/PR 是执行证据，不构成第三级阶段。更细过程通过 Git、PR、CI 和发布制品查询。

## 当前开发入口

- [当前代码状态](status.md)：当前实现、可用页面、技术结构、主要缺口和接手入口。
- [开发计划](wealth-os-development-plan.md)：本仓库唯一当前计划，定义 `OS-P01—OS-P08` 大阶段、每轮 Codex 范围与验收，以及基础库/宿主运行时边界；按核心主线和扩展依赖推进，不以阶段编号强制串行。
- [WealthQuant 兼容矩阵](wealth-quant-compatibility-matrix.md)：开发源码、既有发布基线、公共 API 与能力要求。
- [源码开发装配](../development/local-development.md)：开发 editable 依赖、只读挂载、依赖锁和源码验真；[当前机器证据](wealth-os-source-development-evidence.json)。
- [WealthQuant 消费契约与接入处置](wealth-quant-consumption-inventory.md)：S01 的完整调用清单、候选样本、旧入口处置、外部缺口和 S02 精确输入；附机器清单与校验入口。
- [WealthQuant 候选执行环境](wealth-quant-execution-environment.md)：S02 的固定依赖、环境身份、就绪检查、隔离镜像与 S03 输入。
- [源码运行时验收](wealth-os-source-runtime.md)：S10 开发环境、Gateway/Worker、隔离与恢复闭环；[原始机器证据](wealth-os-source-runtime-evidence.json)保留前置身份。
- [来源与能力目录](wealth-os-source-capability-catalog.md)：P02-S01 实际来源/标准字段/声明单位、权限与不可用原因、公共契约缺口及 S02 精确输入；[机器证据](wealth-os-source-capability-catalog-evidence.json)。
- [固定 Dataset 消费补全](wealth-os-fixed-dataset-completion.md)：P02-S04 公共固定输入、四类依赖、0136 关联、唯一 Worker/沙箱、真实 Dataset 与 Chrome 回读；[机器证据](wealth-os-fixed-dataset-completion-evidence.json)。
- [首次输入配置记录](wealth-os-input-configuration.md)：S04 首次宿主冻结与当时缺口；[历史机器证据](wealth-os-input-configuration-evidence.json)，当前结论由上述补全承接。
- [就绪、质量与血缘补全](wealth-os-input-readiness-completion.md)：S05 冻结公共策略、逐项质量、来源链、同一 Worker 输入验证和本人实际消费索引；最终验收及未验证边界见[机器记录](wealth-os-input-readiness-completion-evidence.json)。[首次记录](wealth-os-input-readiness.md)与原证据保留。
- [OS-P02 阶段验收](wealth-os-p02-acceptance.md)汇总六轮开发验收，含真实复权因子修订、固定 Dataset、双视口和恢复。[机器证据](wealth-os-p02-acceptance-evidence.json)
- [OS-P04 策略 MVP 验收](wealth-os-strategy-mvp-acceptance.md)记录真实固定行情、公开规则、原生重放、比较与恢复。[机器证据](wealth-os-strategy-mvp-acceptance-evidence.json)
- [策略比较与人工复核](wealth-os-strategy-comparison.md)记录可比条件、原生指标、人工结论版本与审计。[机器证据](wealth-os-strategy-comparison-evidence.json)
- [回测明细与解释](wealth-os-backtest-details.md)记录逐日持仓现金、模拟成交、规则来源和账本的分页与行回链。[机器证据](wealth-os-backtest-details-evidence.json)
- [回测总览图表](wealth-os-backtest-overview.md)记录原生净值与绩效、最大回撤区间、基准缺失和双视口验收。[机器证据](wealth-os-backtest-overview-evidence.json)
- [固定回测](wealth-os-fixed-backtest.md)记录来源信号、合成会话、公开事件引擎和双视口验收。[机器证据](wealth-os-fixed-backtest-evidence.json)
- [策略执行结果](wealth-os-strategy-runs.md)记录固定申请派发、技术结果和回测交接。[机器证据](wealth-os-strategy-runs-evidence.json)
- [策略执行配置与申请](wealth-os-strategy-applications.md)记录固定输入预检、申请与 S03 交接。[机器证据](wealth-os-strategy-applications-evidence.json)
- [策略目录与版本](wealth-os-strategy-directory.md)记录受管策略制品、固定登记、启停与 S02 输入。[机器证据](wealth-os-strategy-directory-evidence.json)
- [OS-P03 因子工作台验收](wealth-os-factor-workbench-acceptance.md)记录目录到授权下载的闭环、双视口、原制品与下载复核。[机器记录](wealth-os-factor-workbench-acceptance-evidence.json)
- [因子比较与筛选](wealth-os-factor-comparison.md)记录 P03-S06 同一冻结样本的比较、筛选视图及研究判断。[机器记录](wealth-os-factor-comparison-evidence.json)
- [分组收益与局限](wealth-os-factor-group-returns.md)记录 P03-S05 公共分组毛收益、单调性、缺失状态和费用边界。[机器记录](wealth-os-factor-group-returns-evidence.json)
- [预测有效性展示](wealth-os-factor-predictive-diagnostics.md)记录 P03-S04 单周期相关性、日期切片、公共空值和历史运行入口。[机器记录](wealth-os-factor-predictive-diagnostics-evidence.json)
- [因子值与覆盖](wealth-os-factor-values.md)记录 P03-S03 原值点图、截面与时间切片、缺失语义及冻结覆盖。[机器记录](wealth-os-factor-values-evidence.json)
- [固定因子评估](wealth-os-fixed-factor-evaluation.md)记录 P03-S02 的真实固定样本、公共评估、平台 Worker 和有界回读。[机器证据](wealth-os-fixed-factor-evaluation-evidence.json)
- [因子目录与详情](wealth-os-factor-catalog.md)记录 P03-S01 公共定义、依赖与受限原因，以及 S02 的固定评估前置。[机器证据](wealth-os-factor-catalog-evidence.json)
- [日行情更正排查](wealth-os-real-correction-recheck.md)保留 S06 第三次真实观察和较早逐日归档的对照，所查报价一致。[历史机器证据](wealth-os-real-correction-recheck-evidence.json)
- [真实数据闭环续验](wealth-os-real-data-closure.md)记录 S06 的真实 A/B 观察、固定 Dataset、无头 Chrome 和归档故障恢复。[机器证据](wealth-os-real-data-closure-evidence.json)
- [S06 早期真实归档与 Chrome 续验](wealth-os-real-data-followup.md)记录首次真实样本、Query/HTTP/Worker 和恢复。[历史机器证据](wealth-os-real-data-followup-evidence.json)
- [S06 首次前置记录](wealth-os-real-data-acceptance.md)记录固定 A/修订 B 合成公共契约探针和首次阻断。[历史机器证据](wealth-os-real-data-acceptance-evidence.json)
- [数据准备任务](wealth-os-data-preparation.md)：P02-S03 有限离线准备、公共 RawReadPlan 恢复、统一 Worker/沙箱、授权版本回读与 S04 输入；[机器证据](wealth-os-data-preparation-evidence.json)。
- [固定数据浏览](wealth-os-fixed-data-browser.md)：P02-S02 精确版本、授权引用、有界预览、黄金样本、Chrome 验收、公共契约缺口与 S03 输入；[机器证据](wealth-os-fixed-data-browser-evidence.json)。
- [切换与运行时验收背景](wealth-os-runtime-cutover.md)：早期发布包校验与阻断背景，当前开发结论由 S10 源码证据承接；非开发发布仍单独验收。
- [基本运行控制台](wealth-os-run-console.md)：S09 的本人分页/深链、真实阶段/耗时、脱敏事件、提交/取消/重试/结果入口、Chrome 证据与 S10 输入。
- [重试与中断恢复](wealth-os-run-recovery.md)：S08 的过期接管、有界重跑、原引用/投影恢复、本人新建重试与 S09 输入。
- [结果保存与有界访问](wealth-os-result-storage.md)：S07 的公共 writer/reader、宿主容量与权限、固定样本和 S08 输入。
- [进程隔离与资源控制](wealth-os-process-isolation.md)：S06 的固定容器、资源上限、取消/退出事实和 S07 输入。
- [队列与 Worker 调用](wealth-os-worker-execution.md)：S05 的可靠派发、候选子进程、租约与结果接收及 S06 输入。
- [宿主执行规格](wealth-os-execution-specification.md)：S04 的固定请求、权限、持久化与幂等，以及 S05 Worker 输入。
- [WealthQuant 风险调用与资源生命周期](wealth-quant-gateway-contract.md)：S03 的唯一 Gateway 适配、错误与资源所有权、真实等价证据和 S04 输入。

## 已关闭迁移与交付记录

以下记录用于机器门禁、审计或回滚取证。阶段内出现的 a1—a5、legacy/shadow、旧数据库名、旧路径和
“尚未发布”等表述只描述当时切片；当前事实以[当前代码状态](status.md)、[兼容矩阵](wealth-quant-compatibility-matrix.md)
和实际发布制品为准。

- [WealthQuant 迁移关闭记录](wealth-quant-migration-plan.md)：只用于机器门禁、审计与回滚取证，不是当前开发计划。
- [WealthQuant M0 迁移台账](wealth-quant-migration-inventory.md)：M0 的源码、表、对象前缀、reader/writer、配置、入口、测试、生产测量缺口和回滚锚点。
- [WealthQuant M1 数据契约兼容边界](wealth-quant-m1-data-contract.md)：已冻结 L1/L2/Snapshot v1 的跨工程映射、不变量和接入门禁。
- [WealthQuant M6.1 生产只读盘点](wealth-quant-m6-1-production-readonly-inventory.md)：生产表、对象、writer 和只读身份的采集契约、当前阻断与完成定义。
- [WealthQuant M6.2 生产适配能力](wealth-quant-m6-2-production-adapters.md)：来源、对象、量化引擎与旧 identity adapter 的实现状态和生产门禁。
- [WealthQuant M6.3 QuantGateway 扩展](wealth-quant-m6-3-quant-gateway.md)：同步研究计算、optional dependency 和只读迁移规划的平台端口边界。
- [WealthQuant M6.4 逐能力 shadow 与切换](wealth-quant-m6-4-shadow-cutover.md)：能力级路由、hash-only 差异证据、样本 assessment、fail-closed 门禁与组合优化先导。
- [WealthQuant M6.5 旧实现与数据退役](wealth-quant-m6-5-retirement.md)：development-only 绿地证据、精确清理台账、零阻断 assessment、永久保留项和首次非开发部署门禁。
- [WealthQuant M6.6 稳定公共接口](wealth-quant-m6-6-stable-public-api.md)：独立 `open_quant` facade、安全 CLI、public/v1 基线和 M6.7 平台接线边界。
- [WealthQuant M6.7 Gateway 与 Worker](wealth-quant-m6-7-gateway-worker.md)：完整平台端口、共享 runtime、原生长任务、幂等/取消/恢复与错误映射。
- [WealthQuant M6.8 development 权威切换](wealth-quant-m6-8-development-authority.md)：绿地决定、统一量化 API、旧重叠入口失败关闭、环境门禁和回滚。
- [WealthQuant M6.9 事实归属、旧代码清理和独立发布](wealth-quant-m6-9-ownership-cleanup-release.md)：唯一事实 writer、旧事件回测/Qlib 退役、不可变 release manifest 和制品消费门禁。
- [WealthQuant M6.12 L1—L4 数据事实切换](wealth-quant-m6-12-l1-l4-data-fact-cutover.md)：development 的技术事实单一 writer、旧数据入口关闭、Snapshot 分区投影和回滚边界。
- [WealthQuant M6.13 风险、模型、制品和量化 ORM 收口](wealth-quant-m6-13-risk-model-artifact-orm-closure.md)：关闭剩余技术 writer、冻结历史 ORM 处置，并以 QuantGateway 暴露风险、优化、Artifact 和 Model Registry。
- [WealthQuant M6.15 迁移关闭审计](wealth-quant-m6-15-migration-closure-audit.md)：以 15 项机器控制关闭 development 迁移，冻结精确发布身份并明确未验证的非开发与远端发布边界。
- [WealthQuant M6.16 前端消费面收口](wealth-quant-m6-16-frontend-consumer-closure.md)：删除旧策略、信号、回测和优化前端消费链，并以 OpenAPI 路径门禁防止接口漂移复发。
- [WealthQuant M6.17 单一量化权威](wealth-quant-m6-17-single-authority.md)：删除 legacy/shadow 运行时与后端选择，固定唯一 QuantGateway/Worker 调用链并以导入图门禁禁止回退。
- [WealthQuant M6.18A 旧 ORM 消费者拆除](wealth-quant-m6-18a-old-orm-consumers.md)：拆除 12 个外围量化 ORM/query-port 消费者，改由 QuantGateway canonical catalog 与有界分区读取承接。
- [WealthQuant M6.18B 来源控制面拆分](wealth-quant-m6-18b-source-control-plane.md)：把来源配置、凭证引用、启停、健康投影和审计迁到独立平台表，来源执行只经 QuantGateway 调用 WealthQuant。
- [WealthQuant M6.18C 旧数据内核物理退役](wealth-quant-m6-18c-legacy-data-retirement.md)：删除平台内第二套 L1—L4 源码、ORM、专属测试与 `wealth_data` migration，并固定绿地迁移链。
- [WealthQuant M6.19 开发数据库归零](wealth-quant-m6-19-development-database-reset.md)：以 development-only、精确容器标签和数据库名校验清空本地业务数据，并从 Alembic head 重建空库。
- [WealthOS M6.20 数据库结构清理](wealth-os-m6-20-database-structure-cleanup.md)：清除失效/重复索引与约束，补齐当前 ORM 索引，并以 Alembic 零漂移固定绿地结构。
- [WealthOS M6.21 契约门禁修复](wealth-os-m6-21-contract-gates.md)：以完整模板路径、HTTP 方法、生成类型和负向样本关闭前端 OpenAPI 契约漏检。
- [WealthOS M6.22 交付验证与发布准入](wealth-os-m6-22-delivery-freeze.md)：固定跨架构 optimization 依赖、零 skip CI、备份恢复、数据库深检与真实 Chrome 证据，并保留非开发发布边界。
- [WealthOS M6.23 运维身份清理](wealth-os-m6-23-operations-identity-cleanup.md)：平台数据库、备份、Compose 与对象存储身份归属收口。
- [WealthQuant M6.24 第三方依赖归属](wealth-quant-m6-24-third-party-dependency-ownership.md)：来源、优化和 Qlib 依赖只经固定 WealthQuant extras 进入平台。

## 当前代码映射

- [当前实现映射](wealth-os-implementation-map.md)：产品模块到路由、模型、服务、前端 feature 和测试的对应关系。
- [当前能力处置清单](wealth-os-current-capability-inventory.md)：当前页面、API、服务、模型、任务和运维能力的复用、改造、退役或待定结论。
- [需求追踪矩阵](wealth-os-requirement-traceability.md)：产品需求到当前成熟度和新计划 `OS-P01—OS-P08` 大阶段的方向性映射。
- [事实所有权矩阵](wealth-os-fact-ownership.md)：目标聚合的唯一 owner、当前 ORM 分类和迁移边界。
- [状态语义目录](wealth-os-state-semantics.md)：业务、任务、运行、确认、连接和数据质量状态的边界。
- [URL 迁移与退役清单](wealth-os-url-migration-inventory.md)：当前页面、导航、workspace 和深链的 canonical 去向及退役门禁。
- [导航注册表说明](wealth-os-navigation-registry.md)：当前最终一级导航和页面归属。

## 当前架构契约

- [Task 领域契约](wealth-os-task-domain-contract.md)
- [ProgramRun 领域契约](wealth-os-program-run-domain-contract.md)
- [旧运行事实迁移契约](wealth-os-run-migration-contract.md)
- [Task/ProgramRun 列表读模型](wealth-os-task-list-read-model.md)
- [Task/ProgramRun 普通详情读模型](wealth-os-task-detail-read-model.md)
- [Task/ProgramRun 高级详情读模型](wealth-os-task-advanced-detail-read-model.md)

这些文件描述独立代码契约；风险 ProgramRun 的持久化、API、Worker 与基本控制台已由 S04—S09 实现，
完整 Task、七视图与跨领域投影仍按开发计划推进，不能由契约存在推断已全部产品化。

## 产品与测试证据

- [可信组合代表性样本](wealth-os-representative-portfolio-fixture.md)
- [导入失败与恢复样本](wealth-os-import-failure-fixtures.md)
- [研究项目代表性样本](wealth-os-research-project-fixture.md)
- [量化项目代表性样本](wealth-os-quant-project-fixture.md)
- [决策与复盘代表性样本](wealth-os-decision-review-fixture.md)
- [核心页面状态清单](wealth-os-page-state-catalog.md)

这些是合成测试和语义证据，不得冒充已上线产品能力。

## 当前安全与清理门禁

- [产品边界](../overview/product-boundaries.md)：当前永久非目标、人工确认和外部系统边界；校验脚本直接检查现行文档，不再保存已解决的冲突流水。
- [遗留外部执行清单](wealth-os-legacy-execution-inventory.md)：记录当前外部执行负向边界和合法离线事实能力。
- [遗留执行最终处置清单](wealth-os-legacy-execution-disposition.md)及其 JSON：约束尚未迁移或销毁的历史表和引用。
- [执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)：阻止券商写入口、connector 和调度重新出现。
- [数据平台遗留负向清单](data-platform-legacy-inventory.json)：阻止已删除的数据模块路径和 import 回归。

## 维护规则

- 开始开发前从当前状态和唯一开发计划进入，不从已关闭 M0—M6 记录、历史 commit message 或旧任务编号推导需求。
- 每轮目标、依赖、交付物和验收写入唯一开发计划；字段、API 和实现选择在该轮结合代码细化。既有任务授权覆盖的开发无需重复确认，确有缺失决策或不可逆操作时再单独确认。
- 当前代码变化后同步实现映射、能力处置、事实所有权、状态和 URL 清单中受影响的部分。
- 仍被自动校验读取的文档属于当前工程契约，不应仅因名称含“legacy”而删除。
- 已关闭记录只在机器门禁、迁移审计或回滚仍引用时保留；其它无当前用途的计划和过程资料直接删除，
  不建立新的 change log 或 archive 目录。

- [OS-P01-S10 源码运行时验收](wealth-os-source-runtime.md)：当前 Gateway、运行身份、CI 断言、Chrome 与下一轮输入。
