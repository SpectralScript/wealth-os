# 产品与架构

类型：稳定设计导航
状态：维护中
最后核验：2026-09-12
权威范围：本分区阅读顺序、文档职责和维护边界

本分区描述长期目标和必须保持的边界，不表示代码已经全部实现，也不保存分支状态、临时结果或未来任务。

## 阅读顺序

1. [平台总览](wealth-os-platform.md)：定位、外部工具分工、一级信息架构和平台能力。
2. [产品边界](product-boundaries.md)：永久非目标、人工决策、自动化、事实和 AI 边界。
3. [投资管理工作流](investment-workflow.md)：可信数据到研究、决策、手工执行事实和复盘的闭环。
4. [系统功能架构](system-function-architecture.md)：模块职责、事实所有者和前后端分工。
5. [系统架构](system-architecture.md)：代码、运行组件、存储、任务、隔离、连接和部署原则。
6. [WealthQuant 集成架构](wealth-quant-integration.md)：双工程依赖、事实、调用、运行和兼容边界。
7. [领域模型](domain-model.md)：聚合、关系、状态分层和不变量。
8. [数据模块架构与用例](data-module-architecture.md)：DataAsset、Source、Run、Snapshot/Release、PIT、质量和血缘。

量化依赖和隔离边界见[量化框架与技术边界](../reference/quant-frameworks.md)。

## 维护边界

- 当前完成度和代码缺口写入[当前状态](../project/status.md)。
- 大阶段、每轮 Codex 开发目标和验收写入唯一[开发计划](../project/wealth-os-development-plan.md)；实现细节与执行证据保存在当前任务、issue 或 PR。
- 字段、路径、环境变量和数据格式写入[参考资料](../reference/README.md)。
- 可执行部署、恢复和排障步骤写入[运维手册](../operations/README.md)。
- 被取代且不再约束当前代码的方案直接删除；历史变化通过 Git 查询。
