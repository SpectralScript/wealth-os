# WealthOS 平台总览

类型：稳定设计
状态：维护中
最后核验：2026-08-10
权威范围：WealthOS 平台定位、与 WealthAtlas 的边界、一级能力域和 WorkflowRun 运行契约

## 定位

WealthOS 是 WealthAtlas 的核心数字运行平台。它把 WealthAtlas 的规则、工作流和对象语义，连接到可计算的数据、研究、量化、组合、风险、决策与复盘能力，并用统一 `WorkflowRun` 保存执行事实。

本次升格以 WealthAtlas `WA-ARCH-20260809-04` 和 `WA-OPS-20260809-11` 为基线。WealthQuant 不被删除或稀释，而是作为 WealthOS 的量化能力模块继续负责因子、实验、回测、策略、信号与量化归因。

## 权威边界

| 层级 | 负责 | 不负责 |
| --- | --- | --- |
| WealthAtlas | 规则、方法、人的理解、正式研究语义和治理边界 | 运行状态、量化计算和交易执行事实 |
| WealthOS | 工作流运行、数据与计算事实、人工确认、审计、结果写入与回读 | 擅自改写规则、替代人的最终判断 |
| WealthQuant | WealthOS 内部的量化研究、验证、策略和信号能力 | 独立维护第二套用户流程或平台身份 |
| Human | 批准、拒绝、修订、手工动作和最终责任 | 把审批责任委托给自动化或 AI |

Zotero 继续保存原始来源，Obsidian 继续保存个人知识主库和正式规则，Notion 只承担适合协作的投影。WealthOS 保存数字运行事实，并通过稳定 ID、version、status、as-of 和 evidence 引用它们；禁止双写同一可变事实。

## 十一个一级能力域

Web 固定提供以下一级入口：

1. 今日
2. 工作流
3. 市场
4. 研究
5. 证券
6. 量化
7. 组合
8. 风险
9. 决策与复盘
10. 学习
11. 系统

这些入口是责任域，不是对后端服务数量的映射。现有路由逐步归入相应责任域，避免为“升格”进行高风险的一次性重写。

## WorkflowRun 核心契约

十一条正式工作流 `WA-WF-01..11` 统一创建 `WorkflowRun`。每次运行至少保存：

- `workflow_id`、`run_number`、对象身份与对象状态；
- 触发原因、预期产物、允许范围、完成标准与 `as_of`；
- 来源 ID、输入版本、未知项和唯一 `next_action`；
- 每个 `WorkflowTask` 的计划/实际执行者、执行模式、状态和完成证据；
- `WorkflowApproval` 的唯一确认问题、决定、理由和条件；
- 正式结果位置、对象 ID/version/status、写入状态和回读时间；
- 追加式 `WorkflowAuditEvent`。

状态机为：

```text
OPEN -> IN_REVIEW -> WAITING_HUMAN -> COMPLETED
                  \-> BLOCKED
任意未完成状态 -> CANCELLED
```

完成必须同时满足任务完成、待确认项清零、正式结果已写入并回读、结果对象身份与版本可追溯。自动化失败不得伪装成成功；需要人时进入 `WAITING_HUMAN` 并只提出一个明确问题。

## 渐进实施

当前第一阶段已经建立平台身份、十一个一级入口和 WorkflowRun 运行中心，同时完整保留原 WealthQuant 的稳定能力。后续按以下顺序收敛：

工程层以 `scripts/wealth-os`、`wealth-os-*` 新镜像和 `WEALTH_OS_PRODUCTION_ENV` 为新入口；
`wealth_quant` 数据库、制品路径、研究协议标识与 `wealth_quant_data` SDK 仍是受保护的量化模块和
历史数据兼容边界。Compose project name 涉及命名卷，不随品牌机械改名，原地升级必须采用显式迁移。

1. 把现有研究、组合、风险、交易和复盘运行投影到 WorkflowRun，而不是复制对象；
2. 为 Zotero、Obsidian、Notion 建立受控引用或写入适配器；
3. 让“今日”从统一运行状态生成跨域待办和恢复动作；
4. 补齐自动化授权、可观测性、恢复演练和 production 现场验收。

当前成熟度与缺口以[当前状态](../../../project/status.md)为准；技术拓扑以[系统架构](system-architecture.md)为准。
