# WealthOS 开发计划

类型：唯一当前开发计划
状态：维护中
最后核验：2026-08-23
权威范围：WealthOS 的产品交付顺序、平台职责、阶段出口、三工程依赖和持续工程门禁

本文是 WealthOS 仓库唯一有效的开发计划，只保留 `OS-P01—OS-P07` 一级主阶段及其 `OS-Pxx-Sxx` 二级子阶段，不得再建立并行的开发阶段轨道。`status.md` 只记录当前实现事实，M0—M6 文档和迁移文档只保存已关闭证据，均不得产生新的阶段、优先级或“下一步”。阶段内的具体工作使用 issue、PR 或当轮任务描述，不进入长期计划。

`OS-P01–OS-P07` 仅用于安排实现顺序、定义工程边界和验收出口，不是用户的投资理财步骤、产品内的业务状态，也不表示各模块只能按编号顺序使用。历史计划、完成流水和验证记录通过 Git、PR、CI 与发布制品查询，不在仓库文档中重复维护。

当前实现事实见[当前状态](status.md)，稳定产品边界见[产品边界](../overview/product-boundaries.md)，量化方法和默认参数见[量化框架](../reference/quant-frameworks.md)。

量化核心由独立 `wealth-quant` 纯 Python 库开发：可直接运行或导入，但不是后端进程且不提供 HTTP API；WealthOS 只在自身进程内通过 Python public contract 单向集成。Agent 运行由基于成熟 Agent framework 的独立 `wealth-agent` 服务进程负责，WealthOS 只通过版本化 HTTP/队列协议调用，禁止把 `wealth_agent` 嵌入平台进程。

## 阶段编码规范

三份开发计划共用同一套两级阶段语法：

| 层级 | 格式 | WealthOS 示例 | WealthQuant 示例 | WealthAgent 示例 | 用途 |
| --- | --- | --- | --- | --- | --- |
| 一级主阶段 | `<工程>-P<两位序号>` | `OS-P01` | `WQ-P02` | `WA-P01` | 表示一个有独立目标、进入条件和出口的路线阶段 |
| 二级子阶段 | `<主阶段>-S<两位序号>` | `OS-P01-S03` | `WQ-P02-S06` | `WA-P03-S02` | 表示主阶段内可独立验收的能力单元 |

`OS` 表示 WealthOS，`WQ` 表示 WealthQuant，`WA` 表示 WealthAgent；主阶段和子阶段均从 `01` 连续编号。当前计划只允许这两级阶段，子阶段不得继续嵌套，也不再使用旧 `OS01.1/Q02.3`、`G` 关口或 `R` 切片作为阶段编码。

issue/PR 属于执行记录，不是第三级阶段。需要建议编号时使用 `<主阶段>-I<三位序号>`，例如 `OS-P01-I001`、`WQ-P02-I003`、`WA-P01-I001`；一个 issue 必须归属一个主阶段和至少一个明确子阶段。验收关口、波次和证据包使用名称表达，不创建新的阶段编码。旧编号只允许保留在已关闭历史文档和 Git 记录中，当前路线、状态、issue 与新文档一律使用新编码。

| 旧用途 | 旧示例 | 新示例 | 处置 |
| --- | --- | --- | --- |
| WealthOS 主阶段 | `OS01` | `OS-P01` | 一次性改名 |
| WealthOS 工作包 | `OS01.3` | `OS-P01-S03` | 提升为正式二级子阶段 |
| WealthOS 执行切片 | `OS01-R1` | `OS-P01-I001` | 改为 issue，不再属于阶段层级 |
| WealthQuant 主阶段 | `Q02` | `WQ-P02` | 增加工程前缀并一次性改名 |
| WealthQuant 工作包 | `Q02.6` | `WQ-P02-S06` | 提升为正式二级子阶段 |
| WealthQuant 关口/任务 | `Q02-G3`、`WQ-Q02-004` | “目标存储恢复”关口、`WQ-P02-I004` | 关口不编号为阶段，任务改为 issue |
| WealthAgent 新阶段 | 无 | `WA-P01`、`WA-P01-S01` | 新工程直接采用统一两级编码，无历史编号迁移 |

## 规划原则

- 先完成数据、量化、研究、组合和决策等核心投资能力，再建设跨模块效率工具和 AI。
- 每个阶段必须形成不依赖后续阶段也可操作、可验证、可恢复的结果。
- 符合目标架构的现有能力直接复用；需要调整的能力在目标模块中改造；被替代的路径在完成数据核验后删除。
- 不在 WealthOS 新增量化公共 Python 门面、L1—L4 核心或算法实现；这些能力进入 WealthQuant，平台只新增内部用例和 adapter。
- 不在 WealthOS 实现或嵌入 Agent 推理循环、provider/tool runtime；这些能力进入独立 WealthAgent 进程，平台只维护远程 client、业务治理和失败恢复。
- 不为已退役路径新增 redirect、alias、兼容 API、dual-read 或 dual-write。
- 表结构、API、页面、交互和参数在进入具体开发轮次时确认；长期路线不保存任务级设计。
- 用户始终拥有投资决定。系统不得登录券商、调用券商写接口、自动下单或让 AI 修改确定性事实。

## 三工程职责边界

| 领域 | WealthQuant 唯一负责 | WealthAgent 唯一负责 | WealthOS 唯一负责 |
| --- | --- | --- | --- |
| 数据与量化事实 | 来源执行、Raw/Canonical/PIT、L1—L4 Snapshot、实验、模型、回测、风险、优化、manifest 和 artifact | 只通过公开 API 调用并传播稳定引用，不复制算法或 payload | 来源连接、权限、调度、目录投影、QuantProject、业务上下文、人工采用和审计 |
| Agent 技术运行 | 提供可选量化工具所需 public contract | 独立服务协议、有界循环、provider/tool adapter、执行轨迹、工具回执、引用和技术评估 | AIRequest、ProgramRun、远程 client、用途/预算/隐私政策、服务准入和失败恢复 |
| 投资研究与 AI | 提供可引用 Snapshot/Run/Artifact，不拥有 AI 业务事实 | 生成待校验技术候选，不拥有 Evidence、Conclusion、Decision 或处置状态 | ResearchProject、Evidence、Conclusion、AIRequest、AICandidate、HumanDisposition 和正确 owner 的草稿转换 |
| 组合、风险与决定 | 纯数值风险、归因、约束优化、可复现证据和 PaperPortfolio | 可解释引用，不能写真实账户、建议、决定或交易 | 真实账户、账本、业务 RiskSnapshot、AdjustmentProposal、Decision、Outcome、核验和复盘 |
| 接口与发布 | 仅 Python API/CLI、wheel/sdist 和量化 release manifest；无 HTTP/API 服务 | 成熟 Agent framework、HTTP/队列协议、健康探针、OCI image、Agent release manifest 和 conformance kit | Web/HTTP API、平台队列、服务发现、secret 注入、制品固定、部署准入、备份和回滚决定 |

以下边界没有例外：WealthOS 可在自身进程内导入 WealthQuant Python public API，但只能通过版本化进程协议调用 WealthAgent；WealthAgent 不导入 WealthOS，可选 Quant adapter 只在 Agent 进程内导入 WealthQuant Python public API；WealthQuant 不导入任何上层工程，也不提供远程服务。WealthOS 不实现第二套量化算法或 Agent runtime，Agent 不写平台业务事实，Quant 不读取平台数据库。物理上共用主机、对象存储或 Worker 挂载不改变事实 owner。

### 职责判定规则

新增能力不按“代码放在哪里方便”判定归属，而依次回答以下问题：

1. 该结果能否只依赖显式数据、定义、参数、代码、环境和随机性，在没有用户、权限、审批或 Web 的环境中复现？如果能，计算、技术状态和不可变制品归 WealthQuant。
2. 该能力是否属于模型回合、工具选择、上下文执行、调用轨迹或 Agent 技术评估，且可脱离用户业务状态运行？如果是，进程协议和技术执行归 WealthAgent。
3. 该事实是否表达“谁可以做、何时发起、为何采用、对哪个真实账户生效、由谁确认或如何审计”？如果是，业务状态和治理记录归 WealthOS。
4. 一个对象同时包含量化结果、Agent 候选和业务决定时必须拆成三个层次：WealthQuant 保存不可变量化结果，WealthAgent 保存技术执行证据，WealthOS 保存稳定引用、业务上下文和人工处置。
5. 基础设施的部署者不等于事实 owner。WealthOS 部署 WealthAgent 独立服务，也可运行自身拥有且进程内导入 Quant 的 Worker 与对象存储；这不会产生 WealthQuant 服务，也不授权平台解释或改写任一技术 manifest。
6. 无法明确唯一 writer 时能力不得进入实现；先冻结 owner、identity、command、result、错误和恢复契约，不以共享表、跨仓 ORM、复制 DTO 或临时双写消除歧义。

名称相近的对象按下表强制拆分：

| 概念 | WealthQuant 技术对象 | WealthOS 业务对象 | 交接边界 |
| --- | --- | --- | --- |
| 项目与实验 | ExperimentDefinition、RunSpec、RunRecord | QuantProject 工作区、成员、权限和业务用途 | QuantProject 只引用 experiment/run identity，不成为量化运行 writer |
| 运行与任务 | 技术 Run、Metric、失败证据和 Artifact | ProgramRun 的排队/attempt/取消/重试，Task 的人工推进 | `ProgramRun.status` 与 `RunRecord.status` 独立；任一成功都不自动推进另一对象 |
| 模型 | 模型 identity、ValidationReport、技术 Registry 事件 | 采用、拒绝、暂停、回滚和退役记录 | 技术 Validated/Approved 只表示满足量化规则，不表示用户已采用 |
| 数据来源 | SourceAdapter、来源协议执行和 L1 结果 | Source/Connection 配置、secret 引用、启停、权限和审计 | WealthOS 按次最小注入运行配置；WealthQuant 不持久化平台 secret |
| 风险 | 风险、归因、情景和约束计算结果 | RiskDefinition、RiskSnapshot、RiskIssue、RiskException 与处置 | 业务快照引用技术 result hash，并保存业务口径；不得复制后改写量化 payload |
| 组合 | Optimization、ConstraintEvidence、研究 Ledger、PaperPortfolio | Portfolio、Account、Position、Cash、CostLot 和真实账本 | PaperPortfolio 只能成为建议输入，不能映射为真实持仓或自动生成账本事件 |
| 制品 | 内容寻址 Artifact、manifest、locator/hash | ArtifactReference、展示投影、权限、采用和审计 | 平台先校验 identity/hash 再保存引用；投影可重建且不是第二份权威载荷 |

### 跨仓契约与状态归属

| 跨仓对象 | WealthQuant 权威事实 | WealthOS 权威事实 | 禁止混用 |
| --- | --- | --- | --- |
| Source/Connection | SourceAdapter 能力、来源执行、协议错误和 L1 结果 | 连接配置、secret 引用、启停、权限、健康与审计 | WealthQuant 不持久化 secret；WealthOS 不实现来源协议或 L1 writer |
| Data/Snapshot | DataContract、Snapshot、manifest、PIT、质量、lineage、QueryReceipt 和内容 identity | 目录投影、读取/构建请求、业务用途和稳定 artifact reference | 平台不复制 payload/manifest，不用 `latest` 或平台字段重建技术语义 |
| Experiment/Run | Experiment、技术 Run、Metric、失败和 Artifact 的不可变计算证据 | ProgramRun 的队列、attempt、取消/重试、权限和审计；Task 的人工推进 | ProgramRun 成功不改变技术结论，技术 Run 成功也不自动完成 Task 或批准业务对象 |
| Model/Registry | 模型 identity、验证报告、技术 Registry 版本和事件 | 用户复核、采用、暂停、回滚、拒绝与退役记录 | 技术 `Validated/Approved` 不自动等于平台采用，平台采用不得改写技术证据 |
| Risk/Portfolio | 风险、归因、约束、优化和 PaperPortfolio 技术结果 | 真实组合、业务 RiskSnapshot、AdjustmentProposal、Decision、Outcome 和外部事实 | PaperPortfolio 不是真实持仓，优化结果不自动成为建议或决定 |
| Error/Release | 稳定错误、capability、fact ownership、Schema 和 release manifest | DTO/错误映射、兼容预检、制品固定、部署准入和回滚决定 | HTTP/权限语义不进入 WealthQuant；平台不得绕过不兼容或缺失能力 |

## 跨仓交付协议

一个跨仓能力按以下顺序交付，不使用长期双写或平台内临时算法绕过依赖：

1. WealthQuant 先用普通 Python 调用和进程内测试交付能力，冻结输入、输出、错误、PIT、identity 和数值容差。
2. WealthQuant 构建独立制品并发布版本化 public contract、capability 和 release manifest。
3. WealthOS 固定不可变制品，只在平台自有的唯一 QuantGateway 与 Data/Quant Worker 中进程内导入 Quant，完成 DTO、错误、权限和运行映射；不得启动 Quant 网络服务。
4. WealthOS 建立用户可操作的业务用例、稳定引用、审计和失败恢复，不复制 WealthQuant 技术事实。
5. 双仓以同一黄金样本验证 Python 直接调用与平台 adapter 的 identity、hash 和数值等价；任一侧失败都不得宣称平台能力可用。

公共契约变更需要与已注册消费方协调：WealthQuant 对量化契约和计算正确性负责，WealthAgent 对服务协议及 Quant tool adapter 负责，WealthOS 对消费兼容和产品行为负责。不得由一方替另一方修改私有模型来完成交付。

### 计划独立性与协同方式

- 三份计划分别只排 `OS`、`WQ`、`WA` 自有阶段；任一计划不得为另一工程创建阶段、改变优先级或宣称完成。
- 三条主链独立推进：WealthQuant 为 `WQ-P01 → WQ-P02 → WQ-P03 → WQ-P04/WQ-P05` 并持续执行 WQ-P06；WealthAgent 为 `WA-P01 → WA-P02 → WA-P03 → WA-P04` 并持续执行 WA-P05；WealthOS 为 `OS-P01 → OS-P02 → OS-P03 → OS-P04 → OS-P05 → OS-P06 → OS-P07`。
- 量化交付点保持 `WQ-P02/WQ-P03 → OS-P01`、`WQ-P03/WQ-P04/WQ-P05 → OS-P02`、`WQ-P05 → OS-P04`；Agent 交付点为 `WA-P01/WA-P02/WA-P03/WA-P05 → OS-P07-S02/S03` 和 `WA-P04 → OS-P07-S04`。
- WQ/WA 主阶段出口由各自独立证据判定；OS 主阶段出口由平台业务与用户流程判定。上游 release 未发布只阻断对应 OS 子阶段，不授权平台复制实现。
- 跨工程 issue 必须按 owner 拆成可独立关闭的 issue，并用协议/契约版本、制品 hash 和 conformance kit 关联；不得建立只有联合合并才算完成的 issue。

跨仓运行只允许以下单向交接：

```text
WealthOS command（权限、业务上下文、幂等键、显式技术输入引用）
  -> import WealthQuant Python public API（WealthOS 进程内纯技术执行，无 HTTP 服务）
  -> WealthQuant result（不可变 identity/hash、技术状态、错误与证据）
  -> WealthOS reference/projection（校验后关联 ProgramRun 与业务对象）
  -> WealthOS human disposition（采用、拒绝、决定或恢复）
```

同步进程内调用、隔离 Worker 或 CLI 只改变传输和运行拓扑，不改变这条交接顺序和事实归属。

Agent 运行使用独立进程交接：

```text
WealthOS AIRequest/ProgramRun（权限、用途、预算、上下文和工具范围）
  -> WealthAgent versioned service protocol（独立进程、有界执行）
  -> AgentRunResult/ToolReceipt/Citation（技术状态与稳定引用）
  -> WealthOS validation + AICandidate（平台业务候选）
  -> HumanDisposition（编辑、接受、拒绝或降级）
```

WealthOS 禁止通过 Python import、源码挂载或同进程组合根绕过 WealthAgent 服务边界。WealthAgent 需要量化工具时可在自身进程内单向导入 WealthQuant Python public API，但其调用成功不自动创建 WealthOS 业务事实；该规则不把 WealthQuant 变成后端进程。

## 跨仓交付清单

| WealthQuant 交付 | 稳定边界 | WealthOS 消费责任 |
| --- | --- | --- |
| DataContract、Snapshot、manifest、QueryReceipt | public Schema、canonical identity、PIT/质量语义 | 来源控制面、权限、运行请求、目录投影、页面回读和业务引用 |
| Experiment/Run、Model、Artifact、Backtest | 稳定 ID、状态、错误、artifact locator/hash | QuantProject、ProgramRun/Worker 生命周期、人工复核、采用记录和业务权限 |
| Risk、Attribution、Optimization、PaperPortfolio | 输入口径、数值容差、约束证据、失败原因 | 真实组合映射、业务风险、建议、Decision 和外部事实核验 |
| capability、fact ownership、release manifest | 版本、hash、依赖组和兼容声明 | 固定制品、启动预检、OpenAPI/DTO 映射、部署与回滚准入 |

每一项必须先在 WealthQuant 独立成立，再由 WealthOS 消费。WealthOS 的接线进度不能反向定义 WealthQuant 技术事实已经完成；WealthQuant 的计算完成也不能冒充平台产品已经可用。

## 阶段接口映射

| WealthQuant 阶段交付 | WealthOS 消费阶段 | 跨仓接口 | 完成判定 |
| --- | --- | --- | --- |
| WQ-P01 + 每次 WQ-P06 门禁 | OS-P01—OS-P07 | public API/Schema、稳定错误、capability、fact ownership、release manifest 和不可变制品 | WealthQuant 独立构建/安装通过；WealthOS 固定 hash 并通过兼容预检 |
| WQ-P02 | OS-P01 | SourceAdapter、L1/L2 Snapshot、manifest、质量、lineage 和 QueryReceipt | WQ-P02 真实出口先完成，OS-P01 再验收来源控制面、目录、权限和恢复体验 |
| WQ-P03 | OS-P01、OS-P02 | PIT、Universe/Feature/Label/State/Dataset Snapshot 和导出引用 | OS-P01 验收数据闭环；OS-P02 只消费冻结 Dataset/State，不自行派生 |
| WQ-P04 | OS-P02 | Experiment/Run、Metric、Validation、Model、Artifact 和 Registry 技术事件 | WQ-P04 技术验证先完成，OS-P02 再验收比较、人工复核与采用流程 |
| WQ-P05 | OS-P02、OS-P04 | Backtest、Risk、Attribution、Optimization、ConstraintEvidence 和 PaperPortfolio | OS-P02 验收技术解释；OS-P04 只将结果映射为业务风险、建议和人工决定 |
| 无新增 WQ 主阶段 | OS-P03、OS-P05、OS-P06、OS-P07 | 复用已发布 Snapshot/Run/Artifact/Risk 引用和当前 WQ-P06 兼容制品 | 平台阶段不得要求 WealthQuant 创建研究、Task、Decision、Review、AI 或运维业务事实 |

映射只定义前置和消费关系，不把工程阶段合并计算：WQ 主阶段以独立技术出口完成，OS 主阶段只有在平台业务用例、权限、审计、失败恢复和用户流程验收后才完成。WealthQuant 延期会阻断对应 OS 出口，但不授权 WealthOS 恢复旧实现或临时复制算法。

| WealthAgent 阶段交付 | WealthOS 消费阶段 | 跨工程接口 | 完成判定 |
| --- | --- | --- | --- |
| WA-P01 + WA-P05 基础门禁 | OS-P07-S02 | 独立进程、健康/就绪、v1 服务协议、稳定错误和不可变 release | Agent 独立启动与 conformance 通过；OS 使用远程 client 且无 `wealth_agent` import |
| WA-P02 | OS-P07-S01—OS-P07-S02 | provider capability、结构化响应、预算/终止和隐私执行证据 | Agent adapter 独立失败关闭；OS 另行验收 secret、用户预算与审计 |
| WA-P03 | OS-P07-S02—OS-P07-S03 | 工具 Schema、范围声明、ToolReceipt、Citation 和 Quant tool adapter | 越权/危险工具不可达；OS 校验后才创建 AICandidate |
| WA-P04 | OS-P07-S04 | 可版本化评估集、对抗/引用/成本/降级报告 | WA 技术评估通过；OS 产品场景与误导风险另行验收 |

Agent 映射只允许从独立 WA release 到 OS 远程消费，不新增 OS-P07 之前的 AI 产品前置，也不让 WealthAgent 的阶段状态取代 OS-P07 的业务出口。

工程实施顺序固定为：

```text
OS-P01 数据
  -> OS-P02 量化
  -> OS-P03 研究
  -> OS-P04 组合、风险与投资决策
  -> OS-P05 复盘与工作台
  -> OS-P06 任务、通知与搜索
  -> OS-P07 受控 AI、可移植性与发布
```

真实投资管理闭环独立定义在[投资管理工作流](../overview/investment-workflow.md)，其业务对象衔接为“可信数据 → 研究证据与量化结果 → 组合与风险 → 调整建议 → 用户投资决策 → 外部事实与对账 → 复盘与改进”。产品页面不得把 `OS-P01–OS-P07` 渲染为该闭环的步骤、进度或状态。

## 路线总览

| 阶段 | WealthOS 目标 | 主要外部前置 | 最低出口 |
| --- | --- | --- | --- |
| OS-P01（当前） | 集成可信、时点正确、可冻结和可恢复的数据闭环 | WQ-P02、WQ-P03 | WealthQuant 可独立恢复到 Universe、Feature 和 Dataset Snapshot；WealthOS adapter 一致，质量阻断有效 |
| OS-P02 | 集成可复现、可比较、可人工采用的量化闭环 | WQ-P04、WQ-P05、WQ-P06 发布门禁 | 独立包完成基线、模型、回测和制品；正式 `/quant/projects` 工作区只通过公开契约使用 |
| OS-P03 | 形成材料、证据、假设、事件与人工结论的研究闭环 | 稳定制品引用 | 研究结论可追溯来源、时点、反方证据、失效条件和版本 |
| OS-P04 | 形成可信组合、风险、建议、人工决定和外部事实核验闭环 | WQ-P05 风险/优化技术结果 | 用户能比较方案并亲自记录决定；任何路径均不能自动交易 |
| OS-P05 | 形成决定—结果—归因—改进行动的复盘与日常工作台 | 已冻结的量化/风险引用 | 真实决定和周期复盘可追溯原始事实，首页只投影权威状态 |
| OS-P06 | 形成由真实业务事件驱动的 Task、ProgramRun、通知与搜索 | 无新增算法前置 | 用户可从统一入口定位问题并完成一次确认、恢复或重试 |
| OS-P07 | 形成可关闭的 AI 增强、数据导出、完整恢复和发布闭环 | WA-P01—WA-P05 对应可消费 release；当前 WQ 兼容制品 | 独立 Agent 服务可关闭、可审计；AI 候选带引用且需人工采用；隔离恢复和发布验收通过 |

## 阶段推进规则

每个阶段统一使用“阶段目标与进入条件—子阶段—固定交付物—失败与恢复要求—阶段出口—非目标”结构。阶段完成不是页面出现、API 返回成功或代码合并，而是业务对象、权限、事务、审计、失败恢复、用户流程、文档和可部署证据同时成立；具体负责人、排期、字段和接口进入 issue/PR。

依赖主链为 `OS-P01 → OS-P02 → OS-P03 → OS-P04 → OS-P05 → OS-P06 → OS-P07`。跨仓前置与平台实现按以下规则推进：

- OS-P01 只消费 WealthQuant WQ-P02/WQ-P03 的冻结数据能力；WQ-P02/WQ-P03 未达到真实出口时，合成样本只能验证 adapter，不能替代阶段验收。
- OS-P02 只消费 WealthQuant WQ-P04/WQ-P05 及每次 WQ-P06 发布门禁；WealthOS 不以临时算法或平台 ORM 补齐量化缺口。
- OS-P03 可复用稳定 Snapshot、Run 和 Artifact 引用，不要求 WealthQuant 新增业务研究事实。
- OS-P04 只消费 WealthQuant WQ-P05 的风险、优化和 PaperPortfolio 技术结果；真实组合、建议和决定仍由 WealthOS 拥有。
- OS-P05 依赖 OS-P04 的正式 Decision 与 Outcome；没有决定链时，历史复盘页面不能冒充阶段出口。
- OS-P06 在核心业务对象稳定后产品化 Task、ProgramRun、通知和搜索；现有领域契约可以维护，但不得提前建立第二套业务状态。
- OS-P07 最后通过远程协议接入通过 WA-P05 门禁的独立 Agent 服务、AI 候选、完整导出恢复和非开发发布；AI、Agent 或发布基础设施不能阻断 OS-P01—OS-P06 的核心使用。

阶段状态只使用“未开始、进行中、出口完成、持续门禁”。子阶段可标记现有基线、部分完成或等待前置；历史页面、ORM 或迁移代码只有在符合当前事实 owner、产品边界和恢复要求时才能计入进度。

### 执行层级与完成定义

计划只维护两级阶段，避免路线、设计和实施记录相互覆盖：

1. `OS-P01–OS-P07` 是一级产品主阶段，负责说明用户价值、跨仓前置和阶段出口。
2. `OS-Pxx-Sxx` 是二级产品子阶段，负责形成一个可独立验证的能力边界；子阶段编号稳定，但不表示可以绕过前置并行上线。

issue/PR 是主阶段之外的执行记录，负责字段、接口、迁移、页面、测试、负责人和排期；它通过 `OS-Pxx-Ixxx` 关联主阶段并显式列出所覆盖的子阶段，关闭后不在本文维护流水状态。

子阶段进入实现前必须同时满足：目标用户流程和非目标明确；事实 owner 与跨仓接口明确；上游公共契约已固定或可用受控 fixture 验证；正常、异常和恢复样本明确；迁移、权限、审计、幂等/并发及回滚影响已识别。缺少任一项时，只能做只读盘点、契约设计或技术验证，不能创建临时产品事实。

子阶段只有在以下证据同时成立后才能记为完成：

- domain/application/repository/API/Worker/Web 中适用的链路闭合，且没有旁路 writer、临时兼容 API 或 `latest` 引用。
- 正常、边界、失败和恢复路径通过；写操作具备认证、资源权限、审计及适用的幂等或乐观锁。
- 数据库迁移、约束、索引、升级和恢复影响已经验证；跨仓结果具备版本、hash、identity 和错误等价证据。
- 用户可见流程覆盖 loading、empty、ready、partial、error/recovery，并从错误状态提供唯一、真实的下一动作。
- 定向测试和相关工程门禁通过，当前状态、实现映射、事实所有权、状态语义、URL 或 API 文档按实际影响同步。

“已有页面”“已有 ORM”“合成样本通过”只能记为基线；没有真实 owner、真实数据/制品、恢复证据和用户流程时，不得据此提升子阶段或阶段状态。

### 执行状态与优先级口径

主阶段状态描述是否达到阶段出口，子阶段表中的“当前进度”描述能力成熟度，issue 执行状态描述当前能否投入，三者不得混用。当前执行队列统一使用：

- `ready`：所属主阶段和子阶段、用户流程、事实 owner、输入契约与验收标准已明确。
- `active`：已有负责人和在制 PR；同一事实 writer 或公共 DTO 原则上只有一个 active issue。
- `blocked`：缺少已发布上游制品、真实环境、授权、迁移输入或前置业务事实；记录阻断证据，不以页面或 fixture 冒充完成。
- `done`：代码、迁移、测试、用户流程、恢复证据和文档全部通过；只合并 API、ORM 或页面不算 done。
- `deferred`：不在当前主阶段出口内，除非成为阻断项，否则不得挤占当前主链。

当前只有 OS-P01 为 `active` 主阶段；后续主阶段可做只读盘点、领域契约和负向测试准备，但不得提前创建权威业务事实。

### issue 进入与完成定义

issue 进入开发前必须标明唯一 `OS-Pxx-Ixxx`、所属一级主阶段、覆盖的二级子阶段、用户操作与恢复路径、事实 owner、上游契约/release identity、权限审计要求、迁移影响和可执行验收样例。任一项未知时先建立限时设计或盘点 issue，不直接扩张产品实现。

issue 只有同时满足以下条件才可关闭：

1. 适用的 domain/application/repository/API/Worker/Web 链路闭合，没有旁路 writer、临时兼容 API 或隐式 `latest`。
2. 正常、边界、失败和恢复路径通过；写操作具备认证、资源权限、审计及适用的幂等或乐观锁。
3. 数据库迁移、约束、索引、升级和恢复影响已验证；跨仓消费还需版本、hash、identity、错误和数值等价证据。
4. 页面覆盖 loading、empty、ready、partial、error/recovery，并提供唯一、真实的下一动作。
5. 定向测试、`./scripts/wealth-os-ci policy`、`git diff --check` 及适用的 Chrome 流程通过，受影响的状态、所有权、URL 和 API 文档已同步。

## OS-P01：数据可用

状态：进行中，是当前主要阶段。来源控制面、标准目录、唯一 QuantGateway/Quant Worker 和首个合成纵向链已具备；真实 WQ-P02/WQ-P03 数据出口、质量阻断和目标恢复证据待完成。

### 阶段目标与进入条件

目标是让 WealthQuant 独立准备、检查、冻结、读取和恢复正式投资计算数据，并由 WealthOS 提供来源控制面、标准数据目录、运行编排、权限审计和业务引用体验。进入条件是双仓拆分关闭、WealthQuant 不可变制品可安装、唯一 QuantGateway 和事实所有权门禁成立。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | WealthQuant 前置与主要验证 |
| --- | --- | --- | --- |
| OS-P01-S01 跨仓契约基线 | 基线完成，持续 | 固定 wheel/hash，执行 capability、Schema、错误和事实所有权预检 | WQ-P06 release manifest；直接 Python 与 Gateway identity/hash/错误等价 |
| OS-P01-S02 来源控制面 | 平台基线完成 | 来源连接、secret 引用、启停、权限、连接测试请求、健康投影和配置审计 | WQ-P02 SourceAdapter/capability；最小 secret 注入和脱敏失败测试 |
| OS-P01-S03 标准数据目录 | 平台基线完成 | 27 项标准产品投影、Snapshot catalog、manifest 分区和有界读取页面 | WQ-P02 L1/L2 Snapshot 与 QueryReceipt；禁止平台 payload writer 和无界读取 |
| OS-P01-S04 数据运行编排 | 基线完成，待真实验收 | WealthOS Data/Quant Worker、幂等请求、超时、取消、重试、artifact reference 和恢复状态 | Worker 进程内调用 WQ-P02/WQ-P03 Python public API；重复请求不重复物化，失败保留最后成功结果 |
| OS-P01-S05 质量与血缘投影 | 部分完成 | 展示质量级别、coverage、lineage、QueryReceipt、影响和恢复动作 | WQ-P02 质量阻断和 WQ-P03 泄漏门禁；技术事实只读，不由平台重算 |
| OS-P01-S06 L3/L4 业务引用 | 合成基线完成 | QuantProject/研究/风险对象保存 Universe、Feature、Dataset 的稳定引用和用途 | WQ-P03 冻结 L3/L4 manifest；无 latest 指针、无载荷复制、版本可回读 |
| OS-P01-S07 真实纵向验收 | 等待 WealthQuant WQ-P02/WQ-P03 | 用真实 A 股数据完成来源请求、目录回读、业务引用、失败恢复和审计 | 证券/日历/行情/复权/财务、动态 Universe/Feature/Dataset 的真实 Snapshot |
| OS-P01-S08 页面与发布验收 | 部分完成 | `/data/sources`、`/data/assets` 的 loading/empty/ready/partial/error/recovery、权限和 Chrome 流程 | 目标 runtime/对象存储证据；API、Worker 与页面引用同一版本化结果 |

### 固定交付物

- 来源连接、secret 引用、权限、健康投影和配置审计记录。
- 标准产品目录、Snapshot/partition/quality/lineage/QueryReceipt 只读投影和稳定业务引用。
- QuantGateway/Quant Worker 请求、平台运行证据、artifact reference、错误映射和恢复动作。
- 真实五类数据到 Universe/Feature/Dataset 的跨仓验收包，以及正常与异常页面流程证据。

### 失败与恢复要求

- WealthQuant 版本、capability、Schema 或 hash 不匹配时启动或请求失败关闭，不回退旧 writer。
- 来源停用、secret 不可用、质量阻断、Snapshot 损坏和 Worker 中断必须显示不同原因与唯一恢复动作。
- 数据质量失败不得生成新业务候选；页面继续显示最后成功 Snapshot，并明确其 `as_of` 和过期状态。
- WealthOS 数据库事务与 WealthQuant 制品提交不组成分布式事务；只有验证 artifact reference 后才能关联业务对象。
- 重试不得重复物化或创建第二个业务事实；日志、DTO、审计和页面不得暴露 secret 或原始凭证。

### 阶段出口

- 正常历史日及证券身份变化、财务修订、停牌、风险警示、涨跌停和来源失败场景可重复恢复。
- WealthQuant 直接调用与 WealthOS API/Worker 对同一固定输入返回一致 Snapshot、artifact identity 和版本证据。
- 质量、泄漏和内容损坏会阻断新结果，最后成功结果、影响和恢复动作对用户可见。
- 来源权限、配置审计、日志脱敏、页面状态、迁移升级和目标存储恢复演练通过。
- WealthOS 中不存在第二套 L1—L4 writer、来源执行算法或技术事实 ORM。

### 非目标

不在 WealthOS 实现来源分页、限流、Schema 解析、Parquet/manifest、PIT、Feature/Dataset builder 或自由数据查询；不恢复旧数据总览、工作流、质量、快照和数据集独立页面。

### 当前收口顺序

1. 等待并固定 WealthQuant WQ-P02 的真实证券、日历、行情、复权和财务制品及 WQ-P06 兼容证据。
2. 完成来源控制面到真实 SourceAdapter 的最小 secret 注入、错误映射和直接调用/Gateway 黄金等价读取验收。
3. 消费 WQ-P03 的真实 Universe/Feature/Dataset Snapshot，补齐质量、QueryReceipt 和业务引用投影。
4. 完成目标对象存储、Worker 中断、过期结果和页面恢复演练，满足出口后进入 OS-P02。

## OS-P02：量化可用

状态：未开始。`/quant/projects`、唯一 Gateway/Worker、Experiment/Run/Artifact/模型/回测投影已有可复用基线；正式收口等待 OS-P01 以及 WealthQuant WQ-P04/WQ-P05 出口。

### 阶段目标与进入条件

目标是让用户通过 WealthOS 发起、解释和比较独立 WealthQuant 的中低频量化分析，并由本人决定是否采用技术候选。进入条件是 OS-P01 出口完成，且所用 WealthQuant WQ-P04/WQ-P05 能力通过对应 WQ-P06 发布门禁。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | WealthQuant 前置与主要验证 |
| --- | --- | --- | --- |
| OS-P02-S01 QuantProject 工作区 | 页面与领域基线完成 | 项目、成员权限、业务目的、策略/数据/模型稳定引用和 `/quant/projects` 导航 | 不要求 WQ 保存用户或工作区；引用必须指向版本化公共对象 |
| OS-P02-S02 结构化运行 | Gateway/Worker 基线完成 | 创建实验、训练、回测和验证请求，保存幂等、权限、审计、取消与恢复 | WQ-P04/WQ-P05 public API；长运行不进入同步 HTTP，不接受任意 Python import path |
| OS-P02-S03 运行与制品投影 | 本地基线完成 | 展示 Experiment/Run/Metric/Artifact、输入身份、失败、日志和回读入口 | WQ-P04 不可变运行与安全制品；平台不复制模型状态或技术 writer |
| OS-P02-S04 基线与候选比较 | 部分完成 | 以统一口径展示简单基线、候选、fold、trial、成本、扰动和适用范围 | WQ-P04 Ridge/ElasticNet/候选与 walk-forward；真实 DatasetSnapshot 验收 |
| OS-P02-S05 回测与风险解释 | 部分完成 | 展示 Fill/Ledger/绩效/风险/归因/约束证据和 PaperPortfolio 技术引用 | WQ-P05 现实约束回测、风险、优化、多引擎差异和容量边界 |
| OS-P02-S06 人工采用生命周期 | 历史治理可用，正式链待补 | Challenger、采用、暂停、回滚、拒绝和退役的用户命令、权限、理由与审计 | WQ-P04 append-only Registry 事件；技术 Validated 不等于平台业务采用 |
| OS-P02-S07 可靠度与决策材料 | 待核心基线后 | 环境、Alpha、风险、可靠度、Agreement/OOD 的分栏解释和稳定引用 | WQ-P03 State 与 WQ-P04 Validation/可靠度/OOD 技术结果；不在前端或平台服务临时计算 |
| OS-P02-S08 跨仓与用户验收 | 等待 WQ-P04/WQ-P05 真实出口 | 直接调用/Gateway 等价、项目运行→比较→复核→采用/拒绝→回滚完整流程 | WQ-P06 兼容制品；多个外层窗口、成本、容量和参数扰动证据 |

### 固定交付物

- QuantProject、成员权限、业务上下文和版本化数据/模型/策略引用。
- 结构化实验、训练、验证、回测请求及运行、指标、制品、错误和恢复投影。
- 基线—候选比较、模型技术摘要、回测/风险解释和 PaperPortfolio 引用页面。
- 用户采用、暂停、回滚、拒绝和退役记录，以及跨仓黄金等价与端到端验收证据。

### 失败与恢复要求

- Dataset、模型、环境、参数或制品 identity 不完整时禁止发起正式可比较运行。
- Worker 超时、取消、失败、artifact 缺失和 optional capability 不可用必须分别展示，不得把部分结果标记为成功。
- 月度重训只产生 Challenger；验证失败或未超过简单基线时继续使用上一已采用版本。
- 同一幂等请求不能创建多个平台采用事实；采用、暂停、回滚和退役需要资源权限、乐观锁和审计。
- 量化运行失败不自动改变真实组合、Decision 或 Task 业务结论。

### 阶段出口

- 固定数据、代码、参数、环境和 seed 的运行可由平台重建，并与 WealthQuant 直接调用在声明容差内一致。
- 简单基线和候选模型在多个外层窗口、成本、换手、容量和扰动下可比较，全部 trial 与失败可回读。
- Rank IC、分组收益、回撤、暴露、风险和适用范围有明确口径、来源和版本。
- 用户能完成候选复核、采用或拒绝、暂停和回滚；任何自动重训都不能自动晋级。
- 量化结果只能成为研究或决策材料，不能写真实组合、批准决定或产生外部订单。

### 非目标

不在 WealthOS 实现 Feature、Label、模型、回测、风险或优化算法；不支持深度时序、多任务、Meta-learning、强化学习控仓或自由动态集成进入核心链，除非简单基线稳定后另行立项。

## OS-P03：研究可用

状态：未开始。证券、自选股、行情、新闻、研究运行和页面框架部分可复用；正式收口等待 OS-P02，ResearchProject→Material→Evidence→Hypothesis→Conclusion 事实链尚未形成。

### 阶段目标与进入条件

目标是让用户围绕投资对象管理问题、材料引用、正反证据、假设、结构化事件、人工洞察和版本化结论。进入条件是 OS-P02 能提供稳定量化制品引用；研究核心流程本身不得依赖 AI。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | 主要交付与验证 |
| --- | --- | --- | --- |
| OS-P03-S01 研究项目 | 页面框架可用，正式聚合待补 | ResearchProject、范围、证券/主题、成员权限、问题、状态和版本 | domain/application/repository/API/Web 闭环；权限与并发更新测试 |
| OS-P03-S02 材料引用 | 部分来源能力可用 | MaterialReference、来源定位、可得时间、内容 hash、健康和撤回关系 | 不复制 Zotero/Obsidian 全文；失效、改版和重复材料可识别 |
| OS-P03-S03 证据 | 待实现 | Evidence 的支持/反对方向、引用位置、可信度、时效和用户判断 | 正反证据并列；证据只引用材料；来源与判断分离 |
| OS-P03-S04 假设与人工洞察 | 待实现 | Hypothesis、HumanInsight、Risk Veto、期限、证伪条件和状态历史 | 到期/证伪/取代不覆盖旧版本；任何采用需人工命令 |
| OS-P03-S05 结构化事件 | 候选能力待形成 | 公告、财报、政策和监管事件的实体、数值、引用、时效与撤回 | 规则/AI 抽取只生成候选；交叉核验后才成为研究事实 |
| OS-P03-S06 研究结论 | 待实现 | ResearchConclusion、论点、置信、适用范围、反方证据、失效条件和版本 | 结论必须引用证据与假设；取代关系 append-only；不可直接改组合 |
| OS-P03-S07 跨域引用 | 部分页面引用可用 | 引用 DatasetSnapshot、Run、Artifact、证券、组合、风险和 Decision，不复制结果 | owner/type/id/version/hash/href 稳定；权限来自源对象或显式投影 |
| OS-P03-S08 外部连接与验收 | 连接待正式化 | Zotero/Obsidian 最小权限、健康、重连；项目全流程和页面状态验收 | LLM 关闭仍可完成；loading/empty/partial/error/recovery 与 Chrome 测试 |

### 固定交付物

- ResearchProject、MaterialReference、Evidence、Hypothesis、HumanInsight、Event 和 ResearchConclusion 领域事实。
- 对应迁移、repository、应用命令/查询、权限审计、API、read model 和 Web 工作区。
- Zotero/Obsidian 等外部资料的稳定引用、健康状态和失效恢复，不保存原文副本。
- 一个包含正反证据、结论版本、量化/数据引用和来源回跳的代表性研究项目。

### 失败与恢复要求

- 来源失效不删除材料引用、证据或历史结论；显示最后验证时间、影响和重连/替换动作。
- 证据冲突、假设被证伪、事件撤回和结论被取代都追加关系，不原地改写历史判断。
- 缺少引用、可得时间或资源权限的自动抽取结果只能隔离为候选，不能进入正式证据链。
- 跨域源对象不可用时保留稳定引用和失效状态，不复制其载荷到研究表中补偿。
- LLM、Zotero 或 Obsidian 关闭时，手工项目、材料、证据、假设和结论流程仍可完整工作。

### 阶段出口

- 至少一个研究项目能从问题进入材料、正反证据、假设和人工结论，并回到原始来源定位。
- 来源失效、证据冲突、事件撤回、假设证伪和结论取代均有不可变历史与恢复动作。
- 数据、量化、组合和风险只通过稳定引用关联，权限正确且不复制技术或业务事实。
- 自动抽取只形成可编辑、可接受或拒绝的候选；关闭 AI 后全部研究操作仍可使用。
- 研究结论不能直接修改真实组合、批准 Decision 或生成外部订单。

### 非目标

不托管 Zotero 原文、Obsidian 全文或 Git 仓库，不把新闻列表冒充研究证据，不让 LLM 自动批准结论，也不在研究模块复制量化结果、组合事实或风险计算。

## OS-P04：组合、风险与投资决策可用

状态：未开始。账户、持仓、成本批次、现金、账单导入、账本、估值、绩效、风险和再平衡已有可复用实现；正式收口等待 OS-P03，Decision 聚合、WQ 技术结果引用和人工决定闭环尚未完成。

### 阶段目标与进入条件

目标是让用户建立可信真实组合事实，理解业务与量化风险，比较可解释建议，并亲自创建、确认和追踪投资决定。进入条件是 OS-P03 可提供研究证据引用，WealthQuant WQ-P05 风险/优化/PaperPortfolio 通过 WQ-P06 发布门禁。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | WealthQuant 前置与主要验证 |
| --- | --- | --- | --- |
| OS-P04-S01 组合基线 | 部分可用 | Portfolio、Account、Position、Lot、Cash、目标政策；期初事实、人工录入和离线账单初始化 | 无量化前置；证券匹配、币种、有效时间、成本批次和权限不变量 |
| OS-P04-S02 交易事实与对账 | 基线可用，待正式流程收口 | 已发生外部事实、导入批次、候选匹配、确认、追加/冲销和 reconciliation | 不接券商写接口；重复、未知证券、费用和公司行动差异可恢复 |
| OS-P04-S03 估值与绩效 | 基线可用，待口径验收 | 多币种估值、现金、TWR/XIRR、基准、费用和业务口径版本 | 确定性计算与快照证据；缺价/汇率/公司行动时失败或 partial |
| OS-P04-S04 风险快照 | 历史投影可用，正式引用待补 | 业务 RiskSnapshot、风险预算、阈值、例外、采用口径和影响 | WQ-P05 风险/归因技术结果引用；平台不复制风险算法或技术 writer |
| OS-P04-S05 调整建议 | 历史再平衡可用，目标聚合待补 | AdjustmentProposal、候选分类、理由、约束、成本、替代方案和人工处置 | WQ-P05 Optimization/PaperPortfolio；不可行 ConstraintEvidence 和版本引用 |
| OS-P04-S06 正式投资决定 | 待实现 | Decision、DecisionEvidence、DecisionItem、状态、用户确认、撤回/取代和行动清单 | 数据/研究/量化/风险/备选方案的冻结引用；建议绝不自动批准 |
| OS-P04-S07 外部事实核验 | 部分可用，待 Decision 关联 | 手工执行后的事实导入、DecisionItem 候选匹配、差异确认和 DecisionOutcome | 只接收已发生事实；部分/超额/计划外/未匹配均为正式状态 |
| OS-P04-S08 端到端与负向验收 | 待正式聚合完成 | 初始化→估值→风险→方案→人工决定→行动清单→外部事实→对账 | WQ 技术结果可回读；页面/API/Worker/配置均无券商写能力 |

### 固定交付物

- 账户、持仓、现金、成本批次、交易事实、估值、绩效和对账的版本化业务事实。
- RiskSnapshot、AdjustmentProposal、Decision、DecisionEvidence、DecisionItem、DecisionOutcome 及审计历史。
- WealthQuant 风险、归因、优化和 PaperPortfolio 的稳定技术引用与不可行原因投影。
- 一套代表性组合的初始化、方案比较、人工决定、外部事实核验和恢复验收包。

### 失败与恢复要求

- 未知证券、重复记录、缺价、缺汇率、费用异常、公司行动和现金差异必须预览并由用户确认，不能静默修正。
- 风险数据缺失、技术制品不兼容或约束不可行时阻断新建议，保留最后成功 RiskSnapshot 和原因。
- Proposal、PaperPortfolio、Decision、真实持仓和外部事实使用不同 owner、状态和视觉，不通过字段复用合并。
- Decision 一经确认只能撤回、取代或追加证据，不能原地覆盖当时输入与用户理由。
- 外部导入和对账重试必须幂等；冲销保留原事实，不删除或篡改历史账本。

### 阶段出口

- 代表性组合完成初始化、估值、风险分析、方案比较、用户决定、外部事实核验和对账。
- 决定冻结当时的数据、研究、量化、风险和备选方案版本，后续可完整回读。
- 建议、纸面组合、用户决定、真实持仓和外部事实在状态、权限、视觉和审计上清楚分离。
- 不可行约束、数据问题、风险阻断和对账差异有明确影响与恢复动作。
- 页面、API、Worker、导出、调度和配置均无法登录券商、提交/修改/撤销订单或自动执行交易。

### 非目标

不保存券商凭证，不接券商写接口，不自动批准建议或 Decision，不把 PaperPortfolio 映射为真实持仓，也不在 WealthOS 复制 WealthQuant 风险、归因和优化算法。

## OS-P05：复盘与日常使用

状态：未开始。日度、交易、月度、绩效和归因页面与服务部分可复用；正式收口等待 OS-P04，Decision/Outcome 版本关系、改进行动和权威工作台投影待完成。

### 阶段目标与进入条件

目标是让用户持续对照决定与结果，区分决策质量和短期盈亏，解释偏差并形成可追踪改进行动。进入条件是 OS-P04 的正式 Decision、外部事实、组合和风险版本可用。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | 主要交付与验证 |
| --- | --- | --- | --- |
| OS-P05-S01 决定结果链 | 等待 OS-P04 正式 Decision | DecisionOutcome、观察窗口、外部事实、组合/风险/结论变化引用 | 只读冻结“当时可知”证据；后续修订不改写原决定上下文 |
| OS-P05-S02 决定复盘 | 页面基础可用，正式关系待补 | 按 Decision 创建 Review，记录结果、过程、错误、未知项和判断质量 | 至少一条真实决定全链；盈利不自动等于高质量决定 |
| OS-P05-S03 周期复盘 | 部分可用 | 日度、事件、月度/季度范围、基准、组合、主题和版本 | 同一期间重复运行幂等；期间和口径冻结；过期结果可见 |
| OS-P05-S04 归因与解释 | 基线可用，证据链待补 | 市场、配置、选择、时机、费用、汇率、数据和执行偏差的确定性归因 | 技术归因引用 WQ；业务归因由平台保存，贡献口径可核对 |
| OS-P05-S05 改进行动 | 待实现 | ReviewFinding、有效做法、错误、未知项、待验证问题和 Action | Action 回链决定/证据/异常；OS-P06 可投影为 Task，不复制状态 |
| OS-P05-S06 日常工作台 | 页面框架可用，权威投影待补 | `/home` 汇总最后成功、阻断、过期、待人工判断和恢复入口 | 只读 read model；不拥有组合、风险、决定、Task 或通知事实 |
| OS-P05-S07 节奏与过期 | 待正式化 | 每日/每周/每月/季度建议、到期和过期规则、用户偏好 | 节奏不自动采用模型/规则，不集中补跑过期计算 |
| OS-P05-S08 端到端验收 | 待 OS-P04/本阶段收口 | 一次真实决定复盘、一次周期复盘、改进行动和首页回读 | 历史快照、归因、权限、页面状态和失败恢复完整 |

### 固定交付物

- DecisionOutcome、Review、ReviewFinding、ImprovementAction 及其冻结引用和版本历史。
- 决定复盘、周期复盘、归因解释和改进行动工作区。
- `/home` 权威 read model、过期/阻断/待人工判断投影和 canonical recovery link。
- 真实决定复盘与周期复盘验收样本，以及不同状态下的页面和恢复证据。

### 失败与恢复要求

- 缺少当时快照、外部事实或归因制品时将复盘标记为 partial/blocked，不用当前最新数据回填历史。
- 重算产生新版本，不能覆盖原 Review、原指标或用户判断；口径变化必须可比较。
- 首页投影延迟或失败时显示来源模块最后更新时间与跳转，不生成自己的替代事实。
- 改进行动失效、完成或被取代时保留关系；OS-P06 Task 只推进事项，不拥有复盘结论。
- 自动节奏错过或失败时不得集中补跑、自动改模型或把过期结果包装为当天结果。

### 阶段出口

- 至少完成一次真实 Decision 复盘和一次周期复盘，均可追溯到当时数据、研究、量化、组合和风险证据。
- 决策质量、结果、执行偏差和数据问题分开表达，确定性归因可核对。
- 改进行动可保存、回看并返回触发它的决定、证据或异常。
- 首页覆盖 loading、empty、ready、partial 和 error/recovery，且只投影各模块权威状态。
- 复盘不会直接修改规则、模型、真实组合、Decision 或原始历史。

### 非目标

不根据短期盈亏自动评价决定，不在首页建立第二套业务状态，不让 Review 直接改模型或组合，也不把固定日历节奏视为自动采用授权。

## OS-P06：任务、通知与搜索

状态：未开始。Task/ProgramRun 纯领域契约、read model 和 `/tasks/*` 页面框架已完成；正式收口等待 OS-P05，持久化、repository、应用命令、API、真实投影、通知和搜索尚未实现。

### 阶段目标与进入条件

目标是在核心业务对象稳定后，统一用户待办、程序运行、提醒、检索和诊断，同时保持“业务对象拥有结果、Task 拥有推进、ProgramRun 拥有执行证据”的边界。进入条件是 OS-P01—OS-P05 的主要触发对象和 canonical URL 稳定。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | 主要交付与验证 |
| --- | --- | --- | --- |
| OS-P06-S01 Task 领域契约 | 已完成 | OPEN/IN_REVIEW/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED、下一动作、等待和关系 | 状态/权限/时间线负向测试；不包含程序或业务批准状态 |
| OS-P06-S02 ProgramRun 领域契约 | 已完成 | QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED、attempt、lease、progress、finding、artifact、checkpoint | 幂等 fingerprint、取消竞争、重试预算、必需制品和乐观锁测试 |
| OS-P06-S03 持久化与迁移 | 待实现 | 目标 ORM、约束、索引、Alembic、repository 和 compare-and-swap | 空库升级、现有数据盘点、并发唯一约束和恢复验证 |
| OS-P06-S04 应用命令与 API | 待实现 | 创建/推进/等待/阻断/取消/恢复 Task；创建/领取/进度/失败/取消 ProgramRun | 同一用例供 API/Worker 使用；认证、资源权限、幂等、审计和错误映射 |
| OS-P06-S05 业务触发与去重 | 待实现 | 数据质量、研究复核、模型健康、组合差异、风险例外、决定跟进和改进行动触发 | 事件→Task/Run 映射；correlation ID；去重、取代和不重复事实测试 |
| OS-P06-S06 任务与运行工作区 | 页面框架完成，真实数据待接 | attention、runs、详情、等待、阻断、恢复、最近完成与高级诊断 | 唯一下一动作；普通/高级权限；loading/empty/partial/error/recovery |
| OS-P06-S07 通知与提醒 | 待实现 | 业务事件通知、收件箱、提醒时间和已读/稍后处理投影 | 不复制 Task/业务状态；幂等发送；过期、失败和降级可见 |
| OS-P06-S08 搜索 | 待实现 | 核心对象摘要、权限投影、索引重建、canonical URL 和陈旧标记 | 结果回到 owner 页面；权限过滤；删改重建和索引延迟测试 |
| OS-P06-S09 历史迁移与验收 | 契约已定，实现待开始 | 旧 Workflow/Job 一次性只读映射、核对、切换和退役 | 无长期 dual-write/兼容 API；多领域触发→处理/恢复端到端证据 |

### 固定交付物

- Task 与 ProgramRun 的持久化模型、迁移、repository、应用命令、API 和 Worker 集成。
- 多领域触发规则、去重/correlation、通知/提醒投影和可重建权限搜索索引。
- `/tasks/attention`、`/tasks/runs`、notifications、search 的真实 read model 与高级诊断。
- 一次性旧 Workflow/Job 映射与退役报告，以及跨模块恢复、重试和确认验收包。

### 失败与恢复要求

- Task 完成不代表业务批准或 ProgramRun 成功；ProgramRun 成功不自动完成 Task 或改变业务对象。
- 相同幂等身份和不同 fingerprint 必须冲突失败；终态不可原地重开，恢复创建新对象并保留 lineage。
- 取消请求与成功提交使用乐观锁裁决；已提交事实不能通过取消伪装回滚。
- 通知发送或搜索索引失败不改变源对象状态；可从 outbox/权威数据库恢复投影。
- 普通用户不得看到 queue、worker、冻结 input、原始错误或执行身份；高级诊断仍需脱敏。

### 阶段出口

- 数据、研究、量化、组合、风险、决定和复盘中多个领域能生成连续、去重且可处理的 Task/ProgramRun。
- 用户可从任务、通知或搜索到达同一权威对象并完成一次确认、恢复、重试或外部手工交接。
- 幂等、取消竞争、重试、checkpoint、artifact 校验、权限、审计和恢复均有集成证据。
- 普通用户看不到敏感诊断，高级用户无需直接查询数据库即可定位失败。
- 旧 Workflow/Job 只作一次性迁移来源，产品面、运行时兼容层和长期双写均不存在。

### 非目标

不让 Task 保存业务结果，不把 ProgramRun 细状态合并进 Task，不用通知或搜索索引拥有事实，也不恢复旧 Workflow 产品心智、URL 或兼容 API。

## OS-P07：受控 AI、可移植性与发布

状态：未开始。AI 入口处于关闭状态；正式收口等待 OS-P06 与可消费 WealthAgent release。development 构建、备份与恢复门禁已有基线，staging/production 尚未部署，完整导出和受控 AI 尚未实现。

### 阶段目标与进入条件

目标是在核心产品不依赖 AI 也可完整使用的基础上，通过独立 WealthAgent 进程增加可关闭、可审计的候选辅助能力，并完成个人数据导出、隔离恢复和非开发发布闭环。进入条件是 OS-P01—OS-P06 核心流程和权限模型稳定，且所用 WA release 通过 WA-P05 门禁。

### 子阶段

| 子阶段 | 当前进度 | WealthOS 范围 | 主要交付与验证 |
| --- | --- | --- | --- |
| OS-P07-S01 连接与 secret 治理 | 部分基础设施可用 | Agent 服务、模型服务、知识工具、数据源和计算环境的 capability、权限、secret 引用、健康和成本 | 固定 WA release/协议；最小权限、轮换、失效和日志脱敏；无凭证进入业务事实 |
| OS-P07-S02 AI Gateway 与 Agent client | 待实现 | AIRequest、上下文范围、用途、prompt 版本、预算、审计，以及独立 Agent 进程的远程 client/ProgramRun 映射 | 消费 WA-P01—WA-P03/WA-P05；无 `wealth_agent` import；服务不直连平台数据库；工具范围与用户资源权限一致 |
| OS-P07-S03 候选与人工处置 | 待实现 | 校验 AgentRunResult/ToolReceipt/Citation，创建 AICandidate，支持编辑/接受/拒绝和业务草稿转换 | 正确 owner 创建事实；Agent 技术成功不自动成为 Evidence/Decision/金额/风险 |
| OS-P07-S04 代表性评估 | 待实现 | 材料摘要、反方证据、研究问题、量化解释或复盘草稿样本，叠加 OS 产品评估 | 消费 WA-P04 技术报告；另验引用、权限、格式、成本、降级、提示注入和误导风险 |
| OS-P07-S05 数据导出 | 待实现 | 用户选择范围、schema/version、manifest、checksum、排除项和导出审计 | 权限过滤、大小上限、中断恢复、跨版本回读和敏感字段验证 |
| OS-P07-S06 备份与隔离恢复 | development 基线完成，持续 | PostgreSQL、对象存储、必要配置、应用、WA/WQ 制品版本及 Agent 技术证据的不可变备份和恢复 | 双目标恢复、Agent 重启/重放边界、完整性校验、RPO/RTO 实测；覆盖需单独授权 |
| OS-P07-S07 staging/production 准入 | 尚未部署 | OS/Agent 环境盘点、网络与服务身份、secret 注入、迁移 dry-run、监控、核心流程、停止和前向修复 | 固定 WA/WQ 不可变制品；Agent readiness/隔离/关闭验证；无 development secret/热加载/隐式建表 |
| OS-P07-S08 发布与回滚 | development 门禁完成，非开发待验收 | OS/Agent 相同镜像、版本、release manifest、协议兼容、数据库兼容、健康检查和回滚坐标 | Agent 可独立滚动升级/回滚；迁移失败保留现场；外部发布独立授权 |
| OS-P07-S09 永久负向门禁 | 基线完成，持续 | 阻断券商登录/写连接、自动交易、AI 自动批准和敏感上下文默认外发 | 构建、配置、路由、调度、依赖和运行时负向测试 |

### 固定交付物

- Connection、AIRequest、AICandidate、HumanDisposition、预算与审计的稳定业务契约。
- 独立 WealthAgent 服务 client、协议兼容矩阵、ProgramRun 映射、健康/降级/关闭与回滚证据；不存在包内嵌路径。
- 至少一个带引用 AI 候选场景、代表性评估集和关闭/降级流程。
- 版本化个人数据导出、manifest/checksum、权限和跨版本回读证据。
- PostgreSQL/对象存储/配置/制品的备份恢复报告，以及 staging/production 发布与回滚验收包。

### 失败与恢复要求

- AI provider、预算、引用验证或结构校验失败时返回明确降级，不能生成无来源业务事实。
- 禁用 AI、连接失效或预算耗尽时，OS-P01—OS-P06 全部核心流程仍可操作。
- 导出中断不得发布不完整 manifest；恢复或重试不得泄露未授权对象和敏感字段。
- 备份校验、迁移 dry-run、目标恢复、权限或核心流程任一失败即阻断非开发发布。
- 发布失败保留现场并选择安全停止或前向修复；任何覆盖恢复、删除或真实切换仍需明确授权。

### 阶段出口

- 至少一个 AI 场景在真实授权上下文中生成带引用候选，并完成编辑、接受/拒绝和审计；关闭 AI 后核心流程不变。
- 用户可生成具有 schema/version、范围、checksum 和排除项的可验证导出。
- PostgreSQL、对象存储、必要配置和 WQ 制品在隔离环境完成完整恢复，并记录实测 RPO/RTO。
- staging/production 准入能发现迁移、权限、运行、数据质量和兼容问题，支持安全停止或前向修复。
- AI 不计算确定性金额或风险、不批准决定，也不获得券商凭证或任何外部交易写能力。

### 非目标

不让 AI 成为核心流程前置，不允许模型直接访问数据库、凭证或任意工具，不把候选自动写成事实或决定，也不把一次 development 恢复演练视为 staging/production 已可发布。

## 阶段内交付波次

子阶段按下表组成阶段内波次。前一波的核心证据成立后，后一波才能进入产品实现；接口盘点、fixture、负向测试设计和页面静态状态可以提前准备，但不得因此把后一波标记为已开始或可用。

| 阶段 | 波次 1：建立权威输入 | 波次 2：形成核心业务链 | 波次 3：补齐治理与用户流程 | 波次 4：出口验收 |
| --- | --- | --- | --- | --- |
| OS-P01 | OS-P01-S01 固定跨仓契约与制品 | OS-P01-S02—OS-P01-S04 接入真实来源、目录和运行 | OS-P01-S05—OS-P01-S07 补齐质量、血缘、L3/L4 引用与真实纵向链 | OS-P01-S08 页面、恢复、目标存储和发布验收 |
| OS-P02 | OS-P02-S01—OS-P02-S03 项目、结构化运行和制品投影 | OS-P02-S04—OS-P02-S05 基线/候选比较、回测和风险解释 | OS-P02-S06—OS-P02-S07 人工采用、可靠度和决策材料 | OS-P02-S08 跨仓等价与用户全流程验收 |
| OS-P03 | OS-P03-S01—OS-P03-S02 项目与材料引用 | OS-P03-S03—OS-P03-S05 正反证据、假设、洞察与结构化事件 | OS-P03-S06—OS-P03-S07 版本化结论和跨域引用 | OS-P03-S08 外部连接、降级和用户全流程验收 |
| OS-P04 | OS-P04-S01—OS-P04-S02 组合基线、外部事实与对账 | OS-P04-S03—OS-P04-S04 估值、绩效和业务风险 | OS-P04-S05—OS-P04-S06 方案比较和用户正式决定 | OS-P04-S07—OS-P04-S08 外部事实核验、负向边界和端到端验收 |
| OS-P05 | OS-P05-S01—OS-P05-S03 决定结果链与复盘范围 | OS-P05-S04—OS-P05-S05 归因、解释和改进行动 | OS-P05-S06—OS-P05-S07 权威工作台、节奏和过期规则 | OS-P05-S08 决定复盘、周期复盘和首页验收 |
| OS-P06 | OS-P06-S01—OS-P06-S04 契约、持久化、命令和 API | OS-P06-S05 多领域触发、correlation 和去重 | OS-P06-S06—OS-P06-S08 工作区、通知和可重建搜索 | OS-P06-S09 历史映射、退役和跨模块验收 |
| OS-P07 | OS-P07-S01—OS-P07-S02 连接、secret 和 AI Gateway | OS-P07-S03—OS-P07-S04 候选处置与代表性评估 | OS-P07-S05—OS-P07-S06 导出、备份和隔离恢复 | OS-P07-S07—OS-P07-S09 非开发准入、发布回滚和永久负向门禁 |

波次内允许并行的前提是共享契约已经冻结且不写同一权威事实。例如 OS-P01 的来源控制面和目录 read model 可并行消费同一 WQ-P02 release；OS-P04 的估值页面和风险页面可并行读取已经冻结的组合版本。涉及同一聚合迁移、状态机、公共 DTO 或外部制品 identity 时必须先合并契约切片，再并行实现消费者。

## 依赖与并行范围

当前不使用一条把三个工程串死的联合关键路径。WealthQuant 当前主线是 `WQ-P02 → WQ-P03 → WQ-P04/WQ-P05` 并对每个增量执行 WQ-P06；WealthAgent 主线是 `WA-P01 → WA-P02 → WA-P03 → WA-P04` 并持续执行 WA-P05；WealthOS 主线是 `OS-P01 → OS-P02 → OS-P03 → OS-P04 → OS-P05 → OS-P06 → OS-P07`。近期产品关键路径仍是 `WQ-P02/WQ-P03 可消费 release → OS-P01 出口`；WA 可独立推进基础进程与技术评估，但只在 OS-P07 通过远程服务协议接入，不改变当前 OS 阶段优先级。

允许持续并行：

- 修复阻断当前阶段的工程、测试、安全、权限、可观测性和恢复问题。
- 维护已有跨仓契约、构建、备份、开发环境和永久负向门禁。
- 删除已被当前阶段替代且确认无未来用途的代码，但真实数据删除仍需独立授权。
- 为下一阶段做只读盘点、领域契约和技术可行性验证，不创建产品事实或兼容路径。
- OS-P06 已接受的 Task/ProgramRun 纯领域契约可以维护；持久化、触发、通知和搜索仍等待核心对象稳定。

禁止以并行为由提前建设抽象平台、第二套量化/data writer、搜索/通知事实、通用 Workflow、AI 自动采用或任何券商连接。若上游延期，下游保留已完成基线并记录等待条件，不以临时 Schema、旧实现或“latest”指针绕过。

## 每轮开发闭环

进入一个开发轮次时，只确认本轮真实使用场景、用户操作、成功与失败结果、复用或删除范围、数据口径和最低独立价值。需要时在当轮任务或 PR 中记录领域对象、迁移、API、页面、算法和测试设计；完成后不把过程流水回填到长期文档。

每轮完成必须：

1. 交付可操作或可验证的结果，而不只是抽象接口。
2. 运行与风险相称的单元、API、Web、构建和图形化验证。
3. 只更新受到实际代码变化影响的当前状态、契约和路线。
4. 删除已经确认不再使用的代码和文档，不保留兼容面。
5. 将命令结果和残余风险保存在当前 PR、CI 或发布制品中。

## 持续工程门禁

- 正式计算固定数据、代码、参数、环境和时点；训练与回测防止前视和样本选择偏差。
- 复杂模型只有在严格样本外持续超过简单基线后才可由用户晋级。
- 数据异常时停止新增候选并保留最后成功结果，不能带病运行。
- 数据库变化使用 Alembic，并验证约束、索引、升级和恢复影响。
- API 写操作必须有认证、资源权限、审计，以及适用的幂等或乐观锁。
- 确定性金额、收益、风险、费用、汇率和归因由代码计算并保存证据。
- 用户页面覆盖 loading、empty、ready、partial 和 error/recovery；错误不能只靠 toast。
- 前端遵循[前端 UI 开发规范](../development/frontend-ui.md)，用户流程按[测试指南](../development/testing.md)使用 Chrome 验证。
- 每轮至少通过定向测试、`./scripts/wealth-os-ci policy` 和 `git diff --check`；阶段退出前通过完整 `./scripts/wealth-os test verify`。
- 永久禁止恢复券商登录、券商写接口、自动下单、PaperBroker 和按 AI 输出交易。

## 当前执行窗口：OS-P01 真实数据闭环

当前阶段只推进 `OS-P01`，目标是退出数据阶段，不扩展 OS-P02 页面或新量化算法。WealthQuant 的 WQ-P01 与首个合成纵向链已经完成，WQ-P02 是当前主要前置；WQ-P03 的合成能力可用，但真实数据出口仍依赖 WQ-P02。WealthOS 已完成首个 adapter 黄金等价测试：

```text
当前实现盘点与黄金样本
  -> 来源事实
  -> PIT View
  -> UniverseSnapshot
  -> DatasetSnapshot
  -> 简单信号
  -> T+1 回测
  -> 可恢复审计
  -> WealthOS adapter 契约与页面回读
```

当前执行窗口拆为六个有序切片：

| 切片 | 前置 | 主要动作 | 完成证据 |
| --- | --- | --- | --- |
| OS-P01-I001 真实 release 准入 | WealthQuant WQ-P02 不可变制品 | 固定版本/hash，核验 capability、Schema、稳定错误、fact ownership 和 release manifest | 新环境安装与启动预检通过；缺能力、错版本、错 hash 和错 Schema 均失败关闭 |
| OS-P01-I002 真实来源接线 | OS-P01-I001 | 连接证券、交易日历、行情、复权和财务 SourceAdapter；只注入所需 secret；投影启停、健康和审计 | WealthQuant 直接调用与 Gateway 的请求 identity、结果 identity 和错误分类一致；日志与 DTO 无 secret |
| OS-P01-I003 目录、质量与回执 | OS-P01-I001，可与 OS-P01-I002 并行 | 回读 Snapshot catalog、manifest 分区、质量、lineage 和 QueryReceipt；限制读取范围 | 正常、空、质量阻断、来源失败和内容损坏均返回稳定状态；最后成功版本与 `as_of` 可见 |
| OS-P01-I004 真实 L3/L4 纵向链 | OS-P01-I002、OS-P01-I003、WealthQuant WQ-P03 真实制品 | 从真实 PIT 数据生成动态 Universe、Feature 和 Dataset，并让 QuantProject/研究/风险对象只保存稳定引用 | 三类 manifest、版本、hash 和 lineage 可回读；直接调用/Gateway 等价；不存在 payload 复制或 `latest` 引用 |
| OS-P01-I005 恢复与页面闭环 | OS-P01-I002—OS-P01-I004 | 验证 Worker 中断、取消/重试、对象存储不可用、过期结果和权限失败；接通 `/data/sources`、`/data/assets` | 重试不重复物化；页面覆盖六类状态并给出唯一恢复动作；普通与高级诊断均正确脱敏 |
| OS-P01-I006 阶段出口验收 | OS-P01-I005 | 对代表性正常日和身份变化、修订、停牌、风险警示、涨跌停、来源失败执行全链验证 | 跨仓黄金样本、目标存储恢复、Chrome 用户流程、完整测试和 policy 门禁全部通过；`status.md` 更新为出口事实 |

当前配对关系是 `WQ-P02-I001—WQ-P02-I005 → WQ-P06-I001 → OS-P01-I001`。前两项在 WealthQuant 中以技术证据独立关闭，OS-P01-I001 在 WealthOS 中以制品固定、兼容预检和 Gateway conformance 独立关闭；两边只通过 release manifest、contract version、artifact hash 和验收包关联。OS-P01-I002/OS-P01-I003 消费同一已准入 release，OS-P01-I004 等待后续 WQ-P03 可消费 release，不把未来 WQ-P03 实现并入 OS issue。

OS-P01-I001 完成前，WealthOS 只允许准备 DTO/错误映射、受控 fixture、负向契约测试和只读页面状态；不得用平台临时 Schema、旧 writer、伪造真实数据或兼容路径绕过 WQ-P02。OS-P01-I001 完成后，OS-P01-I002 与 OS-P01-I003 可以并行；OS-P01-I004 必须等待两者和 WQ-P03 真实制品；OS-P01-I005、OS-P01-I006 保持串行以避免用界面或发布证据掩盖数据链缺口。

### 下一开发轮次的开工输入

下一轮首先执行 `OS-P01-I001`。开始实现前必须拿到以下 WealthQuant 输入：

- 可安装的不可变制品及其版本、内容 hash、依赖组和 release manifest。
- WQ-P02 所需真实来源、L1/L2 Snapshot、质量、lineage、QueryReceipt 的 capability 与 public Schema。
- WQ-P03 所需 PIT、Universe、Feature、Dataset 的 capability；若尚未发布，必须明确为后续阻断而不是平台补写。
- 稳定错误目录、代表性真实样本的 identity/时间语义/预期 manifest，以及不含凭证的失败样本。
- artifact/runtime 的存储、校验、损坏识别和恢复说明。

本轮 WealthOS 输出固定为：更新制品锁定与兼容矩阵，补齐启动/请求预检，建立直接 Python 与 QuantGateway 的黄金契约测试，并覆盖缺 capability、版本/hash/Schema 不一致和 secret 脱敏负向测试。只有这些证据通过后才进入 OS-P01-I002/OS-P01-I003；页面微调、模型比较、研究聚合、Task 持久化和 AI 均不属于本轮。

计划按阶段出口和制品准入推进，不在缺少 WealthQuant release 身份、实施负责人和可用环境时虚构日历日期。具体负责人、预计完成时间和 PR 拆分在 OS-P01-I001 开工 issue 中确认；任何上游延期只移动对应 issue，不改变事实 owner、退出标准或后续顺序。
