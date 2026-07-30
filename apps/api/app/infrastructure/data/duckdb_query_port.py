"""仅查询已解析 Snapshot 分区的 DuckDB/Arrow 适配器。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import unquote, urlsplit

import duckdb
import pyarrow as pa

from app.application.data.querying import (
    PointInTimeQueryPort,
    QueryExecutionError,
    QueryPolicyError,
    ResolvedSnapshot,
    SnapshotQueryData,
    SnapshotQueryMode,
    SnapshotQueryPort,
    SnapshotQueryRequest,
    contract_field_definitions,
    scope_within,
)
from app.domain.data import CanonicalPartition, ContentHash


class LocalCanonicalObjectLocator:
    """把受控 HTTPS 对象 URI 映射到一个固定本地存储根目录。"""

    __slots__ = ("_root", "_scheme", "_netloc", "_path_prefix")

    def __init__(
        self,
        root: Path,
        *,
        public_uri_prefix: str = "https://objects.local",
    ) -> None:
        self._root = root.resolve()
        parsed = urlsplit(public_uri_prefix.rstrip("/"))
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("public_uri_prefix 必须是无凭证和 query 的 HTTPS 地址。")
        self._scheme = parsed.scheme
        self._netloc = parsed.netloc
        self._path_prefix = parsed.path.rstrip("/")

    def resolve(self, object_uri: str) -> Path:
        parsed = urlsplit(object_uri)
        if (
            parsed.scheme != self._scheme
            or parsed.netloc != self._netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise QueryExecutionError("canonical object URI 不属于已配置存储。")
        decoded_path = unquote(parsed.path)
        prefix = f"{self._path_prefix}/" if self._path_prefix else "/"
        if not decoded_path.startswith(prefix):
            raise QueryExecutionError("canonical object URI 越过已配置前缀。")
        relative = decoded_path.removeprefix(prefix)
        if not relative or relative.startswith(("/", "\\")) or ".." in Path(relative).parts:
            raise QueryExecutionError("canonical object URI 包含非法相对路径。")
        path = (self._root / relative).resolve()
        if self._root not in path.parents:
            raise QueryExecutionError("canonical object URI 越过存储根目录。")
        if not path.is_file():
            raise QueryExecutionError("canonical partition 文件不存在。")
        return path


class CanonicalObjectLocator(Protocol):
    def resolve(self, object_uri: str) -> Path: ...


class _DuckDBQueryEngine:
    def __init__(
        self,
        *,
        locator: CanonicalObjectLocator,
        point_in_time: bool,
        server_max_scan_bytes: int = 1024 * 1024 * 1024,
        memory_limit_mb: int = 512,
        threads: int = 2,
    ) -> None:
        if (
            isinstance(server_max_scan_bytes, bool)
            or not isinstance(server_max_scan_bytes, int)
            or server_max_scan_bytes < 1
        ):
            raise ValueError("server_max_scan_bytes 必须是正整数。")
        if (
            isinstance(memory_limit_mb, bool)
            or not isinstance(memory_limit_mb, int)
            or not 64 <= memory_limit_mb <= 4096
        ):
            raise ValueError("memory_limit_mb 必须在 64 到 4096 之间。")
        if isinstance(threads, bool) or not isinstance(threads, int) or not 1 <= threads <= 8:
            raise ValueError("threads 必须在 1 到 8 之间。")
        self._locator = locator
        self._point_in_time = point_in_time
        self._server_max_scan_bytes = server_max_scan_bytes
        self._memory_limit_mb = memory_limit_mb
        self._threads = threads

    def query(
        self,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> SnapshotQueryData:
        expected_mode = (
            SnapshotQueryMode.POINT_IN_TIME if self._point_in_time else SnapshotQueryMode.SNAPSHOT
        )
        if request.mode is not expected_mode:
            raise QueryPolicyError("查询请求被发送到错误的物理查询端口。")
        if not scope_within(request.scope, resolved.snapshot.coverage):
            raise QueryPolicyError("查询 scope 超出 DatasetSnapshot coverage。")
        fields = contract_field_definitions(resolved.contract)
        missing = set(request.selected_fields) - set(fields)
        if missing:
            raise QueryPolicyError(f"查询字段不属于 DataContract：{', '.join(sorted(missing))}。")
        self._validate_access_policy(resolved=resolved, request=request)
        self._validate_semantics(resolved=resolved, request=request)
        partitions = self._select_partitions(resolved, request)
        scan_bytes = sum(item.byte_size for item in partitions)
        allowed_scan_bytes = min(
            request.max_scan_bytes,
            self._server_max_scan_bytes,
        )
        if scan_bytes > allowed_scan_bytes:
            raise QueryPolicyError(
                f"查询预计扫描 {scan_bytes} bytes，超过 {allowed_scan_bytes} bytes 上限。"
            )
        paths = tuple(self._verified_path(partition) for partition in partitions)
        sql, parameters = self._build_sql(
            resolved=resolved,
            request=request,
            paths=paths,
        )
        try:
            connection = duckdb.connect(
                ":memory:",
                config={
                    "allow_unsigned_extensions": "false",
                    "autoinstall_known_extensions": "false",
                    "autoload_known_extensions": "false",
                    "threads": str(self._threads),
                },
            )
            try:
                connection.execute(f"SET memory_limit = '{self._memory_limit_mb}MB'")
                raw = cast(pa.Table, connection.execute(sql, parameters).to_arrow_table())
            finally:
                connection.close()
        except duckdb.Error as error:
            raise QueryExecutionError("DuckDB 未能完成受控 Snapshot 查询。") from error
        truncated = raw.num_rows > request.limit
        table = raw.slice(0, request.limit) if truncated else raw
        return SnapshotQueryData(
            table=table,
            truncated=truncated,
            scanned_bytes=scan_bytes,
            partition_count=len(partitions),
        )

    @staticmethod
    def _select_partitions(
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> tuple[CanonicalPartition, ...]:
        requested = set(request.scope.partitions)
        selected = tuple(
            partition
            for partition in resolved.partitions
            if not requested or partition.partition_key in requested
        )
        if not selected:
            raise QueryPolicyError("查询 scope 没有匹配任何 Snapshot 分区。")
        if requested != {item.partition_key for item in selected} and requested:
            raise QueryPolicyError("查询请求包含 Snapshot 中不存在的逻辑分区。")
        return selected

    @staticmethod
    def _validate_access_policy(
        *,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> None:
        policy = resolved.contract.access_policy
        purposes = policy.get("purposes")
        if isinstance(purposes, tuple) and request.purpose.value not in purposes:
            raise QueryPolicyError("DataContract access_policy 不允许当前 purpose。")
        allowed_fields = policy.get("allowed_fields")
        if isinstance(allowed_fields, tuple) and not set(request.selected_fields) <= set(
            allowed_fields
        ):
            raise QueryPolicyError("selected_fields 超出 access_policy.allowed_fields。")
        denied_fields = policy.get("denied_fields")
        if isinstance(denied_fields, tuple) and set(request.selected_fields) & set(denied_fields):
            raise QueryPolicyError("selected_fields 包含 access_policy 禁止字段。")
        if request.consumer_type in {"data_preview", "agent_preview"}:
            max_rows = resolved.contract.preview_policy.get("max_rows")
            if (
                isinstance(max_rows, int)
                and not isinstance(max_rows, bool)
                and request.limit > max_rows
            ):
                raise QueryPolicyError("preview limit 超出 DataContract.preview_policy。")

    @staticmethod
    def _validate_semantics(
        *,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> None:
        contract_semantics = resolved.contract.normalization_semantics
        mismatched = {
            key
            for key, value in request.semantics.items()
            if key not in contract_semantics or contract_semantics[key] != value
        }
        if mismatched:
            raise QueryPolicyError(
                f"请求语义不受 DataContract 支持：{', '.join(sorted(mismatched))}。"
            )

    def _verified_path(self, partition: CanonicalPartition) -> str:
        path = self._locator.resolve(partition.object_uri)
        if path.stat().st_size != partition.byte_size:
            raise QueryExecutionError("canonical partition byte_size 已漂移。")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        actual = ContentHash(f"sha256:{digest.hexdigest()}")
        if actual != partition.file_hash:
            raise QueryExecutionError("canonical partition SHA-256 已漂移。")
        return str(path)

    def _build_sql(
        self,
        *,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
        paths: tuple[str, ...],
    ) -> tuple[str, list[object]]:
        contract = resolved.contract
        all_fields = set(contract_field_definitions(contract))

        def quote(identifier: str) -> str:
            if identifier not in all_fields:
                raise QueryPolicyError("查询计划引用了 DataContract 外字段。")
            return f'"{identifier}"'

        effective = quote(contract.effective_time_field)
        known = quote(contract.known_time_field)
        ingested = quote(contract.ingested_time_field)
        conditions = [
            f"{effective} >= ?",
            f"{effective} < ?",
            f"{known} <= ?",
            f"{ingested} <= ?",
        ]
        parameters: list[object] = [
            list(paths),
            request.scope.time_range.start,
            request.scope.time_range.end,
            request.decision_time,
            request.decision_time,
        ]
        if request.scope.entity_ids:
            if len(contract.entity_keys) != 1:
                raise QueryPolicyError("实体过滤要求 DataContract 只有一个 entity key。")
            entity = quote(contract.entity_keys[0])
            placeholders = ", ".join("?" for _ in request.scope.entity_ids)
            conditions.append(f"{entity} IN ({placeholders})")
            parameters.extend(request.scope.entity_ids)
        selected = ", ".join(quote(name) for name in request.selected_fields)
        order_fields = tuple(
            dict.fromkeys(
                (
                    *contract.primary_key,
                    contract.known_time_field,
                    contract.ingested_time_field,
                )
            )
        )
        order_by = ", ".join(quote(name) for name in order_fields)
        source = "read_parquet(?, union_by_name = false)"
        where = " AND ".join(conditions)
        if not self._point_in_time:
            sql = f"SELECT {selected} FROM {source} WHERE {where} ORDER BY {order_by} LIMIT ?"
        else:
            version_keys = tuple(
                name
                for name in contract.primary_key
                if name not in {contract.known_time_field, contract.ingested_time_field}
            )
            if not version_keys:
                raise QueryPolicyError("PointInTimeQueryPort 无法从 primary_key 推导事实版本身份。")
            partition_by = ", ".join(quote(name) for name in version_keys)
            rank_name = "__wealth_quant_point_in_time_rank"
            while rank_name in all_fields:
                rank_name = f"_{rank_name}"
            sql = (
                f"WITH filtered AS (SELECT * FROM {source} WHERE {where}), "
                f"ranked AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY {partition_by} "
                f"ORDER BY {known} DESC, {ingested} DESC) AS {rank_name} FROM filtered) "
                f"SELECT {selected} FROM ranked WHERE {rank_name} = 1 "
                f"ORDER BY {order_by} LIMIT ?"
            )
        parameters.append(request.limit + 1)
        return sql, parameters


class DuckDBSnapshotQueryPort(SnapshotQueryPort):
    """标准 Snapshot 查询，不执行版本折叠。"""

    def __init__(
        self,
        *,
        locator: CanonicalObjectLocator,
        server_max_scan_bytes: int = 1024 * 1024 * 1024,
    ) -> None:
        self._engine = _DuckDBQueryEngine(
            locator=locator,
            point_in_time=False,
            server_max_scan_bytes=server_max_scan_bytes,
        )

    def query(
        self,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> SnapshotQueryData:
        return self._engine.query(resolved, request)


class DuckDBPointInTimeQueryPort(PointInTimeQueryPort):
    """同时按 decision time 限制已知/入库时间并折叠事实修订。"""

    def __init__(
        self,
        *,
        locator: CanonicalObjectLocator,
        server_max_scan_bytes: int = 1024 * 1024 * 1024,
    ) -> None:
        self._engine = _DuckDBQueryEngine(
            locator=locator,
            point_in_time=True,
            server_max_scan_bytes=server_max_scan_bytes,
        )

    def query(
        self,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> SnapshotQueryData:
        return self._engine.query(resolved, request)
