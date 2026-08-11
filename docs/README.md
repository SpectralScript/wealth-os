# WealthOS 文档中心

类型：文档总导航
状态：维护中
最后核验：2026-08-11

文档按“稳定设计、实现方法、运行操作、精确契约、动态状态、历史档案”分区。同一事实只设置一个当前权威来源；历史文件不能继续指导开发或生产操作。

## 目录

```text
docs/
  overview/      产品定位、边界、工作流、功能架构、系统架构和领域模型
  development/   本地开发、测试和前端 UI 规范
  operations/    数据运行、部署、发布、备份恢复和专项操作
  reference/     API、配置、数据格式、市场规则和量化技术边界
  project/       当前状态、开发主计划和当前变更记录
  archive/       已被取代或已完成的只读历史资料
```

## 新接手项目

按顺序阅读：

1. [平台总览](overview/wealth-os-platform.md)
2. [产品边界](overview/product-boundaries.md)
3. [投资管理工作流](overview/investment-workflow.md)
4. [系统功能架构](overview/system-function-architecture.md)
5. [系统架构](overview/system-architecture.md)
6. [领域模型](overview/domain-model.md)
7. [当前状态](project/status.md)
8. [WealthOS 开发主计划](project/wealth-os-development-plan.md)
9. [当前实现映射](project/wealth-os-implementation-map.md)
10. [需求追踪矩阵](project/wealth-os-requirement-traceability.md)

数据平台任务再读[数据模块架构与用例](overview/data-module-architecture.md)。

## 按任务进入

### 开发功能

1. [本地开发](development/local-development.md)
2. [测试指南](development/testing.md)
3. [API 参考](reference/api.md)
4. 前端任务必须完整阅读[前端 UI 开发规范](development/frontend-ui.md)

### 运行和发布

1. [部署手册](operations/deployment.md)
2. [发布验收](operations/release-validation.md)
3. [备份与恢复](operations/backup-recovery.md)
4. 数据任务使用[数据平台运行手册](operations/data-platform.md)
5. 公司行动、派息或复权异常使用[公司行动与复权](operations/corporate-actions.md)
6. 遗留 IBKR/Futu 文件仅按离线历史事实导入手册处理，不得连接实时账户或提交订单

### 规划和交接

- 当前实现与缺口：[当前状态](project/status.md)
- 下一步及稳定任务编号：[开发主计划](project/wealth-os-development-plan.md)
- 产品需求到代码和任务：[需求追踪矩阵](project/wealth-os-requirement-traceability.md)
- 当前可直接领取：[近期任务卡](project/wealth-os-next-task-cards.md)
- 当前 WealthOS 已完成变化：[变更记录](project/change-log.md)
- 旧 WealthQuant、数据平台实施与自动交易资料：[历史档案](archive/README.md)

## 权威来源

| 主题 | 当前权威 |
| --- | --- |
| 产品定位和一级模块 | [平台总览](overview/wealth-os-platform.md) |
| 永久非目标、人工决策和 AI 边界 | [产品边界](overview/product-boundaries.md) |
| 用户投资闭环 | [投资管理工作流](overview/investment-workflow.md) |
| 模块职责、事实所有者和前后端分工 | [系统功能架构](overview/system-function-architecture.md) |
| 运行时、存储、Worker、连接和部署原则 | [系统架构](overview/system-architecture.md) |
| 聚合、关系、状态和不变量 | [领域模型](overview/domain-model.md) |
| 数据资产、快照、发布、PIT 和血缘 | [数据模块架构](overview/data-module-architecture.md) |
| API 分类和契约来源 | [API 参考](reference/api.md) |
| 环境变量与 Compose 加载 | [配置参考](reference/configuration.md) |
| 本地实现和测试 | [开发指南](development/README.md) |
| 生产操作与恢复 | [运维手册](operations/README.md) |
| 当前代码事实 | [当前状态](project/status.md) |
| 产品模块到代码锚点 | [当前实现映射](project/wealth-os-implementation-map.md) |
| 129 项需求状态与任务 | [需求追踪矩阵](project/wealth-os-requirement-traceability.md) |
| 未来实施顺序 | [开发主计划](project/wealth-os-development-plan.md) |

## 生命周期规则

| 类型 | 放置位置 | 何时归档 |
| --- | --- | --- |
| 稳定产品/架构 | `overview/` | 被新决策整体取代时 |
| 开发方法 | `development/` | 工具链或流程不再使用时 |
| 可执行运维手册 | `operations/` | 对应运行能力退役时 |
| 精确契约与格式 | `reference/` | 接口/格式停止兼容后 |
| 当前状态和计划 | `project/` | 阶段完成、计划被取代或快照失效时 |
| 历史证据 | `archive/` | 不再次归档，只读维护 |

## 维护检查

- 标题下写明类型、状态、最后核验日期和权威范围。
- 当前事实、目标设计和未来计划不得混写。
- 页面、API、配置和命令必须从代码核验，不从历史档案推断。
- 计划使用稳定任务编号，局部意见写入决策日志，不重排历史引用。
- 移动文件时同步根 README、分区导航和交叉链接。
- 提交前执行本地 Markdown 链接检查、旧路径扫描和 `git diff --check`。
