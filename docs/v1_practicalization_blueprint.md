# WealthQuant V1 实用化落地蓝图

更新时间：2026-05-17
当前基线：M0-M12，`v0.13.0` 小资金实盘准备态
V1 目标版本：真实数据 + 实盘交易 + AI 分析 + 多层级看板实用化版本

## 1. 文档目的

本文件把 V1 方案转成可落地的工程蓝图。它不是愿景稿，而是后续开发、评审、拆任务、写测试、做验收时的共同事实来源。

V1 的核心目标是把当前系统从“完整准备闭环”推进到“每天真实辅助投资决策”的状态：

```text
真实数据进入系统
  -> 数据质量和血缘可查
  -> 股票画像、公告、新闻、宏观和策略使用真实数据
  -> LLM 生成结构化分析，但不绕过风控
  -> 策略信号生成订单计划
  -> miniQMT 只读同步和受控下单
  -> 成交、组合、归因、复盘形成审计闭环
```

## 2. 当前开发情况

当前仓库已经完成 M0-M12，对应 `v0.13.0` 小资金实盘准备态。这个状态很重要：V1 不是从零开始，而是在已有安全边界上继续实用化。

### 2.1 已有可复用能力

| 领域 | 当前实现 | V1 复用方式 |
| --- | --- | --- |
| 工程 | monorepo、Next.js、FastAPI、Docker Compose、Alembic、pytest、Vitest | 继续沿用，不重建工程骨架 |
| 认证 | 用户、角色、会话、JWT、审计日志 | V1 复用权限和审计基线 |
| 市场主数据 | `Market`、`Exchange`、`Instrument`、`MarketCalendar`、`MarketSession`、`MarketRule` | 扩展 A 股、港股真实规则，不另建平行模型 |
| 行情导入 | `DataProvider` 协议、CSV 日 K、`DataProviderRecord`、`IngestionJob`、`DailyBarRecord`、`DataQualityResult` | 升级为 DataHub，多 provider、多数据集、健康检查和调度 |
| 自选股和股票画像 | watchlist、证券详情、最近日 K、新闻和信号摘要 | 扩展为真实股票画像 |
| 新闻公告 | `NewsSource`、`SourceDocument`、`NewsArticle`、证券关联、CSV 导入 | 拆出公告域，接入巨潮和 HKEXnews |
| 策略 | 策略、版本、运行、信号、内置动量/均值回归 | 替换样例策略为中低频可解释策略 |
| 回测 | 回测运行、权益曲线、交易明细、报告 | 引入真实复权、停牌、涨跌停、港股手数 |
| 组合和风控 | 组合、账户、现金、持仓、风险规则、风险结果 | 扩展数据质量、公告、QMT 同步和实盘风控 |
| 订单 | 订单草稿、人工确认、幂等提交、模拟成交、审计 | 扩展到 QMT preview、submit、cancel 和回报同步 |
| 券商安全 | `BrokerAdapter`、Paper adapter、安全门、紧急停止 | 新增 `qmt` adapter 和独立 Bridge |
| 复盘归因 | 日复盘、单笔复盘、月报、绩效归因 | 引入 LLM 复盘草稿和滑点归因 |
| 部署 | 生产 Dockerfile、Caddy、Prometheus、Grafana、备份脚本 | 增加 worker、scheduler、MinIO、ClickHouse、qmt-bridge 运行手册 |

### 2.2 当前明确缺口

| 缺口 | 当前状态 | V1 要求 |
| --- | --- | --- |
| 真实数据源 | 只有 CSV provider 和 fixture 导入 | TuShare、AKShare、巨潮、HKEXnews、FRED、GDELT、EIA 等真实 provider |
| 数据任务系统 | `IngestionJob` 能记录导入任务，但没有统一任务编排 | provider registry、job registry、重试、调度、运行日志、任务状态页 |
| 数据质量 | 已有 OHLC 和缺失交易日检查 | 增加重复、停牌、涨跌停、复权、跨源差异、异常成交量、数据新鲜度 |
| 公告 | 新闻公告混在 `NewsArticle`，CSV 导入 | 独立 `Announcement`、原文归档、文本解析、LLM 结构化摘要 |
| 港股 | 架构预留，不完整适配 | 五位代码、HKD、lot size、T+0、T+2、HKEXnews、CCASS 预留 |
| 宏观 | 尚无宏观事件和指标域 | 宏观指标库、事件日历、海外市场和政策雷达 |
| LLM | 尚无 gateway 和分析结果表 | OpenAI-compatible provider、prompt 版本、结构化结果、成本、缓存、审核 |
| miniQMT | 当前是 paper/simulated broker adapter | 独立 Windows qmt-bridge，账户/资金/持仓/委托/成交/下单 |
| 看板 | 有基础页面，部分页面仍是准备态文案和固定默认值 | 多层级真实看板，消除开发痕迹和固定样本假象 |
| 运维 | 已有部署基线 | 增加 worker/scheduler 运行状态、数据源健康、LLM 成本、QMT 心跳、备份 manifest |

### 2.3 前端生产化问题清单

当前前端已经不是“Lorem ipsum”式 Demo，但仍有 V1 必须清理的实用性问题：

- `/market-data` 文案曾说明“固定样本行情”和“开发存储”，V1-M1 已改为真实任务和质量问题视图。
- `/orders`、`/backtests`、`/market-data` 曾使用 `CN` 和 `600000.SS` 作为表单默认值，V1-M1 已移除关键默认样本值。
- `AppShell` 顶部导航曾是静态文字，V1-M1 已改为链接导航。
- `dashboard` 仍是基础状态页，不是“今日投资驾驶舱”。
- 部分页面仍需要继续替换为真实状态、权限、数据源和任务入口。
- 页面状态主要覆盖 loading/error/empty/success，V1 需要补齐 stale、partial、permission_denied、data_quality_issue。

## 3. V1 范围和非目标

### 3.1 V1 必须完成

- A 股真实数据接入：证券主数据、交易日历、日 K、复权、基础财务。
- A 股公告接入：巨潮资讯为核心源，交易所公告作为补充。
- 港股真实适配：主数据、日 K、公告、代码、币种、每手股数。
- 宏观与海外监控：利率、汇率、能源、海外指数、主要央行会议、国际事件。
- DataHub：统一 provider、job、lineage、quality、retry 和 health。
- LLM Gateway：结构化分析结果、prompt 版本、成本、缓存、审核。
- miniQMT Bridge：独立 Windows 服务，只读同步优先，受控下单其次。
- 交易闭环：信号、订单计划、风控、人工确认、QMT 提交、回报、复盘。
- 多层级看板：今日驾驶舱、宏观、中观、股票画像、策略、组合、交易、复盘、系统健康。
- 全量测试和运维手册：关键路径必须有自动化测试、日志、审计和失败恢复。

### 3.2 V1 不做

- 高频交易、tick 级套利和盘口微结构策略。
- 绕过风控的自动下单。
- LLM 直接下单、修改风控规则或给出不可审计的交易指令。
- 只依赖单一数据源的实盘关键决策。
- 无法复现的数据、回测或策略运行。
- 面向多人 SaaS 的复杂租户体系。

## 4. V1 架构落地

### 4.1 目标运行时

```text
Next.js Web
  -> typed API client
    -> FastAPI API
      -> auth / datahub / market / announcements / news / macro / llm
      -> strategies / backtesting / portfolio / risk / orders / brokers / reviews
      -> PostgreSQL
      -> Redis
      -> ClickHouse profile
      -> MinIO profile
      -> provider clients
      -> qmt client

Worker
  -> data sync / quality / strategy / llm / report jobs

Scheduler
  -> cron-like job dispatch

qmt-bridge
  -> Windows host / MiniQMT / XtQuant / xtdata / xttrader

LLM Providers
  -> OpenAI-compatible base_url + api_key + model
```

### 4.2 代码组织原则

V1 不把所有新能力塞进 `services/` 的平铺目录。新增复杂域使用独立包目录，已有简单域保持原状：

```text
apps/api/app/datahub/
  providers/
  normalizers/
  validators/
  lineage/
  jobs/
  registry.py

apps/api/app/llm/
  providers/
  prompts/
  schemas.py
  gateway.py
  cost_control.py
  cache.py

apps/api/app/macro/
  providers/
  calendar.py
  impact_rules.py

apps/qmt_bridge/
  app/
    main.py
    xtdata_client.py
    xttrader_client.py
    account_sync.py
    order_service.py
    risk_proxy.py
    heartbeat.py
    config.py
  tests/
```

数据库模型继续放在 `apps/api/app/models/`，API router 继续放在 `apps/api/app/api/v1/`，Pydantic schema 继续放在 `apps/api/app/schemas/`。

### 4.3 标识和命名约定

当前后端主键使用 `String(36)` UUID。V1 新业务表继续沿用 UUID 字符串主键，避免和现有模型混用 `BIGSERIAL` 造成迁移和引用风格分裂。ClickHouse 或外部分析表可以使用自增、复合键或 MergeTree 排序键。

统一市场和证券代码：

| 类型 | 内部 market | symbol 示例 | 说明 |
| --- | --- | --- | --- |
| A 股 | `CN_A` | `000001.SZ`、`600000.SH`、`688001.SH`、`430001.BJ` | V1 迁移时兼容当前 `CN` 和 `600000.SS` |
| 港股 | `HK` | `00700.HK`、`09988.HK` | 保留五位补零 |
| A 股指数 | `CN_INDEX` | `000300.SH_INDEX` | 指数不混入股票市场 |
| 港股指数 | `HK_INDEX` | `HSI.HK_INDEX` | 预留 HSTECH 等 |
| 海外指数 | `GLOBAL_INDEX` | `SPX.US_INDEX`、`NDX.US_INDEX` | 仅用于宏观和外部环境 |

V1 第一阶段保留旧 `CN` 查询兼容层：

```text
CN + 600000.SS -> CN_A + 600000.SH
CN + 000001.SZ -> CN_A + 000001.SZ
```

兼容层只放在数据归一化和 API 输入适配中，core 层使用新标准代码。

## 5. DataHub 设计

### 5.1 目标

DataHub 是 V1 的地基。所有外部数据必须通过 provider 接入、标准化、校验、落地，再供页面、策略、LLM 和交易使用。

### 5.2 Provider 合约

当前 `DataProvider` 只有日 K 能力。V1 升级为按 dataset 运行的 provider：

```python
class DataProvider(Protocol):
    provider_code: str
    provider_type: str

    async def health_check(self) -> ProviderHealth: ...

    async def fetch(self, request: DataRequest) -> DataResult: ...

    async def normalize(self, result: DataResult) -> list[NormalizedRecord]: ...

    async def validate(
        self,
        records: list[NormalizedRecord],
        context: ValidationContext,
    ) -> ValidationReport: ...

    async def persist(
        self,
        records: list[NormalizedRecord],
        context: PersistContext,
    ) -> PersistResult: ...
```

核心约束：

- provider 不直接服务前端。
- provider 不绕过 `DataJob` 写核心表。
- provider 凭证只通过 env 或加密引用读取，不进入日志。
- provider 原始返回写 raw 层或对象存储引用，方便追溯。
- provider 失败必须形成 job error 和 provider health 状态。

### 5.3 新增和扩展数据表

沿用并扩展当前 `data_providers`：

```text
data_providers
  id
  code
  name
  provider_type
  config
  is_active
  priority
  markets
  rate_limit_per_min
  credentials_ref
  health_status
  last_success_at
  last_failure_at
  failure_reason
  created_at
  updated_at
```

新增 V1 job 表。当前 `ingestion_jobs` 可以迁移为兼容视图或保留给日 K 导入；V1 统一使用 `data_jobs`：

```text
data_jobs
  id
  job_code
  provider_code
  dataset
  market
  symbols
  job_type
  status
  started_at
  finished_at
  records_fetched
  records_inserted
  records_updated
  records_failed
  error_message
  params
  lineage
  created_at
```

新增数据质量问题表：

```text
data_quality_issues
  id
  dataset
  provider_code
  market
  symbol
  issue_type
  severity
  issue_date
  description
  evidence
  status
  resolved_by
  resolved_at
  created_at
```

新增血缘表：

```text
data_lineage_events
  id
  job_id
  dataset
  source_provider
  source_ref
  target_table
  target_ref
  transform_version
  input_hash
  output_hash
  created_at
```

### 5.4 数据分层

V1 使用四层数据：

| 层 | 说明 | 存储 |
| --- | --- | --- |
| raw | 外部源原样返回、文件、PDF、HTML、JSON payload | PostgreSQL JSONB、MinIO |
| staging | 字段初步标准化，但保留 provider 语义 | PostgreSQL |
| core | 统一业务含义，策略和画像主要读取 | PostgreSQL、ClickHouse |
| mart | 看板、报告、策略聚合结果 | PostgreSQL、ClickHouse |

第一阶段不强制所有表都建满四层，但每个 dataset 必须说明 raw、core 和 lineage 如何落地。

### 5.5 V1 第一批 Provider

| provider | provider_type | datasets | 优先级 | 说明 |
| --- | --- | --- | --- | --- |
| `tushare` | market_data | instruments、trade_calendar、daily_bar、adj_factor、finance_basic | 主源 | A 股日频主源 |
| `akshare` | market_data | daily_bar、hk_daily_bar、macro、quote_snapshot | 辅源 | 补充和校验，不做唯一实盘依据 |
| `cninfo` | announcement | cn_announcement、cn_report | 主源 | A 股公告主源 |
| `hkexnews` | announcement | hk_announcement、disclosure | 主源 | 港股公告主源 |
| `qmt_xtdata` | market_data | quote_snapshot、bars、instrument_meta | 交易源 | QMT 环境可用时用于账户侧校验 |
| `fred` | macro | macro_indicator | 主源 | 美国宏观指标 |
| `gdelt` | news_event | global_event、global_news | 雷达源 | 国际事件雷达 |
| `eia` | macro | energy_indicator | 主源 | 能源数据 |
| `manual_import` | local | csv、parquet、broker_statement | 辅源 | 本地导入和兜底 |

### 5.6 数据质量规则

日 K 必须检查：

- `OHLC_VALID`：`high >= open/close >= low`。
- `MISSING_TRADE_DATE`：开市日缺少记录。
- `DUPLICATE_BAR`：同一 provider 或 core 层重复记录。
- `VOLUME_AMOUNT_ANOMALY`：成交量或成交额极端异常。
- `PRICE_LIMIT_BREACH`：涨跌幅超过市场规则允许范围。
- `SUSPENSION_MISMATCH`：停牌期存在普通交易日行情。
- `ADJ_FACTOR_JUMP`：复权因子异常跳变。
- `CROSS_PROVIDER_PRICE_DIFF`：跨数据源收盘价差异超过阈值。
- `STALE_DATA`：超过数据新鲜度 SLA。

公告必须检查：

- `ANNOUNCEMENT_DUPLICATE`：同 source id、URL 或正文 hash 重复。
- `ANNOUNCEMENT_MISSING_ORIGINAL`：没有原文链接或对象存储引用。
- `ANNOUNCEMENT_PARSE_EMPTY`：PDF/HTML 解析正文为空。
- `ANNOUNCEMENT_SYMBOL_UNMATCHED`：公告无法映射到证券。

交易前阻断规则：

```text
severity=error 且 dataset in market/trading/announcement
  -> risk status BLOCK

severity=warning 且和订单 symbol 相关
  -> risk status REVIEW 或 WARN
```

## 6. A 股和港股真实适配

### 6.1 Instrument 扩展

当前 `Instrument` 已有市场、交易所、证券基础字段。V1 需要补齐：

- `canonical_symbol`：标准代码。
- `legacy_symbols`：历史兼容代码，如 `600000.SS`。
- `currency`：A 股 CNY，港股 HKD。
- `lot_size`：港股按证券变动。
- `tick_size`：按市场规则和价位段。
- `board`：主板、创业板、科创板、北交所、港股主板等。
- `status`：上市、停牌、退市、暂停上市、风险警示。
- `list_date`、`delist_date`。
- `timezone`：交易时区。
- `source` 和 `source_updated_at`。

### 6.2 MarketRule 扩展

当前 `MarketRule` 已支持规则版本。V1 将规则类型标准化：

```text
trading_session
lot_size
tick_size
price_limit
t_plus_rule
settlement_rule
auction_rule
fee_rule
stamp_duty_rule
short_sell_rule
suspension_rule
```

策略、回测、风控和订单都通过规则服务读取生效规则：

```text
resolve_market_rule(market, exchange, board, rule_type, trade_date)
```

### 6.3 A 股必备规则

- T+1 可卖。
- 100 股一手。
- 主板、创业板、科创板、北交所涨跌停差异。
- ST 和退市风险标识。
- 新股上市特殊规则。
- 停复牌。
- 现金冻结和可用现金。
- ETF、可转债预留。

### 6.4 港股必备规则

- 五位补零代码。
- 不同股票不同每手股数。
- T+0 买卖。
- T+2 结算。
- HKD 计价。
- 连续交易、午休、收市竞价。
- 半日市、台风黑雨预留。
- CCASS 和披露权益预留。

## 7. 公告和新闻系统

### 7.1 域拆分

当前 `NewsArticle` 可以继续承载普通新闻和轻量公告摘要。V1 增加独立 `Announcement` 域，用于法定公告、PDF/HTML 原文和 LLM 结构化分析。

新增表：

```text
announcements
  id
  market
  symbol
  company_name
  source
  source_announcement_id
  title
  category
  published_at
  original_url
  object_key
  raw_text
  normalized_text
  content_hash
  llm_summary
  event_type
  importance
  sentiment
  status
  created_at
  updated_at
```

新增关联表：

```text
announcement_instrument_links
  id
  announcement_id
  market
  symbol
  relation_type
  confidence
  created_at
```

### 7.2 原文归档

公告原文必须落地：

```text
MinIO bucket: wealth-quant-raw
object_key: announcements/{source}/{yyyy}/{mm}/{source_announcement_id}.{ext}
```

如果 MinIO 未启用，开发环境可落本地目录：

```text
storage/raw/announcements/{source}/{yyyy}/{mm}/
```

对象存储引用写入 `object_key`，原文 URL 写入 `original_url`。

### 7.3 新闻事件

普通新闻升级为 `news_events` mart，用于宏观、行业和个股事件流：

```text
news_events
  id
  source
  title
  url
  published_at
  language
  region
  event_type
  related_markets
  related_sectors
  related_symbols
  summary
  sentiment
  importance
  credibility_score
  raw_payload
  llm_result_id
  created_at
```

`NewsArticle` 可以作为 source document/article 层保留，`news_events` 是供看板和策略使用的标准事件层。

## 8. 宏观和海外监控

### 8.1 目标

宏观模块为 A 股和港股提供外部环境判断，不直接扩展为美股交易系统。

覆盖主题：

- 美国利率、通胀、就业、美债收益率。
- 美元指数、人民币汇率、港币联系汇率。
- 全球主要股指。
- 原油、天然气、黄金、铜等商品。
- 美联储、ECB、BOJ、BOE、PBOC 事件日历。
- 国际贸易、产业政策、监管、地缘冲突。

### 8.2 核心表

```text
macro_indicators
  id
  provider_code
  indicator_code
  name
  region
  country
  unit
  frequency
  source_url
  latest_value
  latest_date
  updated_at
```

```text
macro_indicator_points
  id
  indicator_id
  period_date
  value
  revised_value
  raw_payload
  created_at
```

```text
macro_events
  id
  event_date
  region
  country
  event_type
  title
  source
  source_url
  importance
  expected_impact
  actual_impact
  related_assets
  related_sectors
  llm_summary
  status
  created_at
```

### 8.3 影响映射

宏观影响不允许完全交给 LLM 自由发挥。V1 建立规则库：

```text
macro_impact_rules
  id
  rule_code
  trigger
  impacted_markets
  impacted_sectors
  impacted_factors
  direction
  severity
  explanation_template
  effective_from
  effective_to
```

LLM 只负责解释和归纳，结构化影响由规则库先给出。

## 9. LLM Gateway

### 9.1 设计边界

LLM 是分析基础设施，不是交易执行者。

硬规则：

- LLM 不允许直接调用下单接口。
- LLM 不允许修改风控规则。
- LLM 不允许绕过用户确认。
- LLM 输出必须结构化保存。
- LLM 输出必须带 provider、model、prompt_version、输入引用和证据。
- 高风险分析必须进入 REVIEW 或人工复核。

### 9.2 Provider 配置

```text
llm_providers
  id
  provider_code
  provider_name
  base_url
  api_key_ref
  enabled
  default_model
  supports_streaming
  supports_json_mode
  supports_tool_calling
  max_context_tokens
  created_at
```

业务代码只依赖 OpenAI-compatible 抽象：

```text
provider_code + model + messages + response_schema
```

### 9.3 分析结果

```text
llm_analysis_results
  id
  task_type
  provider_code
  model
  prompt_version
  input_ref
  output_json
  confidence
  evidence
  status
  reviewed_by
  reviewed_at
  cost_tokens_input
  cost_tokens_output
  cost_amount
  created_at
```

### 9.4 第一批任务

| task_type | 输入 | 输出用途 |
| --- | --- | --- |
| `announcement_summary` | 公告标题、正文、公司、行情、持仓 | 公告摘要、事件类型、风险点 |
| `news_event_classification` | 新闻标题、正文、来源 | 新闻事件流、宏观看板 |
| `stock_risk_analysis` | 股票画像、公告、新闻、持仓、行情 | 股票详情风险提示 |
| `strategy_signal_explain` | 策略信号、因子、行情、公告 | 策略看板和订单计划解释 |
| `macro_event_impact` | 宏观事件、指标、影响规则 | 宏观摘要 |
| `daily_report` | 市场、组合、信号、风险、公告 | 今日日报 |
| `review_assistant` | 订单、成交、行情、计划、复盘 | 复盘草稿 |

### 9.5 Prompt 版本管理

Prompt 文件放在：

```text
apps/api/app/llm/prompts/
  announcement_summary.v1.yaml
  news_event_classification.v1.yaml
  stock_risk_analysis.v1.yaml
  strategy_signal_explain.v1.yaml
  macro_event_impact.v1.yaml
  daily_report.v1.yaml
  review_assistant.v1.yaml
```

每个 prompt 必须声明：

```yaml
prompt_code: announcement_summary
version: v1
task_type: announcement_summary
output_schema: AnnouncementSummaryResult
requires_evidence: true
forbidden_actions:
  - submit_order
  - modify_risk_rule
  - bypass_approval
```

## 10. miniQMT Bridge

### 10.1 部署边界

`qmt-bridge` 不放进主 Linux Docker 服务。它运行在 Windows 主机或 Windows 虚拟机，依赖已登录的 MiniQMT 客户端和 XtQuant。

```text
Linux 主系统
  FastAPI API
  PostgreSQL / Redis / MinIO / ClickHouse
  HTTPS internal call

Windows qmt-bridge
  MiniQMT client
  XtQuant / xtdata / xttrader
  qmt-bridge FastAPI service
```

### 10.2 Bridge API

qmt-bridge 对主系统暴露：

```text
GET  /qmt/health
GET  /qmt/accounts
GET  /qmt/accounts/{account_id}/cash
GET  /qmt/accounts/{account_id}/positions
GET  /qmt/accounts/{account_id}/orders
GET  /qmt/accounts/{account_id}/trades

POST /qmt/orders/preview
POST /qmt/orders/submit
POST /qmt/orders/cancel
GET  /qmt/orders/{broker_order_id}

GET  /qmt/market/snapshot
GET  /qmt/market/bars
POST /qmt/market/subscribe
```

### 10.3 主系统 BrokerAdapter

主系统新增 `QmtBrokerAdapter`，它只调用 qmt-bridge，不直接 import XtQuant：

```text
apps/api/app/orders/qmt.py
  QmtBrokerAdapter
  QmtBridgeClient
  QmtOrderMapper
```

主系统负责：

- 用户、组合、订单计划和风控。
- broker safety gate。
- qmt-bridge token、URL 和 mTLS 配置。
- 本地订单状态和审计。
- QMT 回报同步和差异检测。

Bridge 负责：

- MiniQMT 连接。
- 账户、资金、持仓、委托、成交查询。
- 订单 preview、submit、cancel。
- 心跳和 XtQuant 错误归一化。

### 10.4 订单状态映射

V1 使用扩展订单生命周期：

```text
SIGNAL_CREATED
ORDER_PLAN_CREATED
LOCAL_RISK_CHECKED
QMT_PREVIEWED
WAITING_USER_CONFIRM
APPROVED
SUBMITTED_TO_QMT
BROKER_ACCEPTED
PARTIALLY_FILLED
FILLED
RECONCILED
REVIEW_REQUIRED
```

失败状态：

```text
RISK_BLOCKED
QMT_OFFLINE
BROKER_REJECTED
ORDER_TIMEOUT
CANCELLED
MANUAL_REJECTED
SYNC_MISMATCH
```

当前 `OrderPlan`、`Order` 和 `Trade` 可复用，但需要新增：

- `broker_order_id`。
- `broker_status`。
- `submitted_payload`。
- `broker_raw_response`。
- `last_reconciled_at`。
- `sync_mismatch_reason`。

### 10.5 实盘默认配置

V1 默认配置：

```yaml
trading:
  live_enabled: false
  qmt_enabled: true
  require_manual_approval: true
  require_2fa_for_live_order: true
  max_order_amount_without_extra_confirm: 20000
  max_daily_order_count: 20
  block_if_data_quality_issue: true
  block_if_qmt_sync_stale_seconds: 30
```

任何 `production + qmt` 下单必须满足：

```text
BROKER_LIVE_TRADING_ENABLED=true
global emergency_stop=false
portfolio emergency_stop=false
adapter qmt emergency_stop=false
订单计划已风控
BLOCK 不存在
WARN 已填写理由
账户同步未过期
用户人工确认
幂等键存在
```

## 11. 风控系统 V1

### 11.1 新增风控规则

在当前 cash_check 基础上增加：

| rule_code | 阻断级别 | 说明 |
| --- | --- | --- |
| `TRADING_DAY_CHECK` | BLOCK | 非交易日禁止普通股票下单 |
| `TRADING_SESSION_CHECK` | BLOCK/WARN | 非交易时段禁止或提示 |
| `SUSPENSION_CHECK` | BLOCK | 停牌禁止交易 |
| `PRICE_LIMIT_CHECK` | BLOCK | 涨停追买、跌停强卖阻断 |
| `T_PLUS_ONE_SELL_CHECK` | BLOCK | A 股当日买入不可卖 |
| `LOT_SIZE_CHECK` | BLOCK | 数量不满足市场手数 |
| `CASH_AVAILABLE_CHECK` | BLOCK | 可用现金不足 |
| `POSITION_AVAILABLE_CHECK` | BLOCK | 可卖数量不足 |
| `SINGLE_POSITION_LIMIT` | WARN/BLOCK | 单票仓位上限 |
| `INDUSTRY_EXPOSURE_LIMIT` | WARN/BLOCK | 行业仓位上限 |
| `STRATEGY_CAPITAL_LIMIT` | WARN/BLOCK | 策略资金上限 |
| `DRAWDOWN_CIRCUIT_BREAKER` | BLOCK | 回撤熔断 |
| `DATA_QUALITY_BLOCK` | BLOCK | 关键数据质量异常 |
| `MAJOR_NEGATIVE_ANNOUNCEMENT` | REVIEW/BLOCK | 重大负面公告未处理 |
| `LLM_REVIEW_REQUIRED` | REVIEW | 高风险 LLM 分析未复核 |
| `QMT_SYNC_STALE` | BLOCK | QMT 账户同步过期 |

### 11.2 风控结果语义

```text
PASS
  允许进入下一步

WARN
  可以继续，但人工确认必须填写原因

REVIEW
  不允许自动提交，必须人工复核后重新检查

BLOCK
  禁止交易，不允许绕过
```

当前订单批准逻辑已经支持 `PASS/WARN/BLOCK`，V1 需要补齐 `REVIEW` 并明确 UI 状态。

## 12. 策略 V1

### 12.1 第一批策略

| strategy_code | 目标 | 数据依赖 |
| --- | --- | --- |
| `trend_quality_v1` | 趋势质量和回撤控制 | daily_bar、adj_factor、volume、announcement risk |
| `valuation_repair_v1` | 低估值修复 | finance_basic、valuation、dividend、buyback、price |
| `announcement_event_v1` | 公告事件驱动 | announcement、llm_analysis、price reaction |
| `macro_tailwind_v1` | 宏观顺风 | macro_events、fx、rates、sector mapping |
| `portfolio_rebalance_v1` | 组合再平衡 | positions、risk_rules、cash、drawdown |

### 12.2 信号扩展

当前 `Signal.details` 可以保存结构化原因。V1 增加标准字段：

- `target_weight`。
- `expected_holding_days`。
- `risk_flags`。
- `llm_explanation_ref`。
- `data_snapshot_ref`。
- `blocked_reason`。

信号进入订单计划的规则：

```text
Signal.status=active
  -> strategy permits order plan
  -> data snapshot is fresh
  -> no blocking data quality issue
  -> order plan created with source_type=strategy_signal
```

LLM 只能解释信号，不生成信号本身。

## 13. 看板 V1

### 13.1 页面架构

V1 首页不再是基础 health dashboard，而是“今日投资驾驶舱”。

认证后主页面：

```text
/dashboard        今日投资驾驶舱
/macro            宏观与海外雷达
/markets          市场、中观、行业、资金
/instruments      证券列表和股票画像入口
/instruments/[market]/[symbol]  股票画像
/watchlists       自选股和关注标签
/announcements    公告雷达
/news             新闻事件流
/strategies       策略信号和解释
/backtests        回测中心
/portfolio        组合持仓
/risk             风控中心
/orders           交易计划和订单确认
/reviews          复盘
/llm              LLM 分析中心
/data             数据源、任务和质量
/brokers          QMT 和券商状态
/system           系统健康
```

旧 `/market-data` 可保留为 `/data/market-bars` 子视图或重定向。

### 13.2 通用页面状态

所有业务页面必须显式处理：

```text
loading
empty
error
stale
success
partial
permission_denied
data_quality_issue
```

状态展示必须给出下一步动作：

- 重新同步。
- 查看任务日志。
- 查看数据质量问题。
- 切换数据源。
- 请求权限。
- 进入人工复核。

### 13.3 今日投资驾驶舱

桌面端模块：

- 市场状态：A 股、港股、海外、汇率、利率。
- 组合状态：净值、当日盈亏、仓位、现金、最大回撤。
- 待处理：订单、风控、公告、LLM review、数据质量问题。
- 策略：最新信号、信号解释、冲突信号。
- 重要事件：公告、宏观、新闻、行业。
- 今日计划：建议阅读、建议复核、建议交易计划。

移动端模块：

- 今日盈亏。
- 当前仓位。
- 最大风险提示。
- 待确认订单。
- 重要公告。
- 策略信号。
- 宏观风险。
- 写复盘入口。

## 14. API 规划

V1 保留当前 `/api/v1` 前缀，并新增以下端点。

### 14.1 DataHub

```text
GET  /api/v1/data/providers
POST /api/v1/data/providers/{code}/health-check
GET  /api/v1/data/jobs
POST /api/v1/data/jobs/run
GET  /api/v1/data/quality/issues
POST /api/v1/data/quality/issues/{issue_id}/resolve
GET  /api/v1/data/lineage
```

### 14.2 公告和新闻事件

```text
GET  /api/v1/announcements
GET  /api/v1/announcements/{announcement_id}
POST /api/v1/announcements/{announcement_id}/analyze

GET  /api/v1/news/events
GET  /api/v1/news/events/{event_id}
POST /api/v1/news/events/{event_id}/analyze
```

### 14.3 宏观

```text
GET /api/v1/macro/overview
GET /api/v1/macro/events
GET /api/v1/macro/indicators
GET /api/v1/macro/indicators/{indicator_code}/points
GET /api/v1/macro/fx
GET /api/v1/macro/global-markets
```

### 14.4 LLM

```text
GET  /api/v1/llm/providers
POST /api/v1/llm/providers/{provider_code}/health-check
POST /api/v1/llm/analyze/announcement
POST /api/v1/llm/analyze/news-event
POST /api/v1/llm/analyze/stock
POST /api/v1/llm/analyze/strategy-signal
POST /api/v1/llm/reports/daily
GET  /api/v1/llm/results
POST /api/v1/llm/results/{result_id}/review
```

### 14.5 QMT

主系统 API：

```text
GET  /api/v1/broker/qmt/health
GET  /api/v1/broker/qmt/accounts
GET  /api/v1/broker/qmt/positions
GET  /api/v1/broker/qmt/cash
GET  /api/v1/broker/qmt/orders
GET  /api/v1/broker/qmt/trades

POST /api/v1/trading/order-plans
POST /api/v1/trading/order-plans/{plan_id}/risk-check
POST /api/v1/trading/order-plans/{plan_id}/preview
POST /api/v1/trading/order-plans/{plan_id}/approve
POST /api/v1/trading/order-plans/{plan_id}/submit
POST /api/v1/trading/orders/{order_id}/cancel
POST /api/v1/trading/orders/{order_id}/reconcile
```

当前 `/api/v1/orders/*` 保留，V1 可逐步增加 `/api/v1/trading/*` 作为更贴近交易闭环的聚合入口。

## 15. 任务调度

V1 增加 worker 和 scheduler，第一阶段可用进程内调度或 CLI 驱动，第二阶段引入 Redis 队列。

建议任务：

| 时间 | job_code | 说明 |
| --- | --- | --- |
| 08:00 | `macro_morning_sync` | 宏观、外汇、海外市场、隔夜新闻 |
| 08:30 | `announcement_morning_sync` | A/H 重点公告 |
| 09:00 | `pre_market_risk_check` | 组合、资金、持仓、风险 |
| 盘中 5-15 分钟 | `watchlist_intraday_monitor` | 自选股行情、公告、新闻 |
| 15:30 | `cn_close_broker_sync` | A 股收盘后订单和持仓同步 |
| 16:15 | `cn_daily_bar_sync` | A 股日线和数据质量 |
| 17:00 | `strategy_signal_run` | 因子计算和信号生成 |
| 18:00 | `hk_close_sync` | 港股收盘后数据同步 |
| 20:00 | `daily_report_generate` | 日报、摘要、复盘模板 |
| 23:00 | `global_market_sync` | 海外、外汇和宏观事件 |
| 凌晨 | `maintenance_backup_quality` | 备份、数据校验、低优先级回测 |

所有任务都必须形成：

- job record。
- structured log。
- success/failure status。
- retry count。
- affected records。
- next action。

## 16. 测试和验收

### 16.1 后端测试

新增测试文件建议：

```text
apps/api/tests/test_datahub_provider_contract.py
apps/api/tests/test_datahub_jobs_api.py
apps/api/tests/test_data_quality_rules.py
apps/api/tests/test_announcements_models.py
apps/api/tests/test_announcements_api.py
apps/api/tests/test_macro_models.py
apps/api/tests/test_macro_api.py
apps/api/tests/test_llm_gateway.py
apps/api/tests/test_llm_api.py
apps/api/tests/test_qmt_adapter.py
apps/api/tests/test_qmt_api.py
apps/api/tests/test_trading_risk_rules.py
```

每个真实 provider 必须有：

- contract test：字段归一化不破坏核心 schema。
- parser fixture：保存脱敏样例响应。
- failure test：超时、限流、字段缺失、凭证缺失。
- quality test：异常数据形成质量问题。

### 16.2 前端测试

新增测试文件建议：

```text
apps/web/src/features/data/data-center.test.tsx
apps/web/src/features/announcements/announcement-radar.test.tsx
apps/web/src/features/macro/macro-dashboard.test.tsx
apps/web/src/features/llm/llm-center.test.tsx
apps/web/src/features/qmt/qmt-status.test.tsx
apps/web/src/features/dashboard/today-dashboard.test.tsx
```

必须覆盖：

- 无真实数据时不显示假图表。
- stale 数据显示最后同步时间和重新同步入口。
- data quality issue 阻断交易按钮。
- QMT 离线时不能提交真实订单。
- LLM 高风险分析进入人工复核。
- 移动端订单确认仍需要清晰风险展示。

### 16.3 端到端验收

V1 验收路径：

```text
同步真实 A 股日 K
  -> 数据质量通过
  -> 股票画像显示真实行情
  -> 同步真实公告
  -> LLM 生成公告摘要
  -> 策略基于真实日 K 生成信号
  -> 信号生成订单计划
  -> 风控通过或拦截
  -> QMT preview
  -> 人工确认
  -> QMT submit
  -> 同步成交
  -> 组合更新
  -> 复盘草稿生成
```

每个箭头都必须有日志、状态和错误处理。

## 17. V1 里程碑

### V1-M1 前端生产化和 DataHub 骨架

目标：

- 删除前端固定样本和开发态文案。
- 建立 DataHub provider/job/quality/lineage 表和 API。
- 数据中心页面按数据项、数据源、同步运行记录拆分职责，可查看来源选择、数据源健康、任务和质量问题。

当前进度：

- 已新增 `DataProviderHealth`、`DataJob`、`DataQualityIssue`、`DataLineageEvent` 和迁移 `20260517_0013_datahub`。
- 已新增 `/api/v1/data/overview`、`/api/v1/data/dimensions`、`/api/v1/data/providers`、`/api/v1/data/jobs`、`/api/v1/data/quality/issues` 和 `/api/v1/data/lineage` 等认证端点。
- 已新增前端 `/data` 数据中心页面，并重组为数据项管理、数据源管理、同步与运行记录。
- 已清理 `/market-data` 固定样本展示，订单和回测表单不再预填固定市场和证券。

验收：

- 前端不再展示固定样本行情。
- `/api/v1/data/providers`、`/api/v1/data/jobs`、`/api/v1/data/quality/issues` 可用。
- 旧 `market-data` API 仍兼容。

### V1-M2 A 股真实行情

目标：

- TuShare provider。
- AKShare provider。
- A 股证券、交易日历、日 K、复权因子。
- 数据质量规则扩展。

验收：

- 股票画像展示真实 A 股日 K。
- 自选股展示真实价格和最后更新时间。
- 策略可基于真实日 K 运行。

当前收口状态 2026-05-17：

- TuShare/AKShare provider skeleton、fixture normalizer、日 K执行器、质量规则、复权因子和基础财务模型已完成。
- `POST /api/v1/data/jobs/run` 可同步执行 `provider_code=tushare` + `dataset=cn_a_daily_bars`。
- `/data` 数据中心提供手动 A 股日 K同步入口，并显示任务和开放质量问题。
- 股票画像和自选股已展示 freshness / quality 摘要。
- V1-M2 运行手册见 `docs/datahub_v1_m2_runbook.md`。
- 后续调度器、provider 长周期联调、lineage drill-down 和 issue resolution workflow 进入 V1-M2 后续增强或 V1-M3 前置工作。

### V1-M3 A 股公告

目标：

- 巨潮 provider。
- 公告表、原文归档、文本解析。
- 公告雷达和股票公告时间线。
- 公告 LLM 摘要接口骨架。

验收：

- 股票画像看到真实公告。
- 公告详情有原文、解析文本和来源。
- 重大公告进入待处理事项。

### V1-M4 港股数据和公告

目标：

- HKEXnews provider。
- 港股主数据、lot size、HKD、T+0/T+2 规则。
- 港股日 K provider。

验收：

- `00700.HK`、`09988.HK` 股票画像可用。
- 港股公告可查。
- 港股订单风控检查 lot size。

### V1-M5 宏观和海外监控

目标：

- FRED、GDELT、EIA provider。
- 主要央行事件日历。
- 宏观事件和指标表。
- 宏观看板。

验收：

- 首页显示宏观风险摘要。
- 宏观看板显示利率、汇率、能源和海外事件。
- 规则库给出 A/H 影响方向。

### V1-M6 LLM Gateway

目标：

- OpenAI-compatible provider。
- LLM provider 配置、prompt 版本、结果表。
- 公告摘要、新闻分类、股票风险、策略解释、日报。

验收：

- LLM 输出结构化落库。
- 输出带来源、模型、prompt 版本和时间戳。
- LLM 无法直接调用下单或修改风控。

### V1-M7 miniQMT 只读同步

目标：

- qmt-bridge 服务。
- QMT health、accounts、cash、positions、orders、trades。
- 主系统 qmt adapter 只读同步。

验收：

- 系统能看到真实 QMT 账户状态。
- 账户、资金、持仓和成交可同步。
- QMT 同步过期会触发风控阻断。

### V1-M8 miniQMT 受控下单

目标：

- QMT order preview、submit、cancel。
- 本地风控 + QMT 预检查 + 券商回报校验。
- 订单状态同步和 reconciliation。

验收：

- 可创建订单草稿。
- 人工确认后提交 QMT。
- 废单、部分成交、全部成交能同步。

### V1-M9 交易闭环和复盘

目标：

- 策略信号生成订单计划。
- 订单、成交、组合、归因、复盘联动。
- LLM 复盘草稿。

验收：

- 从信号到成交到复盘形成完整链路。
- 每一步有审计和异常状态。
- 滑点和收益影响可查看。

### V1-M10 看板全面升级和运营完善

目标：

- 今日驾驶舱、宏观、中观、股票画像、策略、组合、交易、复盘、系统健康。
- 移动端核心路径。
- 备份、恢复、监控、告警和运行手册。

验收：

- 每天打开首页能回答“今天要不要动”。
- 系统健康页能回答“数据、LLM、QMT、备份是否正常”。

## 18. 开发顺序建议

推荐顺序：

```text
1. 清理前端生产化问题
2. 建 DataHub 骨架
3. 接 TuShare + AKShare
4. 接巨潮公告
5. 接港股和 HKEXnews
6. 升级股票画像和自选股
7. 接宏观和海外事件
8. 建 LLM Gateway
9. qmt-bridge 只读同步
10. qmt-bridge 受控下单
11. 策略信号到订单计划
12. 风控、交易、成交、复盘闭环
13. 全面看板升级
14. 测试、部署、备份、监控完善
```

这一路线避免先做真实下单而数据和风控未成熟，也避免先做华丽看板而底层没有真实数据。

## 19. 发布门槛

V1 不按功能数量验收，按真实闭环验收：

### 数据门槛

- A 股真实日 K 可查。
- 港股真实日 K 可查。
- A/H 公告真实可查。
- 数据任务有日志。
- 数据缺失和质量问题能发现。
- 数据源健康状态可查看。

### 交易门槛

- miniQMT 能连接。
- 账户、资金、持仓、委托、成交能同步。
- 订单草稿能创建。
- 风控能拦截。
- 人工确认能提交。
- 成交后能复盘。

### AI 门槛

- 公告能摘要。
- 新闻能分类。
- 宏观事件能解释。
- 股票风险能提示。
- 策略信号能解释。
- 日报能生成。
- LLM 输出可追溯和可人工反馈。

### 看板门槛

- 首页能回答“今天要不要动”。
- 宏观看板能回答“外部环境如何”。
- 中观看板能回答“哪些行业强弱”。
- 股票画像能回答“这只股票发生了什么”。
- 策略看板能回答“为什么出现信号”。
- 组合看板能回答“风险在哪里”。
- 交易看板能回答“订单执行如何”。
- 复盘看板能回答“哪里做错了”。

## 20. 风险和控制

| 风险 | 控制 |
| --- | --- |
| 数据源不稳定 | 多源校验、健康状态、任务重试、数据质量阻断 |
| API 凭证泄漏 | env/secret ref、脱敏日志、权限隔离 |
| LLM 幻觉 | 结构化 schema、证据引用、置信度、人工复核 |
| QMT 离线或状态滞后 | 心跳、同步新鲜度、过期阻断 |
| 误下单 | 默认关闭实盘、人工确认、幂等键、风控 BLOCK 不可绕过 |
| 前端误导 | 真实空态、stale 标识、最后更新时间、禁用假图表 |
| 回测不可复现 | 数据版本、复权版本、规则版本、策略版本和参数快照 |
| 运维不可恢复 | 备份 manifest、恢复演练、健康检查和监控告警 |

## 21. 文档维护规则

- V1 每个里程碑完成后更新本文件的“当前开发情况”和“里程碑验收”。
- API 变更同步更新 `docs/api.md`。
- 测试命令和验收结果同步更新 `docs/testing.md`。
- 部署和运维变更同步更新 `docs/deployment.md`。
- 实施计划保存在 `docs/superpowers/plans/2026-05-17-v1-productization.md`，开发时按任务勾选。
