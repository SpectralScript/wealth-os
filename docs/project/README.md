# 项目状态与计划

类型：动态文档导航
状态：维护中
最后核验：2026-08-12

本分区严格区分当前事实、未来计划和已完成变化。

## 当前文档

- [当前状态](status.md)：代码现状、成熟能力、当前用户路径、已知缺口和接手检查。
- [WealthOS 开发主计划](wealth-os-development-plan.md)：最终目标、差距矩阵、阶段、稳定任务编号、验收和个人决策日志。
- [P00 review 与收尾报告](wealth-os-p00-review.md)：P00 四个目标组及 T07 的完成结论、边界证据、全栈验证和非阻断后续项。
- [当前实现映射](wealth-os-implementation-map.md)：最终产品模块与现有路由、模型、前端 feature、测试及历史隔离代码的对应关系。
- [当前能力处置清单](wealth-os-current-capability-inventory.md)：页面、API、应用服务、模型、任务和运维能力到需求 ID 及“复用/改造/退役/待定”的逐项映射。
- [事实所有权与当前模型处置矩阵](wealth-os-fact-ownership.md)：目标聚合的唯一 owner、当前 140 个 ORM 类、重叠事实、写入口、只读投影和迁移方向。
- [状态语义目录与枚举冲突矩阵](wealth-os-state-semantics.md)：7 个目标状态层、当前 Python/API/数据库/Web 状态符号、转换、终态、恢复动作和迁移风险。
- [URL 迁移与兼容清单](wealth-os-url-migration-inventory.md)：当前 42 个页面、主导航、workspace 与代码深链的目标 URL、兼容/退役策略、观察期和测试。
- [产品边界冲突清单](wealth-os-product-boundary-conflicts.md)：逐份审计产品、架构与运维文档中的券商写入、自动下单、人工确认、模拟、只读导入和对账口径，并记录冲突处置与来源快照。
- [遗留外部执行路径与数据处置清单](wealth-os-legacy-execution-inventory.md)：逐项记录 broker/order/trading/rebalance 的入口、调用链、外部副作用、数据表、调度、配置、测试、生产可达性和后续处置；其[执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)固定架构门禁的精确例外。
- [遗留执行与数据最终处置清单](wealth-os-legacy-execution-disposition.md)：把 26 张遗留执行相关表逐表归入保留、隔离、迁移和删除候选，并固定状态、外键、保留期、备份、回滚及销毁授权边界。
- [可信组合代表性样本](wealth-os-representative-portfolio-fixture.md)：记录三账户、三币种、四类资产、成本批次、费用/税、公司行动、手工外部事实和异常变体的合成 fixture 及 parser 边界。
- [导入失败与恢复样本](wealth-os-import-failure-fixtures.md)：冻结八类离线账单失败、逐行部分失败、整批阻断、失败证据保留和修复重导契约。
- [研究项目代表性样本](wealth-os-research-project-fixture.md)：冻结 Zotero/Obsidian 只读引用、正反证据、假设版本变化、连接降级和人工确认结论的合成研究图谱。
- [量化项目代表性样本](wealth-os-quant-project-fixture.md)：冻结数据快照、执行环境、策略版本、回测失败/取消/恢复、确定性复现和可比性边界的合成量化图谱。
- [决策与复盘代表性样本](wealth-os-decision-review-fixture.md)：冻结风险、建议、人工决策、外部手工执行、只读事实匹配、对账、复盘及等待/拒绝路径的合成事实链。
- [核心页面代表性状态清单](wealth-os-page-state-catalog.md)：冻结十个一级入口、全局 AI、77 个正式状态、桌面/窄屏布局与五条跨模块恢复旅程。
- [工程基线快照](wealth-os-engineering-baseline.md)：冻结任务开始时的分支、未提交变更、宿主/容器工具链、直接依赖解算和 WealthOS 主 CLI/兼容入口，并区分时间点证据与持续门禁。
- [API 工程绿色基线](wealth-os-api-engineering-baseline.md)：记录 Ruff/Mypy/pytest 阻断的代码、命令与环境根因、最小修复、可复现 uv 恢复方式及 1,053 项全量通过证据。
- [全栈运行验证基线](wealth-os-full-stack-validation-baseline.md)：记录统一 Docker verify、API/SDK、Web、production build、CLI、四环境 Compose 的结果、耗时、skip、环境差异和剩余告警。
- [最小 CI 与耗时基线](wealth-os-ci-baseline.md)：记录每次变更必过集合、amd64/arm64 平台矩阵、缓存预算、精确 skip、npm audit 风险登记和失败分诊。
- [PostgreSQL 备份恢复基线](wealth-os-backup-restore-baseline.md)：记录 custom dump、不可变 manifest/receipt、隔离重复恢复、失败语义和对象存储/配置边界。
- [需求追踪矩阵](wealth-os-requirement-traceability.md)：核心产品资料 129 项需求的产品来源、代码证据、负责人、当前成熟度、主要任务和阶段验收映射；可用 `scripts/verify_wealth_os_requirements.py` 校验。
- [近期任务卡](wealth-os-next-task-cards.md)：下一批 Codex 可直接领取的任务、代码入口、交付物、验证和停止条件。
- [当前变更记录](change-log.md)：采用最终 WealthOS 产品基线后已经完成的重要变化。

旧路线图、旧功能评估、数据平台重构计划与验收记录已移入[WealthQuant 阶段档案](../archive/wealthquant/README.md)。

## 更新规则

- 开始或结束重要切片时更新“当前状态”。
- 优先级、范围或个人偏好变化时更新开发主计划的检查点和决策日志。
- 完成切片并验证后更新当前变更记录，不把未来工作写成已完成。
- 分支、提交哈希、测试数量和运行状态等易变事实必须注明核验日期。
- 阶段计划完成或被取代后整体移入历史档案，当前目录不保留多个竞争路线。
