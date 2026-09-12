# 系统架构

类型：稳定技术架构
状态：维护中
最后核验：2026-08-23
权威范围：目标运行时、代码边界、存储、任务、外部连接、安全和部署原则

本文只拥有工程运行结构和非功能约束。投资政策、产品范围和预算目标以 WealthAtlas 为准；领域语义以[领域模型](domain-model.md)的工程映射为准；特征、标签、模型与阈值以[量化框架](../reference/quant-frameworks.md)的实现契约为准。本文可以说明这些要求怎样部署和受控，但不复制其完整规则表。

## 架构策略

WealthOS 采用模块化单体与隔离 Worker 组合。优先保持清晰领域边界和可恢复任务，不为模块名称机械拆分微服务。

```text
Browser
  -> Next.js Web
  -> FastAPI API adapter
       -> Internal application / domain modules
       -> WealthQuant adapter -> import independent wealth_quant Python library
       -> Agent client -> independent mature-framework wealth-agent service
       -> PostgreSQL
       -> Redis / task queue
       -> Object storage
       -> Search index
       -> Isolated research/data workers
       -> Read-only external connections
```

中低频量化决策支持按松耦合流水线组织，不以单一模型或 Qlib 运行接管产品：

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

蓝图中的模块名表达能力分区，不要求按名称拆成微服务或复制仓库目录。表中的纯计算由 WealthQuant Python 库实现；业务编排、HTTP API 和 Worker 进程始终由 WealthOS 拥有：

| 目标命名空间 | 责任 |
| --- | --- |
| data | sources、ingestion、canonical、PIT、quality、snapshots |
| feature | market、style、industry、price、fundamental、risk、event 特征 |
| context | market/style/industry regime |
| quant | universe、labels、datasets、factors、models、training、validation、backtest、registry |
| intelligence | documents、LLM、events、HumanInsight、hypotheses |
| signal | 把各专家原始输出转换为统一、版本化 Signal |
| decision | gating、ensemble、confidence 和建议状态机 |
| risk | asset、industry、portfolio、system 风险与预算 |
| portfolio | construction、constraints 和 paper portfolio |
| execution | simulator、cost model 和 manual records；不存在券商写连接 |
| monitoring | data、model、strategy/portfolio 和 system 监控 |
| jobs/api/ui | 不属于 WealthQuant；编排、HTTP API、受控查询和产品视图统一由 WealthOS 拥有 |

上述数据、特征、Context、量化、信号、模拟执行、组合和风险纯计算统一迁入独立 WealthQuant Python 库，该库不部署 HTTP/API 进程；智能体技术运行迁入基于成熟 Agent framework 的独立 WealthAgent 服务；研究业务事实、真实组合、投资决定、AIRequest/AICandidate、Task、API 和 UI 继续属于 WealthOS。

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
| Data/Quant Worker（WealthOS 进程） | 在 WealthOS 拥有的 Worker 中导入 WealthQuant，执行获取、检查、物化、训练和回测，并返回运行事件与制品 | 把 Worker 归给 WealthQuant、启动 Quant 网络服务、共享 ORM、直接生成投资决定或访问无关凭证 |
| Research Worker | 隔离运行研究代码并生成受限产物；量化部分调用 WealthQuant | 访问凭证、任意网络或生产写接口 |
| Scheduler | 创建到期 Task/ProgramRun | 自动批准业务对象或触发外部交易 |

训练和日常运行部署在不同设备：MacBook Pro M2 研究机负责月度实验、训练、回测和解释；AMD 8845 常驻主机负责数据更新、每日特征、获批准模型推理、API 和监控；SSD 保存 Parquet、数据库、模型和公告，外部备份覆盖 RawObject 与 DatasetSnapshot。两台设备只交换签名模型制品、manifest、版本和受控输入，生产只能加载 Registry 中已由用户晋级的版本。

第一代资源基线为约 1,500 只股票 × 每年约 250 个交易日 × 五年，约 187.5 万行、100—180 个特征；ElasticNet 和 LightGBM 应在个人研究机可管理。低内存环境把特征控制在约 100—150 个，CatBoost 只使用缩小数据或作为 Challenger；资源实测通过后才比较八年窗口和更大特征集。每日推理只处理约 1,500—2,000 行、数百特征和少量树模型，不应成为 AMD 8845 的主要负担。磁盘、内存、备份恢复和模型加载仍必须通过部署基准测试，估算不能代替验收。

## 数据与存储

### PostgreSQL

保存身份、业务对象、状态、版本、审计、任务元数据和关系。已批准或已确认事实采用追加、冲销或新版本，不原地静默覆盖。

### 对象存储

保存数据原始对象、规范制品、研究产物、导出和备份。对象使用内容哈希、不可变 locator、媒体类型、大小和血缘记录。

### Redis 与队列

用于短期缓存、分布式协调和任务传递，不作为业务事实库。任务消息必须能从 PostgreSQL/outbox 恢复。

### 搜索索引

保存有界摘要与定位键，可重建。搜索结果必须经过当前用户权限过滤，不能成为新的事实来源。

## Task、ProgramRun 与幂等

所有长运行遵循：

1. API 在同一事务创建业务请求、Task/ProgramRun 和 outbox。
2. publisher 投递任务，Worker 取得 lease。
3. Worker 使用幂等键和 checkpoint 推进。
4. 产物先校验并持久化，再原子更新运行结果。
5. 失败保存分类、影响和恢复动作；重试不重复写事实。

取消只能阻止尚未发生的工作，不能假装回滚已经提交的外部或数据库事实。

## 研究与量化隔离

- 使用固定镜像、非 root 用户、只读根文件系统和受限临时目录。
- 默认无外网、无数据库凭证、无 Redis、无云密钥、无用户 JWT。
- 输入为冻结数据与显式参数，输出必须符合 schema 和大小限制。
- 禁止任意模块导入、路径穿越、未审 pickle 和执行环境泄漏。
- 运行产物经过哈希和验证后才进入对象存储事实记录。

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
