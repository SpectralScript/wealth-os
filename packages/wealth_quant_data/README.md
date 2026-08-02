# wealth-quant-data

`wealth_quant_data` 是 FastAPI 的薄 Python 客户端，适合 Agent、自动化脚本等平台外部调用。
它属于 FastAPI 接入方式，不是策略沙箱中的 `wealthquant` 包，也不会实现标准数据业务规则。
它只负责：

- 认证与 HTTP transport；
- 对目标 OpenAPI 契约的 typed request/response 投影；
- 保留完整 `QueryReceipt`；
- Arrow IPC 读取、确定性 hash 校验，以及可选的 Pandas/Polars 转换；
- 轮询异步 `DataRun`；
- 为 Agent 提供默认只读、有界且需要显式写权限确认的工具。

来源选择、质量门、Snapshot/Release 解析和 point-in-time 规则全部由服务端执行，SDK
不会实现第二套业务规则。

```python
from datetime import UTC, datetime

from wealth_quant_data import DataClient, DataScope, QueryRequest, SnapshotSelector

with DataClient(base_url="https://data.example.com", token="...") as client:
    result = client.query(
        QueryRequest(
            selector=SnapshotSelector.channel("cn_a_daily_bars", "research"),
            purpose="research",
            scope=DataScope(
                start=datetime(2025, 1, 1, tzinfo=UTC),
                end=datetime(2025, 12, 31, tzinfo=UTC),
                entity_ids=("instrument-id",),
            ),
            decision_time=datetime.now(UTC),
            semantics={"price_adjustment": "raw"},
            selected_fields=("instrument_id", "trade_date", "close"),
        )
    )
    print(result.receipt.snapshot_id, result.receipt.manifest_hash)
    frame = result.to_arrow()
```

`QueryResult.to_arrow()` 是 JSON preview 的便捷投影；服务端 `result_hash` 对应原始
Arrow 结果，不能用 JSON 往返后的推断 schema 复算。对 Arrow IPC 内容请使用
`read_verified_arrow_ipc(content, receipt)`，该函数会按服务端相同的 canonical
算法校验行数和 `result_hash`。

外部 Python 程序可通过 FastAPI client 读取标准数据：

```python
from wealth_quant_data import StandardDataFilter

# 浏览中低频量化标准数据目录；字段会声明类型、格式、可选值和允许的筛选操作
catalog = client.standard_data.list(search="市盈率")

# 日常读取：只拉取指定证券；有效期内直接返回数据库缓存
bars = client.standard_data.read(
    "cn_a_daily_bars",
    object_ids=("000001.SZ",),
    start=datetime(2025, 1, 1, tzinfo=UTC),
    end=datetime(2026, 1, 1, tzinfo=UTC),
    filters=(
        StandardDataFilter("trade_date", "gte", ("2025-07-01",)),
    ),
)
print(bars["cache_status"], bars["fresh_until"])

# 盘中行情每次直接调用固定来源，不写入数据库缓存
quotes = client.standard_data.live("live_cn_a_quotes", limit=500)
```

`read()` 默认使用 `if_stale`：相同对象和时间范围的缓存仍有效时不调用外部 API；
`cache_only` 只允许读缓存，`force` 用于明确的补数或强制刷新。证券、指数、基金和指标类
数据必须提供 `object_ids`，不会隐式拉取全市场。

筛选只接受目录字段契约声明的类型和操作：枚举值必须在 `allowed_values` 中，日期使用
`YYYY-MM-DD`，日期时间使用包含时区的 RFC 3339，布尔值必须使用 `True`/`False` 而不是
文本。`in` 可提供多个值，其他操作只接收一个值。

每项标准数据的外部来源、原始 API、字段归属、缓存范围和有效期由服务端目录固定。SDK
不允许策略临时切换 AKShare 或 TuShare，也不直接暴露第三方包的原始字段。

平台内的 Python 策略使用预先注入的 `wealthquant.standard_data`，无需配置 URL 或 Token：

```python
from wealthquant import standard_data

bars = standard_data.read(
    "cn_a_daily_bars",
    object_ids=("000001.SZ",),
    count=30,
)
```

策略接口读取任务启动前由内部标准数据服务准备的数据，因此不会绕过缓存规则，也不会在回测
执行期间临时访问外部数据源。
