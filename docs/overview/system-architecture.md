# 系统架构

类型：稳定技术架构
状态：维护中
最后核验：2026-09-12（目标运行时与基础库边界）
权威范围：目标运行时、代码边界、存储、任务、外部连接、安全和部署原则

本文只拥有工程运行结构和非功能约束。投资政策、产品范围和预算目标以 WealthAtlas 为准；领域语义以[领域模型](domain-model.md)的工程映射为准；特征、标签、模型与阈值以[量化框架](../reference/quant-frameworks.md)的实现契约为准。本文可以说明这些要求怎样部署和受控，但不复制其完整规则表。

## 架构策略

WealthOS 采用模块化单体与隔离 Worker 组合，拥有量化功能的宿主运行时、调用编排和可视化。WealthQuant 是安装到该运行环境中的独立 Python 基础库，不拥有平台 API、队列、调度器或常驻 Worker。优先保持清晰领域边界和可恢复任务，不为模块名称机械拆分微服务。

本文描述目标架构，不表示所有能力已实现或候选库已通过消费准入；当前事实见[当前状态](../project/status.md)。模型、投资业务和 AI 按需扩展，核心运行与可视化的开发顺序见[开发计划](../project/wealth-os-development-plan.md)。

```text
Browser
  -> Next.js Web
  -> FastAPI API adapter
       -> Internal application / domain modules
       -> QuantGateway -> import independent wealth_quant Python library
       -> Agent client -> independent mature-framework wealth-agent service
       -> PostgreSQL
       -> Redis / task queue
       -> Object storage
       -> Search index
       -> Isolated research/data workers
       -> Read-only external connections
```

核心执行路径由 WealthOS 冻结请求、入队并分配 Worker；Worker 经 QuantGateway 调用 WealthQuant 公共 API，校验返回结果与引用，更新 ProgramRun 并生成有界展示投影。短查询和轻量计算可由 API 用例经 Gateway 调用；长计算必须通过 Worker。

以下中低频量化决策支持是按需启用的扩展流水线，其节点表示待验收的能力与业务关系，不表示当前库已有全部功能，也不作为因子与策略运行平台的前置：

```text
Data Snapshot / PIT View
  -> Feature Snapshot
  -> Market / Style / Industry Context
  -> Alpha / Trend / Fundamental / Event Experts
  -> Independent Risk Predictions
  -> Regime Router + Reliability + Agreement + OOD
  -> Human Insight Overlay
  -> Eligibility / Decision Candidate
  -> Paper Portfolio
  -> Human Decision
```

各节点通过不可变输入、版本化产物和显式引用连接。环境、预测、风险、建议、纸面组合、用户决定和外部事实分别拥有状态；任何上游成功都不能自动批准下游。

## WealthQuant 核心能力边界

蓝图中的模块名表达能力分区，不要求按名称拆成微服务或复制仓库目录。下表定义目标所有权，具体可用能力必须由固定 WealthQuant 制品的公共 API 与样本证明，不能从名称推断已经交付。

| 能力 | WealthQuant 基础库 | WealthOS 宿主与业务层 |
| --- | --- | --- |
| 数据、特征与输入 | 来源协议、采集清洗、PIT、质量、血缘、Universe/Feature/Label/Dataset 及技术读写 | 来源配置、secret 引用、权限、准备任务、输入选择和冻结、目录及质量展示 |
| 因子与模型 | 因子计算评估、训练预测、验证诊断与技术 Registry | 参数表单、任务执行、因子可视化、实验比较、业务采用与回滚 |
| 策略与信号 | 策略作者协议、Runner、上下文和信号等确定性结果 | 受控代码制品登记、固定执行规格、调用编排、运行控制和信号展示 |
| 回测与组合研究 | 模拟成交、成本、研究账本、组合构建、约束、绩效及模拟跟踪计算 | 回测与跟踪计划、净值/回撤/持仓/成交可视化、比较及复核 |
| 风险与诊断 | 暴露、统计风险、归因、量化约束与已提供的数据/模型/策略诊断 | 业务阈值和预算政策、风险问题、例外处置、告警与系统健康监控 |
| 运行与资源 | 单次调用、库内资源生命周期、已有协作取消能力与技术计算证据 | API、队列、Worker、ProgramRun/attempt、定时调度、环境、进程隔离、硬超时、资源限额和恢复 |
| 制品与展示 | 技术结果 Schema、identity/hash、技术 writer、公开读取与结构化报告载荷 | 存储设施与访问权限、业务引用、有界投影、页面渲染和授权导出 |
| 研究与人工决定 | 对显式输入提供定量证据 | 材料引用、事件业务事实、HumanInsight、假设、建议状态机、Decision 与 HumanDisposition |
| 真实组合与外部事实 | 对固定只读组合输入计算估值、绩效和风险 | Account、Portfolio、真实 Ledger、手工记录、导入对账和确认事实；无券商写连接 |
| AI | 可被 Agent 使用的量化公共 API | AIRequest/AICandidate、权限、预算、隐私、结果校验与人工处置；推理与工具循环归独立 WealthAgent 服务 |

WealthOS 决定何时、由谁、在哪个环境和预算下调用；WealthQuant 决定给定输入的量化语义和数值结果。库内 `Runner` 是策略计算入口，不是平台 Worker 或调度器。`Workspace` 管理库内会话和技术资源，不是用户工作区或平台服务；底层存储设施由宿主管理，量化技术写入仍使用库的公共 writer。

一个 ProgramRun 可关联零个、一个或多个库侧技术 Run，不能假定两者一一对应。纯计算不因平台需要执行记录而强制创建技术 Run 或持久化制品；需要持久回读的能力必须明确库侧 writer 与读取契约。平台可以保存带执行身份和输入引用的返回值投影，不能把投影伪装成库制品，或补写缺少的量化算法。

WealthQuant 不依赖 WealthOS，也不部署 HTTP/API 进程。WealthOS 只通过唯一 Gateway 导入库的公共 API，不导入私有模块或相邻仓库源码，不复制量化算法和技术 writer。智能体技术运行由基于成熟 Agent framework 的独立 WealthAgent 服务提供。

## 代码结构

```text
apps/api/       WealthOS 内部应用/领域/基础设施、FastAPI 与 WealthQuant adapter
apps/web/       Next.js 用户界面
packages/       WealthOS 自有的受限 SDK 或生成协议类型，不承载量化核心或 Agent runtime
infra/          容器、监控、备份和部署资源
scripts/        统一开发、测试和运维入口
docs/           产品、架构、开发、运维、参考、项目状态与档案
```

领域代码按业务模块组织。基础设施适配器只能实现应用层端口，不能反向决定业务状态或事实归属。WealthOS 不再把整个平台发布为量化脚本公共包，也不得导入 `wealth_agent` 内部模块；后端分层以[后端开发规范](../development/backend-architecture.md)为准，量化调用以[WealthQuant 集成架构](wealth-quant-integration.md)为准，Agent 只通过版本化 HTTP/队列协议调用独立进程。

## 运行组件

| 组件 | 责任 | 禁止事项 |
| --- | --- | --- |
| Web | 页面、交互、输入反馈和 read model 消费 | 权威计算、凭证处理、跨域隐式事务 |
| API | 协议、鉴权、用例、查询和审计 | 在请求内同步等待长运行完成 |
| Task Worker | 通用短后台任务和恢复 | 绕过业务用例直接修改多域事实 |
| Data/Quant Worker（WealthOS 进程） | 装配精确版本和获准资源，经唯一 Gateway 调用库的获取、检查、物化、训练和回测能力，记录 attempt、实际进度、结果引用与恢复信息 | 把 Worker 归给 WealthQuant、启动 Quant 网络服务、共享 ORM、复制算法或技术 writer、直接生成投资决定或访问无关凭证 |
| Research Worker | 隔离运行研究代码并生成受限产物；量化部分调用 WealthQuant | 访问凭证、任意网络或生产写接口 |
| Scheduler | 按启用计划创建到期 Task/ProgramRun，负责触发去重、并发、补跑政策并冻结本次输入版本 | 把周期调度交给库、自动批准业务对象或触发外部交易 |

目标部署可将训练和日常运行分配到不同设备：MacBook Pro M2 研究机负责月度实验、训练、回测和解释；AMD 8845 常驻主机负责数据更新、每日特征、获批准模型推理、API 和监控；SSD 保存 Parquet、数据库、模型和公告，外部备份覆盖 RawObject 与 DatasetSnapshot。运行环境、部署和资源分配均归 WealthOS；这不是当前部署已验收的声明。两台设备只交换签名模型制品、manifest、版本和受控输入，生产只能加载 Registry 中已由用户晋级的版本。

第一代资源基线为约 1,500 只股票 × 每年约 250 个交易日 × 五年，约 187.5 万行、100—180 个特征；ElasticNet 和 LightGBM 应在个人研究机可管理。低内存环境把特征控制在约 100—150 个，CatBoost 只使用缩小数据或作为 Challenger；资源实测通过后才比较八年窗口和更大特征集。每日推理只处理约 1,500—2,000 行、数百特征和少量树模型，不应成为 AMD 8845 的主要负担。磁盘、内存、备份恢复和模型加载仍必须通过部署基准测试，估算不能代替验收。

## 数据与存储

### PostgreSQL

保存身份、业务对象、状态、版本、审计、任务元数据和关系。已批准或已确认事实采用追加、冲销或新版本，不原地静默覆盖。

### 对象存储

保存数据原始对象、规范制品、研究产物、导出和备份。对象使用内容哈希、不可变 locator、媒体类型、大小和血缘记录。WealthOS 负责设施、访问权限与备份恢复；量化技术内容的生成、写入和读取走 WealthQuant 公共契约，平台导出和可重建投影使用独立身份，不改写技术制品。

### Redis 与队列

用于短期缓存、分布式协调和任务传递，不作为业务事实库。任务消息必须能从 PostgreSQL/outbox 恢复。

### 搜索索引

保存有界摘要与定位键，可重建。搜索结果必须经过当前用户权限过滤，不能成为新的事实来源。

## Task、ProgramRun 与幂等

所有长运行遵循：

1. API 在同一事务创建业务请求、Task/ProgramRun 和 outbox。
2. publisher 投递任务，Worker 取得 lease。
3. Worker 使用幂等键和 checkpoint 推进。
4. 需要持久技术结果时，由 WealthQuant 公共 writer 写出并通过公开契约回读校验；平台随后在自己的事务中关联引用、更新执行结果。纯计算只记录执行证据和返回值投影，不伪造技术制品。
5. 失败保存分类、影响和恢复动作；重试不重复写事实。

技术写入与平台事务不构成跨存储原子事务；技术结果已写出而平台更新失败时，恢复应复用既有结果身份并重建投影。ProgramRun 成功、技术质量、人工采用和计划启用分别拥有状态。

取消只能阻止尚未发生的工作，不能假装回滚已经提交的外部或数据库事实。库的协作取消不代表宿主进程已终止；进程隔离、硬超时和资源限额由 WealthOS 执行，没有库侧进度事件时只展示已知状态。

## 研究与量化隔离

- 使用固定镜像、非 root 用户、只读根文件系统和受限临时目录。
- 默认无外网、无数据库凭证、无 Redis、无云密钥、无用户 JWT。
- 输入为冻结数据与显式参数，输出必须符合 schema 和大小限制。
- 禁止任意模块导入、路径穿越、未审 pickle 和执行环境泄漏。
- 库侧技术产物经过哈希和读取契约验证后才进入平台结果引用；业务导出和投影不能冒充量化权威事实。

## 外部连接

允许的连接类型包括数据源、Zotero、Obsidian、只读历史事实文件和未来明确批准的工具。连接采用最小权限，凭证由 secret manager 或受限本地机制保存，业务表仅持有引用。

券商登录和写接口不属于系统架构。历史 broker connector、credential、live admission 和 order submission 代码在完成迁移前只能处于不可达、不可配置、不可调度的隔离状态。

## AI 架构

AI 请求统一经过 AI Gateway：

```text
业务页面
  -> AIRequest（上下文范围与用途）
  -> Privacy/Policy Gate
  -> WealthOS Agent client
  -> WealthAgent process（成熟 Agent/Runner、provider、tools、handoffs、guardrails、HITL）
  -> AgentRunResult / ToolReceipt / Citation
  -> WealthOS Schema/Citation Validation
  -> AICandidate
  -> HumanDisposition
  -> 业务草稿
```

模型和 WealthAgent 进程不可直接访问 WealthOS 数据库或用户凭证。WealthOS 按 AIRequest 签发用途、资源和工具范围；Agent 进程再次校验，只通过已注册 adapter 访问显式引用，或在自身进程内导入 WealthQuant Python public API；WealthQuant 不提供远程服务。输出仍视为技术候选，Agent 技术成功不等于 AICandidate 已接受。

公告、财报、监管和政策材料采用“全部文档 -> 来源/标题过滤 -> 内容哈希去重 -> 证券实体映射 -> 本地规则/轻量分类 -> 重要性排序 -> 高价值文档调用 API -> schema 验证 -> 实体/数值/引用交叉核对 -> Event Store”的路径。`facts` 必须指向原文定位，方向、重要性、新颖度、确定性、期限和证伪条件属于 assessment；未经验证的事件不能进入量化特征或决策门控。

来源优先级和预算分配由 WealthAtlas 的 AI 助手产品要求维护，工程以版本化配置接收，不在本架构页建立第二份数值表。AI Gateway 必须落实每日和月度上限、内容哈希缓存、相似文档去重与有限重试，并把预算消耗和降级暴露给产品；全市场普通新闻逐篇调用不属于目标架构。

## 安全与可观测性

- 所有写用例执行身份、资源所有权、权限、幂等和审计检查。
- correlation ID 贯穿 HTTP、Task、ProgramRun、日志、指标和产物。
- 日志不包含密钥、完整材料、个人资产明细或 AI 敏感上下文。
- 指标使用低基数标签，错误可定位到对象和恢复动作。
- 文件上传在隔离区验证类型、大小、内容和路径。

## 部署原则

- development、test、staging、production 使用相同镜像和显式环境配置。
- production 不从源码热加载，不使用开发 secret，不隐式创建 schema。
- 数据库迁移前建立可恢复备份，先在副本 dry-run。
- 发布失败保留现场；回滚应用前确认数据库兼容性。
- 生产构建和网络策略必须证明不存在可用券商写连接器、自动交易调度或隐式 AI 外发。

当前部署命令见[部署手册](../operations/deployment.md)，当前实现差距见[当前状态](../project/status.md)，三工程开发顺序和交付边界见[WealthOS 开发计划](../project/wealth-os-development-plan.md)。已完成的拆分与切换只在[迁移关闭记录](../project/wealth-quant-migration-plan.md)中取证。
