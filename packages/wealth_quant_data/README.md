# wealth-quant-data

`wealth_quant_data` 是 WealthQuant 数据平台的薄 Python SDK。它只负责：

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
