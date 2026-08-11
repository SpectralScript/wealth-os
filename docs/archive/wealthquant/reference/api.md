# API 参考

类型：契约参考
状态：维护中
最后核验：2026-08-01
权威范围：HTTP 路由、认证、主要请求响应语义和跨领域约束

API 使用 FastAPI 和 Pydantic 声明契约。公开业务路由统一使用 `/api/v1` 前缀，健康检查保留根路径和无版本路径供基础设施使用。

注意：`/api/v1` 是 API 版本号，覆盖 V0 基础框架接口和 V1 已落地接口；它不等同于产品开发计划里的 V1。

## 通用错误响应

主 API、券商连接服务和沙箱网关的 HTTP 失败统一返回 `error` 对象，并在响应头返回
`X-Request-ID`。前端和其他新调用方应以 `error` 为准；`detail` 暂时保留原字符串、
校验问题列表或同一结构化详情，供迁移中的旧调用方兼容。

```json
{
  "error": {
    "code": "source_unavailable",
    "title": "外部数据读取失败",
    "message": "AKShare 原始接口请求失败。",
    "category": "upstream",
    "suggestion": "请检查数据源配置、连接健康和上游服务状态后重试。",
    "retryable": true,
    "diagnostics": {
      "connector_code": "akshare",
      "original_error_type": "TimeoutError"
    },
    "request_id": "web-或服务端生成的请求标识"
  },
  "detail": "兼容字段"
}
```

- `code` 是稳定的机器可读错误码；页面不得另行维护同一错误码的原因和建议文案。
- `title`、`message` 和 `suggestion` 可直接用于统一错误组件；`category` 用于归类展示和统计。
- `retryable` 决定是否提供直接重试；权限、输入或结构不兼容等错误应先处理原因。
- `diagnostics` 只包含经过脱敏的排障上下文，不得包含 Token、密码、Cookie、Authorization
  或其他凭证。未处理异常只返回通用描述，原始堆栈仅写入带请求 ID 的服务日志。
- 调用方应同时记录响应头或 `error.request_id`，用于跨前端、API 和连接服务关联排障。

## 当前端点总览

```text
GET /
GET /health
GET /api/v1/health

POST   /api/v1/auth/register
POST   /api/v1/auth/login
POST   /api/v1/auth/refresh
POST   /api/v1/auth/logout
GET    /api/v1/auth/me
GET    /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{session_id}

GET /api/v1/dashboard/overview
GET /api/v1/research/overview

GET  /api/v1/markets
GET  /api/v1/markets/{market_code}
GET  /api/v1/markets/{market_code}/calendar
GET  /api/v1/markets/{market_code}/sessions
GET  /api/v1/markets/{market_code}/rules
GET  /api/v1/instruments
GET  /api/v1/instruments/{market_code}/{symbol}
GET  /api/v1/instruments/{market_code}/{symbol}/profile
GET  /api/v1/instruments/{market_code}/{symbol}/identifiers
GET  /api/v1/instruments/{market_code}/{symbol}/corporate-actions
POST /api/v1/dev/seed-market-reference

GET /api/v1/market-data/daily-bars
GET /api/v1/market-data/adjusted-bars
GET /api/v1/market-data/adjustment-factors
GET /api/v1/market-data/ingestion-jobs
GET /api/v1/market-data/quality-results

GET  /api/v1/data/provider-catalog
GET  /api/v1/data/overview
GET  /api/v1/data/dimensions
PUT  /api/v1/data/dimensions/{dimension_code}/source-selections
GET  /api/v1/data/providers
PUT  /api/v1/data/providers/{code}/config
POST /api/v1/data/providers/health-checks
POST /api/v1/data/providers/{code}/health-check
GET  /api/v1/data/jobs
GET  /api/v1/data/jobs/workbench
POST /api/v1/data/jobs/run
GET  /api/v1/data/bootstrap/ashare
POST /api/v1/data/bootstrap/ashare/run
GET  /api/v1/data/quality/issues
POST /api/v1/data/quality/issues/{issue_id}/resolve
GET  /api/v1/data/items/{data_item_code}/records
GET  /api/v1/data/lineage
GET  /api/v1/data/gics/imports
POST /api/v1/data/gics/imports
GET  /api/v1/data/etf-holdings/snapshots
POST /api/v1/data/etf-holdings/snapshots

GET  /api/v1/portfolios/{portfolio_id}/corporate-actions/entitlements
POST /api/v1/portfolios/{portfolio_id}/corporate-actions/process

GET    /api/v1/watchlists
POST   /api/v1/watchlists
POST   /api/v1/watchlists/{watchlist_id}/items
PATCH  /api/v1/watchlists/{watchlist_id}/items/{item_id}
DELETE /api/v1/watchlists/{watchlist_id}/items/{item_id}

GET /api/v1/news/articles
GET /api/v1/news/articles/{article_id}

GET /api/v1/strategies
POST /api/v1/strategies/python
GET /api/v1/strategies/{strategy_id}/versions
GET /api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/health-checks
POST /api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/health-check
POST /api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/lifecycle
GET /api/v1/signals
GET /api/v1/strategy-runs

POST /api/v1/backtests
POST /api/v1/backtests/python/runs
POST /api/v1/backtests/python/parameter-scans
POST /api/v1/backtests/python/strategy-validations
GET  /api/v1/backtests
GET  /api/v1/backtests/{backtest_id}
GET  /api/v1/backtests/{backtest_id}/equity
GET  /api/v1/backtests/{backtest_id}/trades
GET  /api/v1/backtests/{backtest_id}/report

GET  /api/v1/jobs
GET  /api/v1/jobs/{job_id}
POST /api/v1/jobs/{job_id}/cancel
GET   /api/v1/research/runs
GET   /api/v1/research/runs/{research_run_id}
PATCH /api/v1/research/runs/{research_run_id}/review
POST  /api/v1/research/runs/{research_run_id}/factor-model-release
GET   /api/v1/research/factor-models
GET   /api/v1/research/runs/{research_run_id}/artifacts
GET   /api/v1/research/artifacts/{artifact_id}/content

GET  /api/v1/portfolios
POST /api/v1/portfolios
GET /api/v1/portfolios/{portfolio_id}/summary
GET /api/v1/portfolios/{portfolio_id}/positions
GET /api/v1/portfolios/{portfolio_id}/position-lots

POST /api/v1/risk/checks
GET  /api/v1/risk/checks
POST /api/v1/risk/snapshots
GET  /api/v1/risk/snapshots

GET  /api/v1/orders/plans
GET  /api/v1/orders
GET  /api/v1/orders/trades
POST /api/v1/orders/plans
POST /api/v1/orders/plans/{plan_id}/risk-check
POST /api/v1/orders/plans/{plan_id}/approve
POST /api/v1/orders/plans/{plan_id}/reject
POST /api/v1/orders/{order_id}/simulate-fill

GET /api/v1/trading/overview

GET  /api/v1/brokers/status
GET  /api/v1/brokers/connections/{connection_id}/credentials
POST /api/v1/brokers/connections/{connection_id}/credentials
POST /api/v1/brokers/connections/{connection_id}/credentials/rewrap
DELETE /api/v1/brokers/connections/{connection_id}/credentials/{credential_id}
GET  /api/v1/brokers/safety-switches
POST /api/v1/brokers/safety-switches

GET  /api/v1/broker-statement-imports/template
POST /api/v1/broker-statement-imports
POST /api/v1/broker-statement-imports/ibkr-flex-corporate-actions
POST /api/v1/broker-statement-imports/futu-opend-cash-flow/preview
POST /api/v1/broker-statement-imports/futu-opend-cash-dividends
GET  /api/v1/broker-statement-imports
GET  /api/v1/broker-statement-imports/{statement_import_id}
POST /api/v1/broker-statement-imports/{statement_import_id}/apply
POST /api/v1/broker-statement-imports/{statement_import_id}/reject

GET  /api/v1/reviews/overview
GET  /api/v1/reviews/daily
POST /api/v1/reviews/daily
GET  /api/v1/reviews/trades
POST /api/v1/reviews/trades
GET  /api/v1/reviews/mistakes
POST /api/v1/reviews/mistakes
GET  /api/v1/reviews/performance
GET  /api/v1/reviews/monthly
POST /api/v1/reviews/monthly

GET /api/v1/settings/overview
GET /api/v1/system/status
```

其中带 `ibkr-flex` 或 `futu-opend` 的端点是遗留离线文件导入接口，仅用于历史
事实迁移；它们不提供实时连接、账户同步、订单提交或真实交易支持。真实交易供应商
白名单仅包含 QMT（miniQMT）和 PTrade。

## 通用约定

- 业务 API 默认要求 `Authorization: Bearer <access_token>`，除健康检查、注册、登录和刷新外。
- 响应和请求字段保持英文契约，面向用户的错误消息使用中文。
- 列表端点通常支持 `limit` 和 `offset`。
- 认证、风控、订单和券商安全动作写审计日志。
- 交易相关输入使用受限枚举，不接受随意字符串。

## 今日总览投影

`GET /api/v1/dashboard/overview` 是今日决策入口的权威只读模型。它在同一 `as_of` 下返回：

- 裁剪后的数据、研究、交易、复盘、设置摘要。
- 六阶段工作流的 `completed / action / waiting / blocked`、当前步骤、状态证据和恢复动作。
- 已排序的优先处理队列、整体结论和局部 `findings`。

该端点不创建新的业务事实；交易、数据、研究和复盘的写操作仍通过各自能力域 API 完成。Web 不得重新推导跨域阻断、任务终态或交易准入。

## 研究中心投影

`GET /api/v1/research/overview` 是研究中心首屏的认证只读模型。可选查询参数 `highlighted_signal_id` 用于把深链目标信号补入首屏信号窗口；目标信号仍受当前用户私有策略与系统内置策略的可见性约束。

响应在同一 `as_of` 下返回：

- 市场、最多 8 个候选标的及其 `total / limit / offset / has_next` 分页信息。
- 当前用户观察清单、最多 8 条新闻事件和当前可见策略。
- 最多 8 条活跃信号；若合法的深链目标不在窗口内，则去重后置于窗口首位。
- 最多 5 条策略运行和 5 条回测摘要，以及局部 `findings`。

该端点只装配首屏，不替代资源 API。市场日历、交易规则、交易时段、标的画像、标的关联新闻和信号在用户选中上下文后按需读取；策略保存、回测运行、复核和晋级仍使用原写命令。

## 研究数据证据

`GET /api/v1/research/data-context` 是认证只读模型，仅在进入研究“数据证据”工作区时按需调用。查询参数：

- `symbol`：可选证券代码；提供后只返回该标的的资金流证据，不提供时只返回市场级资金流证据。
- `as_of`：可选 ISO 8601 决策时点，默认当前中国时区时间；只读取 `known_at <= as_of` 的版本。

响应固定最多返回 12 个宏观序列和 8 个资金流序列。宏观按 `provider_code + indicator_code` 分组，资金流按 `provider_code + flow_scope + instrument_code` 分组；每组先选择最新业务期间，再在该期间内选择最新 `known_at / ingested_at` 修订。每条证据包含 DataHub record ID、data item、provider、业务对象、期间、有界原始标量 `values`、原始字段数、截断标识、`effective_at / known_at / ingested_at`、来源哈希和同 key 可见版本数。单条最多返回 20 个标量字段，字符串最多 1,000 字符；嵌套值不进入研究 read model。

接口同时返回相关 data item 的开放质量问题总数和结构化前的 `findings`。不同 provider 的原始字段可能尚未统一，服务不会自动合并、排名、换算或生成交易信号；调用方必须保留 provider 口径并先处理质量问题。为避免研究首屏载荷膨胀，该能力不并入 `/research/overview`。

## 健康检查

`/health` 和 `/api/v1/health` 返回相同结构，供 Docker、CI、部署脚本和监控使用。

响应包含 `api`、`database`、`cache` 与 `object_storage` 组件：

- 全部可用时返回 HTTP 200 和整体状态 `OK`。
- Redis 或制品存储不可用时返回 HTTP 200 和整体状态 `DEGRADED`；普通查询仍可服务，但异步研究或制品读取可能不可用。
- PostgreSQL 不可用时返回 HTTP 503 和整体状态 `FAILED`，供 readiness、Docker 与发布流程阻断流量。

通用异常只返回异常类型，不在公开响应中暴露数据库或 Redis 连接详情。S3 探针使用 bucket 元数据检查，不写入测试对象。

## 认证

注册和登录返回 access token、refresh token 和当前用户。Refresh 会轮换 refresh token。Logout 和 session 删除会撤销 refresh session。前端设备会话页面位于 `/settings/sessions`。

## 市场和证券

市场主数据端点只读，开发环境额外提供 seed：

- calendar 支持 `start`、`end` 和 `month=YYYY-MM`。
- rules 支持 `trade_date`、`rule_code` 和 `exchange`。
- instruments 支持 `market`、`q`、`limit`、`offset` 和 `sort`。
- 单证券与 profile 支持 `as_of` 和 `known_at_lte`，可用历史 ticker 定位同一永久 instrument_id；不提供 `as_of` 时，已过期 ticker 不会冒充当前代码。
- identifiers 返回 ticker/provider symbol/全球标识的有效期、已知时间、入库时间和来源。
- corporate-actions 支持 `known_at_lte`、`ex_date_from`、`ex_date_to`，同一来源事件只返回指定时点最新修订。
- profile 返回证券画像、最近日 K、DataHub freshness、代码历史和公司行动；新闻与信号仍由各自端点按当前兼容 symbol 查询。

`POST /api/v1/dev/seed-market-reference` 在 `APP_ENV=production` 时返回 404。

## 行情数据

- `GET /api/v1/market-data/daily-bars` 要求 `market` 和 `symbol`，可选 `start`、`end`、`limit`。
- 日 K 响应包含解析后的 `instrument_id`；无法由历史 ticker 有效期可靠定位的兼容数据返回 `null`，不会猜测绑定。
- `GET /api/v1/market-data/adjustment-factors` 要求 `market` 和 `symbol`，可选 `start`、`end`、`provider_code`、`known_at_lte` 与 `limit`；按 provider 和交易日折叠为截止时点最新 `source_hash` 版本。
- `GET /api/v1/market-data/adjusted-bars` 要求 `market`、`symbol`，可选 `mode=raw|qfq|hfq`、日期、provider、知识截止、`factor_snapshot_id`、`factor_release_alias=research|production` 和 limit。`raw` 原样返回且不绑定复权数据；`qfq` 使用返回区间末日因子锚定；`hfq` 使用累计因子。存在对应 Release 时，服务读取具体 `cn_a_adj_factors` Snapshot 并与热投影双读，响应返回原始/转换后 OHLC、因子 record/provider/known_at、Snapshot/Release、读取模式、双读状态、锚点和政策版本；尚无 Release 时显式返回 `legacy_hot_projection`。复权模式缺任一交易日因子、Snapshot 覆盖不足或双读漂移均返回 409。
- `GET /api/v1/market-data/ingestion-jobs` 支持 `status`、`limit`。
- `GET /api/v1/market-data/quality-results` 支持 `severity`、`check_code`、`limit`。

当前日 K 使用 PostgreSQL fallback 保存。ClickHouse 是后续分析存储扩展，不改变 API 契约。

## DataHub

DataHub 端点需要认证，属于 V1 优化计划已落地能力，用于数据项、数据源、数据任务、质量问题、原始抓取和血缘管理。

核心端点：

- `GET /api/v1/data/provider-catalog` 返回内置数据源候选、配置字段和同步数据目录。
- `GET /api/v1/data/overview` 返回数据中心快照。
- `GET /api/v1/data/dimensions` 返回数据项目录，支持关键词、分类、状态、重要级别、质量状态和问题类型筛选。
- `PUT /api/v1/data/dimensions/{dimension_code}/source-selections` 保存数据项主数据源选择。
- `GET /api/v1/data/providers` 返回数据源注册信息和最近健康状态。
- `PUT /api/v1/data/providers/{code}/config` 保存数据源启用状态和配置字段，并执行健康检查。
- `POST /api/v1/data/providers/health-checks` 批量注册缺失 provider 并执行健康检查。
- `POST /api/v1/data/providers/{code}/health-check` 对单个数据源执行健康检查。
- `GET /api/v1/data/jobs` 返回任务列表。
- `GET /api/v1/data/jobs/workbench` 返回可分页任务、过滤后总数和运行摘要。
- `POST /api/v1/data/jobs/run` 创建数据任务；`execute_now=true` 时可同步执行当前支持的 A 股数据集。
- `GET /api/v1/data/etf-holdings/snapshots` 返回 ETF 正式组合、定期报告与 PCF 导入摘要、质量覆盖和穿透准入结论，不返回原始文件。
- `POST /api/v1/data/etf-holdings/snapshots` 受控导入正式披露 CSV；仅管理员或交易员可执行，实际组合和 PCF 按不同语义保存。
- `GET /api/v1/data/bootstrap/ashare` 返回 A 股启动引导状态。
- `POST /api/v1/data/bootstrap/ashare/run` 一键执行 A 股启动引导。
- `GET /api/v1/data/quality/issues` 返回质量问题。
- `POST /api/v1/data/quality/issues/{issue_id}/resolve` 将质量问题标记为已处理。
- `GET /api/v1/data/items/{data_item_code}/records` 查询通用数据项不可变来源版本，可用 `provider_code` 过滤；默认按 `known_at`、`ingested_at` 倒序返回。
- `GET /api/v1/data/lineage` 返回数据血缘事件。

通用数据项记录除 `record_key`、`key_hash`、`values`、`lineage` 和 `source_hash` 外，还返回：

- `effective_at`：该事实对业务生效的时间；
- `known_at`：市场或系统在历史上能够知道该事实的时间；
- `ingested_at`：当前系统实际接收该版本的时间；
- `observed_at`：兼容字段，不应作为新的 point-in-time 查询依据。

相同 `data_item_code + provider_code + key_hash` 可以返回多个 `source_hash` 版本。客户端如需复现历史决策，必须同时按 `effective_at` 与 `known_at` 过滤，再从剩余版本中选取当时最新修订；不能直接拿列表第一条回填整个历史区间。

创建数据任务示例：

```json
{
  "job_code": "manual_cn_daily_bar_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_daily_bars",
  "market": "CN_A",
  "symbols": ["600000.SH"],
  "job_type": "manual_sync",
  "execute_now": true,
  "params": {
    "start": "2026-05-14",
    "end": "2026-05-14"
  }
}
```

立即执行路径支持：

- `cn_a_instruments`
- `cn_a_trade_calendar`
- `cn_a_daily_bars`
- `cn_a_adj_factors`
- `cn_a_corporate_actions`（当前仅 TuShare Pro）
- `cn_a_finance_basic`

当前立即执行支持 `provider_code=tushare` 和 `provider_code=akshare`。不支持立即执行的数据集会创建排队任务，后续由 CLI、worker 或专项执行器消费。

`cn_a_instruments` 使用 TuShare 时会分别读取 `L/D/P/G` 四类 `stock_basic` 记录，并校验 `delist_date`。退市会关闭来源 ticker 的有效期但保留永久 `instrument_id`；接口不会推断或执行账户现金清算。

数据平台运行步骤见[数据平台运行手册](../../../operations/data-platform.md)。

### GICS 授权分类

`GET /api/v1/data/gics/imports` 返回最近 GICS Direct / History 导入的批次摘要、文件
SHA-256 和质量发现，不返回原始 CSV。`POST /api/v1/data/gics/imports` 只允许 `admin`
或 `trader`，要求已启用 `sp_global_gics` provider、请求 `source_reference` 与 provider
配置一致，并显式提交 `license_attested=true`。

服务把通过校验的 8 位代码展开为四级 `InstrumentClassification`，以
`delivery_at` 作为 `known_at`，以文件中的有效期作为 `valid_from/valid_to`。标识解析、
代码、层级名称、日期或区间任一异常时返回 `status=rejected`，整批不写分类；相同
`source_package + scheme_version + file_hash` 幂等返回原批次。完整字段与运行约束见
[GICS 授权分类导入](../../../reference/gics-classification-import.md)。

## 自选股

自选股按当前用户隔离。编辑条目只允许更新备注、优先级、目标价和止损价；`market` 和 `symbol` 不通过 PATCH 修改。

## 新闻公告

`GET /api/v1/news/articles` 支持 `market`、`symbol`、`event_type`、`importance_min`、`limit`、`offset` 和可选 `q`。不带 `q` 时按 `published_at` 倒序在数据库分页；带 `q` 时先应用其它条件并最多读取 500 条候选，再对标题、摘要和当前 PDF 正文提取版本执行大小写无关包含匹配，最后应用 `offset / limit`。`q` 长度为 2–100；这是个人部署的有界证据检索，不保证命中候选窗口外记录，也不是搜索引擎或语义检索。

TuShare/AKShare 的 `cn_stock_announcements` 与 `cn_stock_news` 原始同步完成后，会在同一任务事务中把已保存的 `DataItemRecord` 幂等投影为 `SourceDocument`、`NewsArticle` 和证券关联。研究投影不成为新的原始事实所有者；其证据字段始终回指 DataHub：

- `evidence_record_id`：不可变 `DataItemRecord.id`。
- `evidence_data_item_code`：来源 data item code。
- `evidence_known_at` / `evidence_ingested_at`：来源对外可知时间和系统入库时间。
- `content_excerpt`：provider 返回正文的规范化摘要，最多 1,000 字符。
- `document_url`：仅接受 provider 返回的 HTTPS 原文地址；缺失或非 HTTPS 时为 `null`。
- `archive_status`：当前证据版本的独立归档状态，取值为 `queued / running / completed / failed`；未建立归档时为 `null`。
- `archive_sha256`、`archive_media_type`、`archive_size_bytes`、`archive_fetched_at`：仅在归档成功后返回对象完整性与抓取时间证据；对象 key 和存储凭证不进入客户端响应。
- `extraction_status`：当前归档对应当前解析器版本的状态，取值为 `queued / running / completed / failed`；未建立提取任务时为 `null`。
- `extraction_excerpt`：已提取正文的前 1,000 字符；没有文本层或尚未成功时为 `null`。
- `extraction_page_count`、`extraction_char_count`、`extraction_text_sha256`：成功版本的页数、字符数和规范化正文 SHA-256。
- `extraction_requires_ocr`、`extraction_truncated`：分别表示 PDF 没有可用文本层，以及正文达到配置上限后被截断。
- `extraction_parser`：当前解析器的稳定 `code:version` 标识，用于解释和重放提取结果。

旧 CSV 导入的研究文档继续返回相同主体字段，以上证据字段为 `null`。同一来源记录重复同步时，系统优先按 provider 外部 ID 匹配，再按规范 URL 或内容哈希匹配并更新现有投影，不重复创建研究事件。原文归档按不可变 `evidence_record_id` 建立独立版本，不因研究投影更新覆盖旧文件；当前只归档通过安全校验的 PDF，并仅提取其内嵌文本层，不执行 OCR、HTML 解析，也不提供未经授权的内部下载入口。

## 策略和信号

策略端点提供策略、版本、信号和运行记录查询。`GET /api/v1/signals` 支持 `market`、`symbol`、`status`、`direction`、`strategy_code`、`limit` 和 `offset`。

实验性 Python 策略接口：

- `POST /api/v1/strategies/python` 保存策略 code、name、version、source_code、parameters 和依赖 `data_items`。
- Python 策略 code 按用户空间唯一；同一 code/version 只有源码、参数和数据依赖完全相同时才幂等返回，内容不同返回 409，调用方必须显式创建新版本。
- 策略版本响应增加 `language`、`source_code`、`runtime`、`data_items`、晋级字段，以及 `lifecycle_status`、`lifecycle_version`、`lifecycle_reason`、`health_status`、`health_policy_version`、`health_findings` 和检查/更新时间。
- `POST /api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/health-check` 重新核验当前用户 Python 版本的生命周期、活动晋级、验证时效和数据依赖。
- `GET /api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/health-checks` 按时间倒序返回不可变检查记录。每条记录包含政策、触发来源（每日扫描、人工、恢复、实盘准入或订单提交）、结构化 findings、检查前后生命周期、自动处置和检查时间；只允许策略所有者读取。
- `POST /api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/lifecycle` 使用 `{target_status, reason, expected_version}` 暂停、恢复或永久退役版本。恢复要求健康状态为 `healthy`，退役不可恢复，版本冲突返回 409。

这些字段和端点只用于研究，不构成生产可信插件接口。实验能力的当前成熟度见[当前状态](../../../project/status.md)。

## 回测

回测端点使用策略版本、日 K、市场规则、费用模型和滑点模型生成研究回测。标准事件引擎的 `price_adjustment_mode` 固定只接受 `raw`，并按当时已知公司行动处理应收现金、派付现金和整股证券数量变化，避免与供应商复权重复计收益。请求可通过 `corporate_action_dataset_snapshot_id` 显式重放已发布到 `research` 的历史公司行动 Snapshot；不传时解析当前 research Release。Snapshot 必须覆盖完整回测区间并与兼容热投影双读一致，否则返回 `409`。报告除 `total_return`、`annualized_return`、`max_drawdown`、`trade_count`、`win_rate` 和 `final_equity` 外，还披露价格口径、公司行动政策和期末未收现金，实际 Snapshot/Release 与双读 hash 保存于 `rule_snapshot.corporate_action_dataset`。

Python 研究只提供持久化异步端点；同步源码执行路由已经移除，API 进程不再直接执行用户策略：

- `POST /api/v1/backtests/python/runs`：创建 `python_backtest` 任务，返回 `202 Accepted`。
- `POST /api/v1/backtests/python/parameter-scans`：创建 `python_parameter_scan` 任务，返回 `202 Accepted`。
- `POST /api/v1/backtests/python/vectorized-scans`：创建 `python_vectorized_scan` 任务，返回 `202 Accepted`。最多 100 个参数候选由 vectorbt 快速初筛，短名单再由事件引擎精确复排；选中候选执行 point-in-time 前缀、目标信号和订单重放三重审计。
- `POST /api/v1/backtests/python/strategy-validations`：创建 `python_strategy_validation` 任务，返回 `202 Accepted`。服务在每个训练窗口内独立扫描参数，再以选中参数运行后续样本外窗口，并对样本外结果执行正式基准、参数稳定性和 1×/1.5×/2× 成本压力验收。
- `POST /api/v1/research/qlib/workflows`：创建 `qlib_workflow` 任务，返回 `202 Accepted`。请求必须提供至少两个标的、严格递增且互不重叠的 `train` / `valid` / `test`、预测期限与不小于期限的 purge；只允许固定价量特征集以及 `linear_ridge` / `lightgbm` 参数白名单。
- `GET /api/v1/jobs/{job_id}`：查询状态、进度、步骤、错误和完成结果。
- `GET /api/v1/jobs`：按当前用户列出任务，支持 `job_type`、`status`、`limit` 和 `offset`。
- `POST /api/v1/jobs/{job_id}/cancel`：标记取消并撤销已登记的 Celery task。
- `GET /api/v1/research/runs`：列出当前用户的正式研究记录，可按运行类型和复核状态筛选。
- `GET /api/v1/research/history`：按时间合并正式研究和当前用户可见的旧引擎回测，支持 `source_type=formal|legacy`、`limit` 和 `offset`。
- `GET /api/v1/research/runs/{research_run_id}`：读取指标、摘要和复现哈希。
- `PATCH /api/v1/research/runs/{research_run_id}/review`：批准、驳回或重新打开复核。
- `POST /api/v1/research/runs/{research_run_id}/factor-model-release`：从已批准运行的 `factor_exposures` 制品发布不可变历史横截面因子模型；请求包含名称、版本和可选载荷日期。响应除因子目录外，还包含历史起点/日期数、因子风险状态、截面回归权重口径、多组分类控制状态/体系、回归与协方差模型版本、逐期因子/分类收益及每组参考类别、有效样本量、年化期望/波动、协方差/相关系数、特异风险模型/状态、逐证券年化特异波动率与观测数，以及质量发现。当前系统正式生成行业、国家/地区、盈利能力和杠杆证据；单一类别返回 `not_applicable`，缺失或稀疏证据返回 `not_available`。
- `GET /api/v1/research/factor-models`：列出当前用户已发布、可用于风险预算的研究因子模型及其历史和因子风险结果。
- `GET /api/v1/research/runs/{research_run_id}/artifacts`：列出当前用户可访问的研究制品元数据。
- `GET /api/v1/research/artifacts/{artifact_id}/content`：下载压缩制品；响应包含 ETag，并在返回前校验对象完整性。

异步创建响应通过 `Location: /api/v1/jobs/{job_id}` 给出查询地址。调用方可以提供最长 128 字符的 `Idempotency-Key`：

- 同一用户、任务类型、key 和相同输入返回原任务，不重复投递。
- 相同 key 用于不同输入返回 `409 Conflict`。
- 任务状态为 `queued`、`running`、`succeeded`、`failed`、`cancelled` 或 `timed_out`。
- 成功任务通过 `domain_run_id` 关联正式 `ResearchRun`；正式记录初始 `review_status=pending`，不会因任务成功自动视为策略获批。
- 正式运行按冻结的 `quality_policy_version` / `quality_policy_snapshot` 计算 `quality_status` 和结构化 `quality_findings`。普通回测使用 `personal-medium-low-frequency-v1` 检查数据依赖、观测、交易、回撤和换手；Qlib 使用 `personal-medium-low-frequency-qlib-native-v1` 检查冻结数据依赖、三段实际行数、预测覆盖和因子输出，并固定要求人工复核。
- 数据缺失、无参数候选或零交易产生 `blocked`，API 拒绝批准；短样本、高回撤或高换手产生 `review`，允许用户结合策略语义人工批准；其余为 `ready`。旧运行保留 `dependency-readiness-v0`，客户端不得把旧策略结果冒充为新策略验收。
- 复核请求必须携带当前 `expected_review_version`；版本过期返回 `409 Conflict`。待复核可进入 `approved` 或 `rejected`，已批准或已驳回只能先回到 `pending`。
- 驳回和重新打开必须填写至少 5 个字符的说明；批准说明可选。每次有效状态变化增加版本号，并写入 `research.run_review` 审计日志。同一状态、相同说明和当前版本的重复请求保持幂等。
- Celery 只负责任务投递；状态、结果和错误以 PostgreSQL 中的 `JobRun` 为准。
- Worker 在执行前生成行情和 Data Hub 输入快照，策略运行时不持有数据库 Session 或应用凭证；陈旧 heartbeat 默认由 Scheduler 自动重试一次。
- 兼容期内任务结果仍保存在 PostgreSQL；完整结果、权益曲线、交易、记录、参数扫描候选、目标权重、双路径审计、滚动验收 Fold/成本压力、Qlib 工作流/预测/Recorder/安全 JSON 模型状态、冻结数据快照、快照 manifest 和执行日志以 gzip JSON 写入权威 `RunArtifact`。研究中心通过正式运行找到制品、核对 ETag 并在浏览器端解压；兼容窗口结束后再移除 `JobRun.result` 大 JSON 副本。
- 研究沙箱协议和 dataset manifest schema 当前为 v3。`dataset_manifest` 汇总标的永久 `instrument_id`、数据项覆盖、依赖状态和五类复现哈希；`dataset_snapshot` 保存 `instrument_ids_by_symbol`、逐行行情身份及实际传入沙箱的数据，不包含应用凭证；`execution_log` 保存执行环境、阶段和受限的标准输出/错误输出。
- `ResearchRun.universe` 同时保存请求 `symbols` 和 `instrument_ids_by_symbol`。ticker 在回测区间变更时，行情按同一永久身份连续加载；同一请求代码关联多个证券时运行失败，不做猜测性拼接。
- dataset manifest 的 `execution_semantics.version` 当前为 `daily-open-decision-v1`。盘前委托在当日 open 成交；`open/every_bar/handle_data` 只见当日 open 且按 open 成交；`close/after_trading_end` 可见完整当日日线，但委托顺延到下一交易日 open。末日没有下一交易日时不会生成虚假成交。
- 策略允许使用 `print()` 写入执行日志，但不接受 `file` 参数；标准输出和错误输出分别最多保留 256 KiB。原始冻结快照不会随研究历史自动下载。
- development/test 使用一次性子进程；staging/production 只有在 `gateway` 后端与 `RESEARCH_EXECUTION_ENABLED=true` 同时生效时才接受源码执行，否则返回 `403`。
- 强隔离路径由独立 Sandbox Gateway 创建无网络、只读、非 root、无挂载的逐次运行容器；Research Worker 不接触 Docker socket，研究容器不接触 Gateway、数据库或应用 secret。
- Qlib 原生路径固定使用独立 `QLIB_SANDBOX_IMAGE` 和 pyqlib 0.9.7，在冻结 DataFrame 上执行 `DatasetH → Model → Recorder → SignalRecord`。不读取外部 `provider_uri`，临时 Recorder 不作为事实库，pickle 不进入产品制品；Qlib 自带组合回测不能替代 WealthQuant 事件引擎和 walk-forward 上线验收。
- 研究中心加载时查询最近任务，浏览器刷新或关闭后重新进入页面仍可恢复进度或已完成结果。
- 旧引擎 `BacktestRun` 新记录带当前用户归属；列表和所有详情子资源只返回当前用户记录。迁移前没有所有者的历史记录只读可见，不允许被归入任意现有用户。
- 统一历史中的 `review_supported` 只对正式运行为真；旧引擎记录返回 `quality_status=unknown`，迁移前公共记录额外返回 `is_shared_legacy=true`，客户端不得将其显示为已通过正式质量验收。

复核请求示例：

```json
{
  "review_status": "rejected",
  "note": "样本外区间不足，需要补充验证。",
  "expected_review_version": 0
}
```
- 正式研究记录保存 `input_hash`、`code_hash`、`dataset_snapshot_hash`、`environment_hash` 和 `result_hash`，用于检测输入或运行环境漂移。

异步请求示例：

```http
POST /api/v1/backtests/python/runs
Authorization: Bearer <access_token>
Idempotency-Key: research-20260717-001
Content-Type: application/json
```

```json
{
  "name": "Python 动量验证",
  "code": "from wealthquant import history, record\n\ndef handle_data(context, data):\n    record(close=history('600000.SS', 1, 'close')[-1])",
  "market": "CN",
  "symbols": ["600000.SS"],
  "start_date": "2026-05-11",
  "end_date": "2026-05-14",
  "initial_cash": "2000.00",
  "data_items": ["cn_a_daily_bars"],
  "parameters": {}
}
```

日期范围、初始资金、symbol、依赖数据和参数由 schema 校验；执行错误返回 400。接口只面向研究执行，不得直接连接订单流程。资源限制和安全隔离的当前成熟度见[当前状态](../../../project/status.md)。

正式滚动验收请求在普通 Python 回测字段外增加：

- `parameter_grid`、`sort_metric`：每个训练窗口独立使用的候选参数和排序指标，最多 100 组组合；
- `training_days`、`test_days`、`step_days`：分别至少为 60、20、20 个交易日；
- `minimum_folds`：至少 3 个样本外窗口；
- `anchored_training`：`false` 使用固定长度滚动训练，`true` 使用锚定扩展训练；
- `cost_multipliers`：必须包含 1 倍基准成本，并至少覆盖 2 倍成本。

响应契约为 `wealthquant-walk-forward-validation-v2`。每个 Fold 返回不重叠的训练/样本外日期、训练期选中参数、训练和样本外指标、各成本倍数结果及 `wealthquant-engine-comparison-v1`。引擎比较由 `vectorbt-order-replay-v1` 重放事件引擎规范成交带，返回 vectorbt 版本、订单数、最终权益、逐日/最终权益相对差、收益 bps 差、版本化容忍度和不支持原因。汇总返回几何链接的样本外收益、正式基准和超额收益、回撤、交易次数、参数众数稳定度、成本压力、双引擎最大差异及逐条验收 finding。Fold 之间为避免状态污染会从初始资金重新开始，训练窗口收益不会进入样本外汇总。

正式基准缺失、样本外/超额收益不为正、交易或 Fold 不足、回撤超过 35%、参数稳定度低于 50%、成本模型缺失、最高成本倍数收益不为正，或任一 Fold 的 vectorbt 重放缺失/超差时，质量状态为 `blocked`，不能人工批准为正式策略验收证据。历史 `wealthquant-walk-forward-validation-v1` 结果不会改写；因其没有双引擎证据，不能按 v2 政策晋级。

正式向量化扫描请求在普通 Python 回测字段外增加：

- `parameter_grid`、`sort_metric`：最多形成 100 个候选组合；
- `exact_shortlist_size`：进入事件引擎精确复排的候选数，范围为 1–20；
- 策略源码必须同时实现事件路径和 `build_target_weights(data, parameters)` 纯目标权重路径。

响应契约为 `vectorbt-target-weight-scan-v1`，包含 fast / exact 候选排名与指标、两套成本模型、选中参数、规范目标权重点、逐日 point-in-time 前缀审计、事件信号逐点比较、订单重放结果、结构化 findings 和明确披露。fast 阶段使用 fractional target percent、比例佣金与滑点，仅用于排序；exact 阶段使用 WealthQuant 事件引擎的整数手、最低费用和正式日线执行语义。扫描从完整区间选参，质量政策 `personal-medium-low-frequency-vectorized-scan-v1` 即使契约通过也保持 `review` / `promotion_eligible=false`，调用方必须继续提交 `python_strategy_validation`。

`POST /api/v1/research/runs/{validation_run_id}/strategy-promotions` 把已批准的 v2 样本外验收与请求中的 `exploration_research_run_id` 绑定，并创建或幂等复用不可变 Python 策略版本。请求还包含 `strategy_code`、`strategy_name`、`version` 和人工 `note`。两条运行必须属于当前用户，并且源码哈希、市场、证券范围、数据依赖和最终稳定参数完全一致；探索运行必须通过目标权重、point-in-time、事件信号和订单重放契约，验收运行必须通过当前 v2 政策和逐 Fold 双引擎比较。响应返回晋级 ID、策略版本 ID、两条运行、复核代次、状态、政策、代码哈希、冻结证据和撤销信息。

重新打开或驳回任一关联研究运行会把活动晋级改为 `revoked`，同时把策略版本暂停并将健康状态改为 `blocked`。`POST /api/v1/brokers/live-admissions` 对 Python 策略只接受活动晋级且健康的版本；production 提交每次都重新校验研究运行状态、结果契约、复核代次、冻结源码、稳定参数、数据依赖和健康政策，证据缺失、漂移、过期或版本暂停时失败关闭。

Data Scheduler 默认每天 07:30（Asia/Shanghai）为所有活动的用户 Python 策略创建 `StrategyHealthScanRun`，同一 `policy_version + scheduled_for` 只允许一个批次；每个版本在该批次只允许一条 `StrategyHealthCheck`。90 天以上验证证据记录 `attention/review_required` 但保持活动，180 天以上或其他阻断项记录原始 findings 并自动暂停版本。系统不会自动恢复策略；修复证据后仍需人工健康检查和带乐观版本的恢复操作。

当目标环境启用策略健康外部告警时，系统按不同计划日统计连续 `failed` 批次，默认第二次失败创建一次 `failure_threshold_reached`，后续同一失败周期不重复建 incident；首个 `completed` 批次创建一次 `recovered`。`strategy_health_alert_deliveries` 冻结事件类型、连续次数、阈值、载荷与 SHA-256、端点指纹、尝试次数、下一次重试、HTTP 状态和最终结果。外发 JSON 只含部署环境、扫描批次 ID、政策、计划日、状态和连续次数，不含原始异常、用户身份、策略源码或 findings。请求使用 `X-WealthQuant-Event-Id` 幂等标识，以及覆盖时间戳和原始 body 的 HMAC-SHA256 签名；Data Worker 每 5 分钟重试到期事件，成功或耗尽重试都会写系统审计。

## 组合和风控

组合端点提供组合初始化、组合列表、组合摘要、汇总持仓和持仓批次查询。`POST /api/v1/portfolios` 会原子创建一个投资组合、一个 `simulated` 现金账户和当前生效的默认 `cash_check` 规则；请求包含 `name`、`account_name`、`base_currency` 和 `initial_cash`。`POST /api/v1/portfolios/{portfolio_id}/accounts` 在既有组合下新增 CNY、HKD 或 USD 模拟账户，请求包含 `name`、`currency` 和 `initial_cash`；外币必须先有两个不同日期的正式 FX，初始资金会写成当日 `deposit` 现金流水。两个接口都只维护模拟投资账本，不创建券商连接，也不开放实盘交易。组合摘要先把各币种现金和持仓换算到响应中的 `base_currency`，再返回权益和暴露。持仓响应包含永久 `instrument_id`；兼容期无法可靠回填的旧持仓返回 `null`。`GET /position-lots` 支持 `account_id`、`instrument_id` 和 `lot_status` 过滤，返回 FIFO 批次的来源、策略版本、原始/剩余数量、含费用成本基础、币种和血缘。风控端点提供风险检查创建和查询，交易相关检查会写入审计证据。

`GET /api/v1/market-data/fx-rates` 按可选 `base_currency`、`quote_currency`、`start`、`end` 和 `limit` 查询不可变 FX 版本。`POST /api/v1/market-data/fx-rates` 仅允许 `admin` 或 `trader`，请求包含 provider、基础/计价币种、汇率日期、正数汇率、带时区的 `known_at` 和来源说明。人工 provider 固定为 `manual_fx` 且来源说明必填。完全相同输入幂等返回原记录；修订值追加新 `source_hash` 版本。

`POST /api/v1/market-data/fx-rates/sync` 同样只允许 `admin` 或 `trader`，请求包含不超过 10 年的 `start`、`end` 和 `pairs`。当前支持 `USD/CNY`、`USD/HKD`、`HKD/CNY`：前两者读取 Federal Reserve H.10/FRED `DEXCHUS`、`DEXHKUS`，第三者由同日官方值派生并落成带双源血缘的直接记录。响应包含已完成 `DataJob`、获取、新增、复用和质量问题数量。官方值内容哈希保证重放幂等，修订值追加版本；失败任务返回 502 并保留失败状态。正式估值按 `global_fx_rates` 数据源优先级选择直接或倒数币种对，需要两个不同日期，不在运行时做三角换算。人工源最多沿用 7 天；H.10 因周一发布上一营业周而采用显式的 10 天 provider policy。

`POST /api/v1/risk/snapshots` 请求包含 `portfolio_id`、可选 `target_portfolio_id`、当日 `as_of`、`lookback_days`（60–756，默认 252）和 `minimum_observations`（60–756，默认 120，不能大于回看长度）。不指定目标时聚合当前持仓；指定目标时使用“当前持仓 ∪ 目标证券”构造共同价格矩阵，并校验目标日期。服务使用截至当日已知的日线、复权因子和正式 FX，通过 `pypfopt-ledoit-wolf-base-currency-v2` 返回不可变组合风险快照；跨币种价格历史、外币现金和持仓估值统一换算到组合本位币。响应包含目标 ID、窗口、模型/输入哈希、总权益、年化波动率、正态近似单日 95% VaR / ES、风险资产 HHI、持仓、方差贡献、协方差/相关系数、质量发现，以及 FX provider、直接/倒数方法、覆盖日期和 record ID 等数据血缘。`data_lineage.corporate_action_state` 使用 `corporate-action-state-v2` 冻结公司行动、权益状态、已应用账本事件、FIFO 分配、券商结算状态，以及当前/目标证券所有已登记身份生命周期事件和整体哈希；这些事实变化会生成不同输入哈希，即使账户现金与持仓暂时相同，未来生效的代码变更公告也会使旧决策失效。`historical_tail_risk` 使用 `fixed-weight-historical-simulation-95-v1` 在同一价格矩阵上分别重放当前和目标固定权重，返回经验 95% VaR / ES、最差日、偏度、超额峰度、当前权重历史最大回撤及最差 5 个场景的逐证券贡献；未绑定目标时 `target` 为 `null`。`forward_scenario_risk` 使用 `student-t-and-block-bootstrap-forward-scenarios-v1`，对当前和可选目标分别返回默认 20 日、Student-t 与 5 日移动区块 Bootstrap 各 10,000 条路径的引擎指标、代表路径和逐指标保守包络；响应同时冻结零漂移/固定权重语义、参数和确定性 seed。目标使用已发布研究因子模型且启用因子门禁时，响应还包含 `factor_risk_status`、发布 ID/代码、回归权重口径、各分类控制状态/体系、因子收益观测数、因子年化波动、组合因子载荷、逐因子方差贡献和因子协方差/相关系数；特异风险覆盖完整时进一步返回模型版本、状态、特异/完整建模年化波动、建模/资产方差比例和逐证券特异贡献。因子或特异历史不足分别返回 `insufficient`，不影响独立资产协方差、历史模拟和前瞻情景结果。相同输入重复请求返回同一快照；历史日期、缺少永久身份、观测不足、正式 FX 无法覆盖窗口或风险资产权重超过 100% 返回 400。

新建 `RiskBudget` 默认启用协方差和流动性门禁，请求字段包括 `enforce_covariance_risk`、`max_annualized_volatility`、`max_daily_var_ratio`、`max_concentration_hhi`、`enforce_liquidity`、`liquidity_lookback_days`、`max_daily_participation` 和 `max_position_exit_days`。历史预算迁移时两个门禁保持关闭，必须通过新预算版本显式启用。

当目标风险快照包含历史模拟结果时，`max_daily_var_ratio` 使用 `max(正态目标 95% VaR, 历史目标 95% VaR) / 总权益`；建议证据同时返回 `effective_daily_var_95`、`var_gate_method=max_normal_and_historical_95` 和目标历史尾部摘要。旧快照没有该字段时保持 `normal_95_legacy_snapshot`，不会从其他字段反推或伪造历史结果。目标前瞻情景存在时，建议还冻结 `target_forward_scenarios`；其中保守 `expected_shortfall_95_ratio` 超过同一预算的 `max_portfolio_stress_loss` 时阻断。旧快照没有该字段时保持兼容，不伪造或推断前瞻门禁。

`POST /api/v1/reviews/performance/ledger-snapshots/capture` 只接受当前日期，从当前账户、持仓和 FIFO 批次生成不可变快照；相同输入返回原快照，输入改变追加新代次。`GET /api/v1/reviews/performance/ledger-snapshots` 按日期和代次返回摘要，包括账户、持仓和批次数量。

`POST /api/v1/reviews/performance/rebuild` 接收 `portfolio_id` 和 `performance_date`。当日会先确保存在账本快照；历史日期必须精确存在 `ready` 快照，否则返回 400。服务从快照、正式收盘行情、冻结 FX、成交、批次分配和现金流水重建 `total` 日度绩效。响应除权益、现金流、实现/浮动、费用和收益率外，还包含 `status`、`model_version`、`input_hash`、`generation`、逐证券/FIFO 批次策略来源、逐币种证券/现金 FX 归因和行级数据血缘；`data_lineage` 额外保存 `ledger_snapshot_id`、快照代次、FX record 与各子快照 ID。接口不会从当前持仓、持仓最新价、当前汇率或相邻日期推测历史事实。

`InvestmentPolicyCreate` 可选同时提交 `benchmark_market` 和 `benchmark_symbol`。服务端解析当前有效永久证券身份、要求基准市场属于 `allowed_markets`，响应返回 `benchmark_instrument_id` 及市场/代码快照；只填写其中一个、未知证券或越界市场返回 400。政策更新会形成新版本，旧版本和已绑定目标保持原始证据。

`GET /api/v1/reviews/performance/analytics` 必须提交 `portfolio_id`、`start` 和 `end`。响应模型 `performance-review-v7` 只使用区间内 `status=ready` 的 `total` 日度记录，返回：

- 区间 TWR、年化收益、年化波动、最大/当前回撤及峰值/谷值日期；
- `modified-dietz-date-midpoint-v1` 资金加权收益、外部净现金流、最大回撤恢复日期/天数和当前水下持续天数；
- `xirr-intraday-cash-flow-v1` 年化资金加权收益：包括 `ready` / `estimated` / `insufficient` / `no_solution` / `multiple_solutions` 状态、唯一根数量、时间覆盖率、精确/中点估计流水数、外币收盘 FX 估计数，以及期初/外部本金流/期末逐笔本位币现金流证据；
- 年月、月度几何收益、观测数、净盈亏和现金流组成的月度矩阵；
- 最佳/最差单日、上涨日占比和前 5 上涨日集中度；
- 按市场和行业聚合的净盈亏、费用、绝对盈亏活动、活动占比、覆盖交易日和标的数；
- `brinson_attribution` 主动收益归因：按每日当时可知的 TuShare 指数权重、同源复权行情、正式一级行业分类和组合实际期初权重计算 Brinson-Fachler 配置/选择/交互效应，再以 `brinson-fachler-carino-linked-v1` 链接到区间主动收益；返回逐行业贡献、覆盖率、未解释项、逐日对账点和权重/行情/复权/分类 record ID；
- `factor_attribution` 持有期因子归因：按每日实际期初证券市值、当日有效风险预算、不可变发布版本的历史因子/行业/国家/基本面类别收益和冻结载荷计算日贡献，再用 `carino-linked-factor-attribution-v2` 几何链接到区间 TWR；返回模型版本、使用的发布版本及来源哈希、交易日/证券覆盖率、因子/行业/其他分类控制/截距/未解释贡献、逐日对账点和结构化 findings；
- 区间结束日有效政策及其基准身份、基准收益、相对净值超额收益、跟踪误差和信息比率；
- 每日权益、现金流、净盈亏、日收益、组合/基准累计收益、超额收益和水下回撤点；
- `ready` / `partial` / `empty` 状态、被排除记录数、基准重叠观测数和结构化 findings。

基准日收益使用相邻正式日线收盘；缺失日期不跨期拼接、不前值填充。未配置基准、缺失行情、旧绩效被排除或相邻权益不连续返回 `partial`，组合 TWR 仍可用。日收益是收盘日现金流调整口径；Modified Dietz 保留日期中点兼容口径。XIRR 从 `CashMovement.occurred_at` 使用实际秒级间隔；旧流水为空时按账本日 12:00 估计并返回 `estimated`，外币流水使用对应日账本冻结的收盘 FX 并单独计数。底层非成交现金流水与日度绩效现金流不一致、FX 缺失、无根或多根时不返回年化结果。当前仍不提供日内分段 TWR。

年化收益、年化波动、跟踪误差和信息比率少于 20 个有效交易日时返回 `null`；客户端必须显示为空，不得用短样本机械外推。

市场/行业 `gross_pnl` 是逐证券日净盈亏绝对值之和，币种 `gross_pnl` 是每日该币种证券净盈亏与现金汇兑损益合计的绝对值之和；`gross_pnl_share` 是其在同维度总绝对盈亏活动中的占比。该字段用于发现正负抵消后的活跃风险来源，不是收益贡献率。行业取自日度绩效冻结的行业分类，缺失值返回“未分类”并产生 finding。区间币种明细缺失时返回 `partial`，可通过重建对应日度绩效升级。

Brinson 归因只在投资政策已配置正式基准时启用。指数成分使用 `cn_index_weights` 中 `provider_code=tushare` 的不可变版本，并按每个绩效日知识截止时间选取；成分收益使用同一 provider 的相邻正式日线和复权因子，行业使用当时有效且已知的 `TUSHARE_INDUSTRY` 一级分类。权重日期陈旧超过 45 天、权重总和异常，或基准收益/分类与组合正式分类覆盖低于 99.5% 时，该日返回 `uncovered` 并归入未解释主动收益，不用当前成分、当前行业或前值收益补洞。

因子归因只使用 `WQ_RESEARCH_*` 发布模型。每日因子贡献为期初实际组合权重乘冻结载荷与发布版因子收益，行业和其他分类控制贡献使用同一发布版类别收益，截距按模型覆盖的期初风险资产权重计入；实际日收益与这些可解释项的差额保留为未解释收益，其中可能同时包含特异收益、交易时点、费用、汇兑和未覆盖证券。未解释项不是新因子，也不能用作预测信号。发布版本可能晚于被解释区间，因此 `attribution_mode=retrospective_frozen_release` 明确表示事后归因，不冒充历史决策当日已可用信息。没有研究模型时返回 `not_configured`；共同日期、载荷或发布版分类证据不足时返回 `insufficient` / `partial`，不会以当前载荷或当前财务标签回填历史。

状态 `ready` 表示输入达到当前自动化资格；`review` 表示存在复权缺失/非法回退、行情陈旧或开放质量问题，只允许人工审阅。单次快照最多支持 200 只证券，避免无界矩阵计算与响应膨胀。该状态不会绕过现有 `RiskBudget`、订单预检查或券商安全门。`GET /api/v1/risk/snapshots` 按当前用户隔离并按日期倒序查询，可用 `portfolio_id` 和 `limit` 过滤。交易中心 overview 只聚合选中组合最新一条 `risk_snapshots`，完整历史和矩阵按需使用独立端点读取。

## 订单和交易中心

订单端点覆盖订单草稿、风控检查、批准、拒绝、订单查询、撤单和成交查询。订单批准可创建 `simulated` 或 `paper` 券商订单；模拟成交仅适用于 `simulated` 已提交订单。

公司行动端点按当前用户和组合隔离。`POST .../process` 接受 `{as_of}`，只允许今天或过去日期；精确登记日账本缺失时不从当前持仓倒推。simulated 账户按实际处理日写现金/证券事件，paper/券商账户先进入 `awaiting_broker`。`GET .../entitlements` 可按账户、状态和 limit 查询，并返回应收/到账事件、FIFO 批次数量分配及券商实际结算。

`POST /corporate-actions/terminal-cash-settlements` 要求 `admin` / `trader`，用于登记现金并购、强制赎回或退市现金结算。请求必须包含市场/证券、登记/生效/结算日、币种、税前/税后每股现金、权威机构、文件编号、HTTPS 原文、带时区发布时间和 `confirm_authoritative_terms=true`。完全相同的权威文件版本幂等返回；来源不全、日期倒置、跨币种、未来发布时间或文件编号跨证券复用返回 `409` / `422`。登记只创建不可变 `CorporateAction`，不会自行改持仓；生效后的组合处理仍经过精确登记日快照和账本守恒。

`POST /corporate-actions/symbol-changes` 仅允许管理员登记影响全局主数据的权威代码变更。请求包含 `market`、`current_symbol`、`new_symbol`、`effective_date`、权威机构/文件编号、无凭证 HTTPS 原文、带时区发布时间和 `confirm_authoritative_terms=true`。相同文件和条款幂等；同一文件绑定不同事件、同一证券同日重复变更、旧代码不是当前身份、新代码被占用或历史有效期冲突均失败关闭。未来事件返回 `scheduled`；到期后立即尝试，工作日 06:35 的 Data Scheduler 和日终绩效任务会重试。

`GET /corporate-actions/instrument-lifecycle-events` 仅允许管理员按 `status=scheduled|blocked|applied` 查询应用状态。`POST /corporate-actions/instrument-lifecycle-events/process` 接受 `{as_of}`，用于受控重试所有到期事件。活动订单存在时事件返回 `blocked` 并保存订单 ID、质量问题和审计，不会改主数据；券商回报证明订单终态后重试才可应用。应用成功保持永久 `instrument_id`，关闭旧 ticker 有效期、建立新 ticker、同步当前持仓，并拒绝没有执行订单的 `draft / risk_checked / approved` 计划；历史订单、成交和已提交计划的 market/symbol 快照保持不变。

`POST /corporate-actions/broker-settlements/{id}/resolve` 要求 admin/trader、乐观审查版本、结论和至少 10 个字说明；人工接受实际结果不会解除账户级安全阻断。完整状态与处置见[公司行动与复权运行手册](../../../operations/corporate-actions.md)。

`TradeRead` 除成交事实外返回 `order_plan_id`、`source_type` 和 `source_id`，用于从成交追溯订单计划及研究信号。来源字段通过订单计划派生，不允许客户端在成交阶段重新声明。

创建订单草稿时，服务端必须把 market/symbol 解析为当前有效证券主数据；未知或已过期代码返回 400。`OrderPlanRead`、`OrderRead` 和 `TradeRead` 均返回同一 `instrument_id`，下游不得在订单或成交阶段再次按 ticker 猜测身份。

`OrderPlanRead.ownership_allocation` 返回创建时冻结的持仓归属权重。策略信号会解析到对应策略版本；再平衡订单继承目标持仓的策略袖套贡献。买入成交按该权重建立一个或多个 `PositionLot`，未覆盖权重保留原订单来源；卖出成交按 `position-lot-fifo-v1` 核销已有批次。批次成本包含买入费用，卖出实现盈亏扣除分配后的卖出费用。

创建订单草稿时会冻结 `cost_model_version`、分市场 `cost_profile`、参考金额、预计成交价/毛金额、佣金、税费、滑点和净现金影响。再平衡转单继承建议输入快照里的成本参数，手工计划使用组合当前活动政策；无政策的兼容组合使用系统启动估算。后续政策变更不会静默改写已有订单计划。

批准订单计划时，服务端会在资源预占和调用券商 adapter 之前重新读取提交时市场事实。复核同时检查证券是否仍在有效上市期、当日交易日历、当前交易时段、适用 `MarketRule` 和截至提交时可知的最新 `InstrumentTradingStatus`；`suspended` / `halted` 或规则明确禁止交易时直接阻断。production 的非 simulated 订单采用 fail-closed：缺少状态返回 `instrument_trading_status_missing`，最新状态不是提交当地交易日返回 `instrument_trading_status_stale`，两者均不允许提交；sandbox/simulated 可在证据缺失时继续，但会把 `effective_trade_date`、`same_trade_date` 和 `freshness_status` 写入快照。成功提交的 `OrderRead` 返回 `submission_market_snapshot` 和 `submission_checked_at`，后续事实更新不会改写该次决策证据。

`POST /api/v1/data/jobs/run` 对 `dataset=cn_a_trading_statuses`、`provider_code=tushare` 支持立即执行，要求 `params.start`、`params.end` 且单次最多 31 个自然日。成功任务的 `records_fetched` 是生成的显式状态数；失败响应的 `detail` 包含中文 `message` 和已持久化的 `job_id`。A 股启动引导会在交易日历之后执行该步骤。

提交阻断会回滚计划批准状态且不会创建订单或形成预占，同时独立持久化 `orders.market_state_check` 和 `orders.submit_blocked` 审计。客户端不得通过重复点击、跳过预检查或直接构造券商请求绕过该门禁。

订单提交时按账户行锁和持仓行锁形成资源预占：买单从 `available_cash` 扣除包含预计成交金额、佣金和税费的总现金支出，卖单从 `available_quantity` 扣除数量；`OrderRead` 返回 `reserved_cash`、`reserved_quantity`、`reservation_status`、`reserved_at` 和 `reservation_released_at`。账面现金与持仓总量在成交前不变。成交前先释放预占再按成交账本的 `net_cash_effect` 入账。

`POST /api/v1/orders/{order_id}/cancel` 始终要求 `reason`。simulated 订单立即撤销并释放余量预占；paper/实盘订单只调用 adapter 发送撤单请求，进入 `cancel_pending`，保存 `cancel_requested_at`、`cancel_request_reason` 和 `broker_cancel_request_id`，资源继续保持预占。等待期间仍可摄取部分/全部成交；只有券商 `canceled` 或适用的 `rejected` 回报才释放剩余预占。客户端不得重复发送已进入 `cancel_pending` 的撤单请求。

模拟成交按冻结成本模型产生不利方向的成交价，并返回 `reference_price`、`price`、`gross_amount`、`commission`、`tax`、兼容汇总字段 `fee`、逐项 `fee_breakdown`、`slippage`、`net_cash_effect` 和 `cost_model_version`。订单计划对应返回 `estimated_fee_breakdown`。`POST /api/v1/orders/{order_id}/simulate-fill` 可选提交 `{ "quantity": "40" }` 登记部分成交；省略时成交全部剩余数量。成交数量必须大于 0 且不能超过 `remaining_quantity`。

`OrderRead` 返回 `filled_quantity`、`remaining_quantity` 和 `average_fill_price`。部分成交后订单与计划进入 `partially_filled`，每笔成交使用唯一执行号；买单只消耗本次成交对应的现金预占，卖单只消耗本次成交数量对应的可卖预占，剩余资源继续保持 `active`。最后一笔成交才把剩余预占完全释放并进入 `filled`；部分成交后撤单只释放未成交部分。佣金按订单累计口径计提，最低佣金不会因拆成多笔成交而重复收取；税费按累计成交金额计算并把差额分配到各笔成交。滑点只作为参考价到成交价的执行偏差披露，不会在净现金中重复扣减。真实券商接入后上述字段必须由成交回报和券商账单对账，不能把估算值冒充最终收费事实。

paper/实盘订单另外返回 `environment`、`broker_order_id`、`broker_status` 和 `broker_last_event_at`。`POST /api/v1/orders/{order_id}/broker-events` 按 `broker_order_id + event_id` 幂等摄取 `accepted`、状态、部分成交、全部成交、撤单和拒单事件；成交还用券商 `execution_id` 防重。事件必须提供累计成交量与本次成交量：连续事件立即入账，领先内部累计量的乱序事件以 `pending` 持久化，前序补齐后在同一订单行锁下按累计量自动重放。补齐后仍与状态机冲突的事件进入 `failed`，并启用组合、券商和环境范围内的 `broker_event_block`；只有后续完整账户对账通过才会解除。`GET /api/v1/orders/{order_id}/broker-events` 返回包含 `apply_status` 和 `apply_error` 的不可变事件时间线。

券商成交回报以实际成交价、佣金和税费生成 `Trade`，现金、持仓、订单进度及剩余预占在同一事务内更新；券商撤单/拒单回报才允许释放 paper/实盘预占。本地不能把“撤单请求已发送”当成“券商已撤销”。

外部 adapter 应调用 `POST /api/v1/brokers/webhooks/connections/{connection_id}/orders/{broker_order_id}`。请求必须携带 Unix 秒级 `X-WealthQuant-Timestamp` 和 `X-WealthQuant-Signature: sha256=<hex>`；签名内容是 `timestamp + "." + request_path + "." + raw_body` 的 HMAC-SHA256。默认只接受 300 秒时间窗，原始 body、路径或时间戳任一变化都会导致验签失败。每个连接使用独立密钥，轮换窗口可同时接受当前和上一把密钥；验签通过后仍执行连接归属、event ID/payload hash、execution ID 和订单状态机校验。旧的 `{broker_type}/{environment}/users/{user_id}` 地址仅用于非生产兼容，production 返回 410。密钥只能通过 secret manager 注入，不能复用用户 JWT、跨连接共享或保存在数据库明文中。

券商登录/交易凭证端点：

- `GET /api/v1/brokers/connections/{connection_id}/credentials`：按当前用户连接归属返回凭证元数据。响应只包含掩码、状态、加密/主密钥/凭证版本和时间，不包含 `secret_value` 或 `encrypted_secret_ref`。
- `POST /api/v1/brokers/connections/{connection_id}/credentials`：admin/trader 提交 `{key_name, secret_value}`。服务端使用每凭证随机数据密钥的 AES-256-GCM 信封加密；同一 `key_name` 再次写入递增 `secret_version`，视为凭证值轮换。
- `POST /api/v1/brokers/connections/{connection_id}/credentials/rewrap`：admin/trader 使用配置的 current 主密钥重新包裹所有活动本地凭证的数据密钥，返回计数和 key ID；不改变凭证 payload 或 `secret_version`。
- `DELETE /api/v1/brokers/connections/{connection_id}/credentials/{credential_id}`：admin/trader 吊销并清除本地 envelope，保留不可逆的非秘密审计元数据。

本地 envelope 以 `connection_id + key_name` 作为附加认证数据，不能跨连接或字段替换；完整性或 key ID 不匹配时统一拒绝读取，不向客户端暴露底层密码学错误。迁移前 `vault://` 外部引用可继续作为只读元数据存在，但不会被本地密钥环解密或重包裹。生产实盘缺少主密钥环时配置校验失败。运行流程见[券商凭证运行手册](../broker-and-automation/broker-credentials.md)。

`POST /api/v1/brokers/reconciliations` 接收一个指定 `as_of` 的账户现金、可用现金、持仓和活动订单快照，与内部账本逐项比较并返回 `ReconciliationRun` 及 `ReconciliationIssue`。提供 `execution_window_start` 时，该时间到 `as_of` 构成完整闭区间，`executions` 必须列出区间内全部券商成交；系统按 execution ID 核对缺失/未知成交、外部订单号、数量、成交价、佣金、税费和币种。成交明细存在时不得省略窗口，重复 execution ID 或反向时间窗口会被拒绝。critical/major 差异会自动启用组合、券商和环境范围内的 `reconciliation_block`，后续订单提交由券商安全门阻断；无阻断差异的新一轮对账会解除该自动开关。`GET /api/v1/brokers/reconciliations` 返回最近对账记录。`PATCH /api/v1/brokers/reconciliation-issues/{issue_id}` 由 admin/trader 把 open 差异标记为 `resolved` 或 `ignored` 并保存必填处置说明与审计，但不会解除安全开关；仍必须等待下一次完整快照通过。当前对账写入端点是 adapter/运维边界，不是让普通页面手填券商数字的日常表单。

账户自动对账接口：

- `GET /api/v1/brokers/account-bindings`：列出当前用户的内部账户—外部券商账户映射和调度状态。
- `POST /api/v1/brokers/account-bindings`：由 admin/trader 创建或确认映射；连接必须已连接并声明 `account_snapshot` 能力。
- `PATCH /api/v1/brokers/account-bindings/{binding_id}`：暂停/恢复绑定，或调整对账间隔和快照最大年龄。
- `POST /api/v1/brokers/webhooks/connections/{connection_id}/accounts/{external_account_id}/snapshot`：无登录态 adapter 回调。按 connection ID 选择独立的当前/上一把密钥，时间戳、完整路径和原始 body 使用与订单事件相同的 HMAC-SHA256 协议；合法快照写入绑定并立即对账。

Broker Scheduler 按 `next_reconcile_at` 扫描启用绑定。没有快照、快照超过 `snapshot_max_age_minutes` 或内容存在重大差异时都会生成可查询的失败运行和差异，并启用 `reconciliation_block`。同一组合、券商和环境下有多个绑定时，必须全部通过才会解除。

当 `BrokerConnection.capabilities.account_snapshot_pull=true` 时，Broker Worker 不依赖缓存推送，而是通过配置的独立 connector 调用 `GET {endpoint}/v1/accounts/{url_encoded_external_account_id}/snapshot`。请求使用连接独立的 Bearer token，只接受 `application/json`、15 秒默认超时和 4 MiB 默认响应上限，响应必须完整满足 `BrokerAccountSnapshotCreate`。地址/token 缺失、网络失败、超时、超限或 schema 无效都会形成 `broker_snapshot_pull_failed` 差异并 fail-closed，不会回退陈旧快照。

快照的 `coverage` 明确声明 `cash`、`positions`、`orders` 和 `executions` 是否完整。对账只比较已覆盖领域，并为未覆盖领域生成非阻断信息；但部分覆盖不能形成有限实盘影子证据。声明 `executions=true` 必须同时提供 `execution_window_start`。

影子运行与有限实盘准入接口：

- `GET /api/v1/brokers/account-bindings/{binding_id}/shadow-observations`：返回自动对账形成的逐次证据，同一交易日以最后一次观察参与准入。
- `GET /api/v1/brokers/account-bindings/{binding_id}/shadow-readiness?market=US&minimum_shadow_days=20`：按正式市场日历检查至少 20 个交易日的连续性、完整覆盖和对账结果。
- `GET /api/v1/brokers/live-admissions`：列出当前用户的版本化账户准入。
- `POST /api/v1/brokers/live-admissions`：仅管理员可批准 production 账户的 L2 人工确认准入，冻结策略版本、标的、市场、金额、时段、证据和到期时间。
- `POST /api/v1/brokers/live-admissions/{admission_id}/revoke`：仅管理员可立即吊销；吊销后全局开关不能恢复该账户的真实提交。

真实提交时服务端重新检查活动准入、手工确认、目标策略 lineage、标的、市场、单笔/单日金额、当地时段、到期时间和最新完整快照。真实交易供应商白名单仅包含 QMT（miniQMT）与 PTrade；两类具体写入 adapter 尚未完成。遗留 IBKR connector 不受支持，不得进入发布、部署或准入。

交易中心端点：

- `GET /api/v1/trading/overview`

该端点聚合当前账户持仓、未平 FIFO 成本批次、交易计划、订单执行、成交记录和风控约束状态，支持 `portfolio_id`、`account_id`、`trade_date`、`broker_type` 和 `environment` 查询参数。

目标组合与再平衡端点：

- `POST /api/v1/rebalance/targets`：保存不可变目标组合版本，证券与现金权重合计必须为 1。
- `POST /api/v1/rebalance/targets/compose`：按两个以上策略资金袖套合并目标；每个 sleeve 提供启用的 `strategy_version_id`、可选 `strategy_run_id`、`allocation_weight` 和内部归一的证券 `instrument_weight`。现金与袖套资金合计必须为 1。
- `GET /api/v1/rebalance/targets`：按当前用户列出目标版本，可用 `portfolio_id` 过滤。
- `POST /api/v1/rebalance/targets/{target_portfolio_id}/proposals`：按指定账户集合计算再平衡建议，请求包含 `account_ids`、兼容主账户 `account_id`、`min_trade_weight` 和 `expires_in_days`；至少提供一个账户，最多 20 个。输入快照冻结与风险快照一致的 `corporate_action_state`，并在公司行动事实变化时要求重算。
- `GET /api/v1/rebalance/proposals`：列出当前用户建议，可用 `portfolio_id` 过滤。
- `POST /api/v1/rebalance/proposals/{proposal_id}/fx-requirements/{requirement_id}/plan`：为建议中的目标币种现金缺口创建显式换汇计划；请求包含人工理由和创建幂等键，结算完成后仍须重新计算建议。
- `POST /api/v1/rebalance/proposals/{proposal_id}/adjust`：批准前使用 `expected_review_version` 下调或跳过调仓腿；请求必须提供 `reason` 和至少一个 `{leg_id, suggested_quantity}`。只能下调算法原始数量，非零调整必须满足整手约束。
- `POST /api/v1/rebalance/proposals/batch-approve`：一次提交 1–20 个 `{proposal_id, expected_review_version, note}`。逐项执行与单条批准相同的过期、状态、政策、预算和说明门禁；任一项失败则整个事务回滚。
- `POST /api/v1/rebalance/proposals/{proposal_id}/approve`：使用 `expected_review_version` 批准；需关注建议必须提供 `note`。批准前重新比较公司行动状态，旧建议不能人工绕过。
- `POST /api/v1/rebalance/proposals/{proposal_id}/reject`：使用 `expected_review_version` 拒绝尚未转单的建议，必须提供非空 `reason`；响应保存 `rejection_reason` 和 `rejected_at`。
- `POST /api/v1/rebalance/proposals/{proposal_id}/convert`：将已批准且未过期的可执行腿转换为订单草稿；转单前再次比较冻结公司行动状态。

换汇端点：

- `POST /api/v1/portfolios/{portfolio_id}/fx-conversions`：在两个不同币种的 simulated 账户之间创建独立换汇计划，请求包含来源/目标账户、卖出金额、定价日期、理由和创建幂等键；遗留 broker 计划输入不属于受支持用法。
- `GET /api/v1/portfolios/{portfolio_id}/fx-conversions`：倒序列出计划、模拟结算结果或券商提交/事件/结算状态。
- `POST /api/v1/portfolios/{portfolio_id}/fx-conversions/{plan_id}/approve`：使用 `expected_version` 与人工理由批准未过期报价；批准不预占或扣减现金。
- `POST /api/v1/portfolios/{portfolio_id}/fx-conversions/{plan_id}/execute`：使用乐观版本和独立执行幂等键原子写入双边现金流水；重复请求返回原结果。
- `POST /api/v1/portfolios/{portfolio_id}/fx-conversions/{plan_id}/broker-submissions`：遗留 IBKR broker 换汇提交端点；不得在 production 调用，也不得用于 QMT（miniQMT）或 PTrade。
- `POST /api/v1/portfolios/{portfolio_id}/fx-conversions/broker-submissions/{submission_id}/confirm`：遗留 IBKR broker 换汇确认端点；仅为兼容既有数据保留，不属于受支持 API，production 禁止调用。
- `POST /api/v1/portfolios/{portfolio_id}/fx-conversions/{plan_id}/cancel`：使用乐观版本和理由取消未结算计划；已结算计划不可撤销。

`FxConversionPlan` 使用 `personal-simulated-fx-v1` 冻结正式 FX 记录、15 bps 保守点差、费用、来源支出、目标入账、30 分钟报价有效期和完整汇率证据；当前受支持路径仅为 simulated 计划通过 `/execute` 原子结算。现存 broker 提交与确认端点属于遗留 IBKR 兼容代码，不得在 production 调用。QMT（miniQMT）或 PTrade 的真实换汇必须在各自 connector 内重新设计、实现和验收，不能复用遗留 IBKR 协议。退役边界见[IBKR 真实换汇（已停止支持）](../broker-and-automation/broker-fx-conversions.md)。

投资政策端点：

- `POST /api/v1/investment-policies`：保存新的政策版本并将此前活动版本标记为 `superseded`。
- `GET /api/v1/investment-policies`：列出当前用户政策版本，可用 `portfolio_id` 过滤。

风险预算端点：

- `POST /api/v1/risk-budgets`：保存新的风险预算版本并将此前活动版本标记为 `superseded`。
- `GET /api/v1/risk-budgets`：列出当前用户风险预算版本，可用 `portfolio_id` 过滤。

政策包含 `allowed_markets`、`min_cash_weight`、`max_cash_weight`、`max_position_weight`、`max_turnover`、`min_trade_weight` 和 `transaction_costs`。每个成本项必须对应一个允许市场。v2 项除佣金、滑点和兼容汇总基点外，还提供 `currency`、每股/最低/最高佣金、取整单位、规则生效/核验日期、来源 URL 和 `fee_components`；组件声明代码、名称、方向、成交额/数量基础、费率、上下限与取整方式。显式提供时，允许市场不能缺少成本项。没有 `model_version` 的旧客户端继续创建 v1 合并税率政策；省略 `transaction_costs` 时按允许市场填入当前 v2 默认，未知市场使用零成本并要求用户复核。目标组合保存时绑定当时政策 ID；再平衡建议同时返回 `investment_policy_id` 并在输入快照冻结完整政策边界，逐腿返回 `estimated_fee_breakdown`。

政策新版本会把旧活动目标标为 `policy_outdated`，同名目标新版本会把旧目标标为 `superseded`；相关的 `calculated`、`review`、`approved` 或 `blocked` 建议统一标为 `superseded`。失效对象仍可查询作为审计历史，但不能继续计算、批准或转换。

风险预算包含 `max_portfolio_stress_loss`、`max_position_stress_contribution` 和按市场配置的 `market_shocks`。还可通过 `enforce_exposure_limits` 启用行业/币种硬门禁，并设置 `max_industry_weight`、`max_currency_weight` 与 `industry_classification_scheme`；工作台支持 `TUSHARE_INDUSTRY`、`SW`，以及已提前接入正式证券分类的 `GICS`。`enforce_factor_limits` 独立启用因子硬门禁，配套 `factor_model_code`、`factor_exposure_max_age_days` 与通用 `factor_limits[{factor_code,minimum,maximum}]`。默认 `WEALTHQUANT_STYLE_RISK_V2` 支持 `realized_volatility_60d`、`momentum_12_1` 和 `market_beta_252d`；Beta 读取目标绑定投资政策的 `benchmark_instrument_id`，要求至少 253 个共同价格点。历史 `WEALTHQUANT_PRICE_STYLE_V1` 仍可重放前两个因子，但不接受 Beta。`factor_model_code` 也可引用当前用户经批准研究发布的 `WQ_RESEARCH_*` 模型；服务从发布目录验证因子代码，并只读取该发布版本绑定的 zscore 载荷。冲击必须为负数，且必须覆盖当前投资政策允许的每个市场。目标组合保存时绑定活动预算并检查目标压力损失、逐票压力贡献和启用的暴露限制；分类、点时复权历史、正式基准、研究发布或因子载荷缺失及超限均返回 400。预算新版本会把旧活动目标标为 `risk_outdated`，关联的未转换建议标为 `superseded`。

目标和建议中的证券均返回永久 `instrument_id`。目标响应包含 `investment_policy_id`、`risk_budget_id` 和 `strategy_contributions`；每个目标持仓还返回冻结的 `currency`、兼容单值 `industry`、`industry_classification_scheme`、可空 `industry_classification_record_id`、分数型 `industry_exposures`、`industry_lookthrough` 与 `factor_exposures`（因子、模型、载荷、原始记录 ID）。普通证券的 `industry_exposures` 通常只有一个 100% 行业；ETF 的兼容单值行业为空，穿透字段保存跟踪指数、权重日期、覆盖率和记录 ID。多策略目标的每个持仓也返回对应贡献，包含策略/版本/运行 ID、袖套资金权重、袖套内证券权重和最终贡献权重。目标 `input_snapshot.target_exposures` 使用 `target-exposure-gates-v3` 保存行业/币种权重、现金本位币假设、分类记录 ID、ETF 穿透证据，以及组合因子暴露、载荷记录 ID、日期和缺失项。ETF 穿透只在正式 `cn_etf_tracking_index.index_code`、同源 `cn_index_weights` 和成分行业分类齐备时成立；指数权重不得陈旧超过 45 天，行业权重覆盖至少 99.5%。该结果是跟踪指数代理，不代表基金实际持仓。建议响应同时包含 `account_ids`、`base_currency`、两项版本引用、输入哈希、`generation`、`review_version`、有效期、总权益、现金、预计买卖金额、`estimated_fee_amount`、`estimated_slippage_amount`、`estimated_net_cash_change`、`current_stress_loss`、`target_stress_loss`、`max_position_stress_contribution`、换手、阻断原因、拒绝证据、`adjustments` 调整历史、`fx_requirements` 和逐腿调仓前后权重。组合级金额均以 `base_currency` 表示；每条腿另返回执行 `account_id`、本地 `currency` / `fx_rate`、算法原始 `recommended_quantity` / `recommendation_status` / `recommendation_reason`、当前 `suggested_quantity`、本地 `estimated_execution_price`、`estimated_fee`、`estimated_slippage`、`estimated_net_cash_effect` 与 `execution_constraints`。转换后 `OrderPlan.planned_account_id` 与调仓腿账户一致，提交到其他账户返回 400。相同输入在有效期内幂等复用，过期后可生成下一代建议；转换后的订单草稿仍必须逐笔通过现有交易前检查。调整、批准和拒绝都必须携带客户端最后读取的 `expected_review_version`，版本冲突要求刷新后重试。

组合存在 `draft`、`risk_checked`、`approved` 或缺少可靠预占的 submitted 计划时，新建议保守阻断。具有 `reservation_status=active` 的 submitted 订单会按待买/待卖数量计入预计持仓，并在逐腿 `execution_constraints.pending_order_netting` 和建议 `input_snapshot.order_state` 冻结证据；建议批准后到转换前若订单、计划或预占发生任何变化，转换返回 400，要求重新计算。

所选账户必须属于同一组合，但可以覆盖 CNY、HKD 和 USD。组合层使用目标日可知的正式 FX 把账户现金、持仓和建议金额换算到组合本位币，只形成一次目标差额；账户层只把证券腿路由到与其结算币种匹配的账户。目标币种现金不足时建议进入 `blocked` 并返回 `fx_requirements`，必须完成显式换汇和重新计算后才能审批、调整或转单。缺少正式 FX、缺少匹配结算账户、来源现金不足或 real/paper 账户试图本地结算均失败关闭。

交易约束：

- `BLOCK` 风控不可批准。
- `WARN` 风控必须填写说明。
- `idempotency_key` 不能为空。
- 证券主数据无法解析时不可创建交易意图。
- 非模拟提交必须通过券商安全门。
- `paper` 订单进入执行后等待券商回报，不允许走模拟成交端点。

## 券商状态和安全开关

- `GET /api/v1/brokers/status` 返回 live trading 总开关、连接状态、紧急停止和最近安全检查。
- 券商凭证端点只提供掩码与版本元数据；不存在查看明文或密文的 API。
- `GET /api/v1/brokers/safety-switches` 返回安全开关。
- `POST /api/v1/brokers/safety-switches` 创建或更新安全开关，要求 `admin` 或 `trader` 角色。

## 券商账单与公司行动实际结果

账单端点把迁移前的完整券商 CSV 解析为待审证据，并在逐日现金、持仓、成交和公司行动守恒后补建不可变历史账本；也接受只包含 `corporate_action` 的实际结算文件，此模式不创建或覆盖日终快照。遗留 `POST /broker-statement-imports/ibkr-flex-corporate-actions` 以受限 adapter 解析离线 IBKR Flex XML/分段 CSV；遗留富途入口读取已离线导出的 OpenD 文件，再把用户明确选择的 `cashflow_id` 绑定唯一待结算权益。两类入口仅用于历史事实迁移，不提供实时连接、账户同步、订单提交或真实交易准入。原始正文不持久化，通用端点不能自行声明原生 adapter 来源，应用不会改写当前账户余额或当前持仓。创建、应用、驳回和差异处置要求 `admin` 或 `trader`；读取按当前用户隔离。字段、状态、幂等和恢复契约见[券商账单与公司行动实际结果导入](../../../reference/broker-statement-import.md)，遗留文件格式分别见[IBKR Flex 公司行动导入](../../../operations/ibkr-flex-corporate-actions.md)与[富途 OpenD 现金股息导入](../../../operations/futu-opend-cash-dividends.md)。

## 复盘和收益归因

复盘端点覆盖每日复盘、单笔复盘、错误复盘、绩效、收益归因和月度复盘。

## 设置和系统状态

- `GET /api/v1/settings/overview` 聚合当前用户、投资账户、交易连接、会话和系统运行状态。
- `GET /api/v1/system/status` 返回服务、数据库、备份和部署状态。

备份状态尚未接入真实 manifest，当前仍可能显示 `unknown`。
