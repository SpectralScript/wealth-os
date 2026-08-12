# WealthOS 需求追踪矩阵

类型：产品到工程追踪表
状态：维护中
最后核验：2026-08-12
权威范围：`50_WealthOS/20_功能设计` 的 129 项需求到当前成熟度、开发主计划任务和验收阶段的映射

需求标题和产品优先级来自：

```text
/Users/dengcy/Documents/投资理财/WealthAtlas/50_WealthOS/20_功能设计
```

详细产品语义仍以原文件为准。当前代码证据见[实现映射](wealth-os-implementation-map.md)，任务定义见[开发主计划](wealth-os-development-plan.md)，跨模块状态解释见[状态语义目录](wealth-os-state-semantics.md)，当前入口到最终 IA 的去向见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

## 需求登记索引

产品来源根目录使用逻辑路径 `WealthAtlas/50_WealthOS/20_功能设计`，不写入个人设备的绝对路径。下表按需求 ID 前缀登记产品来源、当前代码证据和需求负责人；后续各需求行继承同前缀登记项，三者共同构成该需求的回链信息。需求负责人是维护需求语义、状态和验收证据的产品模块角色，不等同于某次实现任务的执行人；执行人仍在对应任务和检查点中记录。

| ID 前缀 | 产品来源 | 当前代码证据 | 需求负责人 | 需求数 |
| --- | --- | --- | --- | ---: |
| HOME | `01_工作台.md#功能清单` | [工作台实现映射](wealth-os-implementation-map.md#工作台homepartial) | 工作台模块负责人 | 5 |
| DATA | `02_数据管理.md#功能清单` | [数据管理实现映射](wealth-os-implementation-map.md#数据管理datastrong) | 数据管理模块负责人 | 12 |
| RES | `03_投资研究.md#功能清单` | [投资研究实现映射](wealth-os-implementation-map.md#投资研究respartial) | 投资研究模块负责人 | 11 |
| QNT | `04_量化分析.md#功能清单` | [量化分析实现映射](wealth-os-implementation-map.md#量化分析qntstrongpartial) | 量化分析模块负责人 | 12 |
| PTF | `05_组合管理.md#功能清单` | [组合管理实现映射](wealth-os-implementation-map.md#组合管理ptfstrongpartial) | 组合管理模块负责人 | 13 |
| RSK | `06_风险管理.md#功能清单` | [风险管理实现映射](wealth-os-implementation-map.md#风险管理rskstrongpartial) | 风险管理模块负责人 | 11 |
| DEC | `07_投资决策.md#功能清单` | [投资决策实现映射](wealth-os-implementation-map.md#投资决策decmissingpartial) | 投资决策模块负责人 | 11 |
| REV | `08_复盘.md#功能清单` | [复盘实现映射](wealth-os-implementation-map.md#复盘revpartial) | 复盘模块负责人 | 9 |
| AI | `09_AI助手.md#功能清单` | [AI 助手实现映射](wealth-os-implementation-map.md#ai-助手aimissing) | AI 助手模块负责人 | 11 |
| CONN | `10_连接管理.md#功能清单` | [连接管理实现映射](wealth-os-implementation-map.md#连接管理connpartialmisaligned) | 连接管理模块负责人 | 12 |
| TASK | `11_任务管理.md#功能清单` | [任务管理实现映射](wealth-os-implementation-map.md#任务管理taskpartialmisaligned) | 任务管理模块负责人 | 12 |
| SYS | `12_平台公共功能.md#功能清单` | [平台公共功能实现映射](wealth-os-implementation-map.md#平台公共功能syspartial) | 平台公共功能负责人 | 10 |

代码证据描述当前仓库事实而非完成证明。`MISSING` 需求的证据会明确指向“没有目标实现”的审计结论，相邻实现不得因此冒充已交付能力。

## 状态与维护规则

| 状态 | 含义 |
| --- | --- |
| STRONG | 已有较完整工程能力，但仍须按该需求验收 |
| PARTIAL | 有相邻实现，目标对象、状态、入口或异常闭环不完整 |
| MISSING | 没有目标事实所有者或用户闭环 |
| MISALIGNED | 当前实现与产品边界/IA 冲突，必须迁移或退役 |

- `P0/P1` 是产品资料中的优先级，不等于开发计划阶段号。
- 每次完成 `Txx` 后同步状态、代码证据、测试证据和剩余差距。
- `STRONG` 不等于 `DONE`；必须用代表性样本完成产品验收。
- 一项需求可由多个任务共同完成，表中列出主要交付任务。
- 新增或调整需求时必须同步登记索引、需求行和权威产品文件，并运行文末校验命令；不得只改总数。

## HOME：工作台

代码锚点：`dashboard_projection.py`、`api/v1/dashboard.py`、`features/dashboard/`。目标验收：P02-G04。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| HOME-01 | 首页摘要 | P0 | PARTIAL | P01-G01-T03，P02-G04-T01/T02/T05 |
| HOME-02 | 需要处理 | P0 | PARTIAL | P01-G02-T04，P02-G04-T03/T04 |
| HOME-03 | 风险摘要 | P0 | PARTIAL | P02-G04-T01/T03，P05-G02-T02/T05 |
| HOME-05 | 全局收件箱 | P0 | MISSING | P01-G03-T03/T04，P02-G04-T04 |
| HOME-06 | 最近工作 | P1 | MISSING | P01-G03-T01/T02，P02-G04-T01 |

## DATA：数据管理

代码锚点：`domain/data/`、`application/data/`、`api/v1/data_platform.py`、`features/data-platform/`。目标验收：P02-G02/G05。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| DATA-01 | 文件导入 | P0 | PARTIAL | P00-G03-T01/T02，P02-G02-T01/T02/T06 |
| DATA-02 | 字段映射 | P0 | PARTIAL | P02-G02-T01/T03/T05 |
| DATA-03 | 对象匹配 | P0 | STRONG/PARTIAL | P02-G02-T04，P02-G03-T01 |
| DATA-04 | 重复处理 | P0 | STRONG/PARTIAL | P02-G02-T02/T06/T09 |
| DATA-05 | 时间管理 | P0 | STRONG | P00-G01-T04，P02-G05-T01 |
| DATA-06 | 版本血缘 | P0 | STRONG | P02-G05-T01/T02/T04 |
| DATA-07 | 质量检查 | P0 | STRONG | P02-G05-T01/T05 |
| DATA-08 | 影响分析 | P1 | STRONG/PARTIAL | P02-G05-T04，P03-G04-T03 |
| DATA-09 | 数据目录 | P1 | STRONG | P02-G05-T01/T02 |
| DATA-10 | 查询导出 | P0 | STRONG/PARTIAL | P02-G05-T02，P07-G02-T01/T02 |
| DATA-11 | 资料索引 | P0 | MISSING | P03-G01-T01/T02，P03-G03-T03 |
| DATA-12 | 数据来源状态 | P1 | PARTIAL | P02-G05-T03/T05，P03-G03-T01/T02 |

## RES：投资研究

代码锚点：`models/research.py`、`models/news.py`、`models/watchlist.py`、`features/research/`。目标验收：P03。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| RES-01 | 证券视图 | P0 | PARTIAL | P03-G02-T02，P03-G04-T03 |
| RES-02 | 关注列表 | P0 | STRONG/PARTIAL | P03-G02-T01/T02，P03-G04-T01 |
| RES-03 | 研究资料处理 | P0 | PARTIAL | P03-G02-T03/T04，P03-G03-T03/T04 |
| RES-04 | 证据管理 | P0 | MISSING | P03-G01-T01/T02，P03-G02-T04 |
| RES-05 | 研究项目 | P0 | MISSING | P00-G03-T03，P03-G01-T01，P03-G02-T01/T02 |
| RES-06 | 假设管理 | P0 | MISSING | P03-G01-T01/T03，P03-G02-T05 |
| RES-07 | 财务估值 | P1 | PARTIAL | P03-G02-T02/T07，P04-G02-T06 |
| RES-08 | 版本复核 | P0 | MISSING/PARTIAL | P03-G01-T03/T04，P03-G02-T06 |
| RES-09 | 对象比较 | P1 | PARTIAL | P03-G04-T01/T03 |
| RES-11 | 量化引用 | P0 | PARTIAL | P03-G01-T04，P04-G02-T06，P04-G03-T05 |
| RES-12 | 机会线索 | P1 | MISSING | P03-G02-T06，P05-G04-T01/T02 |

## QNT：量化分析

代码锚点：`models/strategy.py`、`models/backtest.py`、`models/research.py`、研究隔离 Worker。目标验收：P04。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| QNT-01 | 量化项目 | P0 | MISSING | P04-G01-T01，P04-G02-T01 |
| QNT-02 | 数据快照 | P0 | STRONG | P04-G01-T02/T03/T05 |
| QNT-03 | 外部代码协作 | P0 | PARTIAL | P03-G03-T01/T02，P04-G01-T02，P04-G04-T02 |
| QNT-04 | 平台运行 | P0 | STRONG | P04-G01-T04，P04-G02-T02/T03 |
| QNT-05 | 实验比较 | P0 | PARTIAL | P04-G02-T04/T05/T06 |
| QNT-06 | 因子信号 | P1 | STRONG/PARTIAL | P04-G01-T01，P04-G03-T01/T02 |
| QNT-07 | 策略回测 | P0 | STRONG | P04-G01-T02/T05，P04-G02-T02/T04 |
| QNT-08 | 组合研究计算 | P1 | PARTIAL | P04-G02-T04/T06，P04-G03-T05 |
| QNT-09 | 模型验证 | P0 | STRONG/PARTIAL | P04-G01-T05，P04-G03-T01/T02 |
| QNT-10 | 模型采用 | P0 | PARTIAL/MISALIGNED | P04-G03-T01/T03，P04-G04-T01 |
| QNT-11 | 定期运行 | P1 | PARTIAL | P01-G02-T02/T08，P04-G03-T04，P04-G04-T03 |
| QNT-12 | 模型监控 | P0 | STRONG/PARTIAL | P04-G03-T04，P05-G02-T05 |

## PTF：组合管理

代码锚点：`models/portfolio.py`、`ledger.py`、`policy.py`、`rebalance.py`、`application/performance_data.py`。目标验收：P02-G02/G03、P05-G01/G03/G05。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| PTF-01 | 资金目标 | P0 | MISSING/PARTIAL | P02-G01-T03/T04，P05-G01-T02 |
| PTF-02 | 账户管理 | P0 | STRONG | P02-G01-T04，P02-G02-T08，P05-G01-T01 |
| PTF-03 | 交易账本 | P0 | STRONG/MISALIGNED | P02-G03-T01/T04/T05，P05-G05-T01/T06 |
| PTF-04 | 持仓计算 | P0 | STRONG | P02-G03-T02/T03/T06，P05-G01-T01 |
| PTF-05 | 组合配置 | P0 | PARTIAL | P02-G03-T03，P05-G01-T01/T02 |
| PTF-06 | 目标偏离 | P0 | STRONG/PARTIAL | P05-G01-T02/T03，P05-G03-T02 |
| PTF-07 | 绩效计算 | P0 | STRONG | P05-G01-T01/T04/T05，P06-G01-T03 |
| PTF-08 | 表现归因 | P0 | STRONG/PARTIAL | P05-G01-T01，P06-G01-T03/T05 |
| PTF-09 | 组合情景 | P1 | PARTIAL | P05-G02-T02/T06，P06-G01-T03 |
| PTF-10 | 再平衡候选 | P1 | STRONG/MISALIGNED | P05-G03-T01/T02/T03/T06 |
| PTF-11 | 账本对账 | P0 | STRONG/PARTIAL | P02-G02-T07/T08，P05-G05-T04/T05/T06 |
| PTF-12 | 组合快照 | P0 | PARTIAL | P02-G03-T01/T03，P05-G04-T02/T05 |
| PTF-13 | 成本批次 | P1 | STRONG | P02-G03-T01/T06，P05-G01-T05 |

## RSK：风险管理

代码锚点：RiskBudget/RiskSnapshot、RiskRule/RiskCheckResult、`application/risk_data.py`。目标验收：P05-G02。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| RSK-01 | 组合暴露 | P0 | STRONG/PARTIAL | P05-G02-T01/T02 |
| RSK-02 | 市场风险 | P1 | PARTIAL | P05-G02-T01/T02/T06 |
| RSK-03 | 流动性风险 | P0 | STRONG/PARTIAL | P05-G02-T01/T02，P05-G03-T02 |
| RSK-04 | 投资论点风险 | P0 | MISSING | P03-G02-T05/T06，P05-G02-T05 |
| RSK-05 | 模型风险 | P0 | PARTIAL | P04-G03-T04，P05-G02-T05 |
| RSK-06 | 规则检查 | P0 | STRONG | P05-G02-T01/T04/T06 |
| RSK-07 | 警报管理 | P0 | PARTIAL | P01-G03-T03/T04，P05-G02-T04 |
| RSK-08 | 风险情景 | P1 | PARTIAL | P05-G02-T02/T06 |
| RSK-09 | 风险阻断 | P0 | STRONG/MISALIGNED | P05-G02-T04，P05-G04-T03/T04 |
| RSK-10 | 风险例外 | P0 | PARTIAL | P05-G02-T04/T06 |
| RSK-11 | 影响关系 | P1 | PARTIAL | P05-G02-T05，P03-G04-T03 |

## DEC：投资决策

当前已有 `/decisions` canonical 壳层与只读外部事实入口，并保留 RebalanceProposal 等相邻能力，但仍没有目标 Decision 聚合；旧 OrderPlan 前端不再作为兼容产品面。代码锚点：`apps/web/src/app/(main)/decisions/page.tsx`、`apps/web/src/features/decisions/`、`models/rebalance.py`、`models/order.py`。目标验收：P05-G03/G04/G05。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| DEC-01 | 机会管理 | P0 | MISSING | P03-G02-T06，P05-G04-T01 |
| DEC-02 | 材料汇总 | P0 | MISSING/PARTIAL | P05-G03-T03，P05-G04-T02 |
| DEC-03 | 完整性检查 | P0 | PARTIAL | P05-G03-T03，P05-G04-T03 |
| DEC-04 | 选项比较 | P0 | MISSING | P05-G03-T04，P05-G04-T03 |
| DEC-05 | 组合影响 | P0 | PARTIAL | P05-G03-T02/T03，P05-G04-T02 |
| DEC-06 | 本人确认 | P0 | PARTIAL/MISALIGNED | P05-G03-T05，P05-G04-T04 |
| DEC-07 | 决策快照 | P0 | MISSING | P05-G04-T02/T05 |
| DEC-08 | 执行前核对 | P0 | PARTIAL/MISALIGNED | P05-G04-T03/T06，P05-G05-T02 |
| DEC-09 | 外部事实录入 | P0 | PARTIAL | P05-G05-T01/T03/T04 |
| DEC-10 | 执行对账 | P0 | STRONG/MISALIGNED | P05-G05-T04/T05/T06 |
| DEC-11 | 决策复核 | P1 | MISSING | P05-G04-T05，P06-G01-T02/T04 |

## REV：复盘

代码锚点：`models/review.py`、`application/reviews.py`、`features/review/`。目标验收：P06-G01。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| REV-01 | 周期报告 | P0 | PARTIAL | P06-G01-T02/T03/T07 |
| REV-02 | 决定回看 | P0 | PARTIAL | P06-G01-T02/T04 |
| REV-03 | 结果对照 | P0 | STRONG/PARTIAL | P06-G01-T03/T04 |
| REV-04 | 过程归因 | P1 | PARTIAL | P06-G01-T03/T05 |
| REV-05 | 反事实比较 | P1 | MISSING | P06-G01-T05 |
| REV-06 | 模型回看 | P1 | PARTIAL | P04-G03-T04，P06-G01-T05 |
| REV-07 | 事件复盘 | P1 | MISSING/PARTIAL | P06-G01-T02/T05/T08 |
| REV-08 | 后续行动 | P0 | PARTIAL | P06-G01-T06 |
| REV-09 | 行动复核 | P0 | MISSING | P06-G01-T06/T07 |

## AI：AI 助手

当前没有正式 AI Gateway、领域模型、API 或前端 feature。目标验收：P06-G02/G03。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| AI-01 | 上下文问答 | P0 | MISSING | P06-G03-T01/T02 |
| AI-02 | 来源引用 | P0 | MISSING | P06-G02-T01/T04，P06-G03-T02 |
| AI-03 | 候选生成 | P0 | MISSING | P06-G02-T01/T04，P06-G03-T03/T05 |
| AI-04 | 工具调用 | P1 | MISSING | P06-G02-T02/T03，P06-G03-T04 |
| AI-05 | AI 长任务 | P1 | MISSING | P01-G02-T02，P06-G02-T01，P06-G03-T06 |
| AI-06 | 模型路由 | P1 | MISSING | P06-G02-T02/T03 |
| AI-07 | 权限控制 | P0 | MISSING | P06-G02-T02/T06 |
| AI-08 | 候选写入 | P0 | MISSING | P06-G02-T04/T05/T06 |
| AI-09 | AI 运行详情 | P0 | MISSING | P06-G02-T01/T03，P06-G03-T06 |
| AI-10 | 评估反馈 | P1 | MISSING | P06-G02-T05，P06-G04-T01 |
| AI-11 | 降级路径 | P0 | MISSING/PARTIAL | P06-G03-T07，P06-G04-T02 |

## CONN：连接管理

当前 Source 能力较强，通用 Connection 缺失，BrokerConnection 与目标冲突。目标验收：P03-G03、P07-G03。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| CONN-01 | 文件位置 | P0 | MISSING/PARTIAL | P03-G03-T01/T02，P02-G02-T01 |
| CONN-02 | 数据源 | P1 | STRONG | P02-G05-T03，P03-G03-T01/T02 |
| CONN-03 | 知识工具 | P0 | MISSING | P03-G03-T03/T04 |
| CONN-04 | 计算环境 | P0 | PARTIAL | P03-G03-T01/T02，P04-G04-T02 |
| CONN-05 | AI 服务 | P1 | MISSING | P06-G02-T02/T03 |
| CONN-06 | 通知服务 | P1 | MISSING | P01-G03-T03/T04，P06-G04-T03 |
| CONN-07 | 连接配置 | P0 | PARTIAL | P03-G03-T01/T02/T05 |
| CONN-08 | 权限密钥 | P0 | PARTIAL/MISALIGNED | P03-G03-T01/T05/T07，P07-G03-T02 |
| CONN-09 | 同步策略 | P0 | STRONG/PARTIAL | P01-G02-T02，P03-G03-T06 |
| CONN-10 | 连接结果核对 | P0 | PARTIAL | P03-G03-T05/T06 |
| CONN-11 | 健康成本 | P1 | PARTIAL | P03-G03-T02/T05，P07-G05-T03 |
| CONN-12 | 手工交接 | P0 | PARTIAL | P05-G05-T02/T03，P07-G02-T01/T02 |

## TASK：任务管理

代码锚点：`app/domain/task.py`、`app/schemas/task.py`、`app/domain/program_run.py` 与 `app/schemas/program_run.py` 已提供独立 Task/ProgramRun 领域契约；`app/domain/run_migration.py` 固定一次性历史映射，`app/application/task_list.py` 提供七视图，`app/application/task_detail.py` 提供普通任务详情，`app/application/task_advanced_detail.py` 以独立 `VIEW_ADVANCED` 权限提供 runner、AutomationPlan、attempt、checkpoint 和执行身份诊断且严格脱敏。Workflow 产品面已退役，ORM 仅待验证数据迁移；Job 仍承担当前执行。目标验收：P01-G02。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| TASK-01 | 工作事项 | P0 | PARTIAL | P01-G02-T01/T04 |
| TASK-02 | 子任务 | P0 | PARTIAL | P01-G02-T01/T03/T05 |
| TASK-03 | 程序运行 | P0 | STRONG/PARTIAL | P01-G02-T02/T03/T05 |
| TASK-04 | 检查运行记录 | P0 | PARTIAL | P01-G02-T05/T06 |
| TASK-05 | 确认请求 | P0 | PARTIAL | P01-G02-T05/T07 |
| TASK-06 | 外部交接 | P0 | PARTIAL | P01-G02-T01/T05，P05-G05-T02 |
| TASK-07 | 输入快照 | P0 | PARTIAL | P01-G02-T05/T06，P04-G01-T02 |
| TASK-08 | 活动时间线 | P0 | PARTIAL | P01-G02-T05，P01-G03-T06 |
| TASK-09 | 运行安排 | P0 | STRONG/PARTIAL | P01-G02-T07/T08 |
| TASK-10 | 自动化计划 | P1 | PARTIAL | P01-G02-T02/T08，P04-G04-T03 |
| TASK-11 | 任务提醒 | P1 | PARTIAL | P01-G03-T03/T04，P06-G01-T07 |
| TASK-12 | 任务恢复 | P0 | PARTIAL | P01-G02-T07/T08 |

## SYS：平台公共功能

代码锚点：auth/session/audit、system/settings API、备份与运维脚本。目标验收：P01-G03、P02-G01、P07。

| ID | 需求 | 优先级 | 当前 | 主要任务 |
| --- | --- | --- | --- | --- |
| SYS-01 | 全局搜索 | P0 | MISSING | P01-G03-T01/T02，P03-G04-T01 |
| SYS-02 | 通知 | P1 | MISSING/PARTIAL | P01-G03-T03/T04，P05-G02-T04 |
| SYS-03 | 运行健康 | P0 | PARTIAL | P01-G03-T07，P07-G05-T03 |
| SYS-04 | 个人设置 | P0 | PARTIAL | P02-G01-T03，P07-G03-T02 |
| SYS-05 | 首次设置 | P0 | MISSING | P02-G01-T01/T02/T03/T04/T05，P02-G02-T08 |
| SYS-06 | 身份会话 | P0 | STRONG/PARTIAL | P07-G03-T01/T02 |
| SYS-07 | 数据便携 | P0 | PARTIAL | P07-G02-T01/T02 |
| SYS-08 | 备份恢复 | P0 | STRONG/PARTIAL | P00-G04-T05，P07-G02-T03/T04/T06 |
| SYS-09 | 活动记录 | P0 | PARTIAL | P01-G03-T06，P07-G03-T04 |
| SYS-10 | 运行诊断 | P0 | PARTIAL | P01-G03-T07，P07-G03-T03 |

## 阶段覆盖检查

| 阶段 | 必须关闭的需求域 | 阶段退出证据 |
| --- | --- | --- |
| P00 | 全局边界与基线 | 需求矩阵、代码调用图、样本、绿色测试基线 |
| P01 | TASK、SYS-01/02/03/09/10、HOME 入口基础 | 最终 IA、Task/ProgramRun 契约、搜索/通知骨架 |
| P02 | HOME、DATA、PTF-01..05/07/08/11..13、SYS-04/05 | 空系统到可信组合、工作台日常旅程 |
| P03 | RES、CONN-01..04/07..12、DATA-11/12 | 研究项目—证据—假设—结论和知识连接 |
| P04 | QNT | 可复现运行、比较、采用和监控 |
| P05 | PTF-06/09/10、RSK、DEC | 建议—决定—手工交接—事实对账闭环 |
| P06 | REV、AI | 当时可知复盘、受控 AI 候选和反馈 |
| P07 | SYS-06..10、CONN 安全与长期运行 | 迁移、导出、备份恢复、安全和发布证据 |

一个阶段只有在其 P0 需求具备代表性样本、异常恢复和用户验收证据后才能退出；P1 需求可以经用户决策延期，但必须记录替代路径和影响。

## 台账校验

仓库内校验不依赖个人目录，检查 12 个命名空间、129 个唯一 ID、登记索引、状态、优先级、负责人、代码证据和主要任务：

```bash
python3 scripts/verify_wealth_os_requirements.py
```

有权威产品目录时再执行来源对照，额外验证 ID、标题和优先级与 12 份产品文件完全一致：

```bash
python3 scripts/verify_wealth_os_requirements.py \
  --source-root "/path/to/WealthAtlas/50_WealthOS/20_功能设计"
```
