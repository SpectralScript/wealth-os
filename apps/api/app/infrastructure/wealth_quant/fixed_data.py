"""固定 DataVersion 的公共读取投影；不实现存储、修订或量化算法。"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

from app.application.quant_gateway import (
    QuantFixedDataInspection,
    QuantFixedDataQuery,
    QuantFixedDataResult,
    QuantFixedDataVersion,
    QuantGatewayArtifactError,
    QuantGatewayDependencyError,
    QuantGatewayInputError,
    QuantLineageSource,
    QuantLineageVersion,
    QuantSourceField,
)

MAX_SCAN_BYTES = 8 * 1024 * 1024
MAX_ROWS = 2000
MAX_RESPONSE_BYTES = 512 * 1024


def inspect(data: Any, version_id: str, identity: str) -> QuantFixedDataInspection:
    """有限版本的血缘与内容验真；物理统计不冒充研究覆盖和缺失指标。"""
    from wealth_quant.data import DataVersionId

    detail = describe(data, version_id, identity)
    if (
        detail.kind != "standard"
        or detail.physical_rows > 62
        or detail.partition_count > 2
        or detail.encoded_bytes > MAX_SCAN_BYTES
        or "trade_date" not in detail.business_time_fields
        or not detail.business_time_start
        or not detail.business_time_end
        or not 1 <= len(detail.fields) <= 16
    ):
        raise QuantGatewayInputError("本轮检查仅接入至多 62 行、2 个分区的有限日行情版本。")
    info = data.describe(DataVersionId(version_id))
    versions = tuple(
        QuantLineageVersion(
            version_id=str(v.version_id),
            data_name=v.data_name,
            kind=v.spec.kind.value,
            declared_history_mode=v.spec.history_mode.value,
            recipe_hash=str(v.recipe_hash),
            upstream_versions=tuple(str(i) for i in v.upstream_versions.values()),
            source_snapshot_ids=tuple(str(i) for i in v.source_snapshots.values()),
        )
        for v in info.lineage.versions
    )
    sources = tuple(
        QuantLineageSource(
            snapshot_id=str(s.snapshot_id),
            source_name=s.source_name,
            data_name=s.data_name,
            raw_version_id=str(s.raw_version_id),
            retrieved_at=s.retrieved_at.isoformat(),
            row_count=s.row_count,
        )
        for s in info.lineage.sources
    )
    if sum(len(v.upstream_versions) + len(v.source_snapshot_ids) for v in versions) > 128:
        raise QuantGatewayInputError("血缘关系超过 128 条的浏览预算。")
    preview = query(
        data,
        QuantFixedDataQuery(
            version_id=version_id,
            range_field="trade_date",
            range_start=date.fromisoformat(detail.business_time_start[:10]),
            range_end=date.fromisoformat(detail.business_time_end[:10]),
            columns=tuple(f.name for f in detail.fields),
            revision_view="physical_history",
        ),
        identity,
    )
    if len(preview.rows) != detail.physical_rows:
        raise QuantGatewayArtifactError("固定版本的物理回读与声明行数不一致。")
    result = QuantFixedDataInspection(
        version_id,
        detail.history_mode,
        versions,
        sources,
        len(preview.rows),
        preview.query_hash,
        identity,
    )
    if len(json.dumps(asdict(result), ensure_ascii=False).encode()) > 128 * 1024:
        raise QuantGatewayInputError("版本血缘超过 128 KiB 响应预算。")
    return result


def workspace(root: Path) -> Any:
    from wealth_quant import WorkspaceConfig, open_workspace

    if not root.is_dir():
        raise QuantGatewayDependencyError("固定数据受管目录尚未就绪。")
    return open_workspace(WorkspaceConfig(root=root))


def describe(data: Any, version_id: str, identity: str) -> QuantFixedDataVersion:
    from wealth_quant.data import DataVersionId

    info = data.describe(DataVersionId(version_id))
    version, spec = info.version, info.version.spec
    if len(spec.schema) > 256 or len(info.lineage.versions) > 64 or len(info.lineage.sources) > 64:
        raise QuantGatewayInputError("版本元数据超过浏览预算。")
    return QuantFixedDataVersion(
        version_id=str(version.version_id),
        data_name=version.data_name,
        kind=spec.kind.value,
        schema_hash=str(spec.spec_hash),
        history_mode=info.lineage.history_mode.value,
        fields=tuple(
            QuantSourceField(
                name=f.name,
                type=str(f.type),
                nullable=f.nullable,
                unit=(f.metadata or {}).get(b"unit", b"").decode("utf-8") or None,
            )
            for f in spec.schema
        ),
        primary_key=spec.primary_key,
        business_time_fields=spec.business_time_fields,
        known_at_field=spec.known_at_field,
        business_time_start=min(
            (
                p.business_time_start.isoformat()
                for p in version.partitions
                if p.business_time_start is not None
            ),
            default=None,
        ),
        business_time_end=max(
            (
                p.business_time_end.isoformat()
                for p in version.partitions
                if p.business_time_end is not None
            ),
            default=None,
        ),
        physical_rows=info.physical_rows,
        encoded_bytes=info.encoded_bytes,
        partition_count=info.partition_count,
        upstream_versions=tuple(str(v.version_id) for v in info.lineage.versions if v != version),
        source_names=tuple(sorted({s.source_name for s in info.lineage.sources})),
        recipe_hash=str(version.recipe.recipe_hash),
        source_identity=identity,
    )


def query(data: Any, request: QuantFixedDataQuery, identity: str) -> QuantFixedDataResult:
    import pyarrow as pa  # type: ignore[import-untyped]
    from wealth_quant.data import DataVersionId, Query

    detail = describe(data, request.version_id, identity)
    if detail.encoded_bytes > MAX_SCAN_BYTES or detail.partition_count > 64:
        raise QuantGatewayInputError("版本超过轻量浏览预算，请由 Worker 准备较小的固定版本。")
    if (
        request.range_field not in detail.business_time_fields
        or not 0 < (request.range_end - request.range_start).days <= 366
        or not 1 <= len(request.columns) <= 16
        or len(set(request.columns)) != len(request.columns)
        or len(request.symbols) > 20
    ):
        raise QuantGatewayInputError("查询需选择业务时间字段、最多一年范围及 1 至 16 个不同字段。")
    spec = data.repository.get(DataVersionId(request.version_id)).spec
    if any(c not in spec.schema.names for c in request.columns):
        raise QuantGatewayInputError("查询包含版本中不存在的字段。")
    if bool(request.symbols) != bool(request.symbol_field):
        raise QuantGatewayInputError("证券字段和证券列表必须同时提供。")
    if request.symbol_field and (
        request.symbol_field not in spec.primary_key
        or not pa.types.is_string(spec.schema.field(request.symbol_field).type)
        or any(not s or len(s) > 64 for s in request.symbols)
    ):
        raise QuantGatewayInputError("证券筛选需使用版本中的字符串主键字段。")
    range_type = spec.schema.field(request.range_field).type
    start: date | datetime = request.range_start
    end: date | datetime = request.range_end
    if pa.types.is_timestamp(range_type):
        from zoneinfo import ZoneInfo

        zone = ZoneInfo(spec.partition_timezone)
        start = datetime.combine(request.range_start, time.min, zone)
        end = datetime.combine(request.range_end, time.min, zone)
    elif not pa.types.is_date(range_type):
        raise QuantGatewayInputError("该业务时间字段暂不支持日期范围浏览。")
    # 排序字段仅用于宿主展示；修订选择始终由公共 Query 完成。
    projected = tuple(dict.fromkeys((*request.columns, *spec.primary_key, spec.known_at_field)))
    public_query = Query(
        data_version_id=DataVersionId(request.version_id),
        revision_view=request.revision_view,
        range_field=request.range_field,
        range_start=start,
        range_end=end,
        columns=projected,
        filters={} if not request.symbol_field else {request.symbol_field: request.symbols},
        as_of=request.as_of,
        required_history_mode="complete" if request.revision_view == "point_in_time" else None,
        streaming=True,
        batch_rows=256,
        maximum_rows=MAX_ROWS,
    )
    result = data.query(public_query, maximum_scan_bytes=MAX_SCAN_BYTES)
    reader = result.batches
    try:
        table = pa.Table.from_batches(list(reader), schema=result.schema)
        order = tuple(dict.fromkeys((*spec.primary_key, spec.known_at_field)))
        if order and table.num_rows:
            table = table.sort_by([(f, "ascending") for f in order])
        import json

        rows = tuple(
            MappingProxyType(
                {
                    key: json.dumps(row[key], ensure_ascii=False, allow_nan=False)
                    if key == "members" and detail.data_name == "etf_equity_portfolio_snapshots"
                    else _scalar(row[key])
                    for key in request.columns
                }
            )
            for row in table.to_pylist()
        )
        if (
            len(json.dumps([dict(r) for r in rows], ensure_ascii=False).encode())
            > MAX_RESPONSE_BYTES
        ):
            raise QuantGatewayInputError("查询结果超过响应预算，请缩小范围或字段。")
        return QuantFixedDataResult(
            version_id=str(result.version_id),
            query_hash=str(result.query_hash),
            columns=request.columns,
            rows=rows,
            scanned_rows=result.statistics.scanned_rows,
            scanned_partitions=result.statistics.scanned_partitions,
            source_identity=identity,
        )
    finally:
        reader.close()


def _scalar(value: object) -> str | int | float | bool | None:
    if value is None or isinstance(value, (str, bool)):
        if isinstance(value, str) and len(value) > 4096:
            raise QuantGatewayInputError("单元格超过预览长度预算。")
        return value
    if isinstance(value, int):
        return str(value) if abs(value) > 2**53 - 1 else value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise QuantGatewayArtifactError("该版本含暂不支持预览的复合或二进制字段。")
