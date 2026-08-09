# WealthOS 文档中心

文档按读者任务和信息生命周期组织。稳定设计、开发方法、生产运维、技术契约、动态项目状态和历史档案彼此分离；同一主题只保留一个权威来源。

## 目录结构

```text
docs/
  overview/      产品边界、投资工作流、目标系统架构、数据模块架构、领域模型
  development/   本地开发、测试、前端 UI 规范
  operations/    数据平台、部署、发布验收、备份恢复
  reference/     API、配置、数据格式、市场规则、外部框架选型
  project/       当前状态、路线图、变更记录
  archive/       已完成且不再维护的历史设计与里程碑
```

`docs/` 根目录只保留本导航，不放某个模块的专项文档。

## 按角色阅读

### 新接手项目

1. [WealthOS 平台总览](overview/wealth-os-platform.md)
2. [产品边界](overview/product-boundaries.md)
3. [投资决策工作流](overview/investment-workflow.md)
4. [系统功能架构](overview/system-function-architecture.md)
5. [系统架构](overview/system-architecture.md)
6. [数据模块架构与用例](overview/data-module-architecture.md)
7. [领域模型](overview/domain-model.md)
8. [当前状态](project/status.md)
9. [路线图](project/roadmap.md)

### 开发功能

1. [本地开发](development/local-development.md)
2. [测试指南](development/testing.md)
3. [API 参考](reference/api.md)
4. 前端任务再读[前端 UI 开发规范](development/frontend-ui.md)

### 运行和发布

1. [部署手册](operations/deployment.md)
2. [发布验收](operations/release-validation.md)
3. [备份与恢复](operations/backup-recovery.md)
4. 真实交易接入先读[QMT（miniQMT）与 PTrade 接入边界](operations/qmt-ptrade-connectors.md)，凭证操作再读[券商凭证运行手册](operations/broker-credentials.md)
5. 数据任务再读[数据平台运行手册](operations/data-platform.md)
6. 公司行动、派息或复权异常再读[公司行动与复权运行手册](operations/corporate-actions.md)
7. 迁移遗留 IBKR/Futu 历史事实时，只能使用明确标记为离线导入的 [IBKR Flex](operations/ibkr-flex-corporate-actions.md) 或[富途 OpenD](operations/futu-opend-cash-dividends.md)手册；这类入口不属于真实交易支持

## 分区职责

| 分区 | 回答的问题 | 不应包含 |
| --- | --- | --- |
| [总览与设计](overview/README.md) | 系统是什么，为什么这样设计 | 当前分支、临时结果、操作命令大全 |
| [开发指南](development/README.md) | 如何实现、调试和测试代码 | production 发布流程、产品路线图 |
| [运维手册](operations/README.md) | 如何运行数据、发布、验收和恢复 | UI 编码规范、未来计划 |
| [参考资料](reference/README.md) | 路由、字段、变量、格式和外部集成边界是什么 | 阶段状态、操作叙事 |
| [项目状态与计划](project/README.md) | 做到哪里，下一步是什么，发生过什么 | 稳定设计和完整命令手册 |
| [历史档案](archive/README.md) | 过去为何做出某项决策 | 当前操作依据和当前完成度 |

## 权威来源

| 主题 | 权威文档 |
| --- | --- |
| WealthOS 定位、能力域与 WorkflowRun 契约 | [WealthOS 平台总览](overview/wealth-os-platform.md) |
| 产品目标、非目标和自动化等级 | [产品边界](overview/product-boundaries.md) |
| 日常、每周和周期投资工作流 | [投资决策工作流](overview/investment-workflow.md) |
| 功能分层、能力域与前后端职责 | [系统功能架构](overview/system-function-architecture.md) |
| 运行时、代码和部署结构 | [系统架构](overview/system-architecture.md) |
| 数据产品、获取、存储、使用、快照、质量与数据工作区 | [数据模块架构与用例](overview/data-module-architecture.md) |
| 领域对象、关系和不变量 | [领域模型](overview/domain-model.md) |
| 量化框架借鉴、依赖选择和集成边界 | [量化框架与技术选型](reference/quant-frameworks.md) |
| 本地环境与测试方法 | [开发指南](development/README.md) |
| 前端组件与交互约束 | [前端 UI 开发规范](development/frontend-ui.md) |
| 发布和恢复操作 | [运维手册](operations/README.md) |
| 真实交易供应商白名单与接入准入 | [QMT（miniQMT）与 PTrade 接入边界](operations/qmt-ptrade-connectors.md) |
| API、配置和数据格式 | [参考资料](reference/README.md) |
| 当前完成度与缺口 | [当前状态](project/status.md) |
| 当前功能分布与结构诊断 | [当前前后端功能架构评估](project/function-architecture-assessment.md) |
| 未来优先级 | [路线图](project/roadmap.md) |
| 已完成的重要变化 | [变更记录](project/change-log.md) |

## 文档粒度

- 一份文档只服务一种主要任务和一种生命周期。
- 导航页只提供入口和边界，不复制正文规则。
- 超过约 250 行时检查是否混合了概念、操作、参考或历史内容；按职责拆分，而不是按篇幅机械拆分。
- 两份文档若需要同步修改同一事实，应指定一个权威来源，另一份改为链接。
- 模块内 README 可以指向中央手册，但不复制操作步骤，例如 `infra/backup/README.md`。

## 维护检查

- 标题下标注类型、状态、最后核验日期和必要的权威范围。
- 移动文件时同步 `AGENTS.md`、根 README、分区导航、测试和交叉链接。
- API、环境变量、脚本与页面从实现核对，不从路线图推断。
- 动态事实只写入 `project/`；完成的阶段方案合并后移入 `archive/`。
- 命令说明执行目录、前置条件、预期结果和失败处理。
- 提交前检查相对链接、旧路径引用和 `git diff --check`。
