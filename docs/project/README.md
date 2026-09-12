# 当前状态与工程契约

类型：动态文档导航
状态：维护中
最后核验：2026-08-21

本目录以当前开发计划、代码状态、实现映射和架构契约为主。仍被自动门禁读取的 M0—M6 文档作为已关闭
迁移与交付证据保留；其旧版本、当时状态和回滚步骤不得解释为当前运行指引。开发路线只使用
`OS-Pxx` 一级主阶段与 `OS-Pxx-Sxx` 二级子阶段；issue 的 `OS-Pxx-Ixxx` 是执行记录，不构成第三级阶段。更细过程通过 Git、PR、CI 和发布制品查询。

## 当前开发入口

- [当前代码状态](status.md)：当前实现、可用页面、技术结构、主要缺口和接手入口。
- [开发计划](wealth-os-development-plan.md)：本仓库唯一当前计划，定义 `OS-P01—OS-P07` 主阶段、所属二级子阶段、双仓边界、阶段出口和工程门禁。
- [WealthQuant 兼容矩阵](wealth-quant-compatibility-matrix.md)：当前固定版本、wheel、公共 API 与能力要求。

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
- [需求追踪矩阵](wealth-os-requirement-traceability.md)：产品需求到当前成熟度和 `OS-P01—OS-P07` 主阶段的方向性映射。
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

这些文件描述已经存在的代码契约，不代表 OS-P06 的持久化、API 或页面细节已经确定。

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
- 每轮具体设计由用户确认后再实现，不提前写入长期计划。
- 当前代码变化后同步实现映射、能力处置、事实所有权、状态和 URL 清单中受影响的部分。
- 仍被自动校验读取的文档属于当前工程契约，不应仅因名称含“legacy”而删除。
- 已关闭记录只在机器门禁、迁移审计或回滚仍引用时保留；其它无当前用途的计划和过程资料直接删除，
  不建立新的 change log 或 archive 目录。
