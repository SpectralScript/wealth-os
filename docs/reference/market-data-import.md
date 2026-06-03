# 市场主数据导入

更新时间：2026-06-03
当前状态：V0 基础框架能力，M2 已纳入 `v0.13.0` 基线；V1 可继续复用该导入格式作为 DataHub 真实数据前的基础种子能力

本文件记录 V0 市场与证券主数据的 CSV 导入格式。文档说明使用中文；CSV 文件名、字段名、enum/code 值保持英文，方便和 API、数据库模型一致。

## 导入命令

在 `apps/api` 目录执行：

```bash
uv run python -m app.cli.market_import --input-dir /path/to/market-csv
```

如需指定数据库：

```bash
uv run python -m app.cli.market_import \
  --input-dir /path/to/market-csv \
  --database-url sqlite:///./wealth_quant.db
```

如需只校验和查看摘要、不写入数据库：

```bash
uv run python -m app.cli.market_import \
  --input-dir /path/to/market-csv \
  --dry-run
```

命令会按固定顺序导入下列文件。文件不存在时跳过，存在时逐行导入。服务层执行幂等 upsert，重复执行不会创建重复市场、交易所、证券、日历、时段或规则版本。

```text
markets.csv
exchanges.csv
instruments.csv
market_calendars.csv
market_sessions.csv
market_rules.csv
```

导入失败时事务会回滚，错误 message 使用中文，并保留出错文件名、CSV 行号和英文字段名。

仓库内提供了一份可运行示例 fixture：

```text
apps/api/tests/fixtures/market_master_csv
```

可以用它快速试运行：

```bash
cd apps/api
uv run python -m app.cli.market_import \
  --input-dir tests/fixtures/market_master_csv \
  --dry-run
```

## markets.csv

字段：

```text
code,name,currency,timezone
```

示例：

```csv
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
HK,Hong Kong,HKD,Asia/Hong_Kong
```

## exchanges.csv

字段：

```text
market_code,code,name
```

示例：

```csv
market_code,code,name
CN,SSE,Shanghai Stock Exchange
CN,SZSE,Shenzhen Stock Exchange
HK,HKEX,Hong Kong Exchanges
```

## instruments.csv

字段：

```text
market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
```

示例：

```csv
market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
CN,SSE,600000.SS,Pudong Development Bank,stock,100,0.01,listed
HK,HKEX,00700.HK,Tencent Holdings,stock,100,0.01,listed
```

同一市场下 `symbol` 唯一。重复导入会更新证券名称、交易所、类型、每手股数、最小报价单位和上市状态。

## market_calendars.csv

字段：

```text
market_code,trade_date,is_open,note
```

示例：

```csv
market_code,trade_date,is_open,note
CN,2026-05-14,true,regular trading day
CN,2026-05-15,false,holiday
```

`trade_date` 使用 `YYYY-MM-DD`。`is_open` 支持 `true`、`false`、`1`、`0`、`yes`、`no`。

## market_sessions.csv

字段：

```text
market_code,name,start_time,end_time,order
```

示例：

```csv
market_code,name,start_time,end_time,order
CN,continuous_am,09:30,11:30,1
CN,continuous_pm,13:00,15:00,2
HK,auction_open,09:00,09:30,1
HK,continuous_am,09:30,12:00,2
HK,continuous_pm,13:00,16:00,3
```

时间支持 `HH:MM` 或 `HH:MM:SS`。

## market_rules.csv

字段：

```text
market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
```

示例：

```csv
market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
CN,SSE,CN_A_MAIN_PRICE_LIMIT,2026-01-01,,"{""price_limit_pct"":0.1,""lot_size"":100}"
HK,,HK_T_PLUS_0_TRADE,1990-01-01,,"{""trade_cycle"":""T+0"",""day_trade_allowed"":true}"
```

`exchange_code` 可以为空，表示市场级规则。`effective_to` 可以为空，表示持续有效。`rules_json` 必须是 JSON object，不能是数组、字符串或数字。

## 验证命令

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py -q
uv run python -m app.cli.market_import --input-dir tests/fixtures/market_master_csv --dry-run
uv run ruff check app tests/test_market_master_data.py
uv run mypy app
```
