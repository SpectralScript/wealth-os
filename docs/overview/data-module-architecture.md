# 数据模块架构

类型：稳定集成架构
状态：维护中
最后核验：2026-12-03
权威范围：WealthOS 数据产品入口与 WealthQuant 四层数据边界

## 核心结论

量化数据按用途分为原始数据、标准数据、因子数据和模型特征。WealthQuant 负责采集、历史时点可知性（PIT）、计算、固化与血缘。WealthOS 通过 QuantGateway 展示因子目录和因子值，按需展示来源与标准数据，并负责平台权限、凭证、任务、审计和业务引用。

```text
WealthOS /data/sources
  -> source configuration + secret reference + health projection
  -> QuantGateway
  -> wealth_quant.data source capabilities

WealthOS /data/assets -> QuantGateway -> 标准数据目录及固定版本
WealthOS /quant/factors -> QuantGateway -> 公共因子目录及固定因子值

WealthQuant
  TuShare 等来源 -> 原始归档 -> 标准版本 -> 固定因子值
  固定因子值 + 历史股票池 + 处理计划 -> 模型特征 -> 训练或预测
```

旧 `apps/api/wealth_os` 与 `packages/wealth_quant_data` 已在 M6 移出代码工程。M6.12 又把当前仓库
`app/domain|application|infrastructure/data` 中的旧 L1/L2 writer 从 API、Web、Worker、Beat 和 CLI
断开。M6.18B 又将来源控制面迁入普通平台业务库；M6.18C 已物理删除旧
`app/domain|application|infrastructure/data`、consumer/runtime、专属测试与 `wealth_data` migration。

## 四层数据归属

| 层 | 定义 | 核心归属 | WealthOS 用途 |
|---|---|---|---|
| L1 原始数据 | 来源响应及原始字段、采集范围与版本，以 TuShare 为主要来源 | WealthQuant | 来源登记、健康、权限和运行引用 |
| L2 标准数据 | 清洗并统一证券标识、字段、类型、单位和时间口径的领域事实 | WealthQuant | 按需查看目录、覆盖、质量与版本 |
| L3 因子数据 | 从固定标准数据计算的因子定义和观测值 | WealthQuant | 按 F01–F23 浏览，查看因子值、依赖、覆盖和评估 |
| L4 模型特征 | 对固定因子值执行排名、标准化、中性化等处理得到的模型输入字段 | WealthQuant | 通过固定 Dataset 引用供训练或预测消费 |

四层共用 WealthQuant 的数据版本库。Dataset 固定所选的输入范围、股票池和可选标签，可供规则、研究或模型使用。模型特征的处理口径和版本保存在固定结果的血缘中。WealthOS 保存业务引用和可重建的展示投影。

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
- 模型特征可由 WealthQuant Python 入口从固定因子 Dataset 生成。长时间的数据准备、训练和回测在 WealthOS 由既有 Worker 编排。

### 因子目录 `/quant/factors`

- 按 F01–F23 浏览公共计算定义，在详情核对标准数据依赖、固定因子值及覆盖和评估。
- 模型特征的处理、固定和回读使用 WealthQuant 原生接口。模型输入通过 Dataset 传递。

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

WealthQuant 通过唯一 QuantGateway/Quant Worker 接入 development。标准数据页读取其固定版本目录和分区，因子目录读取其公共定义和固定因子值。旧 WealthOS L1/L2 物化和分区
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

当前数据开发顺序和双仓分工见[WealthOS 开发计划](../project/wealth-os-development-plan.md)，已完成迁移与回滚证据见[迁移关闭记录](../project/wealth-quant-migration-plan.md)。技术细节见相邻 WealthQuant 仓库的 `docs/reference/data-layer-terminology.md`。
