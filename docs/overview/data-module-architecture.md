# 数据模块架构与用例

类型：稳定数据架构
状态：维护中
最后核验：2026-08-14
权威范围：DataAsset、Source、运行、质量、Snapshot/Release、PIT、血缘、查询和消费边界

## 目标

WealthOS 数据平台为研究、量化、组合、风险、决策和复盘提供可识别、可验证、可冻结、可重放的数据。它优先保证时间点正确、来源透明、质量可解释和故障可恢复，不追求超低延迟或无边界规模。

第一代中低频系统以 A 股日频为落地市场。结构化数据和公告索引优先使用已获授权的 TuShare 能力，关键事件仍以交易所公告、公司正式财报和监管文件原文为事实来源。来源按用途分级，而不是把所有文本等权送入模型：

| 级别 | 来源 | 首要用途 |
| --- | --- | --- |
| S | 交易所公告、公司正式财报、监管文件 | 事实确认和风险判断 |
| A | TuShare 行情、复权、财务、指标和行业 | 核心量化 |
| B | 权威新闻、产业政策、公司正式互动 | 事件增强 |
| C | 普通财经媒体和研报 | 研究线索 |
| D | 社交媒体和短视频观点 | 不进入第一代核心模型 |

全市场历史新闻不是数据底座的前置条件；全市场历史公告只有在权限、许可、存储和恢复均通过验收后才纳入长期留存。

## 核心对象

| 对象 | 责任 | 关键不变量 |
| --- | --- | --- |
| DataAsset | 定义一种稳定数据资产及其 schema | code 和语义版本稳定 |
| Source | 保存某类固定连接器的唯一配置、启用状态与健康投影 | 每个 `connector_code` 永久最多一行；凭证只保存受限引用或密文 |
| SourceStream | 描述来源中的具体数据流 | 与资产映射显式、可版本化 |
| DataContract | 字段、类型、键、时间和兼容规则 | 变化必须可检测和迁移 |
| MaterializationDefinition | 从直接上游到本层资产的确定性转换或计算 | 固定版本、无隐式外部状态 |
| DataRun | 一次获取、物化、检查或发布请求 | 幂等、可取消、可恢复 |
| TaskRun/ExecutionAttempt | DAG 任务与单次执行 | lease、checkpoint 和尝试历史完整 |
| RawObject | 可选的传输正文或来源文件证据，不属于业务四层数据 | 内容寻址、不可覆盖，受许可和保留策略约束 |
| CoverageEvidence | 物化、分区与 Snapshot 上记录的范围完整性证据 | 成功空结果也有证据，失败不能推进覆盖范围 |
| CanonicalPartition | 符合所属层 DataContract 的 typed 列式分区 | schema、分区和 hash 可验证 |
| AssetCheckResult/QualityIssue | 质量检查和问题 | 不用一个全局 ready 掩盖上下文 |
| DatasetSnapshot | 一组不可变资产版本 | manifest 固定、可时间旅行 |
| AssetRelease | 面向 research/production 的命名发布 | 只指向合格 Snapshot |
| QueryReceipt | 一次读取的输入与结果证据 | 保存 release、范围、hash 和时间点 |
| LineageEvent | 对象间生产与消费关系 | 可追踪上游和受影响下游 |

## 统一术语

用户界面、API 说明、日志和文档统一使用以下名称，避免把传输、分区、缓存和快照混为一谈：

| 术语 | 统一含义 | 不应写成 |
| --- | --- | --- |
| 来源连接器 | AKShare、TuShare 等平台内置来源包类型 | 用户添加的数据源实例 |
| 来源配置 | 某个 `connector_code` 永久唯一的连接参数、凭证状态和启用状态 | 可删除、可创建多份的数据源 |
| 来源 API | 被标准数据固定引用的来源包 API | “原始 API” |
| RawObject | 许可和审计策略允许时保存的传输正文或来源文件证据 | L1 来源副本 |
| L1 来源副本 | 来源 API 完成协议解析后的 typed 行或业务对象 | HTTP 响应、原始 JSON、L1 标准数据 |
| L2 标准数据 | 从固定 L1 输入转换出的统一业务事实 | 来源响应缓存 |
| 固定自然分区 | 查缺、刷新和重算的完整逻辑单位 | 任意区间差、逐行缓存 |
| Canonical Parquet | 符合所属层 DataContract 的不可变列式载荷 | “数据库缓存文件” |
| StandardDataSnapshot | 一次 L2 `/read` 固定的分区集合和读取证据 | 分区是否缺失的判断依据 |
| DatasetSnapshot / Release | 通过治理流程冻结并发布给特定用途的数据资产版本 | 可变 latest 或普通响应缓存 |

## 四层数据体系

量化数据采用四层资产体系。四层都通过 `DataAsset`、`DataContract`、
`MaterializationDefinition`、质量政策和 Snapshot/Release 管理，不为每层另建一套平台。
层级表示数据语义和依赖方向，不等同于四个数据库。

| 层级 | 稳定名称 | 内容 | 允许的直接上游 | 典型消费者 |
| --- | --- | --- | --- | --- |
| L1 | 来源副本项（Source Replica） | TuShare、AKShare 等来源 API 解析后的有类型行或业务对象，字段和单位保持来源语义 | 外部 `SourceStream` | L2 转换、来源核验 |
| L2 | 标准数据项（Standard Data Item） | 统一代码、字段、类型、单位和时间语义后的标准事实 | 一个或多个 L1 | 查询、L3 计算 |
| L3 | 派生数据项（Derived Data Item） | 从 L2 确定性计算的指标、特征、标签、Universe、交易状态等 | L2，必要时其他无环 L3 | 研究、组合、L4 组装 |
| L4 | 应用数据集（Application Dataset） | 面向训练、回测、推理或特定量化计算冻结的样本矩阵与切分 | L2/L3 的固定 Snapshot | 模型训练、回测、正式计算 |

“指标项”不足以覆盖 Universe、标签和交易状态，因此第三层统一称为“派生数据项”，再以
`feature`、`indicator`、`label`、`universe`、`state` 等 subtype 分类。第四层不只包含模型
训练数据，统一称为“应用数据集”，训练数据是其中 `training` 用途的一类。

实现时为 `DataAsset` 增加显式 `data_layer`（`source_replica`、`standard`、`derived`、
`application_dataset`）和可选 subtype，不能依赖 asset key 前缀推断层级。现有 L2 key 保持
稳定；L1 可使用 `source_tushare_daily`、`source_akshare_stock_zh_a_hist` 一类 snake_case key。
现有 `CanonicalPartition` 可以继续作为各层共用的“符合本层 DataContract 的 typed partition”，
其中 canonical 表示平台契约合规，不表示所有分区都是 L2 标准数据。

### 传输证据不属于 L1

HTTP 响应正文、SDK 序列化结果和下载文件属于传输证据 `RawObject`，不是“来源副本项”。
L1 必须已经完成协议解析，形成 TuShare/AKShare 原始字段语义下的表或业务对象。许可允许且
审计需要时可以同时保存 RawObject；不保存正文时仍需保存响应 hash、请求参数 hash、来源
版本、行数和 schema fingerprint。下游日常读取 L1，不解析 HTTP envelope。

```text
外部 SourceStream
  -> 可选 RawObject / ExtractionEvent（传输证据）
  -> L1 Source Replica
  -> L2 Standard Data Item
  -> L3 Derived Data Item
  -> L4 Application Dataset
```

### 三种身份必须分开

每层不能只依赖一个“主键”判断是否需要工作，必须同时维护三种身份：

1. **业务主键**：一行事实代表什么，用于唯一性检查和增量合并。例如日行情为
   `(ts_code, trade_date)`。
2. **版本身份**：同一业务事实的哪个来源或修订版本。财报、公告、名称历史等通常还需要
   `known_at`、公告日期、来源修订号或内容 hash；新版本追加，不能覆盖旧版本。
3. **物化身份**：这批结果如何产生。由资产和契约版本、请求 scope、上游 Snapshot/hash、
   转换或计算代码 hash、参数和日历等组成稳定 fingerprint。fingerprint 相同才可复用结果。

主键存在不代表分区完整，也不能证明空结果已成功检查。平台另外维护 `CoverageEvidence`：

```text
asset_key + contract_version + scope_identity + partition_key
+ materialization_fingerprint + status + observed_watermark + fresh_until
```

这是逻辑契约，优先复用现有 `RunPartition`、`AssetMaterialization.coverage`、checkpoint 和
`DatasetSnapshot.coverage` 保存；只有查询性能确有需要时才增加独立 projection，不另建第二套
权威状态。只有 `complete` 或经过策略允许的 `complete_empty` 才能覆盖请求范围。鉴权失败、限流、解析
失败、质量阻断和部分分页都不能写成空数据或推进 watermark。

### L1-L2 固定分区机制与后续复用边界

当前只为 L1、L2 实现并验证固定自然分区规划器。请求范围先按数据项的业务时区对齐为完整日、月、
年或整项 Snapshot 分区，之后只做 `scope_identity + partition_key` 等值查询，不再对任意区间求差，
也不把多维主键解释成需要几何切割的高维立方体。首尾允许有界过取，返回时再按原始请求裁剪。
L3、L4 在未来引入具体数据项时再实现相同机制；当前文档中的四层模型不等于后两层已经具备
分区覆盖、向下取数或持久化实现。

```text
调用请求 [2026-04-10, 2026-07-10)
  -> month=2026-04 [04-01, 05-01)
  -> month=2026-05 [05-01, 06-01)
  -> month=2026-06 [06-01, 07-01)
  -> month=2026-07 [07-01, 08-01)
  -> 按对象精确查询四个 partition_key
  -> 仅对 missing / stale 分区整块物化
  -> 按业务主键合并，再裁剪回原请求范围
```

分区键负责“请求和重算哪一块”，业务主键负责“块内哪一行重复”，物化 fingerprint 负责
“哪一版结果可复用”。三者不得互相代替。平台明确区分两种分区：

覆盖批量查询必须携带逐原子分区期望：L1 为 `scope_hash + materialization_fingerprint`，L2 为
`scope_hash + input_snapshot_hash + materialization_fingerprint`。数据库新鲜度只能在这些身份
完全相同后判断；禁止先按 scope 命中，再在应用层误用旧实现或旧 L1 Snapshot 的证据。单次规划
最多展开 1000 个原子分区。

- **逻辑请求分区**：`scope_identity + partition_key` 的合成身份，最多 3 维。时序数据通常是
  一个或两个对象维度加一个自然时间桶；例如 A 股日行情为 `ts_code + month`。宏观 API 会返回
  完整历史，因此采用 `snapshot=all`；银行间利率支持日期范围，采用 `year`，再在分区内按曲线和
  期限过滤。超过 3 维必须改为 Snapshot、降低分区维度或把其余字段保留在
  业务主键中，禁止构造高维请求立方体。
- **物理存储分区**：Parquet 目录布局，最多 3 维，R01 的 27 个 L2 持久化项实际只使用一个
  `month`/`year` 时间桶或不切目录。`ts_code`、`index_code`、`tenor` 等高基数字段只用于排序、
  过滤和行级主键，不生成单对象文件。

运行时可把对象字段规范化存入 `scope_identity`、把自然时间桶存入 `partition_key`；二者共同构成
页面展示的逻辑请求分区。一个分区只有以下有效终态：

- `complete`：完整成功且有行；
- `complete_empty`：完整成功但合法为空，使用较短 TTL；
- `failed`：失败，只保留运行事实，不推进覆盖；
- `stale`：历史成功但 freshness、上游修订或实现版本已使其不可复用。

每项资产选择固定分区粒度与一种加载模式：

| 加载模式 | 适用数据 | 分区处理 |
| --- | --- | --- |
| `snapshot_replace` | 证券、指数、基金等小型主数据 | `snapshot=all` 整代重建，旧 Snapshot 保留 |
| `append_partition` | 已稳定日行情、估值、资金流 | 缺失自然分区整块追加，按主键幂等合并 |
| `mutable_window` | 近期复权、净值、未收市行情 | 可变窗口内的完整分区按策略重算，窗口外冻结 |
| `revision_append` | 财报、预告、宏观 vintage、公告 | 完整分区重新探测，新修订追加，旧版本不覆盖 |

Snapshot 不参与分区查缺：是否向下请求只由固定分区身份、输入 hash、实现 fingerprint 与新鲜度决定。
每次成功的 L2 `/read` 会创建不可变 `StandardDataSnapshot`，固定本次实际读取的分区集合；正式训练、
回测、发布、审计回放或跨层交接则使用经过质量治理的 `DatasetSnapshot`/`AssetRelease`。两类 Snapshot
职责不同，均不能反向覆盖分区或充当 mutable `latest`。

“已经存储”只有在覆盖和新鲜度仍有效时才表示无需再次请求。每项资产必须选择自己的刷新类：

| 刷新类 | 适用数据 | 已存数据的处理 |
| --- | --- | --- |
| `closed_immutable` | 已收市且越过修订窗口的日行情 | 完整固定分区可长期复用，仅显式修复时重验 |
| `mutable_window` | 当日行情、近期复权、近期基金净值 | 窗口内按截止时间刷新，窗口关闭后冻结 |
| `revisioned` | 财报、预告、宏观 vintage、公告 | 保留旧版本，并按来源更新节奏探测新版本 |
| `snapshot_replace` | 证券列表、指数或基金主数据 | 每次产生新全量 Snapshot，旧 Snapshot 保留 |
| `negative_ttl` | 成功查询但确实没有记录 | 保存 `complete_empty`，使用较短 TTL 后复查 |

因此行主键负责“有没有这条事实”，CoverageEvidence 负责“是否完整检查过这个范围”，刷新类负责
“检查结果何时失效”；三者缺一不可。

### L1：来源副本项

L1 是数据源在 WealthOS 中的可重放副本，不统一成一个 JSON 表。每个来源 API 都需要专属
`DataContract`、业务主键、版本规则、分区规则和刷新策略；TuShare 与 AKShare 即使表达相似
数据，也分别保存为不同 L1 资产，不能在 L1 融合。

代码以 `DataLayer.SOURCE_REPLICA` 标识 L1，以 `SourceReplicaStorageProfile` 固化数据形态、
分区、排序、刷新、负缓存、修订保留和 typed projection 策略。具体来源资产通过
`SourceReplicaDefinitionRegistry` 注册；基础 registry 为空，因此通用框架本身不会触发全量
抓取。`SourceReplicaReplayResolver` 只接受固定 Snapshot，并校验 storage policy hash 与
Parquet 对象清单后交给 L2 转换器。

| 来源类型 | 业务主键或版本建议 | 刷新与存储策略 |
| --- | --- | --- |
| 日行情、资金流、两融 | `source_id + api_name + ts_code + trade_date` | 按对象与完整自然月请求；分区内按业务主键去重；收市后稳定数据只追加 |
| 复权因子、基金净值 | 代码、业务日期和来源修订身份 | 按代码和缺失日期请求；新因子或修订追加版本 |
| 财报、指标、预告、快报 | 代码、报告期、报告类型、公告/实际公告日期、更新标识 | 单证券按需拉取；保留所有公告版本，禁止用最新值覆盖历史 |
| 名称、行业、指数成分 | 代码、有效开始日、成员或分类版本 | 使用有效区间；只支持实体完整历史的来源保存实体 Snapshot，其他来源按可下推范围分区 |
| 公告与公司行为 | 来源公告身份；缺少稳定 ID 时使用业务字段和正文 hash | 按公告日或证券请求；标题不能单独作为唯一身份 |
| 宏观和利率 | 来源序列、观察期、发布日期/修订号 | 按序列与缺失观察期请求；保留修订 vintage |
| 真正非结构化来源对象 | 来源对象 ID 和内容 hash | 正文保存在对象存储，结构化索引仍进入契约表 |

默认权威载荷为对象存储中的 typed Parquet；小规模主数据可以建立 PostgreSQL typed serving
projection，但 projection 可重建且不是第二事实源。严禁 pickle 和无契约 JSONB 作为长期
权威载荷。来源字段变更先进入 quarantine，不允许猜测列含义后继续写入。

“每项专门设计”发生在 DataContract、键、时间、分区、排序、刷新和质量规则上，不等于为每个
接口手写一张 PostgreSQL ORM 表。只有需要高频点查、外键约束或事务更新的小型主数据才建立
专属关系 projection；大部分时序和宽表继续使用专属 schema 的 Parquet 资产，避免数十套重复
CRUD、迁移和双写逻辑。

L1 只在上层请求所引用的来源 API 时按需激活存储。规范化 scope 映射为固定自然分区和来源参数，
按来源、API、scope、`partition_key` 与请求 hash 精确读取 `source_replica_partitions`，只为缺失或
过期分区访问外部来源。来源 API 对一个
分区返回的全部分页必须完成协议解析、typed 转换、质量检查和原子提交后，才能登记覆盖；成功但
确实无数据的分区以空对象定位和较短 `fresh_until` 登记。控制面事实持久化在追加式 PostgreSQL 表
`source_replica_partitions`，业务行写入 typed Parquet，二者职责严格分离。通用
`source_replica_coverage_evidence` 属于 DataAsset 编排内核，不是标准数据 `/read` 的第二套运行路径。

### L2：标准数据项

L2 按业务含义设计 typed schema，不保存 L1 JSON。每个标准数据项在设计时确定唯一来源归属：
TuShare 能完整满足契约时只使用 TuShare；TuShare 无法满足时才固定使用 AKShare；只有契约字段
确实分别来自两者时，才把多个 L1 声明为必需的组合输入。标准数据不做跨来源交叉核验，不在
运行时 fallback，也不因权限、限流或临时故障自动切源；变更来源必须发布新的版本化定义。

L2 的业务主键按具体语义设计，例如：

- 日行情、估值、资金流：`(ts_code, trade_date)`。
- 停复牌事件：`(ts_code, trade_date, status)`。
- 指数成分：`(index_code, effective_date, ts_code)`。
- 财务事实：`(ts_code, period_end, statement_type, line_item, known_at)`。
- 基金净值：`(ts_code, nav_date, known_at)`。

业务主键负责判定“已经写入的行是否是同一个事实”，但不能单独证明一个查询范围已经完整。
例如某股票某日没有日 K，可能是停牌、非交易日、来源尚未返回，也可能是请求失败；仅执行
`SELECT ... WHERE ts_code = ? AND trade_date = ?` 无法区分这些情况。因此 L2 同时使用两类身份：

- 行身份：DataContract 的业务主键，用于唯一约束、幂等写入和多片段合并。
- 覆盖身份：标准数据项、契约版本、对象身份、固定 `partition_key`、L1 输入内容身份和转换
  fingerprint，用于证明整个分区完整，`complete_empty` 也属于完整覆盖。

一次调用采用以下固定流程：

1. 把对象列表拆成单对象 scope，并把请求时间对齐为完整自然分区。
2. 通过 L2 的 `(item, scope, partition_key, converter_ref, fresh_until)` 与 L1 的
   `(source, api, request_hash, partition_key, fresh_until)` 等值索引精确查询需要的分区键。
3. 已命中的 `complete`/`complete_empty` 分区直接复用；缺失或过期分区整块进入物化，不做区间差。
4. 对每个缺失分区先确保对应 L1 来源副本分区存在，再从已提交的 L1 内容转换；外部 API 调用不在
   PostgreSQL 事务中执行。
5. Canonical Parquet 成功提交后追加新的 L1/L2 分区事实；写入前按业务主键校验和去重，不使用
   “先查每一行再插入”。
6. 查询合并全部命中分区和新分区，按业务主键去重，并裁剪到调用者请求范围。

L2 只采用调用时物化：没有读取需求就不拉 L1、不转换、不预建全市场数据。相同对象的并发缺口由
分区级互斥或 PostgreSQL transaction advisory lock 合并；锁内必须再次查缺。数据库事务只覆盖
短暂的状态检查和提交，不跨越
L1 读取或外部网络调用。
- 名称与行业历史：代码、有效开始日、名称或分类版本。

是否重做 L2 由 `standard_materialization_fingerprint` 判断，至少包含 converter ref/code hash、
所有 L1 输入 Snapshot/hash、标准契约版本、scope 和转换参数。业务主键相同但来源修订、转换器
升级或单位规则变化时必须产生新物化版本。未变化的上游分区直接复用，只转换缺失或失效分区。

L2 权威载荷采用 Parquet + Arrow Schema + manifest；质量门检查主键唯一性、非空、范围、
时间顺序、单位和跨来源冲突。PostgreSQL 只保存追加式分区、输入 hash 与 Snapshot 控制面事实；
`standard_data_cache_entries` 和相关 API 已删除，不存在双读或回退路径。

L2 基础实现以 `StandardDataStorageProfile` 固化形态、分区、排序、刷新、projection、来源血缘
粒度和文件目标大小；`StandardDataDefinitionRegistry` 只接受 `standard` 资产、
`transformation` 物化和已注册 L1 的 `asset_snapshot` 输入。转换成功后在追加式 PostgreSQL 表
`standard_data_coverage_evidence` 可为通用 DataAsset 编排登记规范化对象身份、完整分区边界、全部
`SnapshotInputRef`、输入集合 hash、转换 fingerprint、结果分区和有效期。精确复用仍匹配完整
`scope_hash`；调用查缺不再扫描重叠时间片段。上游 manifest 变化会通过
fingerprint 或 freshness 使旧证据失效。当前标准数据 `/read` 的正式控制面表是
`standard_data_partitions` 与 `standard_data_snapshots`；不存在并行双读。两种控制面模型都不保存
L2 业务行，业务载荷只写 Canonical Parquet。
`StandardDataDefinition` 同时拒绝 `cross_check` 输入以及包含 fallback、validation 或 supplement
语义的选择策略；跨 TuShare/AKShare 的合法组合必须把双方输入都冻结到同一次转换指纹中。

### L3：派生数据项

L3 只从固定 L2/L3 Snapshot 计算，不允许直接调用外部来源。每个派生项都有独立定义、参数、
主键、数据类型、有效时间、可知时间、计算代码 hash、上游血缘和质量政策。

不同派生类型采用不同表形：

| subtype | 推荐行粒度与主键 | 推荐物理布局 |
| --- | --- | --- |
| `feature` / `indicator` | `(entity_id, as_of)`；定义版本进入物化身份 | 同一计算族可用宽表，按日期分区 |
| `label` | `(entity_id, sample_date, horizon, label_definition)` | 与特征分开存储，防止未来信息泄漏 |
| `universe` | `(universe_version, as_of, entity_id)` | 保存成员、入选和排除原因 |
| `state` | 实体、有效时间和状态类型 | 事件或有效区间表，不强行转成稠密宽表 |
| 稀疏事件特征 | 实体、事件时间、事件类型、来源版本 | 长表，按事件日期分区 |

不要把所有指标保存为通用 EAV 表；高频共同读取的同一计算族可形成版本化宽表，定义和单位差异
大的派生项保持独立资产。L3 fingerprint 至少包含全部上游 Snapshot ID/hash、计算代码、参数、
Universe、交易日历、PIT `decision_time` 和缺失值政策。只有 fingerprint 与请求 scope 都匹配
才复用；上游新修订只使受影响的实体和区间失效。

### L4：应用数据集

L4 是为一次明确用途组装的不可变样本集合，不再做来源获取，也不拥有可被上游复用的新事实。
它必须记录：

- 样本粒度和主键，通常为 `(entity_id, sample_time)`。
- Feature、label、Universe、基准和日历的固定 Snapshot。
- `as_of`、`decision_time`、PIT join 和滞后规则。
- 训练/验证/测试或 walk-forward 切分及防泄漏间隔。
- 缺失值、缩尾、标准化、类别编码和样本权重参数。
- 字段顺序、dtype、结果 hash、代码版本和随机种子。

L4 默认保存 Parquet/Arrow Snapshot；Qlib、NumPy、PyTorch 等格式只是由该 Snapshot 可重建的
框架适配制品。正式运行不能引用 mutable `latest`。完全相同的 dataset fingerprint 可以复用，
否则创建新 Snapshot；按请求的 Universe、字段、时间窗和用途组装，不预先生成所有组合。

### 按需物化算法

读取任意一层时使用同一递归规划规则：

```text
请求 L4/L3/L2
  -> 规范化 scope 与契约版本
  -> 查找完全匹配的已发布 Snapshot 或 CoverageEvidence
  -> 计算缺失/过期/受修订影响的分区
  -> 递归检查直接上游
  -> 只对缺口创建 DAG Task
  -> staging 写入、契约预检、质量检查
  -> 原子提交分区与 manifest
  -> 更新 CoverageEvidence
  -> 创建 Snapshot，按用途显式 Release
```

并发相同 fingerprint 的请求必须合并或由唯一约束选出单一胜者；消费者等待同一 Run，不能重复
调用来源。`refresh=force` 可以要求重新验证来源覆盖，但仍生成新证据，不能覆盖已经发布的对象。

## 数据生命周期

```text
DataAsset + 直接上游（SourceStream 或上游 Snapshot）
  -> DataRun
  -> RawObject + ExtractionEvent（可选传输证据）
  -> L1 Source Replica Partition
  -> L2 Standard Partition
  -> L3 Derived Partition
  -> L4 Application Dataset Partition
  -> AssetCheckResult / QualityIssue
  -> DatasetSnapshot
  -> AssetRelease
  -> QueryReceipt
  -> Research / Quant / Portfolio / Risk / Decision / Review
```

L1 来源副本分区成功提交并通过契约检查后才推进来源 checkpoint；任一层的分区与质量结果完成后
才能创建该层 Snapshot；只有满足指定用途质量政策的 Snapshot 才能进入 Release。

## 时间语义

- `event_time`：来源事实发生或适用的时间。
- `as_of`：业务查询或结果所代表的时间点。
- `known_at`：该事实最早可被系统知道的时间。
- `ingested_at`：进入 WealthOS 的时间。
- `published_at`：进入特定 Release 的时间。

对财务、公告和会修订的来源，记录还应按资产契约明确：

- `observation_time`：数据描述的经济时点或报告期。
- `source_published_at`：原始来源发布时间。
- `available_at`：按来源和系统截止规则最早允许被决策使用的时间。
- `valid_from` / `valid_to`：同一事实版本的有效区间。
- `revision_id`、`source_id` 和 `content_hash`：修订、来源与内容身份。

财务 DataContract 至少映射 `report_period`、`ann_date`、`f_ann_date`、`update_flag` 和 `report_type`。PIT 读取只能从 `available_at <= decision_time` 的版本中选择当时最新有效版本，绝不能按报告期取得当前数据库里的最新修订。

现有 `event_time/as_of/known_at/ingested_at/published_at` 仍是平台通用时间语义；上述字段通过具体 DataContract 映射，不能为了蓝图另建一套并行时间系统。PIT 查询必须同时限制业务时点与 `known_at/available_at`，不得按报告期读取当前最新修订。

## 面向量化的证券范围

```text
L1 Source Replica（受许可与当前来源实现约束）
  -> L2 Standard Snapshot
  -> PIT View
  -> L3 Derived Snapshot
  -> L4 Application Dataset Snapshot
  -> 当前 Signal / Decision / Paper State
```

来源许可不允许保存完整传输正文时，至少保存响应哈希、来源、请求时间、行数和转换审计；这不
影响在许可范围内保存解析后的 L1 来源副本。不得为了追求“Raw 永久保存”绕过授权。CSV 只用于
临时导出和人工检查，训练读取 Parquet/Arrow Snapshot。

证券主数据按时点维护代码与名称历史、上市退市、风险警示、停复牌、行业归属、股本、复权、交易板块和可交易状态。量化 Universe 由历史日的资格、流动性、数据覆盖和风险状态动态生成；约 1,000—2,000 只或按 60 日成交额保留约 1,500 只只是首批 A 股实验候选，不是固定契约。

第一代 Universe 规则以“达到最低上市观察期、最近流动性不在最差区间、可交易、关键行情和财务字段完整、无明确风险警示”为目标口径；规则版本、入选原因、排除原因和每日成员必须进入 UniverseSnapshot。市场与环境指标可以使用全市场，个股训练和纸面组合只能使用对应历史日的动态 Universe。

研究和历史分析必须同时约束 `as_of` 与 `known_at`，不能用后来披露的数据污染当时判断。`latest` 只能用于探索界面；正式运行必须固定 Snapshot/Release。

## 获取与物化

有界标准数据 `/read` 在请求内同步完成 L2/L1 固定分区查缺、来源访问、不可变对象提交和
`StandardDataSnapshot` 组装；较大批次、计划任务和治理发布通过 DataRun/Worker 执行：

1. 请求先冻结目标资产、契约、对象 scope、自然分区、实现版本和刷新方式。
2. Planner 从目标层开始精确查询固定分区，只为缺失、过期或输入身份变化的分区建立工作。
3. 标准数据目录中的固定来源绑定决定 L1 连接器和 API；编排侧如生成 SourceSelectionPolicy，
   也只能是该绑定的一项固定投影，不能由用户选择备用来源或在运行时切源。
4. 只有 L1 可以访问外部 Source。来源响应完成协议解析后生成 typed L1 来源副本；RawObject
   是否保存由许可与审计策略决定。
5. 版本化转换器从已提交 L1 分区生成 L2；未来 L3/L4 从固定 L2/L3 Snapshot 确定性计算。
6. 每层质量策略检查 schema、业务主键、覆盖、三时态、异常值和上游血缘。
7. 失败保存 finding、影响和恢复动作，不登记成功覆盖，也不伪装成空结果。
8. 成功结果提交不可变 Parquet 和 manifest；需要治理发布时再创建 DatasetSnapshot/Release。

重复请求使用稳定 fingerprint 复用安全结果。分页 checkpoint 只在 L1 分区和当前目标层输出均已
提交时推进；RawObject 为可选证据，不能成为所有来源推进 checkpoint 的硬依赖。

## 存储边界

存储选择以数据形态、访问模式和一致性要求为准，不按 L1/L2/L3/L4 机械地各选一种数据库。
同一资产只能有一个权威载荷；索引、缓存和 serving projection 必须记录所对应的
`snapshot_id`、schema hash 或 partition hash，并且能够从权威载荷重建。

| 存储角色 | 采用的技术 | 适合的数据 | 不适合的数据 |
| --- | --- | --- | --- |
| 关系控制面 | PostgreSQL typed table | 目录、契约、运行状态、覆盖证据、质量、血缘、发布、权限和小型关系投影 | 大规模宽表、历史版本全量扫描、训练矩阵、来源正文 |
| 列式权威载荷 | S3 兼容对象存储中的 Parquet + manifest | 四层结构化数据、长时间序列、宽财务表、Feature/Label 和不可变 Dataset | 高频单行事务更新、队列、锁 |
| 非结构化权威载荷 | S3 兼容对象存储中的原始媒体类型对象 | 许可允许留存的公告正文、来源文件、导出和归档文档 | 可直接关系查询的结构化事实 |
| 进程内分析查询 | DuckDB + Arrow | 对固定 Snapshot 做列裁剪、分区裁剪、PIT join 和批量读取 | 保存权威状态、并发业务事务 |
| 短期协调 | Redis | 队列、lease 辅助、去重和短 TTL 响应缓存 | Coverage、watermark、Snapshot、业务事实 |

### 按数据特点选择

| 数据特点 | 代表数据 | 权威存储与布局 | PostgreSQL 的角色 |
| --- | --- | --- | --- |
| 小而低频变化、需要唯一约束和点查 | 证券、指数、基金主数据，交易日历 | 每次来源变更生成小型 Parquet Snapshot，保持可重放历史 | 可建立当前态或按有效期查询的 typed projection；不能脱离 Snapshot 单独更新 |
| 规则追加、按日期和列批量扫描 | 日行情、估值、资金流、两融、价格限制 | Parquet；仅按交易年月分区，按 `trade_date, ts_code` 排序，禁止按市场或单证券产生大量小文件 | 只保存 manifest、覆盖与可选的小范围查询缓存 |
| 近期会变、历史最终冻结 | 复权因子、基金净值、近期行情 | Parquet；mutable window 内重物化受影响分区，窗口外不可变 | 保存失效范围和物化状态，不逐行承担权威事实 |
| 宽、稀疏、存在公告修订和 PIT 版本 | 财务报表、财务指标、业绩预告和快报 | Parquet；按报告年或公告年月分区，按 `ts_code, period_end, available_at` 排序，修订追加 | 可建立最新可用版本索引；历史版本仍从 Snapshot 查询 |
| 稀疏事件或有效区间 | 停复牌、公司行动、名称、行业、指数成分 | 事件长表或有效区间 Parquet；名称完整历史按实体 Snapshot，支持日期下推的数据按事件/生效年月分区；不展开成每日稠密表 | 可建立当前成员、当前名称等可重建 projection |
| 很小但会发布修订的序列 | 宏观指标、Shibor、LPR | 仍以版本化 Parquet Snapshot 为权威，按序列和观察期排序；小数据不强行切出碎分区 | 可建立 typed serving projection，支持低延迟时间范围查询 |
| 真正非结构化或必须保真 | 公告正文、下载文件、可留存响应证据 | 保留原媒体类型并内容寻址；结构化索引另存 Parquet | 只保存 locator、hash、媒体类型、许可、保留期和检索字段 |
| 同一日期批量读取、列较多 | L3 Feature/Indicator | 同一计算族使用宽 Parquet，按 `as_of` 年月分区，按 `as_of, entity_id` 排序 | 保存定义、fingerprint、质量和 Snapshot 引用 |
| 语义差异大或非常稀疏 | L3 Label、Universe、State、事件特征 | 分资产的长表或有效区间 Parquet；Label 与 Feature 分开 | 可投影当前 Universe，但历史成员以 Snapshot 为准 |
| 一次构建后反复顺序读取 | L4 训练、回测和推理数据集 | 不可变 Parquet Dataset；字段顺序、dtype、切分和 hash 进入 manifest | 保存 Dataset 目录、构建状态、血缘、评价和发布引用 |

Parquet 分区服务于范围裁剪，业务主键服务于行唯一性，两者不必相同。逻辑请求分区和物理存储
分区都不得超过 3 维；R01 的物理布局默认只选择一个日期桶，不以市场、`ts_code`、任务 ID 或
其他高基数字段作为顶层目录，避免小文件爆炸。只有实测证明单时间桶仍无法满足裁剪需求时，才可
在新契约版本中增加低基数维度，且必须保留在 3 维以内。
R01 以 64–256 MiB 的压缩文件作为生产调优目标；数据量不足时保留一个较小完整文件，不为达到
目标大小拼入无关资产。Row Group 以列裁剪和日期过滤的实测为准。当前 canonical writer 已使用
Zstd、统计信息、Parquet 2.6、SHA-256 内容寻址和不可覆盖提交；字典编码是否对低基数列启用，
必须先用真实数据比较文件大小、扫描耗时和内存，不能只按类型推断。
Parquet schema metadata 还保存 `wealth_quant.data_layer` 和
`wealth_quant.storage_policy_hash`，使文件内容身份能够与目录中的层级和物理布局契约闭合。

Compaction 只合并同一资产、契约版本和兼容分区的已提交小文件。它产生新的 partition、manifest
和 Snapshot，不覆盖已发布对象；旧对象只有在所有 Snapshot、Release、Receipt、lineage、导出
和保留策略均不再引用后，才可进入经过精确 key 预检的回收流程。

### PostgreSQL

保存控制面、关系、状态、版本、CoverageEvidence projection、质量、运行、manifest 元数据和审计。小规模
主数据和热查询可以建立有类型的 serving projection，但 projection 必须能从 Snapshot 重建。
projection 采用 Snapshot 驱动的单向更新：先验证新 Snapshot，再在事务中切换 generation；
Connector 不得同时双写 PostgreSQL 行和 Parquet。PostgreSQL 不保存大规模传输正文或四层
列式权威载荷，也不把通用 JSONB/EAV 表作为量化事实模型。

### 对象存储

保存可选 RawObject、四层 Parquet/Arrow 分区、真正非结构化的来源对象、Snapshot manifest、
导出和归档文档。四层使用独立前缀或 bucket policy，quarantine 与可发布数据物理隔离。对象 key
按内容 hash 定位，不把可变 `latest`、业务主键或分区目录当作对象身份，也不包含 token、个人
身份、账户号、签名参数或其它 secret。生产使用 S3 兼容后端；本地文件后端只用于开发与测试，
两者必须通过同一 commit、hash 和 manifest 契约。

### Redis

用于队列和短期协调，也可以缓存可丢弃的小查询结果；缓存 key 必须包含 Snapshot/hash，TTL 到期
只影响性能，不能改变数据是否完整的判断。Redis 不保存数据平台权威状态，任务能够从
PostgreSQL/outbox 和对象存储恢复。

## 质量与适用性

质量不是单一红绿灯。`FitnessEvaluation` 至少包含：

- 目标用途：exploration、research、portfolio、risk 等。
- 时间范围、市场、证券范围和所需字段。
- 输入 Snapshot/Release 与评估政策版本。
- `pass`、`review` 或 `blocked` 结论。
- findings、受影响对象和恢复动作。

同一数据可以适合探索但不适合正式回测；工作台摘要不能替代任务开始时针对真实范围的重新评估。

进入每日特征或推理前执行以下最低门控；每项动作是目标语义，具体阈值由版本化质量策略保存：

| 检查 | 失败动作 |
| --- | --- |
| 交易日错误 | 停止当日流程 |
| 行情覆盖异常 | 停止新增候选 |
| 重复主键 | 停止特征生成 |
| 复权因子异常跳变 | 隔离相关证券 |
| 财务版本违反时间顺序 | 阻止相关数据进入训练 |
| 行业成分缺失 | 降低行业模型置信度 |
| 公告重复或时间异常 | 不进入事件因子 |
| 特征缺失率突增 | 建立数据告警和复核任务 |
| 超过最大允许陈旧时间 | 输出 `SYSTEM_HALT`，不生成新增候选 |

阻断级问题将受影响运行标记为不可用并保留上一份成功结果、截至时间和影响范围；恢复后必须重新生成快照和所有受影响下游结果。

## 查询契约

- 用户和服务通过 typed selector 查询，不提交任意 SQL 或对象路径。
- 查询必须固定 DataAsset、Snapshot/Release、字段、过滤、排序和上限。
- 返回数据同时返回 QueryReceipt 或等价引用。
- 大结果生成有界导出产物，不在 HTTP 内无限流式返回。
- Python SDK 只依赖公开 HTTP 契约，不导入服务端 ORM、provider 或基础设施。
- 搜索索引和缓存可以重建，不成为新的数据事实来源。

## 业务消费

| 消费者 | 必须保存的证据 |
| --- | --- |
| 投资研究 | 材料/数据引用、QueryReceipt、时间点和来源 |
| 量化分析 | Snapshot/Release、代码、参数、日历、费用和运行产物 |
| 组合估值 | 价格、汇率、时间点、缺失和陈旧状态 |
| 风险计算 | 组合快照、数据版本、模型版本和计算窗口 |
| 投资决策 | 被引用的研究、量化、组合和风险结果版本 |
| 复盘 | 当时可知的历史 Snapshot/Release，而非后来数据 |

数据平台不拥有研究结论、组合估值、风险结果或投资决定。它提供输入事实、质量和血缘。

## 前端工作区

数据管理至少提供：

- 资产目录和详情。
- 平台内置来源连接器的唯一配置、启停、健康与被引用 API；不提供添加、删除或多实例入口。
- 自动化策略和计划。
- 运行、步骤、日志摘要、取消、重试和恢复。
- 质量问题、影响分析和处置。
- Snapshot/Release、比较、发布和回滚。
- 查询、血缘和受影响消费者。

页面必须覆盖无来源、无数据、运行中、部分成功、质量阻断、发布等待和恢复状态。

## 安全与恢复

- 凭证不进入前端、日志、RawObject 元数据、Task payload 或导出。
- 外部文档抓取使用 HTTPS 主机白名单、大小限制、重定向限制和隔离解析。
- Worker 使用 lease、heartbeat、attempt 和 checkpoint 处理崩溃恢复。
- 发布、waive、回滚和删除要求明确权限、理由、预览和审计。
- 备份必须覆盖 PostgreSQL 控制面与对象存储内容，并在隔离环境验证恢复。

## 当前实现和历史

当前实现、成熟度和缺口见[当前状态](../project/status.md)，运行操作见[数据平台运行手册](../operations/data-platform.md)，后续方向见[开发路线](../project/wealth-os-development-plan.md)。旧 DataHub 和数据平台重构计划已经删除，当前代码、测试和负向门禁是唯一有效依据。
