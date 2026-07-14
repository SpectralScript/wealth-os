# DataHub 运行手册

类型：运行手册
状态：维护中
最后核验：2026-07-14
适用范围：DataHub 配置、A 股启动、任务执行、数据项落库与排障

本手册用于把 DataHub 从空库或新环境推进到可运行、可验收、可排障的状态。基础 CSV/行情导入能力仍然保留；本文聚焦真实数据入口、数据项工作台、数据源工作台、运行记录、原始抓取和通用数据项落库。

## 范围

当前覆盖：

- TuShare provider 注册、配置、健康检查和 token 状态展示。
- AKShare supplemental provider 的本地可用性检查。
- A 股启动引导：证券主数据、交易日历、日 K、复权因子和基础财务。
- DataHub 任务：排队任务、立即执行任务、运行记录工作台。
- DataHub 质量问题和血缘。
- 股票投研原始抓取：raw snapshot、adapter 标准化和 `data_item_records` 落库。

当前不覆盖：

- 独立 scheduler / worker。
- 大规模生产批量调度策略。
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

- `/data`：DataHub 总入口。
- `/data/items`：数据项管理。
- `/data/sources`：数据源管理。
- `/data/runs`：同步与运行记录。

旧的查询参数式工作区入口只作为兼容跳转，不再作为文档推荐入口。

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
  -> cn_a_daily_bars
  -> cn_a_adj_factors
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

日期格式必须为 `YYYY-MM-DD`。日 K、交易日历和复权因子通常需要 `params.start` 和 `params.end`；基础财务通常需要 `symbols`。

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
