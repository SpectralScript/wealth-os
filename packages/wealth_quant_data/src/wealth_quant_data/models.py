"""目标 OpenAPI 契约的领域友好薄投影。"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from importlib import import_module
from typing import Literal, Self, cast

import pyarrow as pa

from .errors import DataContractError

type JsonObject = dict[str, object]
type ReleaseChannel = Literal["research", "production"]
type QueryMode = Literal["snapshot", "point_in_time"]
type DataPurpose = Literal["research", "backtest", "risk", "performance", "trading"]
type StandardDataFilterOperator = Literal["eq", "in", "contains", "gte", "lte"]
type StandardDataFilterScalar = str | int | float | bool


def _isoformat(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("时间必须包含时区。")
    return value.isoformat()


def _object(value: object, field_name: str) -> JsonObject:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise DataContractError(f"响应字段 {field_name} 必须是 object。")
    return cast(JsonObject, value)


def _objects(value: object, field_name: str) -> tuple[JsonObject, ...]:
    if not isinstance(value, list):
        raise DataContractError(f"响应字段 {field_name} 必须是 array。")
    return tuple(_object(item, field_name) for item in value)


def _string(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise DataContractError(f"响应字段 {field_name} 必须是非空 string。")
    return value


def _integer(value: object, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise DataContractError(f"响应字段 {field_name} 必须是 integer。")
    return value


def _boolean(value: object, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise DataContractError(f"响应字段 {field_name} 必须是 boolean。")
    return value


@dataclass(frozen=True, slots=True)
class StandardDataFilter:
    """使用标准字段名和目录允许的操作筛选转换后的标准数据。"""

    field: str
    operator: StandardDataFilterOperator
    values: tuple[StandardDataFilterScalar, ...]

    def __post_init__(self) -> None:
        if re.fullmatch(r"[a-z][a-z0-9_]{0,95}", self.field) is None:
            raise ValueError("field 必须是小写字母开头的标准字段名，最长 96 个字符。")
        if self.operator not in {"eq", "in", "contains", "gte", "lte"}:
            raise ValueError("operator 必须是 eq、in、contains、gte 或 lte。")
        if not self.values or len(self.values) > 100:
            raise ValueError("values 必须包含 1 到 100 个值。")
        if self.operator != "in" and len(self.values) != 1:
            raise ValueError("只有 in 操作允许多个值。")
        if any(
            not isinstance(value, (str, int, float, bool))
            or isinstance(value, float) and not math.isfinite(value)
            for value in self.values
        ):
            raise ValueError("values 只能包含文本、整数、有限小数或布尔值。")

    def to_payload(self) -> JsonObject:
        return {
            "field": self.field,
            "operator": self.operator,
            "values": list(self.values),
        }


@dataclass(frozen=True, slots=True)
class SnapshotSelector:
    """只表达服务端支持的三种固定版本选择方式，不解析版本。"""

    asset_key: str
    release_id: str | None = None
    snapshot_id: str | None = None
    release_channel: ReleaseChannel | None = None

    def __post_init__(self) -> None:
        if not self.asset_key:
            raise ValueError("asset_key 不能为空。")
        if self.release_id is not None:
            if self.snapshot_id is not None or self.release_channel is not None:
                raise ValueError("release_id 不能与 snapshot_id 或 release_channel 同时使用。")
        elif self.release_channel is None:
            raise ValueError("未指定 release_id 时必须提供 release_channel。")

    @classmethod
    def release(cls, asset_key: str, release_id: str) -> Self:
        return cls(asset_key=asset_key, release_id=release_id)

    @classmethod
    def snapshot(
        cls,
        asset_key: str,
        snapshot_id: str,
        channel: ReleaseChannel,
    ) -> Self:
        return cls(
            asset_key=asset_key,
            snapshot_id=snapshot_id,
            release_channel=channel,
        )

    @classmethod
    def channel(cls, asset_key: str, channel: ReleaseChannel) -> Self:
        return cls(asset_key=asset_key, release_channel=channel)

    def to_payload(self) -> JsonObject:
        return {
            "asset_key": self.asset_key,
            "release_id": self.release_id,
            "snapshot_id": self.snapshot_id,
            "release_channel": self.release_channel,
        }


@dataclass(frozen=True, slots=True)
class DataScope:
    start: datetime
    end: datetime
    partitions: tuple[dict[str, str], ...] = ()
    entity_ids: tuple[str, ...] = ()

    def to_payload(self) -> JsonObject:
        return {
            "start": _isoformat(self.start),
            "end": _isoformat(self.end),
            "partitions": [dict(item) for item in self.partitions],
            "entity_ids": list(self.entity_ids),
        }


@dataclass(frozen=True, slots=True)
class QueryRequest:
    selector: SnapshotSelector
    purpose: DataPurpose
    scope: DataScope
    decision_time: datetime
    semantics: JsonObject
    selected_fields: tuple[str, ...]
    mode: QueryMode = "snapshot"
    limit: int = 100
    max_scan_bytes: int = 64 * 1024 * 1024

    def to_payload(self) -> JsonObject:
        return {
            "selector": self.selector.to_payload(),
            "mode": self.mode,
            "purpose": self.purpose,
            "scope": self.scope.to_payload(),
            "decision_time": _isoformat(self.decision_time),
            "semantics": deepcopy(self.semantics),
            "selected_fields": list(self.selected_fields),
            "limit": self.limit,
            "max_scan_bytes": self.max_scan_bytes,
        }


@dataclass(frozen=True, slots=True)
class FitnessRequest:
    snapshot_id: str
    purpose: DataPurpose
    scope: DataScope
    decision_time: datetime
    requested_semantics: JsonObject

    def to_payload(self) -> JsonObject:
        return {
            "snapshot_id": self.snapshot_id,
            "purpose": self.purpose,
            "scope": self.scope.to_payload(),
            "decision_time": _isoformat(self.decision_time),
            "requested_semantics": deepcopy(self.requested_semantics),
        }


@dataclass(frozen=True, slots=True)
class RunRequest:
    selection_mode: str
    run_target: str
    scope: DataScope
    reason: str
    source_id: str | None = None
    frozen_input_refs: tuple[str, ...] = ()
    release_channel: ReleaseChannel | None = None
    execution_budget: JsonObject = field(default_factory=dict)

    def to_payload(self) -> JsonObject:
        return {
            "selection_mode": self.selection_mode,
            "run_target": self.run_target,
            "scope": self.scope.to_payload(),
            "source_id": self.source_id,
            "frozen_input_refs": list(self.frozen_input_refs),
            "release_channel": self.release_channel,
            "execution_budget": deepcopy(self.execution_budget),
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class QueryReceipt:
    """常用证据字段的 typed view，同时无损保留完整服务端回执。"""

    id: str
    snapshot_id: str
    release_id: str
    release_channel: str
    release_generation: int
    manifest_hash: str
    result_row_count: int
    result_truncated: bool
    result_hash: str
    query_hash: str
    receipt_hash: str
    persistence: str
    _raw: JsonObject = field(repr=False, compare=False)

    @classmethod
    def from_payload(cls, payload: object) -> Self:
        raw = deepcopy(_object(payload, "receipt"))
        return cls(
            id=_string(raw.get("id"), "receipt.id"),
            snapshot_id=_string(raw.get("snapshot_id"), "receipt.snapshot_id"),
            release_id=_string(raw.get("release_id"), "receipt.release_id"),
            release_channel=_string(
                raw.get("release_channel"),
                "receipt.release_channel",
            ),
            release_generation=_integer(
                raw.get("release_generation"),
                "receipt.release_generation",
            ),
            manifest_hash=_string(raw.get("manifest_hash"), "receipt.manifest_hash"),
            result_row_count=_integer(
                raw.get("result_row_count"),
                "receipt.result_row_count",
            ),
            result_truncated=_boolean(
                raw.get("result_truncated"),
                "receipt.result_truncated",
            ),
            result_hash=_string(raw.get("result_hash"), "receipt.result_hash"),
            query_hash=_string(raw.get("query_hash"), "receipt.query_hash"),
            receipt_hash=_string(raw.get("receipt_hash"), "receipt.receipt_hash"),
            persistence=_string(raw.get("persistence"), "receipt.persistence"),
            _raw=raw,
        )

    def to_dict(self) -> JsonObject:
        return deepcopy(self._raw)


@dataclass(frozen=True, slots=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[JsonObject, ...]
    row_count: int
    truncated: bool
    scanned_bytes: int
    partition_count: int
    snapshot_id: str
    manifest_hash: str
    receipt: QueryReceipt
    _raw: JsonObject = field(repr=False, compare=False)

    @classmethod
    def from_payload(cls, payload: object) -> Self:
        raw = deepcopy(_object(payload, "query"))
        columns_value = raw.get("columns")
        if not isinstance(columns_value, list) or not all(
            isinstance(item, str) for item in columns_value
        ):
            raise DataContractError("响应字段 columns 必须是 string array。")
        receipt = QueryReceipt.from_payload(raw.get("receipt"))
        snapshot_id = _string(raw.get("snapshot_id"), "snapshot_id")
        manifest_hash = _string(raw.get("manifest_hash"), "manifest_hash")
        if snapshot_id != receipt.snapshot_id or manifest_hash != receipt.manifest_hash:
            raise DataContractError("查询版本字段与 QueryReceipt 不一致。")
        row_count = _integer(raw.get("row_count"), "row_count")
        if row_count != receipt.result_row_count:
            raise DataContractError("查询行数与 QueryReceipt 不一致。")
        return cls(
            columns=tuple(columns_value),
            rows=_objects(raw.get("rows"), "rows"),
            row_count=row_count,
            truncated=_boolean(raw.get("truncated"), "truncated"),
            scanned_bytes=_integer(raw.get("scanned_bytes"), "scanned_bytes"),
            partition_count=_integer(raw.get("partition_count"), "partition_count"),
            snapshot_id=snapshot_id,
            manifest_hash=manifest_hash,
            receipt=receipt,
            _raw=raw,
        )

    def to_dict(self) -> JsonObject:
        return deepcopy(self._raw)

    def to_arrow(self) -> pa.Table:
        """把 JSON preview 投影为 Arrow；不冒充服务端原始 Arrow hash。"""

        if not self.rows:
            return pa.table({column: pa.array([]) for column in self.columns})
        table = pa.Table.from_pylist([dict(row) for row in self.rows])
        return table.select(list(self.columns))

    def to_pandas(self) -> object:
        return self.to_arrow().to_pandas()

    def to_polars(self) -> object:
        try:
            module = import_module("polars")
        except ImportError as error:
            raise ImportError(
                "使用 to_polars() 需要安装 wealth-quant-data[polars]。"
            ) from error
        from_arrow = cast(Callable[[pa.Table], object], module.from_arrow)
        return from_arrow(self.to_arrow())


@dataclass(frozen=True, slots=True)
class ExportResult:
    export_id: str
    artifact_ref: str
    format: str
    artifact_hash: str
    byte_size: int
    row_count: int
    receipt: QueryReceipt
    _raw: JsonObject = field(repr=False, compare=False)

    @classmethod
    def from_payload(cls, payload: object) -> Self:
        raw = deepcopy(_object(payload, "export"))
        receipt = QueryReceipt.from_payload(raw.get("receipt"))
        row_count = _integer(raw.get("row_count"), "row_count")
        if row_count != receipt.result_row_count:
            raise DataContractError("导出行数与 QueryReceipt 不一致。")
        return cls(
            export_id=_string(raw.get("export_id"), "export_id"),
            artifact_ref=_string(raw.get("artifact_ref"), "artifact_ref"),
            format=_string(raw.get("format"), "format"),
            artifact_hash=_string(raw.get("artifact_hash"), "artifact_hash"),
            byte_size=_integer(raw.get("byte_size"), "byte_size"),
            row_count=row_count,
            receipt=receipt,
            _raw=raw,
        )

    def to_dict(self) -> JsonObject:
        return deepcopy(self._raw)


@dataclass(frozen=True, slots=True)
class RunStatus:
    id: str
    status: str
    error_code: str | None
    error_message: str | None
    allowed_actions: tuple[str, ...]
    _raw: JsonObject = field(repr=False, compare=False)

    @classmethod
    def from_detail_payload(cls, payload: object) -> Self:
        raw = deepcopy(_object(payload, "run_detail"))
        run = _object(raw.get("run"), "run_detail.run")
        actions = run.get("allowed_actions")
        if not isinstance(actions, list) or not all(isinstance(item, str) for item in actions):
            raise DataContractError("响应字段 run.allowed_actions 必须是 string array。")
        error_code = run.get("error_code")
        error_message = run.get("error_message")
        if error_code is not None and not isinstance(error_code, str):
            raise DataContractError("响应字段 run.error_code 必须是 string 或 null。")
        if error_message is not None and not isinstance(error_message, str):
            raise DataContractError("响应字段 run.error_message 必须是 string 或 null。")
        return cls(
            id=_string(run.get("id"), "run.id"),
            status=_string(run.get("status"), "run.status"),
            error_code=error_code,
            error_message=error_message,
            allowed_actions=tuple(actions),
            _raw=raw,
        )

    def to_dict(self) -> JsonObject:
        return deepcopy(self._raw)
