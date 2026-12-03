# OS01 数据开发入口

> M6.12 更新（2026-08-18）：本文保留 OS01 时 WealthOS 旧 L1/L2 实现的设计与验收背景，但这些 writer
> 已从 API、Web、Worker、Beat 和 CLI 断开。当前唯一技术事实源、运行入口和排障方式以
> [M6.12 迁移记录](../project/wealth-quant-m6-12-l1-l4-data-fact-cutover.md)和
> [数据平台运行手册](../operations/data-platform.md)为准；不得按本文历史示例恢复旧物化链。

类型：开发指南
状态：维护中
最后核验：2026-08-14
权威范围：OS01 纵向切片的代码入口、复用边界和开发顺序

当前首个可执行切片位于 WealthQuant `wealth_quant.workflow`，由 WealthOS
`app.infrastructure.wealth_quant.gateway.WealthQuantGateway.run_pit_signal_backtest` 唯一接入。它固定
L2 历史 PIT、Universe/Feature/Dataset manifest、QueryReceipt hash、简单信号、T+1 订单与回测结果；
`apps/api/tests/test_os01_quant_gateway.py` 证明 direct 与 Gateway 等价并验证幂等重放。该入口当前是
应用端口能力，不新增同步 HTTP API、数据库 writer 或页面业务状态。

OS01 不新建第二套数据平台。现有 `DataRun`、质量门、`DatasetSnapshot`、`AssetRelease`、
`QueryReceipt`、lineage、对象存储、Worker 和 SDK 继续承担唯一权威职责。本轮基础框架只补齐
投资计算所需的时点契约、组件依赖蓝图和跨资产编排边界。

截至 2026-08-14，L1 与 L2 正式按需物化代码已经落地；目录中的 27 项 persisted L2 已逐项声明业务
主键、对象键、时间字段、查询索引、存储形态、写入方式、覆盖模式、逻辑请求分区和物理存储分区，
并由启动时校验禁止遗漏、静默推断或超过 3 维。每个被 persisted L2 引用的 TuShare/AKShare API
均已登记独立 L1 资产 key 和来源行主键。L1 已具备显式层级、
七种存储形态、分区规划、成功空结果覆盖证据和 Snapshot 回放；L2 已具备独立 storage profile、
只读取 L1 Snapshot 的定义注册、输入内容 hash、转换 fingerprint、成功空结果覆盖证据和 Snapshot
回放。两层权威载荷都使用 Canonical Parquet 与 manifest，控制面证据使用追加式 PostgreSQL 表。
27 项 persisted L2 的启动校验还会逐项执行来源请求规划，确认目录绑定的 API、对象参数和日期
下推能力与固定分区策略一致；必须读取实体完整历史的财务、公告和有效区间接口则显式列入允许
过取清单。此类来源按实体完整历史 Snapshot 保存，再由 L2 按业务时间裁剪，不能把无法下推的
条件伪装成来源过滤或按年份重复保存同一份完整历史。

四层数据体系、三种身份、覆盖记录和递归按需物化的稳定定义见
[数据模块架构](../overview/data-module-architecture.md#四层数据体系)。OS01 按该体系实现，业务行只
进入 Canonical Parquet；PostgreSQL 只保存追加式分区与 Snapshot 控制面事实。

## OS01 四层落地映射

| 层级 | OS01 对象 | 当前或目标物理存储 | OS01 责任 |
| --- | --- | --- | --- |
| L1 来源副本项 | `tushare.daily`、`akshare.stock_zh_a_hist` 等来源专属资产 | typed Parquet + manifest；小主数据可有 PostgreSQL projection | 保存解析后的来源字段副本、覆盖范围和来源版本 |
| L2 标准数据项 | 27 项 Snapshot 产品契约；原 3 项 live 已在 M6.18C 退役 | WealthQuant Canonical Parquet + Snapshot | 统一代码、类型、单位、PIT 时间和固定来源转换 |
| L3 派生数据项 | `cn_a_trading_status`、Universe、Feature、Label | derived Parquet + Snapshot/Release | 固定计算版本、参数和全部上游 Snapshot |
| L4 应用数据集 | `cn_a_investment_dataset` 及训练/回测变体 | dataset Parquet/Arrow + Snapshot/Release | 冻结样本、字段、切分、PIT join 和结果 hash |

正式路径不再存在 JSON 行缓存或缓存读写接口。迁移 `20260814_0122` 删除
`standard_data_cache_entries`，并建立 `source_replica_partitions`、`standard_data_partitions` 与
`standard_data_snapshots`。三张表只保存身份、hash、对象定位、新鲜度和 manifest，不保存业务行。

### L1-L2 调用时固定分区查缺

`fixed_partition_planning.py` 是当前 L1、L2 的统一规划内核。L3、L4 尚未接入；`cn_a_universe`
当前只有代码侧 `AssetDefinition`、DataContract、物化输入与质量检查定义，尚不具备 L3 分区持久化
或生产物化能力。未来引入时复用同一模式，但不能据此声称后两层已经具备覆盖存储。当前两层遵循
以下顺序：

1. 用 DataContract 业务主键定义行唯一性，时间字段进入时序数据主键；主键不承担范围完整性判断。
2. 请求按 `storage_scope` 拆成单证券、单指数、单基金、单市场或单序列。
3. 先按数据项更新策略声明的业务时区解释 `[start, end)`，再对齐成完整
   `day=YYYY-MM-DD`、`month=YYYY-MM`、`year=YYYY` 或 `snapshot=all`；首尾不裁剪，因此只有
   有限、稳定的分区键。中国市场默认使用 `Asia/Shanghai`，不能先转 UTC 再判断自然年或自然月。
4. PostgreSQL 使用等值复合索引精确读取所需 `partition_key`/`scope_hash`。L1 查询同时绑定当前
   `materialization_fingerprint`；L2 查询同时绑定每个原子分区的 L1 `input_snapshot_hash` 和
   `materialization_fingerprint`。只有不存在、过期或因上游/实现变更而 stale 的完整分区进入
   下层请求，不再扫描重叠区间或计算最小连续缺口。
5. 每个缺失分区整块请求、转换或计算。网络与 Parquet 写入在数据库事务外进行；提交锁内再次查缺，
   完成后追加新的分区事实。`complete_empty` 是成功终态，但 TTL 更短。
6. Parquet 写入前按业务主键校验和去重；查询合并分区、主键去重后再裁剪到原始请求范围。

业务主键维数不受逻辑分区维数限制。例如财务事实可以使用五字段业务主键，但请求仍只按
`ts_code + year` 两维拆分。规划器会把显式对象维度与自然时间桶合并并在执行前校验，任何 L1、
L2 逻辑分区超过 3 维都会直接失败。单次调用最多展开 1000 个原子分区，超过时必须缩小对象集或
时间范围，避免多对象长区间形成失控的内存与 SQL 参数规模。物理 Parquet 对现有 L2 时序项统一只按一个自然时间桶
切目录；Snapshot 项不切物理目录。

例如请求 `[2026-04-10, 2026-07-10)` 的月分区数据，只会检查 `2026-04`、`2026-05`、
`2026-06`、`2026-07` 四个键。若 4 月和 6 月完整，则只整块拉取 5 月和 7 月；不会把日级空洞
拆成大量 API 调用。对多证券请求，每个证券独立复用同一组自然时间键，不构造高维请求立方体。

不同数据形态采用不同物理策略：

| L2 形态 | 存储存在性判断 | 缺口单位 | 权威数据与查询投影 |
| --- | --- | --- | --- |
| 小型主数据快照 | scope generation + Snapshot/覆盖证据；主键只做行幂等 | 整个市场或交易所 scope | 小 Parquet Snapshot；可重建 PostgreSQL typed current projection |
| 日行情、估值、资金流等追加时序 | 对象/市场 + 固定月键；行主键通常为代码和交易日 | 完整月或日自然分区 | 月分区 Parquet；小范围热查询可使用可重建投影 |
| 近期可变序列 | 覆盖区间 + mutable window generation | 与受影响窗口相交的分区 | Parquet 分区重物化，窗口外保持不可变 |
| 财务、预告、快报等修订事实 | 业务主键包含报告期与 `known_at`/公告版本，覆盖证据证明探测完整 | 报告年或公告月 | 修订只追加 Parquet；PostgreSQL 只投影最新可知版本索引 |
| 名称、行业、成分、公司行动等有效区间/事件 | 事件主键或有效期起点 + scope 覆盖 | 来源支持范围下推时用生效月/事件月；只支持实体完整历史时用实体 Snapshot | 长表 Parquet；可重建当前关系 projection |
| 宏观、利率等小型修订序列 | 序列身份 + 年分区 + vintage | 完整观察年 | 版本化小 Parquet；可选 typed time-series projection |
| 公告索引 | 证券 + 发布时间 + 标题主键，覆盖证据区分无公告与未请求 | 公告月 | 索引 Parquet；正文不进入 L2 JSON/关系宽表 |

### 现有 27 项 L2 存储契约

下表与 `STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE` 一一对应。主键用于数据库唯一约束、重复发现、
幂等 `UPSERT` 或修订追加；是否需要拉取则由对象与覆盖证据共同判断，不能仅扫描主键行。

| 标准数据项 | 业务主键 | 写入方式 | 逻辑请求分区 | 物理存储分区 |
| --- | --- | --- | --- | --- |
| A 股证券基本信息 | `ts_code` | 快照整代替换 | `snapshot`（1/3） | 不切目录 |
| A 股交易日历 | `exchange + calendar_date` | 主键 UPSERT | `exchange + year`（2/3） | `year`（1/3） |
| A 股日行情 | `ts_code + trade_date` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| A 股每日估值与交易指标 | `ts_code + trade_date` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| A 股证券名称与风险警示历史 | `ts_code + valid_from + name` | 实体快照换代，区间版本保留 | `ts_code scope + snapshot=all`（1 个显式分区维度） | 不切目录 |
| A 股每日停复牌 | `ts_code + trade_date + status` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| A 股每日涨跌停价格 | `ts_code + trade_date` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| A 股每日资金流 | `ts_code + trade_date` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| A 股融资融券明细 | `ts_code + trade_date` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| A 股限售股解禁 | `ts_code + float_date + announcement_date + holder_name` | 修订追加 | `ts_code + year`（2/3） | `year`（1/3） |
| A 股业绩预告 | `ts_code + period_end + announcement_date + forecast_type` | 修订追加 | `ts_code + year`（2/3） | `year`（1/3） |
| A 股业绩快报 | `ts_code + period_end + known_at` | 修订追加 | `ts_code + year`（2/3） | `year`（1/3） |
| A 股上市公司公告索引 | `ts_code + published_at + title` | 修订追加 | `ts_code + month`（2/3） | `month`（1/3） |
| A 股复权因子 | `ts_code + effective_date` | 主键 UPSERT / 可变窗口 | `ts_code + year`（2/3） | `year`（1/3） |
| A 股财务指标 | `ts_code + period_end + announcement_date` | 修订追加 | `ts_code + year`（2/3） | `year`（1/3） |
| A 股三大财务报表 | `ts_code + period_end + statement_type + line_item + known_at` | 修订追加 | `ts_code + year`（2/3） | `year`（1/3） |
| A 股分红送股 | `ts_code + period_end + event_type + announcement_date + known_at` | 修订追加 | `ts_code + year`（2/3） | `year`（1/3） |
| 中国指数基本信息 | `index_code` | 快照整代替换 | `snapshot`（1/3） | 不切目录 |
| 中国指数日行情 | `index_code + trade_date` | 主键 UPSERT | `index_code + month`（2/3） | `month`（1/3） |
| 中国指数成分与权重 | `index_code + effective_date + ts_code` | 主键 UPSERT | `index_code + month`（2/3） | `month`（1/3） |
| A 股申万行业分类 | `classification_version + industry_code + ts_code + valid_from` | 修订追加 / 快照换代 | `snapshot`（1/3） | 不切目录 |
| 中国公募基金基本信息 | `ts_code` | 快照整代替换 | `snapshot`（1/3） | 不切目录 |
| 场内基金日行情 | `ts_code + trade_date` | 主键 UPSERT | `ts_code + month`（2/3） | `month`（1/3） |
| 中国公募基金净值 | `ts_code + nav_date` | 主键 UPSERT / 可变窗口 | `ts_code + year`（2/3） | `year`（1/3） |
| 场内基金复权因子 | `ts_code + effective_date` | 主键 UPSERT / 可变窗口 | `ts_code + year`（2/3） | `year`（1/3） |
| 中国宏观月度指标 | `indicator_code + period + published_at` | 修订追加 / 快照换代 | `snapshot`（1/3） | 不切目录 |
| 中国银行间利率 | `curve_code + tenor + rate_date` | 主键 UPSERT | `year`（1/3） | `year`（1/3） |

宏观 API 不支持按平台标准字段和年份下推，使用完整历史 Snapshot，查询时再按 `period` 和
`indicator_code` 裁剪。利率 API 支持日期范围，使用单年分区并在分区内按 `curve_code`、`tenor`
过滤。两者都避免把无法下推的字段伪装成请求分区。

API 和 `/data/assets` 页面直接读取同一策略登记：页面同时展示中文字段含义与技术字段名、查询索引、
逻辑请求分区及维数、物理存储分区及维数、重复发现规则和 L1 缺口规则，避免文档与运行时策略漂移。

### OS01 物理存储决策矩阵

OS01 不按来源 API 建 PostgreSQL 宽表，也不把所有数据塞入同一种 Parquet 布局。每个
`DataAsset` 在定义时必须从下表选择数据形态，并把权威存储、分区、排序、刷新和 projection
策略写入资产定义；未声明这些内容的资产不能进入 production Release。

| 数据族 | 代表资产或来源接口 | 数据特点 | 对象存储布局 | PostgreSQL projection |
| --- | --- | --- | --- | --- |
| 小型主数据快照 | `stock_basic`、`index_basic`、`fund_basic`、`trade_cal` | 行数小、点查多、来源按批更新 | 单 Snapshot 一个或少量 Parquet；按稳定业务键排序，不按代码分文件 | 当前态和有效期 typed table；记录 `snapshot_id` 与 generation，可整代重建 |
| 证券日频事实 | `daily`、`daily_basic`、`moneyflow`、`margin_detail`、`stk_limit`、`index_daily`、`fund_daily` | 追加为主、日期范围扫描、单日全截面读取 | 物理目录只按 `month=YYYY-MM`；分区内按日期和代码排序；同月小文件后续 compact | 默认不逐行投影，只保存分区、manifest、统计和可丢弃的短期查询缓存 |
| 复权和净值 | `adj_factor`、`fund_adj`、`fund_nav` | 近期可修订、按实体与日期读取 | 与日频事实同样按日期桶分区；mutable window 重建受影响桶，历史 Snapshot 保留 | 可选最新值 typed projection，不保存唯一历史副本 |
| 财务和业绩 | `income`、`balancesheet`、`cashflow`、`fina_indicator`、`forecast`、`express` | 宽、空值多、公告修订、PIT 查询 | `report_year` 或 `announcement_year/month` 分区；按 `ts_code, period_end, available_at` 排序；修订追加 | 只建立“指定 decision time 的版本定位”索引或最新可用视图，不复制全宽历史 |
| 事件和有效区间 | `namechange`、`suspend_d`、`dividend`、`share_float`、`index_member_all`、`index_weight` | 稀疏、存在生效区间、当前态不能回填历史 | `namechange` 按证券保存完整历史 Snapshot；支持日期下推的事件按事件或生效年月分区；成员数据按 index family 聚簇 | 当前名称、当前成员等 typed projection，可由任一 Release 原子重建 |
| 小型修订序列 | `cn_gdp`、`cn_cpi`、`cn_pmi`、`shibor`、`shibor_lpr` | 数据量小、时间范围查询、可能有 vintage | 不切碎文件；按 `series_code, observation_time, available_at` 排序并版本化 Snapshot | 建立 typed serving projection，提升 API 点查；Snapshot 仍是回测权威输入 |
| 公告与来源文件 | `anns_d` 索引和许可允许的正文/文件 | 索引结构化、正文非结构化、需要保真 | 索引进入 Parquet；正文保持原媒体类型并以 SHA-256 内容寻址 | 保存公告定位、hash、媒体类型、许可与保留期，不把正文放入 JSONB |
| L3 Universe/State | `cn_a_universe`、`cn_a_trading_status` | 每日成员或有效区间、排除原因可解释 | Universe 按年月保存成员长表；State 保存事件/有效区间，不生成全量稠密状态矩阵 | 只投影当前 Universe/State，历史研究固定 Snapshot |
| L3 Feature/Label | `derived_market_features` 及后续标签 | 同日期批读、列较多、计算族稳定 | Feature 按计算族使用宽 Parquet；Label 独立资产；按年月分区和日期/实体排序 | 不保存训练矩阵，仅保存定义、fingerprint、质量与引用 |
| L4 Dataset | `cn_a_investment_dataset` | 一次冻结、反复扫描、字段顺序固定 | 不可变 Parquet Dataset；manifest 固定 schema、切分、PIT 参数、seed 和 hash | 保存 Build、Snapshot、Release、评价和血缘，不逐行保存样本 |

production 对象载荷使用现有 S3 兼容 immutable backend，本地开发和测试使用
`LocalImmutableObjectBackend`；两者继续遵守同一 staging、SHA-256、不可覆盖 commit 和 manifest
契约。结构化载荷统一采用 Arrow Schema + Parquet 2.6 + Zstd，生产压缩文件以 64–256 MiB 为
调优目标，但小型主数据和宏观序列允许保留单个小文件，禁止为了文件大小把不同资产或契约混合。
每个新写入的 canonical Parquet 同时固化 `data_layer` 与 `storage_policy_hash`，回放时从固定
Snapshot 重新解析 profile 并校验对象清单，防止存储策略变化后误读旧分区。

PostgreSQL projection 只在以下任一条件成立时建立：页面或 API 需要高频单行/小范围点查；需要
唯一约束、外键或当前有效关系；每次直接扫描 Snapshot 的延迟经基准测试不达标。projection 必须
带 `snapshot_id`、generation 和 schema hash，从已通过质量门的 Snapshot 单向构建并事务切换；
不能由 Connector 与 Parquet 双写。Redis 只用于任务协调和包含 Snapshot/hash 的短 TTL 查询缓存，
不参与 Coverage 或新鲜度裁决。

标准数据正式读取直接从固定 L2 Parquet 分区组装 Snapshot。若未来建立 typed projection，只能从
已提交 Snapshot 单向重建并携带 Snapshot/hash，不能从 Connector 双写，也不能参与覆盖裁决。

### L1 来源副本设计清单

每新增一个 TuShare/AKShare API，必须先提交独立 L1 设计，不能统一落入无契约 JSON 表：

- 来源资产 key、官方接口和固定输入参数。
- 原始字段、类型、单位和允许为空规则。
- 业务主键、来源修订身份和重复行处理。
- 业务时间、来源发布时间、`known_at` 和 `ingested_at` 映射。
- 对象 scope、请求切片、分页、单次上限与限频策略。
- 分区、排序、目标文件大小和 compaction 策略。
- 正常有效期、成功空结果复查期和历史稳定窗口。
- schema 漂移、部分分页、无权限和限流的 quarantine/失败行为。
- 对应 L2 消费者、字段血缘和影响范围计算。

首批接口按语义采用以下基线：

| 接口族 | L1 业务身份 | 按需请求单位 | 失效与修订 |
| --- | --- | --- | --- |
| `daily`、`daily_basic`、`moneyflow`、`margin_detail`、`stk_limit` | `(source_id, api_name, ts_code, trade_date)` | 标准项请求对象与完整自然月分区 | 当日按更新时间刷新；稳定历史只在显式修复时重验 |
| `adj_factor`、`fund_nav`、`fund_adj` | 代码、业务日期、来源版本 | 单证券/基金与完整自然月分区 | 公司行动或净值修订使相关完整分区失效 |
| `income`、`balancesheet`、`cashflow`、`fina_indicator`、`forecast`、`express` | 代码、报告期、报告类型、公告/实际公告日、更新标识 | 单证券；接口日期语义不等于报告期时拉取该证券历史并差分 | 新公告和修订追加版本，不覆盖旧版本 |
| `namechange` | 证券、名称、有效开始日 | 单证券完整历史 Snapshot；查询范围不下推到公告日期 | 新来源快照按业务主键重建，查询按 `[valid_from, valid_to]` 与请求区间是否重叠来裁剪 |
| `index_member_all`、`index_weight` | 来源分类或指数、成员、有效日期/版本 | 请求实体和有效区间 | 追加有效区间，禁止当前状态回填历史 |
| `dividend`、`share_float`、`anns_d` | 证券、公告/事件身份、来源 hash | 证券与完整自然年/月分区 | 公告修订追加；成功空结果单独记录 |
| `cn_gdp`、`cn_cpi`、`cn_pmi`、`shibor`、`shibor_lpr` | 来源序列、观察期、发布 vintage | 指标/期限与观察期缺口 | 宏观修订保留 vintage；利率按发布日期追加 |

主键只解决行身份。当前标准数据正式链路是否访问来源由追加式 `source_replica_partitions` 决定，
以固定 connector/API、scope、`partition_key`、请求 hash 和 `fresh_until` 判断能否复用。即使某证券
某个完整自然分区没有行，只要来源请求成功且完整，也要登记空分区和较短有效期，避免每次读取都
重复调用。无权限、限频、网络错误、字段漂移和返回截断不能登记为成功空分区。通用 DataRun 编排的
CoverageEvidence 仍用于治理与血缘，但不是 `/read` 的并行缓存路径。

## 外部数据治理

数据源配置和标准数据契约构成外部事实进入 WealthOS 的统一入口。适用范围包括商业行情、公开网页与
API、第三方导出的新闻与公告、市场主数据和制度文件、研究证据包以及券商报表。纯业务输入如研究者的
判断和手工录入的账本操作使用所属业务契约。技术链接和凭据服务连接本身不构成投资数据。

1. 在「数据源」登记固定连接器、配置环境和授权。公开网站免凭证，但也需要启用。来源禁用、环境不符、
   或尚无对应的配额和合规执行器时，业务入口不读取该来源。
2. 在「标准数据」登记固定来源接口、对象键、单位、发布时间和可用时间、系统接收时间及转换版本。
   网站抓取结果由解析器校验，再通过受管观察契约进入业务。各页面和策略共用同一契约。
3. 行情展示的观察缓存按标准数据项、转换版本、数据源 ID 和配置版本隔离。禁用即停止新的行情读取和缓存
   复用。固定版本、已登记的历史文件和账本记录可按原有权限审阅，以保留审计及复现能力。
4. 文件导入在业务写入的同一事务登记来源版本和内容指纹。公开披露样本也要核验相应来源授权。
   所有使用市场历史数据的正式实验应引用固定版本。受管观察缓存和文件登记本身不构成历史时点回测证据。
5. 遇到缺项、校验失败或权限不足，向使用者说明原因。无对应标准数据的外部接口须先登记后接入。
   不用任意网址、同名接口、未登记来源或数据缓存规避准入。
6. 新增采集必须补充目录、准入和数据血缘检查，至少覆盖未配置、禁用及有效来源。接入只读公开网站时，
   更新外部数据架构测试中的明确采集适配器范围。

## 标准数据目录与来源覆盖

固定快照目录提供 27 项按需物化契约。行情展示和外部证据还登记受管观察与文件契约，
具体清单以「标准数据」页面为准。观察和文件契约可查看来源、字段和更新方式，固定数据版本仍由
WealthQuant 的分区和 Snapshot 链路提供。数据源启停与 API 能力均在「数据源」统一管理。

| 量化需求 | 标准数据项 | 固定来源 API |
| --- | --- | --- |
| 证券身份、上市退市 | `cn_a_instruments` | TuShare `stock_basic` |
| 名称与风险警示历史 | `cn_a_name_history` | TuShare `namechange` |
| 交易日、停复牌、涨跌停 | `cn_a_trade_calendar`、`cn_a_suspensions`、`cn_a_price_limits` | TuShare `trade_cal`、`suspend_d`、`stk_limit` |
| 日行情、复权、估值、股本和流动性 | `cn_a_daily_bars`、`cn_a_adjustment_factors`、`cn_a_daily_valuation` | TuShare `daily`、`adj_factor`、`daily_basic` |
| 资金与杠杆拥挤度 | `cn_a_money_flows`、`cn_a_margin_details` | TuShare `moneyflow`、`margin_detail` |
| 财务报表、质量与成长 | `cn_a_financial_facts`、`cn_a_financial_indicators` | TuShare `income`、`balancesheet`、`cashflow`、`fina_indicator` |
| 预期与公告事件 | `cn_a_earnings_forecasts`、`cn_a_earnings_express`、`cn_a_announcements` | TuShare `forecast`、`express`、`anns_d` |
| 公司行动与流通盘变化 | `cn_a_corporate_actions`、`cn_a_share_float` | TuShare `dividend`、`share_float` |
| 基准、成分和行业 | `cn_index_master`、`cn_index_daily_bars`、`cn_index_constituents`、`cn_a_industry_memberships` | TuShare `index_basic`、`index_daily`、`index_weight`、`index_classify`、`index_member_all` |
| 基金行情、净值与复权 | `cn_fund_master`、`cn_fund_daily_bars`、`cn_fund_nav`、`cn_fund_adjustment_factors` | TuShare `fund_basic`、`fund_daily`、`fund_nav`、`fund_adj` |
| 宏观与无风险利率 | `cn_macro_indicators`、`interest_rates` | 宏观使用 TuShare `cn_gdp`、`cn_cpi`、`cn_pmi`；利率使用 TuShare `shibor`、`shibor_lpr` |
| 盘中查看 | `live_cn_a_quotes`、`live_cn_etf_quotes`、`live_cn_index_quotes` | AKShare 固定实时接口，不落库 |
| 富途跨市场行情 | `futu_market_snapshots`、`futu_daily_bars` | 富途开放平台 `snapshot`、`history_kline`，按需读取 |
| 富途分时与分钟行情 | `futu_instrument_identity`、`futu_trading_sessions`、`futu_minute_bars` | 富途证券资料、交易日历、当前与历史 K 线 |
| 富途当日报价与周期行情 | `futu_current_chart_bars`、`futu_daily_bars` | 富途当前 K 线与历史日 K 线 |
| 富途盘口与逐笔成交 | `futu_order_books`、`futu_recent_ticks` | 富途买卖盘与逐笔成交 |

### 富途开放平台行情

在「数据源 → 富途开放平台 → 配置」填写对应运行环境、AppKey ID 和完整 Ed25519 PEM 私钥，保存后启用。
凭证由来源控制面的加密存储或既有 Vault 引用管理。可用「测试配置」检查签名和 `HK.00700` 样例的报价权限。
启用后，「查看富途行情」可按富途证券代码查询快照、查看最近三个月日 K 线并切换复权方式。

`GET /api/v1/market-monitor/futu/snapshots` 接收多个 `symbol` 参数。富途行情快照单批最多 400 个标的，返回明确的缺失代码列表。
`GET /api/v1/market-monitor/futu/daily-bars/{symbol}` 接收 `start`、`end` 和 `adjustment`，起止日均包含，
区间最多 366 个自然日。支持 `raw`、`forward_adjusted`、`backward_adjusted`，默认不复权。日 K 按证券市场当地
交易日归属，富途提供的原始时间戳与宿主接收时点统一用 UTC 表达。价格和成交额沿用标的原报价单位。

页面和 API 适用已启用的同环境来源及原账号行情权限，覆盖沪深北、港股、美股的富途证券代码。
返回值带标准数据契约、转换版本和来源配置版本，属于按需观察。历史研究另走固定版本准入。
[富途认证](https://open.futunn.com/zh-cn/api/overview/getting-started) ·
[行情快照](https://open.futunn.com/zh-cn/api/quote/realtime/market-snapshot) ·
[历史 K 线](https://open.futunn.com/zh-cn/api/quote/basic-data/history-kline)

实时列表通过 `POST /api/v1/market-monitor/page-quotes` 传入当前页的标的代码和品类。沪深京正股、场内基金及可映射的指数在正常交易时段每分钟合并请求富途 HTTP 快照，无需订阅。按富途标的、分钟及来源配置版本共享结果，翻页只补读当前页未命中的代码。页面隐藏或切离列表后停止轮询。
午休和收盘时补齐该时段的最后快照，休市期间复用快照。待 TuShare 返回相同标的和当日交易日的收盘数据后切换来源。快照使用原始价格、标的对应的实际成交数量和人民币成交额，保留来源及报价时点。榜单名次、历史区间收益和固定样本沿用各自原有的盘后口径。

分时和分钟K共用富途正常交易时段的 1 分钟 OHLCV。股票和场内基金默认前复权，支持切换后复权与不复权。
指数使用原点位。行情周期栏在富途证券代码和品类核验通过后
启用分钟周期，核验未通过时显示原因。目录中的中证全指、中证红利和中证 2000 分别核验 `SH.000985`、
`SH.000922` 和 `SH.932000`，其代码对应关系见
[中证全指](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/000985factsheet.pdf)、
[中证红利](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/000922factsheet.pdf)和
[中证 2000](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/932000factsheet.pdf)。
标的的分钟图处于前台且在当地正常交易时段时，按分钟请求当前 K 线。近期分钟数据有缺口时
最多取 370 根，其余盘中更新取最近 3 根。午休、收盘、半日市的休市时段和非交易日不会调用当前 K 线。
向右拖动按交易日加载历史，当日范围使用富途历史分钟接口的右开日期口径。美股等超过 370 根的交易日按官方游标补齐。

按来源配置版本、富途证券 ID、交易日期与复权口径压缩保存分钟分片。复权分片再按市场基准交易日区分，分页只合并同一基准的数据。
前复权基准日复用原始价格分片。其他日期的复权价格按分钟时点与原始成交量额合并。
分片保留每分钟的 API 来源和接收时间，并合并同一时间戳的记录。
盘后复核完整历史后复用已确认分片。通过共享锁合并跨窗口和跨进程刷新，按标的每分钟最多尝试一次当前读取；
证券核验和交易日历在共享缓存中复用，限频时短暂退避。分钟行情属于运行观察，研究回测仍需另行冻结输入。

盘中日 K 的收盘量预估复用 `futu_minute_bars` 的不复权分钟分片和同一富途来源版本的当日累计成交量。
取前 20 个已结束交易日相同分钟的累计成交量占各自全日成交量的比例，等权平均后作为当日成交进度基准。
只在 20 日时段可对齐且覆盖完整时输出估算值，并返回样本日期、当日观测时点与全天收盘时点。午休沿用上午收盘进度，
全天收盘后只显示实际成交量。估算沿用原成交量单位，不纳入成交量均线。
[当前 K 线](https://open.futunn.com/zh-cn/api/quote/realtime/cur-kline) ·
[交易日历](https://open.futunn.com/zh-cn/api/quote/basic-data/trading-days)

分时走势和分钟K默认显示成交对比、每分钟成交量和成交额。成交对比与累计量变化位于价格主图正下方。可在「添加观察序列」中调整副图。
分钟K和日K共用图表工具与明细表。在分钟K的图形工具中可切换「分时走势」。分钟图的基础均线按连续分钟 K 线的收盘价计算，停市间隔与缺失分钟中断窗口。
成交额和日内成交均价沿用原报价币种，均价使用当日累计量额。开盘段或已过去的盘中分钟缺失时，后续累计值留空。
成交对比或分钟量价关系启用时，读取当前可见交易日共用的基准。先复用已存不复权分钟分片，历史缺口经富途历史接口补齐。
以标的市场当地时间对齐前一交易日和此前 5 个交易日，绘制累计成交量及同刻 MA5。变化率为当日累计量除以对应基准再减 1。
分位使用此前 20 个交易日的同刻变化率，各日使用各自之前 5 个交易日的 MA5，并列值取中位秩。
分钟量价独立使用受管原价、原始成交量额和交易时段。按当地时刻与开盘、连续、收盘时段对齐，1 分钟成交量与连续 5 分钟量额分别对比前 5 个交易日对应窗口的算术均值（MA5）。五日量额分别检查覆盖，缺任一交易日或 MA5 为零时对应量比或额比留空。
历史量分位和常态价格波幅独立使用近 20 个交易日的同刻样本，至少 12 日。另在同一连续交易时段，以之前 10 根分钟作为当前单分钟的近邻基准，当前五分钟对比之前三个连续且不重叠的五分钟窗口。当天近邻量额使用中位数，价格按各自基准的常态幅度判定。
午休、跨日、开收盘专门时段或缺根时重置近邻窗口，历史同刻指标仍按本时段可核验样本独立显示。同刻活跃且近邻显著缩量时暂缓新增顺势事件。
日内成交均价仅在原始累计量额完整、成交单位与价格可核对时展示。
放量突破、破位、回收、回落与均价穿越仅以结束分钟为候选，在三根连续结束分钟内两次连续收盘达标后标记在确认时点。复权主图与量价明细的原价口径分开标明。
活跃窗口按峰值量占比和同刻量比分辨单分钟脉冲与多分钟放量，并展示价格推进效率、近三根收盘相对日内均价的位置。单分钟脉冲触发的事件要求随后达标收盘至少一根同刻量比达到 1。
已经确认的区间突破或破位在随后 8 分钟观察首次缩量回踩或反抽。后两根分钟内再次放量越过回踩或反抽高低点及缓冲后，独立标记回踩守稳或反抽受阻。
MA5 或分位的固定窗口缺样本时留空。来源实报零量计入，比较基准为零时变化率留空。
历史窗口按需分批补齐并缓存。盘中刷新使用最新缓存的分钟数据和已有历史基准。

量价关系使用单根 K 线的成交量、成交额与价格形态。日 K 到年 K 使用同周期历史。计算窗口排除当前观测，指标说明列出最低样本数、量比阈值和分位口径。成交量缺失时不推断零量，未结束的 K 线暂缓判定缩量和地量。日换手率通过已登记的日线指标读取，分钟行情缺少日期匹配的参考流通股本时不推算换手率。
[盘中成交量季节性研究](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0165057)

六种量价组合采用相对成交量和按常态振幅缩放的价格变化，结合此前区间、趋势及额比展示相关证据。A 股背景只在查看说明时读取所选交易日前的已收盘缓存快照，沿用市场状态与广度的既有来源和口径。

个股日 K 的四阶段观察使用同一价格口径的 OHLC、相对成交量和蜡烛形态。先识别筑底承接、回踩回收、趋势推进或高位转弱，再用随后已收盘的日线确认。候选保留原始观察日与判定日，主图在实际确认日标记。未复权日线的昨收参考价与上一根实际收盘价相差至少 2% 时重新积累有效窗口。四类结构可以独立出现，样本不足或确认冲突时保留未判定状态。

沪深北标的的日 K 及以上图表仅在前台查看最新范围、正常交易时段且缺少当日已发布 TuShare 日线时，按当前展示周期读取富途当前 K 线。
分钟、日、周、月、季、年分别使用 `ktype=1/2/3/4/11/5`。半年 K 以动态日线与 TuShare 已发布日线合成。
相同来源配置、证券、交易日、周期和复权口径的当前观测按分钟共享。普通周期请求只取一根，复权周期另取一根用于核对口径。
周及以上仅替换当前周期一根，已发布的历史部分始终以 TuShare 聚合为准。复权盘中周期与 TuShare 的价格基准不兼容时，改用逐日复权后聚合。
交易日开盘后，日 K 和各周期顶部的原始报价共用同一份当日报价。正常交易时段使用富途当前日 K，午休和收盘后使用富途历史日 K。当日 TuShare 日线发布后自动切换至 TuShare。分钟 K 和分时走势使用仅返回最近一根原始日线的报价摘要接口，与其他周期共用富途当前日 K 缓存。
行情页内嵌图表和详情弹窗使用市场日历的下一交易状态切换时点自动重查。图表返回前台或回到最新行情后，同步市场状态与最新行情。
分钟 K 首次补齐当日较早分钟和已结束时段时使用富途历史接口。交易时段内最近分钟通过当前分钟 K 更新，近期缺口可复用当前接口返回的历史。午休、收盘和历史分页复用分钟分片，由富途历史接口补齐缺口。

现行标的图表提供富途买卖盘和最近逐笔成交。交易时段内仅在面板启用时每分钟按来源版本及证券共享一次读取，休市显示最近观测。
盘口适用于可交易证券，每侧最多取五档，保留场所、价格、数量、可用笔数和交易所时点。多个原生场所可以分别查看。指数展示富途提供的逐笔记录，买卖盘提示指数无独立盘口。
逐笔成交最多读取 40 笔盘中记录，保留来源序号、成交时间、原始价格、数量、成交额及来源方向。两项分别报告权限、限频或数据缺口。
[富途买卖盘](https://open.futunn.com/zh-cn/api/quote/realtime/order-book) · [富途逐笔成交](https://open.futunn.com/zh-cn/api/quote/realtime/rt-ticker)

动态日 K 的来源、行情时间和复权状态可在图表核对。缺少当日正式复权因子时，仅在上一市场交易日的 TuShare 收盘价、
因子和富途当日昨收参考价均可核验时估算该日因子，沿用最近确认日为前复权基准。无法核验时保留已有复权行情，
可切换不复权查看动态日 K。形态分析将盘中日 K 标记为未完成。

`cn_a_trading_status` 是 Dataset 蓝图中的 canonical 组件，不是新的原始来源接口。它必须从
`cn_a_name_history`、`cn_a_suspensions`、`cn_a_price_limits`、交易日历和日行情按历史日合成，
不能用当前状态回填历史。Universe、风格、动量、质量、估值、拥挤度、标签和行业轮动等均为
派生数据，同样不在 L2 标准数据目录中伪装成来源字段。

行情工作区按 `cn_index_master` 的 TuShare `index_basic` 目录读取 CSI、SSE、SZSE、CNI、SW 下现行的「主题指数」，以带后缀的完整代码去重。指数日线和成分分别沿用 `cn_index_daily_bars` 和 `cn_index_constituents` 的来源绑定。成分使用截至观察日最近一份通过权重覆盖校验的快照，股票目录、个股资料和策略看板从同一份已核验的成分快照投影多对多题材归属，保留指数代码、观察日、成分快照日与已核对覆盖。目录或成分缺口保留为待核对。

盘后异动沿用 A 股日线、交易日历、停复牌、交易所限价、指数日线和目录的受管入口，价格和收益均截断在扫描日收盘。个股监测只纳入沪深 A 股，路径使用日线的除权参考昨收，收盘涨跌停使用未复权成交价和价格上下限。市场、申万行业和题材优先使用已绑定的指数日线，没有发布指数的行业和用户自定义板块使用该日成分的等权序列。自定义结果按所有者隔离。交易日 17:00 后在研究队列内按批推进，按来源配置版本和交易日缓存结果，重试复用已有收盘数据。页面保留最近 45 个已扫描交易日，并显示缺少行情或历史窗口的覆盖差额。

异动监测覆盖封板、1／3／5 日价格急涨跌、区间突破与失败、圆弧形态、波动状态、跳空与日内回转、成交额和相对市场表现。短线急涨跌使用事件前 60 日、与事件等长的对数收益样本，结合中位数、中位绝对偏差、方向性历史分位及最低绝对涨跌幅。区间突破使用此前 20 日收盘价，突破失败要求在 2 至 5 个交易日内连续两日越回原固定边界及缓冲带。圆弧要求二次曲线比直线有足够拟合增益、末端与转折区有实际价差。波动状态比较近 10 日与此前独立 60 日日收益的标准化四分位距，同时检查历史 10 日窗口分位和连续两日确认。[NIST 稳健尺度说明](https://www.itl.nist.gov/div898/handbook/eda/section3/eda356.htm) · [Engle 关于波动聚集的讲座](https://www.nobelprize.org/uploads/2018/06/engle-lecture.pdf)

相对强弱采用事件前 60 日的单因子市场模型。个股市场参照为剔除该股的沪深 A 股等权收益。拟合使用截尾后的历史对数收益，观测值及历史残差保留原收益，界面分别展示实际收益、模型预期、市场敏感度及残差。个股价格异动若至少 70% 的其他有效沪深 A 股及沪深 A 股等权基准当天皆同向，标记市场同向。跳空和回转使用可核验的开高低收与除权参考昨收，成交额使用已登记的人民币成交额及独立的短期窗口。开高低、成交额、波动及圆弧分别显示可用数据覆盖。历史回放用于核对触发率、重叠和缺口。误报率和收益预测能力需另做独立标注及样本外检验。扫描缓存以规则版本隔离。[MacKinlay 关于市场模型的综述](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf)

市场、行业、题材和自定义板块共用板块监测规则。板块对应的指数使用 1／5／10 日涨跌、两日区间突破，以及滚动 5 日平均成交额。短线涨跌的绝对幅度门槛依次为 1.4%、3%、4.5%，同时须满足指数自身的历史波动和分位条件。指数开盘价可以辅助解释日内回转，独立跳空及收盘封板标签适用于股票。板块以同交易日全市场等权收益检验 5／10 日相对轮动，全市场等权指数本身仅参与绝对和成分广度等规则。成分广度只使用当天有效除权收益及已核验的适用成分。有效成分不足五只、样本覆盖不足七成或缺少适用成分时，保留广度缺口。全市场等权指数的成分直接来自当日有效收益截面。板块复用已登记成分及行情入口，不触发逐板块成分下载。[S&P 道琼斯指数编制方法](https://www.spglobal.com/spdji/en/methodology/article/index-mathematics-methodology/)

行业目录使用 `cn_a_industry_memberships` 的 `SW2021` 分类、父级代码和历史纳入／剔除日期；行情读取已发布的申万行业指数日线。A 股归属与观察日有效上市名录对齐，分别校验一级与二级的唯一归属，缺失或冲突保留为空。未发布日线的二级行业仍可查看分类和成分。

现行个股功能排除北交所股票。个股目录、榜单、策略跟踪和个人自选按该范围对外展示。板块目录排除北交所发布的宽基，以及凭完整成分证据确认全部为北交所股票的板块。混合板块与全市场统计继续使用各自发布或登记的成分，北交所成分及其权重可核对，点击个股显示「暂不支持北交所股票」。已确认账本、来源记录及冻结研究数据按原事实留存。

股票聚类复用受管上市名录、全市场日收益截面、申万行业目录和题材成分投影。参与聚类的股票与等权收益基准均使用沪深 A 股。收益截面使用按交易日核验的除权收益，行业必须与观察日一致，题材成分有效日期最多向前 45 个自然日，题材目录观察日最多向前 7 个自然日。缺失、过期和未来归属均不参与计算。盘后任务在共用行情缓存内分批补齐近期交易日，优先等待行业和题材目录，20:00 后允许保留分类缺口并显示实际覆盖。

Wealth OS 通过 Wealth Quant 的 `wealth_quant.features.stock_clustering.cluster_stocks(model="extended")` 使用最多 80 个交易日的行情。个股资格仍以最近 40 个交易日为准，要求至少 36 个有效交易日且形成日有收益。对数收益和市场残差分别以中位数为中心，按 4.5 倍稳健尺度截尾，稳健尺度为 1.4826 倍中位绝对偏差与 0.002 的较大值。市场模型按各股有效观测估计对沪深 A 股等权基准的贝塔，并按样本量向 1 收缩，先验权重相当于 10 个交易日。停牌或缺报保留为空。

走势相关分用近期和前期两个独立的 20 日窗口，权重为 55% 和 45%。每窗至少有 14 日共同样本，相关系数分别至少为 0.22 和 0.12 才算双窗联动。相关系数以 `n/(n+6)` 向零收缩后映射到 0 至 1，`n` 为当窗共同观测数。走势分以相关分为主，权重为 80%。近 5 日残差累计、此前 15 日残差累计、近 20 日残差波动率的截面分位距离分别占 7.5%、7.5%、5%，缺失的辅助分量以其余权重归一。

第 41 至 80 个交易日用于校正走势分。至少有 28 日共同观测时，将较早相关乘以 `n/(n+8)`，用其与近期双窗相关乘以 0.75 的差值校正走势分，系数为 `0.80 × 0.35 / 2`。0.75 对应近期窗口有 18 日共同观测的参考收缩值。较早观测不足的股票对仅使用近期走势分。

当股票对达到双窗联动门槛时，题材和行业可分别补足剩余分差的至多 12% 和 8%。题材用加权交并比，成分完全相同的题材共用一次权重，各代码可独立筛选。同二级行业相似度为 1，同一级不同二级为 0.5。完整连接使用组间最弱配对作为合并依据，有较早证据的股票对需达 0.59，较早证据不足需达 0.63。双窗联动未达标时相似度最高为 0.48。每组至少四只，任意成员对均须达到双窗门槛。组内相关为可比成员对的双窗相关中位数。超额收益以沪深 A 股等权收益为基准，群组显示成员的 1 日、5 日和 20 日超额收益中位数。1 日超额使用形成日收益比 `(1 + 个股收益率) / (1 + 基准收益率) - 1`，近期强弱使用 5 日和 20 日超额。跨日编号使用成员交并比至少 50% 的一对一匹配。上一版可用 `model="robust"` 复算。 [SciPy 层次聚类连接规则](https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html)

Wealth OS 按受管来源配置版本、交易日和算法版本保存结果、固定输入与 SHA-256 内容指纹。升级使用冻结输入重算历史快照，较早日期只补读冻结窗口之前连续、已核验的共享行情，并一同冻结。页面读取当前算法版本，旧版快照保留。API 只读取已保存结果，禁用来源后不可读取其快照。独立验证可用 `validate_stock_clusters` 比较综合、纯走势和行业题材三种口径，或用 `evaluate_stock_clusters` 对固定成员比较两代模型。在形成日之后至少十个交易日观察组内相关，分别报告全部有效配对的中位数、各组中位数的中位数和有效配对数。

聚类分布图按当前条件比较全量群组的组内相关、1 日、5 日或 20 日超额收益中位数及成员规模。成员联动矩阵从同一份冻结行情复算任意两位组员的市场残差相关和共同观测数。按需返回当前矩阵页的配对和焦点股与全部组员的配对。共同题材按冻结成分核对，合并成分完全相同的题材，并优先显示覆盖较窄的题材。

市场对象目录以北京时间 19:00 为每日更新边界。开发和部署环境的研究队列每天预热 A 股、场内基金、指数及申万分类目录，首次使用或错过调度时按同一日版本补读。搜索与题材观察复用同一指数目录，申万一级、二级和股票归属共用带生效日期的成分数据。目录更新日与业务观察日分开，历史查询从已读取的有效区间投影；目录读取失败后退避一小时，搜索和展示可回退到最近核验的目录。行情及其交易日期沿用各自的读取规则。

TuShare 权限和频率属于当前数据源配置的实际能力：目录存在不表示当前 Token 已购买对应接口。运行时会把
“无权限”和“频率超限”作为明确失败返回并停止刷新，不会静默写入空数据或改用 AKShare。
若后续确认 TuShare 无法满足某项标准契约，必须先修改并发布该标准数据的固定来源定义。

接口实现不能由开发环境 Token 的当前权限裁剪。对暂未开通的接口，测试使用 TuShare 官方文档
定义的输入参数和完整输出字段样例执行离线契约转换；在线探测只记录当前配置的实时能力，
不决定目录项是否存在。`moneyflow.net_mf_vol` 与 `moneyflow.net_mf_amount` 按官方 L2 主动订单
口径原样保留，不用大小单差额重算；`share_float.float_share` 的来源单位已是股，不做万股换算；
`express.yoy_net_profit` 映射为上年同期修正后净利润，净利润同比使用 `yoy_dedu_np`。

F14 因子准备单独登记了沪深股票的两项研究数据。Wealth OS 沿用 TuShare 来源启用与版本授权，
仅接收受管原始计划或已发布的精确标准版本。标准化和日内因子计算由 WealthQuant 提供。
分钟行情和开盘集合竞价使用各自的来源权限，固定版本按北京时间日终可知，保留原始采集时间。

| TuShare 原始接口 | 标准版本 | 原始业务键与固定采集条件 |
| --- | --- | --- |
| `stk_mins` | `equity_minute_bars` | `ts_code + trade_time`，固定 1 分钟，按单证券和自然月采集，单次达到 8,000 行时拒绝截断结果 |
| `stk_auction_o` | `opening_auction_trades` | `ts_code + trade_date`，单证券和自然月采集，只采用开盘集合竞价 |

两个标准版本都保留原始血缘和人民币元、实际股数、元/股的单位约定。分钟数据依证券、交易日期和
分钟结束时间定位。因子详情可查到各自依赖和缺口。实时买卖盘缓存与历史研究分别使用各自的数据契约。

F15 沿用 `margin_detail` 和股东户数，并允许以下研究标准版本绑定到固定因子输入。持仓按实际可知
时间进入因子，互联互通按沪股通、深股通分开，2024-08-19 起只接收可核验的季末观测。

| TuShare 原始接口 | 固定标准版本 | 业务时间与采集范围 |
| --- | --- | --- |
| `block_trade` | `block_trade_totals` | 沪深单证券和自然月，保留原始明细，标准成交额用元、成交量用股 |
| `stk_holdertrade` | `shareholder_trade_disclosures` | 沪深单证券和公告月，标准成交净额依赖已完成日期、变动股数及公告均价 |
| `top10_holders` | `reported_institutional_holdings` | 单证券单报告季，保留披露股东类型及逐股东的股数、比例 |
| `fund_portfolio` | `reported_fund_holdings` | 单股票单报告季，保留各基金代码、公告日及持有股数 |
| `hk_hold` | `stock_connect_holdings` | 沪深单证券和自然月，按通道和披露制度保存日频或季末记录 |

上述版本仅供需要固定原料的研究与验证入口使用。请求达到来源返回上限时停止发布，留待缩小范围
或确认分页能力后补采。真实源权限和特定日期的覆盖由输入准备核验。

F16 使用 `price_limits` 与未复权日线确定收盘涨跌停。封板、龙虎榜、公告和关注度的固定研究
原料仍由 WealthQuant 从 TuShare 原始归档标准化。Wealth OS 准入固定引用和展示因子口径。

| TuShare 原始接口 | 固定标准版本 | 日期和业务约束 |
| --- | --- | --- |
| `limit_list_d` | `limit_board_disclosures` | 沪深单证券自然月，分开采集涨停与炸板，来源不覆盖 ST |
| `top_list` | `dragon_list_disclosures` | 单证券单交易日，只有确认完整采集才可将空榜单登记为未上榜 |
| `anns_d` | `announcement_day_observations` | 沪深单证券公告月，保留正文身份、标题和可信时间；休市公告归到下一可用样本 |
| `ths_hot` | `stock_attention_observations` | 单证券单日热股榜收盘后观测，未上榜不补零 |

新闻业务表中的现有链接用于展示。历史研究仍需要固定、可回放的去重语料、证券归属和覆盖记录。
公告重要性只提供待验证的规则分数，政策相关度和经济影响依赖独立可核验的研究证据。

F17 继续消费已有日线、复权因子、指数日线、申万成分和每日指标，新增以下固定标准原料。

| TuShare 原始接口 | 固定标准版本 | 范围和可知时间 |
| --- | --- | --- |
| `sw_daily` | `shenwan_industry_daily_returns` | 固定沪深北市场范围，逐日采集申万指数，按自然月归档 |
| `dc_index` | `concept_daily_returns` | 固定市场范围，按日期和来源的板块类型采集，研究只采用概念板块 |
| `dc_member` | `concept_daily_memberships` | 单证券和自然月，保留逐日成分，按前一交易日已知归属使用 |
| `stk_ah_comparison` | `ah_daily_comparisons` | 单 A 股和自然月，保留同日报价、H 股代码及已换汇溢价 |

Wealth OS 对两个汇总指数资产仅接受 `CN_A` 市场范围。个股 A/H 及题材成分版本仍按研究配置核对证券。
行业内排名、龙头和估值差的比较证券来自本次固定股票池，显示的分位和关系随该股票池变化。
含市场基准的因子通过在 Wealth Quant 显式选定指数、固定指数日线后生成的 Dataset 导入 Wealth OS。

F18 的实体是行业、题材、指数或自定义股票池。四类群组复用 Wealth Quant 的固定版本计算入口，
Wealth OS 因子目录展示口径、数据依赖和固定群组状态。指数成员取已通过覆盖和权重校验的
`index_weight_snapshots`，题材成分使用固定日期的 `concept_daily_memberships`。
成交额占比新增 `market_equity_turnover`，按完整 `CN_A` 范围归档 TuShare `daily`，保留成交额
和已报价证券数。缺交易所、达到来源行数上限或请求失败的日期不发布分母。群组明细的计算和读取
使用 Wealth Quant 工作区的 `features.group_dynamics`，现有个股自动评估入口继续按个股粒度工作。

F19 沿用 F18 的群组成分和日线准入。龙头强度另需显式市场基准的 `index_prices`，龙头成交占比依赖
完整群组成交额及可核验的全日停牌记录。Wealth OS 目录显示固定群组口径和产业扩散的来源缺口。
市场级强势行业留存、轮动速度和方向一致性只在 `market:industry_rotation` 汇总行发布。

尚未建立无法由两套来源稳定给出的项目，包括逐笔订单簿、完整分析师一致预期历史、可验证的
公告正文结构化事实和供应链关系；后续不得用估算值或当前网页快照冒充这些原始数据。

## 已建立的代码入口

| 入口 | 责任 | 不承担的责任 |
| --- | --- | --- |
| `DataLayer.SOURCE_REPLICA`、`SourceReplicaStorageProfile` | 声明 L1 身份、存储形态、分区、排序、刷新、负缓存和 projection | 不定义某个供应商 API 的字段 |
| `SourceReplicaDefinition`、`SourceReplicaDefinitionRegistry` | 编译前校验 L1 契约只能读取 `SourceStream`，并为后续数据项提供注册入口 | 不负责执行来源包请求 |
| `source_replica_catalog.py` | 为每个 persisted L2 引用 API 固定 L1 资产 key 与来源行主键 | 不为实时接口伪造持久化契约 |
| `CalendarRangePartitionPlanner`、`SingleScopePartitionPlanner` | 生成有界日/月/年分区或完整小快照 scope | 不根据业务字段猜测粒度 |
| `SourceReplicaCoverageService` | 在成功分区后追加 `complete`/`complete_empty`，提供精确 scope 复用判断 | 不把失败、截断或无权限响应登记为空覆盖 |
| `SourceReplicaReplayResolver` | 从不可变 Release/Snapshot 固定 Parquet 对象清单和存储策略 hash | 不绕过 Snapshot 直接读取 mutable head |
| `20260813_0117_source_replica_foundation` | 持久化数据层身份和不可变覆盖证据，建立复用及外键索引 | 不为具体来源建立宽业务表 |
| `StandardDataStorageProfile`、`StandardDataDefinitionRegistry` | 声明 L2 布局，并保证 transformation 只直接依赖已注册 L1 | 不注册具体标准数据项，不决定字段映射 |
| `standard_materialization_fingerprint` | 冻结标准契约、转换器、参数、scope 和全部 L1 Snapshot 内容身份 | 不以业务主键或 mutable head 代替版本身份 |
| `StandardDataCoverageService` | 仅在成功分区后登记 `complete`/`complete_empty`，按精确输入 hash 复用 | 不接受失败、部分转换或非 L1 输入 |
| `fixed_partition_planning.py`、L1/L2 `plan_missing` | 按单对象和固定自然分区键精确计算缺失分区 | 当前 L1/L2 共用；未来 L3/L4 接入时复用，不用缺少业务行推断缺少覆盖 |
| `MaterializedStandardDataService` | 按需查缺 L2/L1、写入不可变 Parquet、组装本次读取快照（StandardDataSnapshot）并返回裁剪结果 | 不读取 JSON 行缓存，不允许 L2 直接访问来源包 |
| `SqlAlchemyLayeredDataPartitionStore` | 追加 L1/L2 分区和 Snapshot 控制面事实，并校验内容寻址对象 | 不在 PostgreSQL 保存业务行 |
| `StandardDataReplayResolver` | 固定 L2 Parquet 对象、storage policy 及全部 L1 输入引用 | 不绕过 Snapshot 读取当前分区 head |
| `20260813_0118_standard_data_foundation` | 持久化不可变 L2 覆盖证据及复用索引 | 不为具体标准项建立宽业务表或 projection |
| `20260814_0119_standard_data_partial_coverage` | 历史迁移：为旧实现增加对象/时间重叠索引 | 已由 0122 退役，不是运行时入口 |
| `20260814_0120_fixed_natural_partitions` | 历史迁移：把旧实现改为固定自然分区 | 已由 0122 退役，不是运行时入口 |
| `20260814_0121_exact_coverage_identity` | L1 批量命中绑定实现 fingerprint，L2 批量命中绑定 L1 输入 hash 与转换 fingerprint，并按查询前缀重排索引 | 防止新鲜但属于旧实现或旧上游 Snapshot 的覆盖证据被误复用 |
| `20260814_0122_remove_standard_cache_path` | 删除 JSON 行缓存，建立正式 L1/L2 分区和本次读取快照（StandardDataSnapshot）表 | 不提供旧表、旧 API 或双读路径 |
| `app.domain.data.investment_datasets.PointInTimeContext` | 冻结 `as_of` 与 `decision_time`，统一有效、可知和入库时间门禁 | 不查询数据库，不推断交易日 |
| `InvestmentDatasetBlueprint` | 定义来源事实、Universe、Feature 与最终 Dataset 的稳定 DAG | 不保存运行状态，不替代目录定义 |
| `DatasetComponentEvidence` | 闭合单组件 Snapshot、Release、Receipt、质量和结果 hash | 不复制 Snapshot manifest 或质量明细 |
| `InvestmentDatasetBuild` | 只保存完整成功纵向链的不可变结果与 fingerprint | 不保存部分失败或 mutable head |
| `InvestmentDatasetBuilder` | 按拓扑顺序执行组件，质量失败或降级时 fail closed | 不直接调用数据库、Connector、对象存储或 Worker |
| `InvestmentDatasetMaterializer` | 后续实现对接现有 DataRun 与读取能力的应用端口 | 当前不规定具体来源、参数或调度方式 |

首个蓝图由 `cn_a_investment_dataset_blueprint()` 提供：

```text
cn_a_instruments ───────────────┐
                               ├─> cn_a_universe ───────────┐
cn_a_trading_status ────────────┤                            │
cn_a_daily_bars ────────────────┘                            ├─> cn_a_investment_dataset
                                                            │
cn_a_adjustment_factors ────────┐                            │
cn_a_daily_bars ────────────────┤                            │
cn_a_financial_facts ───────────┼─> derived_market_features ┘
cn_a_trading_status ────────────┘
```

这个蓝图只冻结依赖和不可越过的语义，不冻结选股规则、特征清单或生产资源参数。L2 来源已经由
标准数据目录固定，不存在运行时来源优先级；后续实现通过版本化 `DataContract`、
`MaterializationDefinition` 和 `QualityPolicyVersion` 落地，编排侧若需要
`SourceSelectionPolicy`，只能编译为目录固定绑定的一项投影。

## 后续 L3/L4 接入顺序

L1/L2 正式按需物化、不可变分区、请求级 Snapshot 和零缓存兼容路径已经完成，后续不得重新引入
JSON 行缓存、逐行查缺或 Connector 直写 L2。`cn_a_universe` 已补齐代码侧 L3 定义：输出为按月
分区的每日资格长表，保留入选或排除原因，固定读取证券身份、日行情和交易状态三份不可变
Snapshot；60 日流动性窗口、上市观察期、目标成员数等默认规则进入版本化物化参数，不读取当前证券
列表。剩余工作按以下顺序推进：

1. 扩展 `derived_market_features` 的版本化定义；每种特征冻结计算代码、参数和全部上游
   Snapshot hash，禁止 Connector 直读。
2. 为 `cn_a_investment_dataset` 增加聚合定义，把同一 `PointInTimeContext` 下的 Universe 与
   Feature 组合成最终 Dataset Snapshot，并明确 T+1 输入语义。
3. 在 infrastructure 层实现 `InvestmentDatasetMaterializer`：创建或复用幂等 DataRun，等待
   Snapshot/Release，执行 point-in-time 查询并返回完整 `DatasetComponentEvidence`。
4. 增加 `InvestmentDatasetBuildRepository` 的追加式持久化与 Alembic migration；只持久化完整
   成功结果，部分失败继续由 DataRun、QualityIssue 与运行制品记录。
5. 最后增加受权限保护的 API、Worker 入口与数据页面投影；API 和 SDK 对固定输入必须返回一致
   的 Snapshot、Release、Receipt 与结果 fingerprint。

## 不变量

- `as_of <= decision_time`，`effective_at <= as_of`，`known_at <= decision_time`，
  `ingested_at <= decision_time`；任一条件失败都不能进入正式数据集。
- 所有组件使用同一个 `decision_time` 和 `ReleaseChannel`。
- Universe、Feature 与最终 Dataset 只能使用冻结 Snapshot，不能解析 mutable channel head 后把
  head 当作运行输入保存。
- 任一 required 组件缺失、质量未通过、结果截断或 degraded 时，不创建
  `InvestmentDatasetBuild`，也不生成新的下游候选。
- 构建结果必须闭合 manifest、release、receipt 和 Arrow result hash；重复 `build_id` 只有在
  `request_hash` 完全相同时才能幂等复用。
- L1/L2/L3/L4 都必须同时声明业务主键、版本身份和物化 fingerprint；不得用“已有一行”替代
  区间覆盖判断，也不得把失败或部分结果登记成成功空覆盖。
- 阶段编号只存在于开发文档和协作记录中，领域对象、API 与页面不得使用 `OS01` 作为业务状态。

## 最小验证

修改基础契约或编排器后运行：

```bash
uv run --directory apps/api pytest tests/test_r01_investment_dataset_foundation.py -q
uv run --directory apps/api pytest tests/test_r01_source_replica_foundation.py -q
uv run --directory apps/api pytest tests/test_r01_standard_data_foundation.py -q
uv run --directory apps/api pytest tests/test_standard_data_module.py -q
uv run --directory apps/api pytest tests/test_data_platform_architecture.py -q
uv run --directory apps/api ruff check app tests/test_r01_investment_dataset_foundation.py
uv run --directory apps/api mypy app
git diff --check
```

涉及真实物化、发布或查询后，还应执行[测试指南](testing.md)中的数据平台与最终切换测试集合。
