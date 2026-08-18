# WealthOS 文档

当前文档按职责分为产品与架构、开发、运维、参考和工程契约五类。仓库只保留仍约束当前产品或代码的内容；历史通过 Git、PR、CI 和发布制品查询。

## 开始阅读

1. [产品边界](overview/product-boundaries.md)
2. [系统架构](overview/system-architecture.md)
3. [WealthQuant 集成架构](overview/wealth-quant-integration.md)
4. [迁移重构计划](project/wealth-quant-migration-plan.md)
5. [WealthQuant 兼容矩阵](project/wealth-quant-compatibility-matrix.md)
6. [M0 迁移台账](project/wealth-quant-migration-inventory.md)
7. [M1 数据契约兼容边界](project/wealth-quant-m1-data-contract.md)
8. [M6.7 Gateway 与 Worker](project/wealth-quant-m6-7-gateway-worker.md)
9. [M6.8 development 权威切换](project/wealth-quant-m6-8-development-authority.md)
10. [M6.9 事实归属、旧代码清理和独立发布](project/wealth-quant-m6-9-ownership-cleanup-release.md)
10. [当前代码状态](project/status.md)
11. [开发路线](project/wealth-os-development-plan.md)
12. [本地开发](development/local-development.md)
13. [测试指南](development/testing.md)

涉及前端实现时，还必须完整阅读[前端 UI 开发规范](development/frontend-ui.md)。

## 产品与架构

- [产品与架构导航](overview/README.md)
- [WealthOS 平台总览](overview/wealth-os-platform.md)
- [产品边界](overview/product-boundaries.md)
- [系统功能架构](overview/system-function-architecture.md)
- [系统架构](overview/system-architecture.md)
- [WealthQuant 集成架构](overview/wealth-quant-integration.md)
- [领域模型](overview/domain-model.md)
- [投资工作流](overview/investment-workflow.md)
- [数据模块架构](overview/data-module-architecture.md)

这些文件描述稳定产品边界、模块职责和技术架构，不承担开发排期。

## 开发

- [开发文档导航](development/README.md)
- [本地开发](development/local-development.md)
- [测试指南](development/testing.md)
- [WealthOS 后端开发规范](development/backend-architecture.md)
- [前端 UI 开发规范](development/frontend-ui.md)

## 运维

- [运维导航](operations/README.md)
- [部署](operations/deployment.md)
- [发布验收](operations/release-validation.md)
- [备份恢复](operations/backup-recovery.md)
- [数据平台运行](operations/data-platform.md)
- [公司行动](operations/corporate-actions.md)
- [富途离线现金分红导入](operations/futu-opend-cash-dividends.md)
- [IBKR Flex 公司行动导入](operations/ibkr-flex-corporate-actions.md)

## 接口与规则参考

- [参考导航](reference/README.md)
- [API](reference/api.md)
- [配置](reference/configuration.md)
- [量化框架](reference/quant-frameworks.md)
- [市场规则](reference/market-rules.md)
- [市场数据导入](reference/market-data-import.md)
- [账单导入](reference/broker-statement-import.md)
- [ETF 持仓导入](reference/etf-holdings-import.md)
- [GICS 分类导入](reference/gics-classification-import.md)

## 当前状态与工程契约

- [项目文档导航](project/README.md)
- [当前代码状态](project/status.md)
- [开发路线](project/wealth-os-development-plan.md)
- [WealthQuant 迁移重构计划](project/wealth-quant-migration-plan.md)
- [WealthQuant 兼容矩阵](project/wealth-quant-compatibility-matrix.md)
- [WealthQuant M0 迁移台账](project/wealth-quant-migration-inventory.md)
- [WealthQuant M1 数据契约兼容边界](project/wealth-quant-m1-data-contract.md)
- [WealthQuant M6.9 事实归属、旧代码清理和独立发布](project/wealth-quant-m6-9-ownership-cleanup-release.md)
- [当前实现映射](project/wealth-os-implementation-map.md)
- [当前能力处置清单](project/wealth-os-current-capability-inventory.md)
- [需求追踪矩阵](project/wealth-os-requirement-traceability.md)
- [事实所有权矩阵](project/wealth-os-fact-ownership.md)
- [状态语义目录](project/wealth-os-state-semantics.md)
- [URL 迁移与退役清单](project/wealth-os-url-migration-inventory.md)

其它架构契约、测试 fixture 和安全门禁由[项目文档导航](project/README.md)统一索引。

## 文档维护规则

- 当前代码事实只写入 `project/status.md` 和受自动校验约束的实现映射。
- 长期开发方向只写入 `project/wealth-os-development-plan.md`，并且只使用 `R01` 至 `R07` 一套阶段编号。
- 每轮实现细节、命令结果和残余风险保存在当前 issue、PR、CI 或发布制品中，不回填为仓库内的开发流水。
- 测试方法写入 `development/testing.md`，运行操作写入 `operations/`。
- 不建立历史计划、变更记录、旧任务队列或 archive；已无当前用途的文档直接删除。
