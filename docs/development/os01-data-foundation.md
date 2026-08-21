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

## 标准数据目录与来源覆盖

标准数据目录当前提供 30 项契约，其中 27 项按需物化、3 项实时直取。中低频量化原始事实按
“TuShare 能满足则只用 TuShare；TuShare 无法满足才固定使用 AKShare”组织。只有标准契约字段
确实需要双方数据时才建立必需组合输入，不做交叉核验、备用来源或运行时自动回退。来源包返回值
必须先经过固定转换器，业务代码不得直接依赖中文列名、包内单位或任意 API 方法。

外部数据源采用与标准数据模块一致的主从工作区：左侧固定列出 AKShare、TuShare 等连接器，
右侧只提供配置、启用、禁用、健康检查和 API 能力。数据源不是用户创建的业务对象，系统不提供
添加、删除或多实例入口。每个 `connector_code` 永久最多对应一行 Source 配置；应用层按连接器
执行配置 upsert，数据库使用无条件唯一约束兜住并发。禁用不会把该来源移出标准数据绑定，
也不会触发回退或允许同类连接器再产生第二行；已有 L2 标准分区仍可读取，已有 L1 来源副本
仍可用于转换。只有在缺少可复用存储、需要向外部来源拉取新数据时才返回 `source_disabled`，
强制重新物化和实时直取同样会报错。禁用期间也停止手动与定期健康探测。

公开写接口仅包括 `PUT /source-connectors/{connector_code}/configuration` 和
`PATCH /sources/{source_id}/enabled`。首次保存配置默认由前端保持禁用，管理员确认后显式启用；
只有启用的数据源才能执行手动或定期健康检查。调度器每分钟扫描一次，但只对已启用且超过各自
`health_check_interval_seconds` 的配置发起探测。

页面的 API 目录展示全部 30 项标准数据所引用的 TuShare/AKShare API，包括 27 项
按需物化数据和 3 项实时直取数据；是否显示不取决于存储模式。显示集合由标准数据目录自动
派生，不维护第二份人工白名单。只有来源绑定声明了 `source_replica_asset_key` 且对应 L1 契约
已经建立，页面才标注“已建立 L1 来源副本”。当前 persisted 项引用的 API 均在
`source_replica_catalog.py` 登记 L1 资产 key 与行主键；实时接口不落库。来源包的全部接口仍由
页面上的官方文档入口提供。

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

`cn_a_trading_status` 是 Dataset 蓝图中的 canonical 组件，不是新的原始来源接口。它必须从
`cn_a_name_history`、`cn_a_suspensions`、`cn_a_price_limits`、交易日历和日行情按历史日合成，
不能用当前状态回填历史。Universe、风格、动量、质量、估值、拥挤度、标签和行业轮动等均为
派生数据，同样不在 L2 标准数据目录中伪装成来源字段。

TuShare 权限和频率属于当前数据源配置的实际能力：目录存在不表示当前 Token 已购买对应接口。运行时会把
“无权限”和“频率超限”作为明确失败返回并停止刷新，不会静默写入空数据或改用 AKShare。
若后续确认 TuShare 无法满足某项标准契约，必须先修改并发布该标准数据的固定来源定义。

接口实现不能由开发环境 Token 的当前权限裁剪。对暂未开通的接口，测试使用 TuShare 官方文档
定义的输入参数和完整输出字段样例执行离线契约转换；在线探测只记录当前配置的实时能力，
不决定目录项是否存在。`moneyflow.net_mf_vol` 与 `moneyflow.net_mf_amount` 按官方 L2 主动订单
口径原样保留，不用大小单差额重算；`share_float.float_share` 的来源单位已是股，不做万股换算；
`express.yoy_net_profit` 映射为上年同期修正后净利润，净利润同比使用 `yoy_dedu_np`。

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
