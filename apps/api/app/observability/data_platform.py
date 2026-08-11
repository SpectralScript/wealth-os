"""数据平台低基数 Prometheus 指标。"""

from __future__ import annotations

from threading import Lock

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    start_http_server,
)

DATA_PLATFORM_METRIC_NAMES = (
    "data_plan_fire_delay_seconds",
    "data_run_duration_seconds",
    "data_partition_count",
    "data_source_request_total",
    "data_source_request_latency_seconds",
    "data_source_quota_remaining",
    "data_raw_bytes_total",
    "data_transform_rows_total",
    "data_quality_check_total",
    "data_release_lag_seconds",
    "data_asset_freshness_seconds",
    "data_snapshot_query_duration_seconds",
    "data_snapshot_query_rows",
    "data_projection_drift_total",
)

_REGISTRY = CollectorRegistry(auto_describe=True)


class DataPlatformMetrics:
    """集中定义指标及允许的有界标签，业务代码不能任意追加 label。"""

    def __init__(self) -> None:
        self.plan_fire_delay = Histogram(
            DATA_PLATFORM_METRIC_NAMES[0],
            "AutomationPolicy 计划触发到实际评估的延迟。",
            registry=_REGISTRY,
        )
        self.run_duration = Histogram(
            DATA_PLATFORM_METRIC_NAMES[1],
            "DataRun 从创建到终态的时长。",
            ("asset", "selection_mode", "status"),
            registry=_REGISTRY,
        )
        self.partition_count = Gauge(
            DATA_PLATFORM_METRIC_NAMES[2],
            "按状态统计的 RunPartition 数量。",
            ("status",),
            registry=_REGISTRY,
        )
        self.source_requests = Counter(
            DATA_PLATFORM_METRIC_NAMES[3],
            "按 Connector/Stream/result 统计的来源请求。",
            ("source", "stream", "result"),
            registry=_REGISTRY,
        )
        self.source_latency = Histogram(
            DATA_PLATFORM_METRIC_NAMES[4],
            "来源请求时长。",
            ("source", "stream"),
            registry=_REGISTRY,
        )
        self.source_quota_remaining = Gauge(
            DATA_PLATFORM_METRIC_NAMES[5],
            "来源报告的剩余额度。",
            ("source", "stream"),
            registry=_REGISTRY,
        )
        self.raw_bytes = Counter(
            DATA_PLATFORM_METRIC_NAMES[6],
            "成功提交的 RawObject 字节数。",
            registry=_REGISTRY,
        )
        self.transform_rows = Counter(
            DATA_PLATFORM_METRIC_NAMES[7],
            "transform 输出行数。",
            ("asset",),
            registry=_REGISTRY,
        )
        self.quality_checks = Counter(
            DATA_PLATFORM_METRIC_NAMES[8],
            "AssetCheck 执行结果。",
            ("check", "status", "severity"),
            registry=_REGISTRY,
        )
        self.release_lag = Gauge(
            DATA_PLATFORM_METRIC_NAMES[9],
            "Snapshot as_of 到 Release 的延迟。",
            ("asset", "channel"),
            registry=_REGISTRY,
        )
        self.asset_freshness = Gauge(
            DATA_PLATFORM_METRIC_NAMES[10],
            "已发布资产相对当前时钟的新鲜度。",
            ("asset",),
            registry=_REGISTRY,
        )
        self.snapshot_query_duration = Histogram(
            DATA_PLATFORM_METRIC_NAMES[11],
            "固定 Snapshot 查询时长。",
            ("mode", "result"),
            registry=_REGISTRY,
        )
        self.snapshot_query_rows = Histogram(
            DATA_PLATFORM_METRIC_NAMES[12],
            "固定 Snapshot 查询返回行数。",
            ("mode",),
            registry=_REGISTRY,
        )
        self.projection_drift = Counter(
            DATA_PLATFORM_METRIC_NAMES[13],
            "投影与权威事实对账漂移次数。",
            ("projection",),
            registry=_REGISTRY,
        )


data_platform_metrics = DataPlatformMetrics()
_server_lock = Lock()
_server_started = False


def metrics_payload() -> bytes:
    return bytes(generate_latest(_REGISTRY))


def start_data_metrics_server(port: int) -> None:
    global _server_started
    if isinstance(port, bool) or not 1024 <= port <= 65535:
        raise ValueError("数据指标端口必须在 1024 到 65535 之间。")
    with _server_lock:
        if _server_started:
            return
        start_http_server(port, addr="0.0.0.0", registry=_REGISTRY)
        _server_started = True


__all__ = (
    "DATA_PLATFORM_METRIC_NAMES",
    "DataPlatformMetrics",
    "data_platform_metrics",
    "metrics_payload",
    "start_data_metrics_server",
)
