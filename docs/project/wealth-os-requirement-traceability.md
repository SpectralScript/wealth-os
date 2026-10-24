# WealthOS 需求追踪矩阵

类型：产品到工程追踪表
状态：维护中
最后核验：2026-09-12
权威范围：`50_WealthOS/20_功能设计` 的 129 项需求到当前成熟度和开发阶段的方向性映射

需求标题和产品优先级来自：

```text
WealthAtlas/50_WealthOS/20_功能设计
```

详细产品语义仍以原文件为准。当前代码证据见[实现映射](wealth-os-implementation-map.md)，阶段范围见[开发计划](wealth-os-development-plan.md)，跨模块状态解释见[状态语义目录](wealth-os-state-semantics.md)，当前入口到最终 IA 的去向见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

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
- 每轮开发完成后同步状态、代码证据、测试证据和剩余差距。
- `STRONG` 不等于 `DONE`；必须用代表性样本完成产品验收。
- 一项需求可跨多个阶段完成，表中只列出主要阶段；每轮交付与验收以唯一开发计划为准。此次只重排计划引用，不把现有成熟度提升为已交付。
- 本矩阵保留完整产品需求，不代表全部需求均是运行平台首次发布的前置。模型、投资业务、连续模拟和 AI 的扩展范围以唯一计划为准；运行时、调用和可视化按核心主线先交付，阶段编号不表示必须依次完成。
- 新增或调整需求时必须同步登记索引、需求行和权威产品文件，并运行文末校验命令；不得只改总数。

## HOME：工作台

代码锚点：`dashboard_projection.py`、`api/v1/dashboard.py`、`features/dashboard/`。目标验收：OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| HOME-01 | 首页摘要 | P0 | PARTIAL | OS-P08 |
| HOME-02 | 需要处理 | P0 | PARTIAL | OS-P08 |
| HOME-03 | 风险摘要 | P0 | PARTIAL | OS-P07，OS-P08 |
| HOME-05 | 全局收件箱 | P0 | MISSING | OS-P08 |
| HOME-06 | 最近工作 | P1 | MISSING | OS-P08 |

## DATA：数据管理

代码锚点：`domain/data/`、`application/data/`、`api/v1/data_platform.py`、`features/data-platform/`。目标验收：OS-P02、OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| DATA-01 | 文件导入 | P0 | PARTIAL | OS-P07 |
| DATA-02 | 字段映射 | P0 | PARTIAL | OS-P07 |
| DATA-03 | 对象匹配 | P0 | STRONG/PARTIAL | OS-P02，OS-P07 |
| DATA-04 | 重复处理 | P0 | STRONG/PARTIAL | OS-P02，OS-P07 |
| DATA-05 | 时间管理 | P0 | STRONG | OS-P02 |
| DATA-06 | 版本血缘 | P0 | STRONG | OS-P02 |
| DATA-07 | 质量检查 | P0 | STRONG | OS-P02 |
| DATA-08 | 影响分析 | P1 | STRONG/PARTIAL | OS-P02 |
| DATA-09 | 数据目录 | P1 | STRONG | OS-P02 |
| DATA-10 | 查询导出 | P0 | STRONG/PARTIAL | OS-P02，OS-P08 |
| DATA-11 | 资料索引 | P0 | MISSING | OS-P07，OS-P08 |
| DATA-12 | 数据来源状态 | P1 | PARTIAL | OS-P02 |

## RES：投资研究

代码锚点：`models/research.py`、`models/news.py`、`models/watchlist.py`、`features/research/`。目标验收：OS-P07。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| RES-01 | 证券视图 | P0 | PARTIAL | OS-P07 |
| RES-02 | 关注列表 | P0 | STRONG/PARTIAL | OS-P07 |
| RES-03 | 研究资料处理 | P0 | PARTIAL | OS-P07 |
| RES-04 | 证据管理 | P0 | MISSING | OS-P07 |
| RES-05 | 研究项目 | P0 | MISSING | OS-P07 |
| RES-06 | 假设管理 | P0 | MISSING | OS-P07 |
| RES-07 | 财务估值 | P1 | PARTIAL | OS-P07 |
| RES-08 | 版本复核 | P0 | MISSING/PARTIAL | OS-P07 |
| RES-09 | 对象比较 | P1 | PARTIAL | OS-P07 |
| RES-11 | 量化引用 | P0 | PARTIAL | OS-P07 |
| RES-12 | 机会线索 | P1 | MISSING | OS-P07 |

## QNT：量化分析

代码锚点：`models/strategy.py`、`models/backtest.py`、`models/research.py`、研究隔离 Worker。目标验收：OS-P01、OS-P02、OS-P03、OS-P04、OS-P05、OS-P06、OS-P07。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| QNT-01 | 量化项目 | P0 | MISSING | OS-P03，OS-P04，OS-P05 |
| QNT-02 | 数据快照 | P0 | STRONG | OS-P02，OS-P03，OS-P04，OS-P05 |
| QNT-03 | 外部代码协作 | P0 | PARTIAL | OS-P04 |
| QNT-04 | 平台运行 | P0 | STRONG | OS-P01，OS-P04 |
| QNT-05 | 实验比较 | P0 | PARTIAL | OS-P03，OS-P04，OS-P05 |
| QNT-06 | 因子信号 | P1 | STRONG/PARTIAL | OS-P03 |
| QNT-07 | 策略回测 | P0 | STRONG | OS-P04 |
| QNT-08 | 组合研究计算 | P1 | PARTIAL | OS-P04，OS-P07 |
| QNT-09 | 模型验证 | P0 | STRONG/PARTIAL | OS-P05 |
| QNT-10 | 模型采用 | P0 | PARTIAL/MISALIGNED | OS-P05 |
| QNT-11 | 定期运行 | P1 | PARTIAL | OS-P06 |
| QNT-12 | 模型监控 | P0 | STRONG/PARTIAL | OS-P05，OS-P06 |

## PTF：组合管理

代码锚点：`models/portfolio.py`、`ledger.py`、`policy.py`、`rebalance.py`、`application/performance_data.py`。目标验收：OS-P07。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| PTF-01 | 资金目标 | P0 | MISSING/PARTIAL | OS-P07 |
| PTF-02 | 账户管理 | P0 | STRONG | OS-P07 |
| PTF-03 | 交易账本 | P0 | STRONG/MISALIGNED | OS-P07 |
| PTF-04 | 持仓计算 | P0 | STRONG | OS-P07 |
| PTF-05 | 组合配置 | P0 | PARTIAL | OS-P07 |
| PTF-06 | 目标偏离 | P0 | STRONG/PARTIAL | OS-P07 |
| PTF-07 | 绩效计算 | P0 | STRONG | OS-P07 |
| PTF-08 | 表现归因 | P0 | STRONG/PARTIAL | OS-P07 |
| PTF-09 | 组合情景 | P1 | PARTIAL | OS-P07 |
| PTF-10 | 再平衡候选 | P1 | STRONG/MISALIGNED | OS-P07 |
| PTF-11 | 账本对账 | P0 | STRONG/PARTIAL | OS-P07 |
| PTF-12 | 组合快照 | P0 | PARTIAL | OS-P07 |
| PTF-13 | 成本批次 | P1 | STRONG | OS-P07 |

## RSK：风险管理

代码锚点：RiskBudget/RiskSnapshot、RiskRule/RiskCheckResult、`application/risk_data.py`。目标验收：OS-P05、OS-P06、OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| RSK-01 | 组合暴露 | P0 | STRONG/PARTIAL | OS-P07 |
| RSK-02 | 市场风险 | P1 | PARTIAL | OS-P07 |
| RSK-03 | 流动性风险 | P0 | STRONG/PARTIAL | OS-P07 |
| RSK-04 | 投资论点风险 | P0 | MISSING | OS-P07 |
| RSK-05 | 模型风险 | P0 | PARTIAL | OS-P05，OS-P07 |
| RSK-06 | 规则检查 | P0 | STRONG | OS-P07 |
| RSK-07 | 警报管理 | P0 | PARTIAL | OS-P06，OS-P07，OS-P08 |
| RSK-08 | 风险情景 | P1 | PARTIAL | OS-P07 |
| RSK-09 | 风险阻断 | P0 | STRONG/MISALIGNED | OS-P07 |
| RSK-10 | 风险例外 | P0 | PARTIAL | OS-P07 |
| RSK-11 | 影响关系 | P1 | PARTIAL | OS-P07 |

## DEC：投资决策

当前已有 `/decisions/proposals` 与 `/decisions/external-facts` 工作区，并保留 RebalanceProposal 等相邻能力，但仍没有目标 Decision 聚合；`/decisions` 仅作为一级导航容器和路径前缀，不再对应页面。代码锚点：`apps/web/src/app/(main)/decisions/[workspace]/page.tsx`、`apps/web/src/features/decisions/`、`models/rebalance.py`、`models/order.py`。目标验收：OS-P07。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| DEC-01 | 机会管理 | P0 | MISSING | OS-P07 |
| DEC-02 | 材料汇总 | P0 | MISSING/PARTIAL | OS-P07 |
| DEC-03 | 完整性检查 | P0 | PARTIAL | OS-P07 |
| DEC-04 | 选项比较 | P0 | MISSING | OS-P07 |
| DEC-05 | 组合影响 | P0 | PARTIAL | OS-P07 |
| DEC-06 | 本人确认 | P0 | PARTIAL/MISALIGNED | OS-P07 |
| DEC-07 | 决策快照 | P0 | MISSING | OS-P07 |
| DEC-08 | 执行前核对 | P0 | PARTIAL/MISALIGNED | OS-P07 |
| DEC-09 | 外部事实录入 | P0 | PARTIAL | OS-P07 |
| DEC-10 | 执行对账 | P0 | STRONG/MISALIGNED | OS-P07 |
| DEC-11 | 决策复核 | P1 | MISSING | OS-P07 |

## REV：复盘

代码锚点：`models/review.py`、`application/reviews.py`、`features/review/`。目标验收：OS-P05、OS-P06、OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| REV-01 | 周期报告 | P0 | PARTIAL | OS-P07 |
| REV-02 | 决定回看 | P0 | PARTIAL | OS-P07 |
| REV-03 | 结果对照 | P0 | STRONG/PARTIAL | OS-P07 |
| REV-04 | 过程归因 | P1 | PARTIAL | OS-P07 |
| REV-05 | 反事实比较 | P1 | MISSING | OS-P07 |
| REV-06 | 模型回看 | P1 | PARTIAL | OS-P05，OS-P06，OS-P07 |
| REV-07 | 事件复盘 | P1 | MISSING/PARTIAL | OS-P07 |
| REV-08 | 后续行动 | P0 | PARTIAL | OS-P07，OS-P08 |
| REV-09 | 行动复核 | P0 | MISSING | OS-P07，OS-P08 |

## AI：AI 助手

当前没有正式 AI Gateway、领域模型、API 或前端 feature。目标验收：OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| AI-01 | 上下文问答 | P0 | MISSING | OS-P08 |
| AI-02 | 来源引用 | P0 | MISSING | OS-P08 |
| AI-03 | 候选生成 | P0 | MISSING | OS-P08 |
| AI-04 | 工具调用 | P1 | MISSING | OS-P08 |
| AI-05 | AI 长任务 | P1 | MISSING | OS-P08 |
| AI-06 | 模型路由 | P1 | MISSING | OS-P08 |
| AI-07 | 权限控制 | P0 | MISSING | OS-P08 |
| AI-08 | 候选写入 | P0 | MISSING | OS-P08 |
| AI-09 | AI 运行详情 | P0 | MISSING | OS-P08 |
| AI-10 | 评估反馈 | P1 | MISSING | OS-P08 |
| AI-11 | 降级路径 | P0 | MISSING/PARTIAL | OS-P08 |

## CONN：连接管理

当前 Source 能力较强，通用 Connection 缺失，BrokerConnection 与目标冲突。目标验收：OS-P01、OS-P02、OS-P04、OS-P06、OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| CONN-01 | 文件位置 | P0 | MISSING/PARTIAL | OS-P07 |
| CONN-02 | 数据源 | P1 | STRONG | OS-P02 |
| CONN-03 | 知识工具 | P0 | MISSING | OS-P07 |
| CONN-04 | 计算环境 | P0 | PARTIAL | OS-P01，OS-P04 |
| CONN-05 | AI 服务 | P1 | MISSING | OS-P08 |
| CONN-06 | 通知服务 | P1 | MISSING | OS-P08 |
| CONN-07 | 连接配置 | P0 | PARTIAL | OS-P02，OS-P07，OS-P08 |
| CONN-08 | 权限密钥 | P0 | PARTIAL/MISALIGNED | OS-P01，OS-P02，OS-P07，OS-P08 |
| CONN-09 | 同步策略 | P0 | STRONG/PARTIAL | OS-P02，OS-P06 |
| CONN-10 | 连接结果核对 | P0 | PARTIAL | OS-P02，OS-P07 |
| CONN-11 | 健康成本 | P1 | PARTIAL | OS-P02，OS-P07，OS-P08 |
| CONN-12 | 手工交接 | P0 | PARTIAL | OS-P07，OS-P08 |

## TASK：任务管理

代码锚点：`app/domain/task.py`、`app/schemas/task.py`、`app/domain/program_run.py` 与 `app/schemas/program_run.py` 已提供独立 Task/ProgramRun 领域契约；`app/domain/run_migration.py` 固定一次性历史映射，`app/application/task_list.py` 提供七视图，`app/application/task_detail.py` 提供普通任务详情，`app/application/task_advanced_detail.py` 以独立 `VIEW_ADVANCED` 权限提供 runner、AutomationPlan、attempt、checkpoint 和执行身份诊断且严格脱敏。Workflow 产品面已退役，ORM 仅待验证数据迁移；Job 仍承担当前执行。目标验收：OS-P01、OS-P04、OS-P06、OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| TASK-01 | 工作事项 | P0 | PARTIAL | OS-P08 |
| TASK-02 | 子任务 | P0 | PARTIAL | OS-P08 |
| TASK-03 | 程序运行 | P0 | STRONG/PARTIAL | OS-P01，OS-P06 |
| TASK-04 | 检查运行记录 | P0 | PARTIAL | OS-P01，OS-P08 |
| TASK-05 | 确认请求 | P0 | PARTIAL | OS-P07，OS-P08 |
| TASK-06 | 外部交接 | P0 | PARTIAL | OS-P07，OS-P08 |
| TASK-07 | 输入快照 | P0 | PARTIAL | OS-P01，OS-P04 |
| TASK-08 | 活动时间线 | P0 | PARTIAL | OS-P08 |
| TASK-09 | 运行安排 | P0 | STRONG/PARTIAL | OS-P06 |
| TASK-10 | 自动化计划 | P1 | PARTIAL | OS-P06 |
| TASK-11 | 任务提醒 | P1 | PARTIAL | OS-P08 |
| TASK-12 | 任务恢复 | P0 | PARTIAL | OS-P01，OS-P06，OS-P08 |

## SYS：平台公共功能

代码锚点：auth/session/audit、system/settings API、备份与运维脚本。目标验收：OS-P01、OS-P02、OS-P06、OS-P07、OS-P08。

| ID | 需求 | 优先级 | 当前 | 主要阶段 |
| --- | --- | --- | --- | --- |
| SYS-01 | 全局搜索 | P0 | MISSING | OS-P08 |
| SYS-02 | 通知 | P1 | MISSING/PARTIAL | OS-P08 |
| SYS-03 | 运行健康 | P0 | PARTIAL | OS-P01，OS-P06，OS-P08 |
| SYS-04 | 个人设置 | P0 | PARTIAL | OS-P08 |
| SYS-05 | 首次设置 | P0 | MISSING | OS-P01，OS-P02，OS-P07 |
| SYS-06 | 身份会话 | P0 | STRONG/PARTIAL | OS-P01，OS-P08 |
| SYS-07 | 数据便携 | P0 | PARTIAL | OS-P08 |
| SYS-08 | 备份恢复 | P0 | STRONG/PARTIAL | OS-P08 |
| SYS-09 | 活动记录 | P0 | PARTIAL | OS-P01，OS-P08 |
| SYS-10 | 运行诊断 | P0 | PARTIAL | OS-P01，OS-P08 |

## 阶段覆盖检查

本表只聚合需求到新计划的映射，不另行定义阶段顺序或出口。每个阶段的进入条件、开发轮次和验收以[开发计划](wealth-os-development-plan.md)为准。

| 大阶段 | 主要关联需求 | 对应产品交付 |
| --- | --- | --- |
| OS-P01 | QNT-04、TASK-03/04/07/12、CONN-04/08、SYS-03/05/06/09/10 | 新版 WealthQuant 准入、调用边界、ProgramRun 和执行恢复基座 |
| OS-P02 | DATA-03..10/12、QNT-02、CONN-02/07..11、SYS-05 | 数据来源、输入版本、质量、Snapshot 和查询回执工作台 |
| OS-P03 | QNT-01/02/05/06 | 因子定义引用、计算运行、诊断图表与因子比较 |
| OS-P04 | QNT-01..05/07/08、CONN-04、TASK-07 | 策略配置、执行、回测、结果解释与复现 |
| OS-P05 | QNT-01/02/05/09/10/12、RSK-05、REV-06 | 模型运行、验证、实验比较和人工采用 |
| OS-P06 | QNT-11/12、RSK-07、REV-06、CONN-09、TASK-03/09/10/12、SYS-03 | 周期运行、去重恢复、模拟跟踪和偏差监控 |
| OS-P07 | RES、PTF、RSK、DEC、REV、DATA-01..04/11、CONN-01/03/07/08/10..12、TASK-05/06、SYS-05 | 研究证据、可信组合、业务风险、人工决定、外部事实与复盘 |
| OS-P08 | HOME、AI、SYS、DATA-10/11、REV-08/09、CONN-05..08/11/12、TASK-01/02/04..06/08/11/12 | 统一工作台、人工事项、通知搜索、可选 AI、导出恢复与发布 |

共享需求按对应轮次的实际范围验收；前置阶段只交付其中一部分时不得标记整项完成。产品优先级继续保留，调整范围时明确延期部分、替代路径和影响。

## 台账校验

仓库内校验不依赖个人目录，检查 12 个命名空间、129 个唯一 ID、登记索引、状态、优先级、负责人、代码证据和主要阶段：

```bash
python3 scripts/verify_wealth_os_requirements.py
```

有权威产品目录时再执行来源对照，额外验证 ID、标题和优先级与 12 份产品文件完全一致：

```bash
python3 scripts/verify_wealth_os_requirements.py \
  --source-root "/path/to/WealthAtlas/50_WealthOS/20_功能设计"
```
