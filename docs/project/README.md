# 项目状态与计划

类型：动态文档导航
状态：维护中
最后核验：2026-08-12

本目录只保留当前代码仍在使用的计划、状态、实现映射、架构契约和验证资料。旧路线、旧任务队列和一次性工程基线已经删除；历史实现过程通过 Git 查询。

## 开发入口

- [当前代码状态](status.md)：当前实现、可用页面、技术结构、主要缺口和接手入口。
- [开发主计划](wealth-os-development-plan.md)：R01-R07 阶段顺序、功能目标、参考特性、模块边界、技术选型和每轮确认方式。
- [当前变更记录](change-log.md)：从当前代码重新规划后的重要变化。

## 当前代码映射

- [当前实现映射](wealth-os-implementation-map.md)：产品模块到路由、模型、服务、前端 feature 和测试的对应关系。
- [当前能力处置清单](wealth-os-current-capability-inventory.md)：当前页面、API、服务、模型、任务和运维能力的复用、改造、退役或待定结论。
- [需求追踪矩阵](wealth-os-requirement-traceability.md)：129 项产品需求到当前成熟度和 R01-R07 阶段的方向性映射。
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

这些文件描述已经存在的代码契约，不代表 R06 的持久化、API 或页面细节已经确定。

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

- 开始开发前从当前状态和主计划进入，不从历史 commit message 或旧任务编号推导需求。
- 每轮具体设计由用户确认后再实现，不提前写入长期计划。
- 当前代码变化后同步实现映射、能力处置、事实所有权、状态和 URL 清单中受影响的部分。
- 仍被自动校验读取的文档属于当前工程契约，不应仅因名称含“legacy”而删除。
- 已无当前用途的计划和过程资料直接删除，不再建立新的 archive 目录。
