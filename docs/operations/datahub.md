# DataHub 运行手册

类型：运行手册
状态：维护中
最后核验：2026-07-24
适用范围：DataHub 配置、A 股启动、数据产品 Pipeline、Snapshot 与排障

本手册用于把 DataHub 从空库或新环境推进到可运行、可验收、可排障的状态。基础 CSV/行情导入能力仍然保留；本文聚焦真实数据入口、数据项工作台、数据源工作台、运行记录、原始抓取和通用数据项落库。

## 范围

当前覆盖：

- `cn_a_daily_bars`、`cn_a_trade_calendar`、`cn_a_trading_statuses`、`cn_a_adj_factors` 和 `cn_a_corporate_actions` 数据产品目录、provider raw 获取/重放、Snapshot Pipeline、Parquet 分区、DuckDB 查询、质量门、manifest、release 和生产门禁。
- TuShare provider 注册、配置、健康检查和 token 状态展示。
- AKShare supplemental provider 的本地可用性检查。
- S&P Global GICS 正式授权来源配置、整批文件校验和 point-in-time 四级分类落库。
- A 股启动引导：证券主数据、交易日历、停复牌状态、日 K、复权因子、公司行动和基础财务。
- A 股主数据规范 market 为 `CN`；TuShare 等 provider 的 `CN_A` 在接入边界解析为兼容别名。证券生命周期、日 K、复权因子和基础财务按对应日期解析并保存永久 `instrument_id`。
- `cn_a_finance_basic` 在保留 `FinanceBasicRecord` 兼容读模型的同时写入不可变 `DataItemRecord`：报告期是 `effective_at`，公告日期是 `known_at`，ROE、资产负债率及其他标准化指标和来源血缘进入内容哈希。研究因子只读取数据源选择中启用的 primary provider，不在运行时混合补洞。
- 公司行动产品通过 TuShare `dividend` 按证券和日期范围获取，按来源事件和内容 hash 追加修订；完整响应没有事件时仍发布零事件覆盖 Snapshot。AKShare 公司行动仍作为后续交叉校验源，不能在页面选择。
- 停复牌状态通过 TuShare `suspend_d` 立即或定时同步；成功返回的每日完整清单会为当日全部有效股票/ETF 生成显式状态，不用成交量为零推断停牌。
- DataHub 任务：排队任务、立即执行任务、运行记录工作台。
- DataHub 质量问题和血缘。
- Federal Reserve H.10/FRED 官方 FX 历史回补、每周增量同步、质量检查和不可变修订。
- 股票投研原始抓取：raw snapshot、adapter 标准化和 `data_item_records` 落库。

当前不覆盖：

- 除已落地的研究、绩效、券商对账、官方 FX 和 A 股停复牌任务外，其余 DataHub 数据项的统一 scheduler / worker。
- 大规模生产批量调度、跨源额度和优先级治理。
- 数据源付费额度、限流和合规策略的自动治理。

## 前置条件与环境变量

```bash
TUSHARE_TOKEN=<your-token>
TUSHARE_BASE_URL=https://api.tushare.pro
DATABASE_URL=<database-url>
```

要求：

- `TUSHARE_TOKEN` 不得提交到 Git，不得写入前端环境变量。
- `TUSHARE_TOKEN` 未配置时，A 股启动引导只会完成 provider record 注册/检查，并将后续真实同步步骤标记为 `blocked`。
- AKShare 是 supplemental provider，生产镜像默认不强制安装；如需真实 AKShare fallback，需要在运行环境单独安装并验证。
- 数据库必须已迁移到当前 Alembic head；Compose 环境优先使用 `./scripts/wealth-quant <environment> migrate`。

## 数据库准备

临时 SQLite 验证：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_datahub.sqlite uv run alembic upgrade head
```

后续 CLI 或 API 验证必须使用同一个 `DATABASE_URL`，否则会连到未迁移的新库。

## 前端入口

认证后 DataHub 页面：

- `/data`、`/data/products`：数据产品目录与产品契约。
- `/data/products/[productCode]`：产品详情与研究 Snapshot 创建。
- `/data/sources`：数据源管理。
- `/data/runs`：数据产品 Pipeline 运行。
- `/data/quality`：Snapshot 质量证据。
- `/data/snapshots`：不可变 Snapshot 与发布别名。

`/data/items` 和 `/data/items/[itemCode]` 只作为旧数据项工作区兼容入口，不再作为新数据产品的文档推荐入口。

## 获取并发布 A 股核心数据产品

前端可在五个产品详情页选择“增量同步”或“历史回补”。日 K 和复权因子指定 provider、证券与日期；公司行动指定证券与事件日期范围且只使用 TuShare；交易日历和停复牌仅使用 TuShare，按日期获取且不要求证券代码。命令只创建 Pipeline 和 outbox，不在 API 请求内访问 provider。

首次历史回补：

```http
POST /api/v1/data/products/cn_a_daily_bars/runs
Authorization: Bearer <access_token>
Idempotency-Key: cn-a-daily-bars-backfill-20260724
Content-Type: application/json

{
  "mode": "backfill",
  "provider_code": "tushare",
  "start": "2026-07-01",
  "end": "2026-07-24",
  "symbols": ["600000.SH", "000001.SZ"],
  "release_alias": "research",
  "release_reason": "补齐研究区间"
}
```

增量同步允许省略 `start`，系统从最近 Snapshot 的 `effective_end + 1` 继续；首次增量没有 Snapshot 时必须显式提供 `start`。`end` 省略时使用当前日期。每个受控请求按以下顺序执行：

1. provider 原始响应写入对象存储并校验 SHA-256；
2. 元数据登记为不可变 `DataRawObject` 并提交；
3. adapter 标准化为 canonical 行，质量失败时 raw 仍保留；
4. 更新 `daily_bars` 兼容热投影；
5. 写 canonical Parquet、输入血缘、manifest 和 Snapshot；
6. 质量通过后追加指定 Release。

标准化或质量规则升级后可直接重放 raw，不重新请求 provider：

```http
POST /api/v1/data/products/cn_a_daily_bars/runs
Authorization: Bearer <access_token>
Idempotency-Key: cn-a-daily-bars-replay-raw-object-id
Content-Type: application/json

{
  "mode": "replay",
  "raw_object_ids": ["<raw_object_id>"],
  "release_alias": "research",
  "release_reason": "升级 adapter 后重放原始响应"
}
```

`GET /api/v1/data/pipeline-runs/{pipeline_run_id}/lineage` 返回本次运行的 RawObject、canonical 分区、Snapshot、Release，以及最多 50 个已绑定该 Snapshot 的研究、风险、绩效、再平衡和订单消费者。响应只包含请求摘要、对象 key、hash 与有界消费者摘要，不返回 provider secret 或完整 raw 正文。

### 旧任务入口与 A 股初始化兼容

旧页面或调用方仍可向 `POST /api/v1/data/jobs/run` 提交 `cn_a_daily_bars`。系统会把 `start`、`end`、provider 和 symbols 映射为 `backfill` Pipeline，并返回：

- `status=queued`；
- 兼容 `DataJob.id`；
- `pipeline_run_id`；
- `execution.domain_run_id=pipeline_run_id`。

兼容层也接受历史任务使用的单个 `params.trade_date`，并将其解释为同一天的开始和结束日期。无论旧请求是否携带 `execute_now=true`，API 都不会在请求内访问 provider；前端因此统一显示“提交数据产品 Pipeline”。运行完成后 Worker 把 RawObject、partition、Snapshot 和 Release 引用写回兼容 `DataJob.lineage`，旧任务列表和取消入口仍可工作。

A 股 bootstrap 仍按依赖顺序同步证券主数据、交易日历等兼容步骤，但日 K 步骤只负责入队。启动响应中的该步骤为 `queued`，其余同步步骤可以继续完成；应在 `/data/runs` 或 `/data/products/cn_a_daily_bars` 跟踪日 K Pipeline，不得把 bootstrap HTTP 返回当作日 K 已发布的证据。

## 从兼容热投影创建 A 股日频 Snapshot

前置条件：既有同步链路已经向 `daily_bars` 写入目标日期和证券的 canonical 记录。

```http
POST /api/v1/data/products/cn_a_daily_bars/runs
Authorization: Bearer <access_token>
Idempotency-Key: cn-a-daily-bars-20260724-research
Content-Type: application/json

{
  "mode": "snapshot",
  "start": "2026-07-01",
  "end": "2026-07-24",
  "symbols": ["600000.SH", "000001.SZ"],
  "release_alias": "research",
  "release_reason": "冻结本轮策略研究输入"
}
```

API 返回 `202` 后，`data-scheduler` 发布 transactional outbox，`data-worker` 执行物化。运行成功后：

1. `/data/runs` 显示 `succeeded` 和行数。
2. `/data/quality` 显示非空、主键唯一和 OHLC 一致性证据。
3. `/data/snapshots` 显示有效日期范围、记录数和 `research` Release。
4. `GET /api/v1/data/snapshots/{snapshot_id}/preview?limit=50` 经对象 hash 校验后有界读取 Parquet。

条件查询使用 DuckDB `SnapshotQueryPort`，证券和日期过滤在 Parquet 扫描阶段下推：

```http
GET /api/v1/data/snapshots/{snapshot_id}/query?symbols=600000.SH&start=2026-07-01&end=2026-07-24&limit=200
Authorization: Bearer <access_token>
```

本地对象直接按已校验路径查询；S3 等非本地对象先受下载大小和 SHA-256 约束，再注册为 Arrow table。浏览器不得提交任意 SQL，也不得直接获得对象存储凭证。

`production` Release 使用同一命令，但必须将 `release_alias` 显式设为 `production`；当前只在 Snapshot 质量门通过时生成。调用方必须保存返回的 Snapshot ID 或 release generation，不应改为直接读取 provider SDK。

## 研究任务使用 Snapshot

Python 回测、参数扫描、向量化扫描、滚动验收和 Qlib 请求继续使用原有接口。服务端在写入 `JobRun` 前执行以下冻结：

1. 若请求显式携带 `dataset_snapshot_id`，校验它属于 `cn_a_daily_bars`、状态和质量均通过且覆盖完整研究区间。
2. 否则只解析一次最新 `cn_a_daily_bars/research` Release；同时独立解析最新 `cn_a_adj_factors/research` Release，用于系统生成的下一交易日收益标签。
3. 把两个产品的 Snapshot ID、Release ID、代次、manifest hash、证券与日期范围写入不可变任务 payload；任务重试不得切换到更新 Release。
4. Worker 通过 DuckDB 从冻结 Snapshot 读取日 K，并用相同证券和日期范围读取 `daily_bars` 兼容热投影；生成收益标签时再按研究截止知识时间读取冻结复权因子 Snapshot，并与 `adjustment_factors` 热投影按来源版本做规范化 hash 对账。任一双读不一致时任务失败，结果不得进入正式研究运行。
5. `ResearchRun.dataset_snapshot_id` 保存日 K主引用，`dataset_query_summary.adjustment_factor_dataset` 保存复权因子引用与双读证据；dataset manifest 和两个 Pipeline 血缘都能反查实际研究消费者。
6. 只有对应产品尚未建立首个 `research` Release 时才分别使用 `legacy_hot_projection`，并在研究证据中明确记录；该模式是迁移状态，不是正式 Snapshot。

运维核验时分别打开日 K 与复权因子 `/data/runs` Pipeline 血缘，确认“下游消费者与影响范围”出现同一目标研究运行；再检查研究运行查询摘要中的两个 Snapshot ID。若出现“双读不一致”，不得跳过检查，应按报错产品重建热投影或重新发布 research Snapshot 后重新提交研究任务。

## 组合风险使用 production Snapshot

`POST /api/v1/risk/snapshots` 保持原有同步契约，但在计算收益矩阵前执行数据产品门禁：

1. 默认只解析一次最新 `cn_a_daily_bars/production` Release；请求可显式携带 `dataset_snapshot_id`，但该 Snapshot 必须已发布为 `production`。
2. Snapshot 必须就绪、质量通过并覆盖风险回看查询范围；否则请求失败，不回退到 `research` Release。
3. 服务通过 DuckDB 读取 Snapshot 日 K，并按永久证券标识映射持仓；同范围热投影逐字段 hash 不一致时风险计算失败关闭。
4. `RiskSnapshot.dataset_snapshot_id`、`dataset_release_id`、`dataset_read_mode`、`dataset_query_summary` 和 `data_lineage.daily_bar_dataset` 保存实际引用、查询引擎、行数及双读 hash。
5. 尚未建立首个 `production` Release 时，为兼容迁移才允许 `legacy_hot_projection`；风险页面会明确显示“兼容热投影（迁移中）”。

运维核验应同时检查风险页面的 Snapshot 短 ID 和 `/data/runs` 血缘中的“风险快照”消费者。发现 production Snapshot 与热投影不一致时，先定位对应 Pipeline、manifest 和热投影重建来源；不得临时改读 research Release 或忽略门禁。

## 日度绩效使用 production Snapshot

`POST /api/v1/reviews/performance/rebuild` 会把账本和行情固定在同一次重建证据中：

1. 当日先冻结账户、持仓、FIFO 批次和 FX 账本快照；历史日期必须已有精确日期账本快照。
2. 行情默认只解析一次最新 `cn_a_daily_bars/production` Release；请求可显式携带 `dataset_snapshot_id`，但该 Snapshot 必须已发布为 `production` 且覆盖绩效日期。
3. 服务通过 DuckDB 读取 Snapshot 覆盖起点至绩效日的记录，按永久证券标识只选择当日/最近前收所需的两条价格；相同选择范围的热投影经 Decimal 数值规范化后 hash 不一致时失败关闭。
4. `PerformanceDaily.dataset_snapshot_id`、`dataset_release_id`、`dataset_read_mode`、`dataset_query_summary` 和 `data_lineage.dataset_reference` 保存 Release 代次、manifest hash、查询引擎、加载行数和双读 hash；这些字段同时进入绩效输入哈希。
5. 尚无首个 `production` Release 的迁移环境才使用 `legacy_hot_projection`，复盘页面会显示“兼容热投影（迁移中）”。该模式不得作为新环境的正式运行目标。

运维核验应在绩效分析页确认 Snapshot 短 ID，再在 `/data/runs` 的对应 Pipeline 血缘中确认“日度绩效”消费者。历史重建要复用当时已发布的 production Snapshot ID，不得用今天的最新 Release 静默重算旧结果。

## 再平衡与订单使用 production Snapshot

再平衡和订单预检查把下单前估值、流动性、交易日历和停复牌证据与订单版本绑定：

1. 再平衡计算默认解析最新 `cn_a_daily_bars/production` Release，也可显式指定已经发布为 production 的 `dataset_snapshot_id`。
2. DuckDB 读取截至目标日的收盘价及风险预算要求的流动性窗口；按永久证券标识选择相同窗口后，与兼容热投影做 OHLCV、成交额和 Decimal 规范化 hash 对账，不一致时不生成建议。
3. 同一次计算还解析 `cn_a_trade_calendar/production` 与 `cn_a_trading_statuses/production`，通过 DuckDB 读取目标日开闭市及截至检查时点可知的证券状态，并分别与 PostgreSQL 点时热投影做 hash 对账。
4. `RebalanceProposal` 保存日 K引用和 `market_state_dataset_refs`；转换订单草稿时，`OrderPlan` 原样继承同一组三个 Snapshot。手工订单在预检查时建立相同的市场状态绑定。
5. 尚无首个 Release 的迁移环境可以显示 `legacy_hot_projection`，但真实券商的 production 批准和提交必须拥有覆盖提交日、已就绪且质量通过的三个 production Snapshot。
6. production 批准和提交会确认冻结引用仍是当前 Release；若 Release 已换代、Parquet 与热投影漂移或引用失效，必须重新执行风控，不能沿用旧批准。
7. 最终订单的 `submission_market_snapshot` 保存三类数据产品引用和实际市场状态证据；日 K Snapshot 仍不代表盘中状态，停复牌 Snapshot 的 `checked_at` 才定义点时边界。

运维核验应分别在再平衡建议和交易计划页确认“交易 Snapshot”“交易日历”“交易状态”三个短 ID，再在对应三个 `/data/runs` 血缘中确认“再平衡建议”和“订单草稿”消费者。若批准或提交提示 Snapshot 日期过期或 Release 已更新，应先发布覆盖当日的新 production Release，再重新执行订单预检查；不得只修改订单状态或绕过门禁。

交易、估值和日终任务接入时必须先检查：

```http
GET /api/v1/data/products/cn_a_daily_bars/production-gate?required_through=2026-07-24
Authorization: Bearer <access_token>
```

只有 `allowed=true` 才能使用响应中的 `snapshot_id` 和 `release_generation`。没有 production Release、质量未通过、状态不可用或覆盖日期不足都返回明确阻断原因；不得自动回退到 research Release。

排障顺序：

- Pipeline 长期停留 `queued`：检查 `data-scheduler`、Redis 和 `wealth_quant.data.dispatch_outbox`。
- Pipeline 进入 `running` 后失败：检查 `data-worker` 日志、对象存储权限和 `error_message`。
- 返回“查询范围内没有可发布记录”：获取模式先检查 provider 权限、请求范围和 raw 对象行数；snapshot 模式先用新获取 Pipeline 或兼容同步链路补齐 `daily_bars`，再使用新的 Idempotency-Key 创建 Snapshot。
- raw 已生成但标准化失败：从血缘或运行步骤取得 RawObject ID，修复 adapter 后创建 `replay`，不要删除或覆盖原对象。
- manifest 或预览完整性失败：隔离该对象和 Snapshot，不覆盖旧文件；修复后创建新的 Pipeline 和 Snapshot。

## 官方 FX 历史与自动同步

个人中低频组合的 CNY、USD、HKD 估值默认使用 `fred_h10`：

- `USD/CNY` 读取 FRED `DEXCHUS`，单位是每 1 USD 对应的 CNY。
- `USD/HKD` 读取 FRED `DEXHKUS`，单位是每 1 USD 对应的 HKD。
- `HKD/CNY` 使用同日 `DEXCHUS ÷ DEXHKUS` 派生为一条正式直接记录；运行时估值仍只读取直接币种对或倒数，不临时做三角换算。
- 官方原值或派生输入决定 `source_hash`。重复同步会复用原记录；官方历史修订产生新的不可变版本。
- 每条记录写入 `DataLineageEvent`；间隔超过 10 天或请求截止日已陈旧超过 10 天时生成可操作的 `DataQualityIssue`。

Federal Reserve Board 的 [H.10 发布页](https://www.federalreserve.gov/releases/h10/)说明其在周一发布上一营业周的日度双边汇率；FRED 提供 [DEXCHUS](https://fred.stlouisfed.org/series/DEXCHUS) 和 [DEXHKUS](https://fred.stlouisfed.org/series/DEXHKUS) 的 CSV 分发。系统因此为 `fred_h10` 配置 10 个自然日的最大陈旧期，人工源仍为 7 天。该差异是发布节奏政策，不是静默放宽。

首次使用在“设置 → 交易接入 → FX 汇率与本位币估值”点击“同步官方历史”，默认回补两年。也可调用：

```http
POST /api/v1/market-data/fx-rates/sync
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "start": "2024-07-19",
  "end": "2026-07-19",
  "pairs": ["USD/CNY", "USD/HKD", "HKD/CNY"]
}
```

单次最多 10 年，只允许 `admin` 或 `trader`。返回完成的 `DataJob`、获取/新增/复用数量和质量问题数量；失败任务仍持久化，便于在 `/data/runs` 排查。

独立 `data-scheduler` 默认每周二 08:30（Asia/Shanghai）投递增量同步，`data-worker` 回看 45 天，以吸收上一周发布和后续修订。两者是正式环境默认运行的核心服务，不依赖可选的研究执行 profile。通过 `FX_AUTO_SYNC_ENABLED=false` 关闭，通过 `FX_AUTO_SYNC_LOOKBACK_DAYS` 调整 14–365 天的回看窗口。自动任务只维护行情事实，不下单、不创建账户，也不绕过质量门禁。

## A 股证券生命周期

TuShare [`stock_basic`](https://tushare.pro/document/1?doc_id=25) 是当前正式主源。每次完整同步分别读取 `L`（上市）、`D`（退市）、`P`（暂停上市）和 `G`（过会）四类证券，并保存 `list_date` 与 `delist_date`：

- `Instrument.id` 是永久证券身份；退市不会新建证券，也不会删除历史行情、持仓或公司行动。
- 退市日写入 `Instrument.delisted_on`，来源 ticker 的 `valid_to` 同步关闭到退市日；历史查询在退市日仍可解析，之后不再把该 ticker 视为有效代码。
- 同一 `ts_code` 在一次完整抓取中出现互相冲突的状态会整批失败，不按请求顺序覆盖。
- `D` 缺少退市日期、非退市状态携带退市日期、退市早于上市或未知状态均失败关闭。
- 已退市证券不能由普通主数据同步恢复上市；若上游纠错或重新上市，必须走受审的生命周期修订流程。
- AKShare 当前只提供在市代码名称，不能覆盖 TuShare 的退市事实。

`data-scheduler` 默认在工作日 06:30（Asia/Shanghai）投递完整主数据更新，`data-worker` 执行四类状态抓取。通过 `INSTRUMENT_MASTER_AUTO_SYNC_ENABLED=false` 关闭。自动任务要求先完成 A 股启动引导并注册 TuShare 数据源；失败会保留 `DataJob` 及错误信息供 `/data/runs` 排查。

主数据退市只负责交易资格和永久身份边界，不代表账户已经完成清算。系统不会根据最后收盘价猜测退市现金、自动卖出或删除持仓；账户终止结算必须来自交易所正式条款或券商实际结算记录，并继续经过公司行动 entitlement、账本守恒和对账安全门。

## A 股停复牌状态

TuShare [`suspend_d`](https://tushare.pro/document/2?doc_id=214) 是当前正式主源。系统按 `effective_at`、`known_at`、`ingested_at` 保存 point-in-time 状态：

- 全天 `S` 生成当日零点起的 `suspended`，全天 `R` 生成 `resumed`。
- 日内时间段生成起点 `suspended` 和终点 `resumed`。
- 未进入成功返回清单的有效证券生成显式 `trading`，但只有日历覆盖完整且请求成功时才能作此判断。
- 上游修订不会覆盖旧事实；相同生效时刻追加较晚的 `known_at` 校正版。
- 日历缺失、未知证券、无效时段或上游失败会保留失败任务并创建 `TRADING_STATUS_SYNC_FAILED` 质量问题。

可在“数据 → 数据项管理 → A 股停复牌状态”按日期立即同步。单次最多 31 个自然日；A 股启动引导只回看结束日前最多 7 天，避免无边界扩张。

正式产品路径为 `/data/products/cn_a_trading_statuses`；它把 `suspend_d` 原始响应先保存为 `DataRawObject`，再为每个有效证券生成完整日基线，写入兼容点时热投影和 canonical Parquet，通过质量门后发布 Snapshot。`/data/items` 的旧任务入口和自动调度仍保留兼容写入，尚未改为创建统一 Pipeline。

`data-scheduler` 在工作日 08:45、09:20 和 12:50（Asia/Shanghai）投递更新，`data-worker` 默认回看 7 天吸收修订。通过 `TRADING_STATUS_AUTO_SYNC_ENABLED=false` 关闭，通过 `TRADING_STATUS_AUTO_SYNC_LOOKBACK_DAYS` 调整 1–31 天窗口。production 的 paper/实盘订单要求最新状态的当地日期等于提交交易日；前一交易日状态视为 `stale` 并失败关闭。

仅选择 TuShare 主源不会把数据项标记为可用：未配置 Token 时显示阻断；主源健康但尚无成功任务时显示“等待首次同步”；只有成功记录仍在 4 小时 SLA 内且没有阻断质量问题时才显示可用。

## A 股启动引导

查看状态：

```http
GET /api/v1/data/bootstrap/ashare
Authorization: Bearer <access_token>
```

推荐空库启动顺序：

```text
provider_check
  -> cn_a_instruments
  -> cn_a_trade_calendar
  -> cn_a_trading_statuses
  -> cn_a_daily_bars
  -> cn_a_adj_factors
  -> cn_a_corporate_actions
  -> cn_a_finance_basic
```

一键启动：

```http
POST /api/v1/data/bootstrap/ashare/run
Authorization: Bearer <access_token>
```

请求示例：

```json
{
  "symbols": ["600000.SH", "000001.SZ"],
  "start": "2026-05-14",
  "end": "2026-05-16"
}
```

验收重点：

- token 未配置时不尝试真实同步。
- 每一步都写入 `data_jobs`。
- 成功同步的数据写入对应业务表或 `data_item_records`。
- 同步产生的来源证据写入 `data_lineage_events`。

## 手动执行数据任务

创建排队任务：

```http
POST /api/v1/data/jobs/run
Authorization: Bearer <access_token>
```

请求示例：

```json
{
  "job_code": "manual_cn_daily_bar_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_daily_bars",
  "market": "CN_A",
  "symbols": ["600000.SH"],
  "job_type": "manual_sync",
  "execute_now": false,
  "params": {
    "start": "2026-05-14",
    "end": "2026-05-14"
  }
}
```

立即执行支持：

- `provider_code=tushare`
- `provider_code=akshare`
- `cn_a_instruments`
- `cn_a_trade_calendar`
- `cn_a_daily_bars`
- `cn_a_adj_factors`
- `cn_a_finance_basic`

日期格式必须为 `YYYY-MM-DD`。日 K、交易日历和复权因子通常需要 `params.start` 和 `params.end`；基础财务通常需要 `symbols`。基础财务同步后应在数据项工作台核对 `known_at` 为真实公告日而非报告期；缺少公告日的记录不能获得伪造的历史可见性。

## CLI 验证

A 股日 K fixture 同步：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_datahub_daily_bars.db uv run alembic upgrade head
uv run python -m app.cli.datahub_daily_bars \
  --fixture-file tests/fixtures/datahub/tushare/daily.json \
  --symbols 600000.SH \
  --start 2026-05-14 \
  --end 2026-05-14 \
  --database-url sqlite:////private/tmp/wealth_quant_datahub_daily_bars.db
```

TuShare-backed 日 K 同步：

```bash
cd apps/api
TUSHARE_TOKEN=<your-token> uv run python -m app.cli.datahub_daily_bars \
  --provider-code tushare \
  --job-code manual_cn_a_daily_bars \
  --symbols 600000.SH,000001.SZ \
  --start 2026-05-14 \
  --end 2026-05-16
```

预期输出包含抓取、插入、更新和质量问题计数。

## 原始抓取和通用数据项

股票投研原始抓取链路：

```text
DataItemSpec
  -> ProviderApiSpec
  -> raw fetcher
  -> data_raw_snapshots
  -> adapter normalize
  -> data_item_records
  -> data_lineage_events
```

适用场景：

- 新数据项还不值得建立专表。
- 数据源原始接口需要先审计和验证。
- 多 provider 字段差异需要先通过 adapter 归一化。

查询通用数据项记录：

```http
GET /api/v1/data/items/{data_item_code}/records?provider_code=tushare&limit=50
Authorization: Bearer <access_token>
```

可通过重复 `key=field=value` 参数按通用 key 过滤。

### 申万行业与 ETF 指数代理穿透

行业门禁使用申万体系或目标含 A 股 ETF 时，按目标日之前完成以下原始抓取：

1. `cn_sw_industry_membership`：TuShare `index_member`，保存证券、申万一至三级代码/名称和纳入/移出日期。
2. `cn_etf_tracking_index`：TuShare `fund_basic`，只保留明确提供 `index_code` 的 ETF；只有自由文本 `benchmark` 的行会被 adapter 拒绝。
3. `cn_index_weights`：按上一步稳定指数代码同步 TuShare `index_weight`。

目标保存按 `effective_at <= as_of` 且 `known_at <= as_of` 选择数据。ETF 指数权重日期距目标日不得超过 45 天，成分证券正式一级行业的权重覆盖必须达到 99.5%；否则目标创建返回可操作错误。该链路是跟踪指数代理暴露，不能用于声称基金当日真实持仓。若后续接入上交所/深交所每日 PCF 或基金披露持仓，必须以新的模型版本和独立口径保存，不能覆盖本模型的历史解释。

### GICS 正式授权文件

GICS 不走通用 raw fetch 或排队抓取。收到供应商交付后：

1. 在 `/data/sources/sp_global_gics` 保存 `license_reference` 和交付渠道，执行测试；
   `OK` 只表示本地受控导入器已就绪，不表示供应商网络连通。
2. 在同一页面选择 GICS Direct 或 History，填写交付说明中的 `scheme_version`、数据包
   `as_of` 和系统实际收到文件的带时区时间。
3. 上传 UTF-8 CSV，确认授权声明后执行“校验并导入”。
4. 检查批次状态、解析证券数、写入数和文件哈希。`rejected` 表示整批未写分类，应按
   finding 修复永久标识、日期或文件后重新导入。
5. 首批或新版本上线后，在风险预算选择 GICS 的测试组合中核对分类覆盖、目标冻结的
   record ID 和历史决策截止时间。

不要把原始授权文件放入仓库、日志或公共对象存储。数据库只保留批次摘要与标准化分类；供应商
交付单和本系统文件哈希的对应关系应在组织允许的外部合规记录中留存。字段、幂等和 PIT 细节见
[GICS 授权分类导入](../reference/gics-classification-import.md)。

### ETF 正式持仓与 PCF

在“数据中心 → 数据源 → ETF 正式披露”启用本地受控导入器后，可导入发行人每日组合、
基金定期报告或交易所/基金管理人 PCF。系统冻结原始 HTTPS 地址、公告或文件 ID、实际
公开时间和文件 SHA-256，并把实际组合与申赎对价分开保存。ETF 发行人每日组合、
定期报告和 PCF 的 CSV 契约、优先级与 99.5% 门禁见
[ETF 正式持仓与 PCF 导入](../reference/etf-holdings-import.md)。

### 研究公告 PDF 独立归档

公告同步只保存 DataHub 原始记录和轻量研究投影，不在同步事务中访问外部文件。需要保留 PDF 时，由运维人员先核对目标站点授权、稳定 URL 与出口策略，再在 Data Worker/Scheduler 配置：

```dotenv
DOCUMENT_ARCHIVE_ENABLED=true
DOCUMENT_ARCHIVE_ALLOWED_HOSTS=notice.example.cn,disclosure.example.com
DOCUMENT_ARCHIVE_MAX_BYTES=16777216
DOCUMENT_ARCHIVE_TIMEOUT_SECONDS=10
DOCUMENT_ARCHIVE_MAX_ATTEMPTS=3
DOCUMENT_ARCHIVE_RETRY_MINUTES=30
DOCUMENT_EXTRACTION_TIMEOUT_SECONDS=20
DOCUMENT_EXTRACTION_MAX_PAGES=300
DOCUMENT_EXTRACTION_MAX_CHARS=1000000
DOCUMENT_EXTRACTION_MAX_ATTEMPTS=2
```

白名单只接受逗号分隔的小写精确主机名，不接受通配符、端口或完整 URL。任务每 5 分钟扫描 `cn_stock_announcements` 当前 evidence version；仅处理白名单内的标准 HTTPS `.pdf`，每次请求和重定向都会重新校验主机及 DNS 公网地址，并同时检查响应大小、`application/pdf` 和 `%PDF-` 文件头。成功对象沿用 `ARTIFACT_STORAGE_*` 配置，数据库保存 SHA-256、大小、抓取时间和对象引用；对象 key 不返回前端。

排障时先在 DataHub 任务列表查找 `job_type=document_archive`，再按 `source_document_archives.status` 查看 `queued / running / completed / failed`、尝试次数和截断错误。失败会在配置间隔后重试，达到上限后停止；修正网络、白名单或上游响应后，应通过受控运维流程创建新的 evidence version 或重置任务，不得把失败记录直接改成成功。对象写入使用 evidence ID 与内容哈希组成的确定性 key，数据库提交失败后的安全重试不会制造不同文件名。

归档成功后，同一 Data Worker 会为当前 `parser_code / parser_version` 创建 `job_type=document_text_extraction`，读取时再次核对对象 SHA-256，并在无数据库、对象存储、JWT、provider 或券商凭证的受限子进程中运行 `pypdf`。结果按解析器版本保存正文哈希、页数、字符数、截断和 OCR 需求；失败沿用归档重试间隔，任务历史保留最后错误。解析器版本升级会产生新记录，不能原地重写旧证据。排障时同时检查 `source_document_extractions` 与对应 `DataJob`。

启用前必须确认对象 bucket、数据库正文的访问控制和保留期符合原站点许可。当前能力只提取 PDF 内嵌文本层；纯扫描件只标记 `requires_ocr`，不自动 OCR，不绕过登录或反爬限制，也不提供内部下载 API。新闻 `q` 查询最多扫描过滤后的 500 条候选，适合基础证据定位，不承担大规模全文索引。

## 验收标准

- provider、job、质量、原始抓取、adapter 和 lineage 的受影响测试通过。
- 写入结果能通过 job、snapshot/record 和 lineage 追溯。
- token 缺失、数据源失败和质量异常不会静默变成成功。
- 数据项、数据源和运行记录的前端流程通过测试与必要的 Chrome 验证。

具体测试集合统一维护在[测试指南](../development/testing.md)，发布前检查见[发布验收](release-validation.md)。

## 排障

- `provider_code` 未注册：先打开 `/data/sources` 保存配置或执行 provider health check。
- TuShare token 缺失：检查后端环境变量或 provider config；前端只显示是否配置，不显示明文。
- 立即执行返回不支持：确认 `provider_code` 和 `dataset` 是否在当前支持列表。
- SQLite 临时库缺表：确认 Alembic 和 CLI/API 使用同一个 `DATABASE_URL`。
- AKShare 真实调用失败：确认运行环境已安装 `akshare`，并先用小样本验证。
- 质量问题未消失：先查看 `data_quality_issues` 是否仍有 `OPEN` 状态，必要时在数据项详情中标记处理并重新同步。
