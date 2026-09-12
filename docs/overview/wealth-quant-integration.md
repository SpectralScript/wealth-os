# WealthQuant 集成架构

类型：稳定技术架构
状态：M6.17 单一量化权威已收口；首次非开发部署执行环境准入门禁
最后核验：2026-08-23
权威范围：WealthOS 与 WealthQuant 的依赖、调用、事实、运行和兼容边界

## 核心结论

WealthOS 与 WealthQuant 是独立工程，依赖方向固定为：

```text
wealth-os -> wealth-quant
wealth-quant -X-> wealth-os
```

WealthQuant 提供可脱离 Web 独立运行的量化 L1—L4、特征、实验、模型、验证、回测、组合和风险研究能力。WealthOS 提供 Next.js/FastAPI 产品、用户和权限、Task/ProgramRun、审计、AI、研究、真实组合、投资决定及整个 WealthAtlas 的数字化运行。

旧 `apps/api/wealth_os` 与 `packages/wealth_quant_data` 已在 M6 移出代码工程；M6.18C 又物理删除了平台内 `app/domain|application|infrastructure/data` 第二套 L1—L4 内核。WealthOS 只保留 Web 用例编排、权限、平台业务 ORM、平台自有 Worker、审计投影、来源控制面和 QuantGateway 映射；Worker 只在自身进程内导入 WealthQuant，后者不拥有服务或 Worker。当前从未部署 staging/production，非开发 writer 与清理仍须重新验收。

## 事实所有权

| 事实 | 唯一 owner | 另一方怎样使用 |
|---|---|---|
| L1—L4 契约、载荷、Snapshot、质量和血缘 | WealthQuant | WealthOS 保存稳定引用、权限投影和用户可见摘要 |
| Experiment、QuantRun、Metric、Artifact、模型技术制品、Backtest、PaperPortfolio | WealthQuant | WealthOS 发起、展示、比较并关联业务对象 |
| source adapter 能力和 capability manifest | WealthQuant | WealthOS 保存 secret 引用、启停和平台健康投影 |
| User、Role、Session、Task、ProgramRun、Notification、Audit | WealthOS | WealthQuant 不感知平台用户或权限模型 |
| ResearchConclusion、真实 Portfolio/Ledger、RiskDisposition、Decision | WealthOS | 引用 WealthQuant 的不可变结果，不复制算法事实 |
| 模型采用 | WealthOS/Human 的业务记录 | WealthQuant Registry 可保存外部 HumanApproval 的技术 registration，但不拥有平台采用决定、不替人采用 |

WealthQuant Run 与 WealthOS ProgramRun 是关联而非同一状态机：前者记录量化执行事实，后者记录平台编排、权限、用户可见进度和恢复。两者使用 correlation ID 与 artifact reference 连接。

## 调用方式

| 方式 | 场景 | 约束 |
|---|---|---|
| 进程内 Python | 目录、短查询、轻量计算 | adapter 显式创建/关闭 runtime；请求不得等待长训练 |
| WealthOS 隔离 Worker | 数据构建、训练、回测和批量计算 | 进程由 WealthOS 拥有，内部导入 WealthQuant；消息只传稳定请求和引用，不传 ORM/session/JWT |
| CLI/子进程 | 本地运维和迁移过渡 | 固定退出码、JSON 事件和 manifest，日志不是契约 |
| 制品交换 | 多设备与离线研究 | 校验和、Schema、包版本、环境与采用记录齐全 |

M6.7 已将同步平台端口扩展到数据 catalog/有界读取、Experiment/Run 和安全 Artifact，并将
Snapshot 构建、模型训练、Qlib workflow 隔离到 WealthOS 专用 Worker。API 与 Worker 共享显式
`WEALTH_QUANT_RUNTIME_ROOT` 持久卷；任务只保存稳定请求、结果投影和内容检查点。具体版本、错误映射
与恢复语义见[M6.7 状态](../project/wealth-quant-m6-7-gateway-worker.md)。

M6.8 已在 development 环境启用内容哈希绑定的能力权威清单。平台量化调用通过 `/api/v1/quant`
或既有组合优化用例进入唯一 Gateway/Worker；公共能力或 optional dependency 不满足时失败关闭，不回退
旧计算。旧事件回测和 Qlib 创建入口停止接受新运行，历史结果仍可读取。外部数据源控制面、任意 Python
源码沙箱和平台业务事实不属于该量化核心切换。详见
[M6.8 状态](../project/wealth-quant-m6-8-development-authority.md)。

M6.13 后，`/quant` 同步面还包括原生组合优化与 Model Registry 当前状态、事件链和人工批准迁移；
风险、优化、模型与 Artifact 结果不再回写 WealthOS 量化 ORM。平台只保存 Job/checkpoint/稳定引用，
或修改严格列入白名单的人工治理字段。历史 ORM 处置见
[M6.13 收口](../project/wealth-quant-m6-13-risk-model-artifact-orm-closure.md)。

M6.15 已对以上边界进行聚合关闭审计，并把 `CLOSED_DEVELOPMENT_SCOPE`、精确 wheel/契约 hash、
15 项控制和未验证边界冻结为机器记录。后续新量化能力直接按本架构演进，不再恢复迁移期旧实现；
首次 staging/production 部署必须另取环境证据。详见
[M6.15 关闭审计](../project/wealth-quant-m6-15-migration-closure-audit.md)。

M6.16 进一步删除前端对旧 Strategy、Signal、Backtest、FactorModelRelease 与
PortfolioOptimization ORM API 的残余消费，并以 OpenAPI 路径门禁约束所有生产前端源码。新的量化
Web 交互必须消费 `/api/v1/quant` Gateway/Worker 或明确的平台业务 API，不得恢复历史技术路由。详见
[M6.16 前端消费面收口](../project/wealth-quant-m6-16-frontend-consumer-closure.md)。

M6.17 删除 WealthOS 的 legacy/shadow 执行路由与后端选择配置，`/api/v1/quant/authority` v2 恒定声明
`authority=wealth_quant`。版本、能力或运行时依赖不满足时失败关闭，不得调用平台旧算法。详见
[M6.17 单一量化权威](../project/wealth-quant-m6-17-single-authority.md)。

## FastAPI adapter

标准调用路径：

```text
router
  -> WealthOS application use case
  -> QuantGateway port
  -> WealthQuant adapter
  -> wealth_quant public API
```

路由负责 HTTP 鉴权、DTO、状态码和错误体；application use case 负责平台事务、权限、Task/ProgramRun 和业务关联；adapter 负责把稳定请求转换为 WealthQuant 类型并把结果/错误转回。页面、路由和用例均不得导入 WealthQuant `_internal`、repository 或第三方 adapter 内部对象。

## 版本与兼容

- WealthOS 在锁文件中固定经过验证的 WealthQuant 兼容范围，不使用路径穿透导入。
- `package_version`、`api_version`、`schema_version` 和 `artifact_version` 分开管理。
- 升级 PR 必须通过公开 API 契约、artifact 回读、黄金样本、数值容差、错误映射和 Web 端到端测试。
- WealthQuant 版本不兼容时启动预检失败，不做静默格式转换；已有制品保持可读。
- 生产回滚先判断新制品是否仍向后可读，不能仅回滚容器而忽略数据/manifest 兼容。
- 当前固定版本、wheel hash 和必需能力见[兼容矩阵](../project/wealth-quant-compatibility-matrix.md)。

## 失败和安全降级

- 短调用超时或失败：保存结构化原因，显示最后成功结果、截止时间、影响和恢复动作。
- 长运行失败：ProgramRun 关联 WealthQuant Run 的错误、checkpoint 和 artifact；重试不得重复写业务事实。
- WealthQuant 不可用：量化新运行停止，研究、组合、决定等非量化平台功能继续使用已有事实和人工路径。
- secret 由 WealthOS 管理并以最小授权注入来源 adapter；不得写入请求日志、artifact 或 manifest。
- 两边均永久禁止券商写接口和自动下单。

## 架构门禁

- WealthQuant 仓库扫描不得出现 `wealth_os`、FastAPI DTO 或 WealthOS `app` 导入。
- WealthOS 量化调用只能经过 `QuantGateway` 和指定 adapter；禁止散落直接导入，也禁止把 adapter 暴露成 WealthQuant 网络服务。
- 跨工程 DTO 必须来自 WealthQuant 公共包或版本化 JSON/Arrow Schema，不共享源码文件。
- 当前跨仓交付顺序和职责边界见[WealthOS 开发计划](../project/wealth-os-development-plan.md)；已完成的迁移和首次非开发部署取证见[迁移关闭记录](../project/wealth-quant-migration-plan.md)。
