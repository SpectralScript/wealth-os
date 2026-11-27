# 数据模块架构

类型：稳定集成架构
状态：迁移目标
最后核验：2026-08-23
权威范围：WealthOS 数据产品入口、WealthQuant 数据边界、当前过渡实现和迁移约束

## 核心结论

量化数据 L1—L4 的核心实现归属独立 WealthQuant。WealthOS 不再拥有第二套数据获取、转换、PIT、物化、质量、Snapshot 或 Dataset 核心；它只通过 WealthQuant adapter 提供“外部数据源”和“标准数据”两个 Web 页面，并负责平台权限、secret、Task/ProgramRun、审计、错误展示和业务对象引用。

```text
WealthOS /data/sources
  -> source configuration + secret reference + health projection
  -> QuantGateway
  -> wealth_quant.data source capabilities

WealthOS /data/assets
  -> standard product projection + Snapshot catalog/read request
  -> QuantGateway
  -> wealth_quant.data L1—L4 runtime
  -> Snapshot / QueryReceipt / quality / artifact reference
```

旧 `apps/api/wealth_os` 与 `packages/wealth_quant_data` 已在 M6 移出代码工程。M6.12 又把当前仓库
`app/domain|application|infrastructure/data` 中的旧 L1/L2 writer 从 API、Web、Worker、Beat 和 CLI
断开。M6.18B 又将来源控制面迁入普通平台业务库；M6.18C 已物理删除旧
`app/domain|application|infrastructure/data`、consumer/runtime、专属测试与 `wealth_data` migration。

## 四层数据归属

| 层 | 定义 | 核心 owner | WealthOS 保存什么 |
|---|---|---|---|
| L1 来源副本 | 来源 API/文件完成协议解析后的 typed Snapshot | WealthQuant | source key、运行引用、健康与权限投影 |
| L2 标准数据 | 稳定代码、字段、类型、单位和时间语义 | WealthQuant | 目录/read projection、收藏和业务引用 |
| L3 派生数据 | PIT、Feature、Label、Universe、State 和指标 | WealthQuant | 量化项目、研究或风险中的 artifact reference |
| L4 应用数据集 | 训练、验证、回测或推理的不可变样本 | WealthQuant | ProgramRun 关联、使用目的和业务采用记录 |

L1—L4 载荷、manifest、质量和 lineage 不复制到 WealthOS 业务表。WealthOS 可以建立可重建 read model，但不能成为第二个 writer 或改变层级语义。

## WealthOS 产品面

### 外部数据源 `/data/sources`

- 显示 WealthQuant source adapter 的 capability manifest、支持数据和固定来源绑定。
- 保存平台 secret 引用、启停、权限、连接测试请求和最近健康投影。
- 停用来源不删除已有 Snapshot；需要新数据时明确返回 `source_disabled`。
- 来源协议、分页、重试、限流、Schema 解析和 L1 构建由 WealthQuant 负责。

### 标准数据 `/data/assets`

- 浏览 L2 目录、Schema、主键、时间、来源、覆盖、分区、质量和版本。
- 只读展示 WealthQuant Snapshot/分区；有界读取和结构化构建分别进入 QuantGateway 与 WealthOS 自有 Data/Quant Worker，二者都在进程内导入量化库。
- 显示 Snapshot、QueryReceipt、最后成功结果、影响和恢复动作。
- L3/L4 批量构建和训练/回测数据集从量化项目、Worker 或外部 Python 发起，不恢复独立数据页面。

目标产品不包含数据总览、数据工作流、数据导入、自动化、运行、质量、快照、权限或数据集等其它独立数据页面。账户、交易和持仓文件由各业务 owner 的导入用例处理。

## 调用和事务边界

```text
FastAPI router
  -> WealthOS data/quant application use case
  -> QuantGateway
  -> WealthQuant adapter
  -> wealth_quant public API
```

- 路由处理鉴权、DTO、状态码和错误体；平台用例处理权限、ProgramRun、审计和业务引用。
- adapter 负责公共类型转换，不导入 WealthQuant `_internal`、repository 或第三方 client。
- 短查询可进程内调用；长物化、L3/L4、训练和回测进入 WealthOS 隔离 Worker。WealthQuant 不启动或拥有该 Worker。
- WealthOS 数据库事务与 WealthQuant 制品提交不组成分布式事务；使用 outbox、幂等 key 和经验证 artifact reference 最终关联。
- source secret 只以最小范围注入 adapter，不进入 manifest、日志或 Web 响应。

## 当前实现

WealthQuant 已通过 WealthOS 自有的唯一 QuantGateway/Quant Worker 接入平台并成为 development 的 L1—L4 唯一
技术事实源。标准数据页只读其 Snapshot catalog 与 manifest 分区；旧 WealthOS L1/L2 物化和分区
API 已删除。当前只发布 27 项具有 WealthQuant Snapshot/有界读取路径的产品目录投影；这些定义只描述
业务口径，不意味着 WealthOS 拥有 payload。原 3 个 live 项因没有对应 Snapshot 契约已在 M6.18C 退役，
来源控制面只做连接探测，不得扩成通用 endpoint/parameters 来源代理。

当前约束：

- 新构建只通过本地 `wealth_quant`，或由 WealthOS 的 `quant_data_build` / Quant Worker 进程内导入后发起；失败时禁止旧 writer fallback。
- 行读取必须提交完整 DataContract、Snapshot 和有界 partition keys，不从旧目录字段猜测 PIT 时间语义。
- 旧平台数据内核、空表定义与 `wealth_data` migration 已删除，CI 阻止其重新出现。
- 首次 staging/production 部署前重新执行 M6.1，只能按环境证据另行审批切换和清理。

## 行情监测和重复计算

- 标准数据、固定因子值和已发布研究结果仍使用 WealthQuant 的 Snapshot、Parquet 及制品引用。固定版本行情每次读取时仍核验权限和原始制品。
- 行情监测使用现有 Redis 持久化卷保存可重建投影。TuShare 日线按来源配置版本、标的类型、代码及自然月保存，补采合并连续缺月。历史分区保留 30 天，已覆盖分区只复查最近 7 个自然日和新增日期，频率根据最新行情是否已收盘调整。短暂失败进入重试间隔，保留上次可读行情并标记延迟。
- 首页和行情分析的新浪公开行情在 Web 服务内合并同时到达的请求，成功响应复用 30 秒，沿用来源时间戳。
- 交易日历按年、上市退市清单按日、申万成分按行业保存。成分完整历史可以按生效和退出日期裁剪，复用时仍保留历史股票池口径。
- 图表、等权走势图、广度基准和固定因子评估按输入内容、参数及计算版本复用。因子评估须先完成固定 Dataset、来源和定义核验，正式结果仍通过原有制品流程登记。Redis 中的投影可随时重建。

## 迁移完成标准

- 只安装 WealthQuant、不启动 WealthOS，可以从来源构建并读取 L1—L4。
- Python 直接调用与 WealthOS adapter 对同一请求产生相同 Snapshot/artifact identity 和业务结果。
- WealthOS 只保留来源配置/secret、平台运行、权限审计和 read projection；重复数据 writer 为零。
- 旧包、核心代码、API、依赖、表和对象前缀已经按关闭证据完成 development 范围处置；首次非开发部署仍须独立完成备份、回读和环境准入。
- `/data/sources` 与 `/data/assets` 的正常、空白、部分、失败和恢复状态通过 Chrome 端到端验证。

当前数据开发顺序和双仓 owner 见[WealthOS 开发计划](../project/wealth-os-development-plan.md)，已完成迁移与回滚证据见[迁移关闭记录](../project/wealth-quant-migration-plan.md)，独立数据技术细节以 `../wealth-quant/docs/architecture/data-architecture.md` 为准。
