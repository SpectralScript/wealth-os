# WealthQuant 迁移关闭记录

类型：已关闭迁移证据（非开发计划）
状态：已关闭（development-only；M0—M6.24 已完成，关闭状态为 `CLOSED_DEVELOPMENT_SCOPE`）
最后核验：2026-08-21
权威范围：已完成的 WealthOS 数据/量化核心处置、切换、验证、清理与目标环境回滚证据

> 本文因机器门禁、迁移审计和回滚取证保留，不再承担开发排序或“下一步”。当前开发只遵循
> [WealthOS 开发计划](wealth-os-development-plan.md)；WealthQuant 自身工作只遵循其仓库中的
> `docs/project/development-plan.md`。

## 目标

把可独立运行的量化核心迁入兄弟工程 `../wealth-quant`，使 WealthOS 只单向依赖其公开 API。迁移后关闭 WealthOS 不影响本地数据获取、L1—L4、训练、回测和组合研究；关闭 WealthQuant 只影响平台的新量化运行，不影响 WealthOS 其它数字化功能。

## 当前迁移来源

| 当前位置 | 当前能力 | 目标处置 |
|---|---|---|
| `apps/api/wealth_os` | 旧可导入平台运行时和数据门面 | M6 已移出代码工程；不再发布平台 Python 功能层 |
| `packages/wealth_quant_data` | 旧进程内/HTTP 标准数据 client | M6 已由 WealthQuant wheel 和 QuantGateway 取代并移出工程 |
| `app/domain/data` | 数据契约和规则 | 量化 L1—L4 迁入 WealthQuant；平台连接/权限语义留在 WealthOS |
| `app/application/data` | 目录、物化、查询和来源端口 | 核心迁入 WealthQuant；Web 用例改为 QuantGateway 调用 |
| `app/infrastructure/data` | SQLAlchemy、Parquet、来源和组合根 | 核心存储/来源迁入 WealthQuant adapter；平台投影留在 WealthOS |
| 研究/回测/Qlib/vectorbt/模型制品代码 | 量化实验与计算 | 纯核心迁入 WealthQuant；业务关联、采用和 Task 留在 WealthOS |
| 组合优化、风险和归因纯计算 | 数值核心 | 迁入 WealthQuant；真实组合账本、风险处置和决定留在 WealthOS |

精确源码、表、对象前缀、reader/writer、环境变量、测试、运维消费者和回滚锚点已登记在[M0 迁移台账](wealth-quant-migration-inventory.md)。M6.1 已交付强制只读采集器；项目所有者确认从未部署 production/staging，当前状态为 `NOT_APPLICABLE_GREENFIELD`。该状态只适用于 development，首次非开发部署前必须重新盘点。执行手册见[生产只读盘点](../operations/wealth-quant-migration-readonly-inventory.md)。

M6.2 已补齐首批生产 adapter；M6.3 已把适合同步短调用的 CVXPY、因子风险、vectorbt 和旧 identity
只读规划收敛到唯一 QuantGateway，并向兼容预检补充 optional dependency 状态。来源访问、对象写入和
native Qlib 训练不进入 FastAPI 同步请求，继续作为受控 Worker 与 shadow cutover 的后续任务。详见
[M6.3 状态](wealth-quant-m6-3-quant-gateway.md)。

M6.4 已建立按能力 `legacy / shadow / wealth_quant` 的路由、哈希差异证据、样本 assessment 与 fail-closed
切换门禁，并把组合优化作为首条真实双跑链路。所有能力默认仍为 legacy；development 可绑定绿地决定，
非开发环境仍必须有 production inventory、审批、报告 hash、公共能力和 optional dependency。其它能力
在各自用例接线和证据完成前保持冻结。详见[M6.4 状态](wealth-quant-m6-4-shadow-cutover.md)和
[能力切换手册](../operations/wealth-quant-capability-cutover.md)。

M6.5 已建立十组精确 retirement target、Schema、只读 assessment/CLI 和 CI 门禁，并完成绿地边界
重审。旧公共 Python 表面已退役；其余九组是平台 adapter/ORM/业务事实、迁移历史或 development
数据，全部 `KEEP`。报告为 `COMPLETE` 且 0 blocked；没有通过重新分类授权任何数据删除。详见
[M6.5 状态](wealth-quant-m6-5-retirement.md)。

M6.6 已在 WealthQuant 建立 `QuantConfig`/`open_quant` 稳定组合根，公开数据、实验、模型、制品、
回测、风险与组合 facade，并完成安全 CLI、public/v1 baseline 和破坏性 diff 门禁。该切片不改变
WealthOS writer、事实 owner 或切换决定；完整 QuantGateway/Worker 接线已由 M6.7 承接。详见
[M6.6 状态](wealth-quant-m6-6-stable-public-api.md)。

M6.7 已把 WealthOS 固定依赖升级到 WealthQuant `0.1.0a3`，完整扩展数据、Experiment/Run、模型、
Artifact、Qlib、回测、风险和组合 Gateway，并把数据构建、模型训练、Qlib 和事件回测长任务放入具备
幂等、取消、超时、stale recovery、稳定错误码和内容检查点的专用 Worker。该阶段没有自动切换旧
业务路由或事实 owner；逐能力接线仍服从 M6.4。详见
[M6.7 状态](wealth-quant-m6-7-gateway-worker.md)。

M6.8 已绑定 `WA-M6.8-DEV-001` 绿地决定，将 development 的数据快照、Experiment/Artifact、模型、
Qlib、event/vectorbt、风险/因子风险和组合优化切到 WealthQuant 权威；统一 `/quant` API/Worker 提供新
运行入口，重叠的旧事件回测与 Qlib 创建入口失败关闭，历史结果仍可读。该决定不适用于
staging/production，也不改变 WealthOS 的来源控制面、任意 Python 沙箱或业务事实所有权。详见
[M6.8 状态](wealth-quant-m6-8-development-authority.md)。

M6.9 已发布跨工程 `wealth-quant.fact-ownership/v1`，把量化技术事实、平台业务事实、稳定引用和可重建
投影明确分开；删除 WealthOS 内旧同步事件回测与旧 Qlib 执行链、旧专用镜像和前端旧入口。独立
WealthQuant `0.1.0a6` 生成 wheel/sdist/release manifest，WealthOS 只保留一个经 hash 与 lock
校验的 wheel。详见[M6.9 状态](wealth-quant-m6-9-ownership-cleanup-release.md)。

M6.10 已完成双仓库本地定版准备并把远端归属纠正为 `SpectralScript/wealth-os` 与
`SpectralScript/wealth-quant`；该切片当时未执行认证、push、tag 或真实发布验证。后续在明确授权下
已发布 WealthOS 当前分支，并为 WealthQuant a6 创建、验证和推送签名 tag `v0.1.0a6`。

M6.11 已物理删除 WealthOS 内旧 Python 源码执行器、参数扫描/vectorbt/滚动验收实现、Sandbox
Gateway 与旧 Worker 分流，并移除四个 `/backtests/python/*` 创建入口。历史运行、制品、回测和策略
治理继续保留，新计算只允许走 QuantGateway/Quant Worker 或直接导入 WealthQuant。详见
[M6.11 状态](wealth-quant-m6-11-python-research-backtest-retirement.md)。

M6.12 已把 development 的 L1—L4 manifest、Parquet、质量、lineage 与构建/读取入口切到 WealthQuant；
删除旧标准数据物化/分区 API 和 Web writer，Data Worker/Beat/CLI 只保留来源健康控制面。旧历史表和对象
未删除且不再可写；逐行读取必须绑定完整 WealthQuant DataContract、Snapshot 与 partition keys。详见
[M6.12 状态](wealth-quant-m6-12-l1-l4-data-fact-cutover.md)。

M6.13 已关闭 WealthOS 剩余的风险快照、组合优化结果、因子模型发布、RunArtifact 附加、Python 策略
版本和健康重算 writer；历史 ORM 继续只读或仅允许人工治理字段变化。QuantGateway 新增无 ORM 双写的
组合优化和 WealthQuant Model Registry 查询/事件链/人工批准迁移。没有删除历史数据。详见
[M6.13 状态](wealth-quant-m6-13-risk-model-artifact-orm-closure.md)。

M6.15 已完成迁移关闭审计：15 项控制覆盖独立运行、单向依赖、公共契约、不可变发布消费、唯一
Gateway/Worker、L1—L4、研究/回测、风险/模型/Artifact/ORM、事实归属、历史数据保护和 CI 门禁。
development 范围没有未处置 blocker，状态为 `CLOSED_DEVELOPMENT_SCOPE`。staging/production 与远端
首发没有被冒充为已验证；首次非开发部署重新开启独立的环境迁移生命周期。详见
[M6.15 关闭审计](wealth-quant-m6-15-migration-closure-audit.md)。

M6.16 在关闭审计后补做前端消费面纠偏：删除仍指向旧 Strategy、Signal、Backtest、研究因子发布和
PortfolioOptimization API 的 client、组件与类型，并把前端 `/api/v1/*` 字面路径和 OpenAPI 的一致性
纳入 policy。该纠偏不改变 M6.15 冻结的事实 owner、wheel 身份或非开发边界。详见
[M6.16 状态](wealth-quant-m6-16-frontend-consumer-closure.md)。

M6.17 在消费面收口后固定单一量化权威：删除 legacy/shadow 路由器、旧组合优化 adapter 和后端
选择配置；权威报告升级为 v2，所有能力恒选 WealthQuant；导入图门禁保证只有唯一 adapter 可以直接
导入包，Gateway 也只有一个构造点。详见
[M6.17 状态](wealth-quant-m6-17-single-authority.md)。

M6.18A 已拆除 12 个旧 ORM/query-port 消费者：风险、交易、绩效、研究、市场状态、FX 与因子数据
改经 QuantGateway 选择 WealthQuant canonical 且质量通过的 Snapshot，并执行契约驱动的有界分区读取；
平台业务质量事件迁到 AuditLog。底层旧 ORM 与 migration 已在 M6.18C 完成物理删除。详见
[M6.18A 状态](wealth-quant-m6-18a-old-orm-consumers.md)。

M6.18C 已删除 WealthOS 内第二套 L1—L4 领域、应用、基础设施、consumer/runtime、专属测试和
`wealth_data` migration，Alembic 只保留旧 public 数据清理、Workflow、旧量化 ORM 清理和来源控制面
四个后续节点。无 WealthQuant Snapshot 读取契约的 3 个 live 项已退役。详见
[M6.18C 状态](wealth-quant-m6-18c-legacy-data-retirement.md)。

M6.19 已执行 development-only 数据库归零入口：只对精确校验后的 `wealth-os-development` PostgreSQL
容器与 `wealth_quant` 数据库执行 drop/create，再从当前 Alembic head 重建；不删除任何 volume，
也不作用于 test/staging/production。数据库已迁移到 `20260819_0126` head，51 个已退役旧表不存在，
排除 Alembic 账本后的当前业务表均为空。M6.19 的数据库归零证据与后续 M6.18C 源码/迁移物理退役
证据相互独立。
详见[M6.19 状态](wealth-quant-m6-19-development-database-reset.md)。

M6.20 已清理 12 个失效/冗余结构对象并补齐 10 个 ORM 索引；M6.21 已把前端完整模板路径与 HTTP
方法纳入 OpenAPI 负向门禁；M6.22 已关闭 ARM64 optimization 依赖、陈旧 S3 skip/job 和交付验证
缺口。当前 development 的代码、空库迁移、备份恢复、容器门禁与 Chrome 用户路径均已闭环；首次
staging/production 部署仍按目标环境重新执行 M6.1 与发布手册。详见
[M6.20](wealth-os-m6-20-database-structure-cleanup.md)、
[M6.21](wealth-os-m6-21-contract-gates.md)与
[M6.22](wealth-os-m6-22-delivery-freeze.md)。

M6.23 已把 PostgreSQL、SQLite、ClickHouse、MinIO、备份与 Compose 运维身份收敛为 WealthOS，
保留 WealthQuant runtime/artifact 技术身份；M6.24 已移除 WealthOS 对 AKShare/Tushare 等量化第三方
包的直接声明，来源、优化与 Qlib 运行时只经固定 a6 extras 安装。详见
[M6.23](wealth-os-m6-23-operations-identity-cleanup.md)与
[M6.24](wealth-quant-m6-24-third-party-dependency-ownership.md)。

分离后的本机收尾也已完成：旧单体工作树已退出正式源码路径；8 个旧 WealthQuant Docker 卷经标签、
引用和内容审计后，5 个数据卷先完成只读归档与 SHA-256 校验，再按精确名称删除，当前 WealthOS runtime
卷保持存在。卷证据与恢复位置见[遗留执行最终处置清单](wealth-os-legacy-execution-disposition.md)。

## 与 OS01—OS07 的关系

- OS01 先完成边界冻结、数据契约、黄金样本、WealthQuant Q01/Q02 起点和 WealthOS QuantGateway；不继续扩展平台内公共 Python 门面。
- OS01/OS02 完成 L1—L4、量化实验、模型和回测核心迁移，并把数据页面/API 切到 adapter。
- OS03—OS07 只在需要量化结果时消费公开制品；研究、组合、风险、决定、任务和 AI 继续是 WealthOS 平台域。

迁移不建立第二套阶段编号。具体实现任务进入当前 issue/PR；WealthQuant 自己使用 Q01—Q06 开发阶段。

## 实施顺序

### 边界与黄金样本

M0 源码与代码侧数据事实基线已经建立，M1—M3 已完成 L1—L4 本地合成闭环；M4 已完成 Experiment/Run、安全 Artifact、Ridge、Validation、Model Registry 和 Qlib 受控端口；M5 已完成 Strategy/Signal/OrderIntent、现实约束事件回测、Fill/Ledger、收缩协方差、尾部/压力风险、归因、约束优化、RiskUnit 和 PaperPortfolio 的本地合成闭环。真实来源、远端对象、生产第三方 adapter、跨工程数值差异和 QuantGateway 仍按后续切片推进。

M6 已增加 WealthQuant compatibility manifest 与 CLI，WealthOS 通过版本化 wheel 建立唯一
QuantGateway、兼容预检 API、风险/优化/回测映射和直接调用等价测试，并清理无运行时消费者的旧
公共 Python 门面与 SDK。M6.12 已关闭 development 旧 L1/L2 writer 的所有运行入口，M6.13 已关闭
剩余量化技术 ORM writer。M6.15 已关闭 development 迁移计划；历史 ORM、表和对象继续受保留规则
保护，首次非开发部署前必须重新盘点，物理清理仍需独立授权。

M6.1 已实现 PostgreSQL catalog/精确计数/时间范围/外键孤儿/writer 观察，以及 S3 前缀 inventory、
有界回读、内容 hash、缺失引用和孤儿候选报告。采集器在连接级强制只读并限制 SQL/S3 操作，但工具
就绪不能替代目标环境报告；`WQM-DEC-001/002` 在 production `COMPLETE` 证据取得前继续阻断。

M6.4 的组合优化先导只改变调用路由和证据保存，不改变唯一 writer 或数据 owner。shadow 永远返回
PyPortfolioOpt 旧结果；显式切换后 WealthQuant/CVXPY 失败将拒绝请求，不静默回退。

- 已冻结 L1—L4、Experiment/Run、Artifact、线性模型状态、Validation、Model Registration、Backtest/Fill/Ledger、Risk/Constraint 和 PaperPortfolio 的 canonical identity 与合成样本；后续补真实来源、远端对象、生产框架 adapter 和跨工程映射。
- 建立 `QuantGateway`、版本协商和架构测试；禁止新增 `wealth_os` 公共功能与散落量化导入。
- 分离平台事实和量化事实，确认每个表和对象只有一个目标 owner。

### 代码提取

- 从纯契约和确定性转换开始，去除 FastAPI、SQLAlchemy model、Celery 和 HTTP DTO 依赖。
- 在 WealthQuant 使用端口接入来源、存储、时钟、执行器和 artifact backend。
- 先完成直接 Python 黄金测试，再把 WealthOS API/Worker 改为 adapter 调用。

### 数据迁移与切换

1. 首次 staging/production 部署前，使用专用只读身份执行 M6.1，取得未截断的表、对象和 writer 证据；当前 development-only 不执行本段。
2. 建立数据库和对象存储可恢复备份。
3. 在隔离目标复制必要载荷与元数据，核对 Schema、行数、hash、时间/PIT、lineage、质量和代表性查询。
4. 保持旧 writer 唯一，按单项 capability 使用只读 shadow comparison 比较新路径，形成内容寻址
   assessment 并单独审批。
5. 维护窗口内停写，最终同步，切换新 writer 和 reader；禁止 dual-write。
6. 完成 Web、Python、Worker、恢复和回滚验证后，停用旧路径。

本计划不授权真实数据迁移、删表或删除对象；执行时必须单独审批精确目标。

### 清理

- 使用 M6.5 machine manifest 对每个目标单独评估；当前 CLI 只提供 `plan`，不提供通用删除能力。
- 旧公共门面已移出；重复 domain/application/infrastructure、API、Worker、ORM 只有在对应能力完成
  cutover/soak、reader/writer 归零和回滚验证后删除。
- 数据表和对象前缀只有在 M6.1、备份回读、引用扫描、保留期和精确用户授权后处置；Alembic 历史永久保留。
- 更新实现映射、能力清单、事实所有权、状态语义、API、运维和恢复手册。

## 验收

- `wealth-quant` 可独立检出、安装、构建、测试和完成代表性数据到回测流程。
- WealthQuant 导入图无 WealthOS/FastAPI；WealthOS 量化调用只经过唯一 adapter。
- Python 直接调用和 WealthOS adapter 对相同输入得到同一 Snapshot/artifact identity 和已定义容差内结果。
- WealthOS 数据主导航只有 `/data/sources` 与 `/data/assets`；旧页面、API 和兼容跳转不存在。
- Writer 唯一、旧代码不可达、旧数据可恢复、版本升级/回滚和故障降级通过。
- 关闭 WealthOS 后 WealthQuant 可运行；WealthQuant 不可用时 WealthOS 非量化功能和已有结果可安全使用。

以上验收已由 M6.15 在 development-only 边界内关闭，并由 M6.16 补齐前端消费契约、M6.17 固定
单一量化权威。后续功能分别进入
WealthQuant 自身路线或 WealthOS `OS01—OS07`；首次 staging/production 部署按目标环境重新执行迁移门禁。

## 回滚

切换前保留经过回读的旧版本、数据库备份、对象清单和配置。回滚只恢复冻结的旧 reader/writer，不把新旧数据合并、不反向覆盖新 artifact。若 Schema 已产生不可逆变化，停止回滚并采用已验证的前向修复；不能仅回滚应用镜像。
