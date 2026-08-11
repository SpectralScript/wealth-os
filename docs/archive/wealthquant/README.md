# WealthQuant 阶段档案

类型：历史导航
状态：只读
归档日期：2026-08-11
权威范围：保存迁移到最终 WealthOS 产品基线前的设计、计划、验收和运行资料

本目录中的内容用于回答“当时如何设计、实现和验收”，不能作为当前产品、API、部署或安全边界。文件中的路径、状态、命令、测试数量和外部连接说明可能已经失效。

## 分区

- `product-and-architecture/`：旧 WealthQuant/初版 WealthOS 产品边界、工作流、功能和技术架构原文。
- `project-history/`：旧路线图、功能评估和截至切换前的完整变更记录。
- `data-platform-transition/`：已完成的数据平台重构计划、逐轮任务、迁移清单和验收证据。
- `broker-and-automation/`：券商凭证、真实交易、换汇和连接器方案；最终 WealthOS 明确不支持这些方向。
- `design-assets/`：旧“今日”和“工作流中心”概念图与实现截图。
- `reference/`：旧详细 API 和量化框架说明。

## 归档清单

| 分区 | 原当前路径 | 归档原因 |
| --- | --- | --- |
| 产品与架构 | `docs/overview/{wealth-os-platform,product-boundaries,investment-workflow,system-function-architecture,system-architecture,domain-model}.md` | 采用 `50_WealthOS` 最终定位后整体重写 |
| 数据架构 | `docs/overview/data-module-architecture.md` | 原文混合目标架构、G8/G9 实施记录和交易门禁；当前版已提炼稳定契约 |
| 项目历史 | `docs/project/{roadmap,function-architecture-assessment,change-log}.md` | 旧路线被开发主计划取代，评估快照失效，巨型变更记录封存 |
| 数据平台迁移 | `docs/project/data-module-*` | 重构与验收已经完成，不再作为未来任务或操作手册 |
| 券商与自动化 | `docs/operations/{broker-credentials,broker-fx-conversions,ibkr-connector,qmt-ptrade-connectors}.md` | 与永久排除券商写接口和自动下单的边界冲突 |
| 公司行动旧手册 | `docs/operations/corporate-actions.md` | 混入实时券商提交与准入语义；当前版只保留来源、账本和离线事实 |
| 设计资产 | `docs/assets/design/*` | 反映旧“今日/工作流中心”一级信息架构 |
| 旧参考 | `docs/reference/{api,quant-frameworks}.md` | 混合大量旧路由、券商写入和 PaperBroker 语义；当前版改为契约导航与量化边界 |

## 使用规则

1. 不从档案复制任务到当前 backlog。
2. 不按档案恢复券商写接口、自动下单或旧一级信息架构。
3. 需要复用历史实现时，先从当前代码核验，再在开发主计划中建立迁移任务。
4. 档案只修复损坏或严重事实错误，不跟随日常代码更新。
5. 当前资料从[文档中心](../../README.md)进入。
