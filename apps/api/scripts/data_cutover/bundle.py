"""旧数据模块的确定性、只读、无 secret 离线导出 bundle。"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection

_SENSITIVE_FRAGMENTS = frozenset(
    {
        "api_key",
        "authorization",
        "cookie",
        "credential",
        "password",
        "private_key",
        "secret",
        "signature",
        "token",
    }
)
_RAW_TABLES = frozenset({"data_raw_objects", "data_raw_snapshots"})
_CANONICAL_TABLES = frozenset(
    {
        "canonical_partitions",
        "canonical_partition_inputs",
        "daily_bars",
        "adjustment_factors",
        "finance_basic",
        "factor_exposure_records",
        "fx_rate_records",
    }
)
_SNAPSHOT_TABLES = frozenset(
    {
        "dataset_snapshots",
        "dataset_snapshot_partitions",
        "dataset_releases",
    }
)


class BundleError(RuntimeError):
    """导出 bundle 不完整、被篡改或违反离线迁移边界。"""


class CutoverDisposition(StrEnum):
    IMPORTED = "imported"
    RECOMPUTED = "recomputed"
    ARCHIVED = "archived"
    DROPPED = "dropped"


def _json_value(value: object) -> object:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            value = value.replace(tzinfo=UTC)
        return (
            value.astimezone(UTC)
            .isoformat(timespec="microseconds")
            .replace(
                "+00:00",
                "Z",
            )
        )
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return {
            "encoding": "base64",
            "sha256": f"sha256:{hashlib.sha256(value).hexdigest()}",
            "body": base64.b64encode(value).decode("ascii"),
        }
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    raise BundleError(f"旧数据包含不支持的导出类型：{type(value).__name__}。")


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        _json_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _hash(value: object) -> str:
    return f"sha256:{hashlib.sha256(_canonical_bytes(value)).hexdigest()}"


def _file_hash(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def _is_sensitive(key: str) -> bool:
    normalized = key.lower()
    return normalized != "credential_ref" and any(
        fragment in normalized for fragment in _SENSITIVE_FRAGMENTS
    )


def _sanitize(
    value: object,
    *,
    path: str = "",
) -> tuple[object, tuple[Mapping[str, object], ...]]:
    if isinstance(value, Mapping):
        clean: dict[str, object] = {}
        dispositions: list[Mapping[str, object]] = []
        for raw_key, item in value.items():
            key = str(raw_key)
            child_path = f"{path}.{key}" if path else key
            if _is_sensitive(key):
                disposition: dict[str, object] = {
                    "path": child_path,
                    "action": "dropped_secret",
                }
                if isinstance(item, str) and item.startswith("vault://"):
                    disposition["vault_ref"] = item
                dispositions.append(disposition)
                continue
            child, nested = _sanitize(item, path=child_path)
            clean[key] = child
            dispositions.extend(nested)
        return clean, tuple(dispositions)
    if isinstance(value, (list, tuple)):
        clean_items: list[object] = []
        dispositions: list[Mapping[str, object]] = []
        for index, item in enumerate(value):
            child, nested = _sanitize(item, path=f"{path}[{index}]")
            clean_items.append(child)
            dispositions.extend(nested)
        return clean_items, tuple(dispositions)
    return _json_value(value), ()


def _disposition(table: str) -> CutoverDisposition:
    if table in _RAW_TABLES:
        return CutoverDisposition.IMPORTED
    if table in _CANONICAL_TABLES or table in _SNAPSHOT_TABLES:
        return CutoverDisposition.RECOMPUTED
    if table in {
        "data_provider_health",
        "data_jobs",
        "data_quality_issues",
        "data_quality_results",
        "data_quality_check_results",
        "data_lineage_events",
        "ingestion_jobs",
    }:
        return CutoverDisposition.ARCHIVED
    if table in {"data_item_records", "data_outbox_events"}:
        return CutoverDisposition.DROPPED
    return CutoverDisposition.RECOMPUTED


@dataclass(frozen=True, slots=True)
class ExportedRecord:
    source_table: str
    source_key: str
    payload: Mapping[str, object]
    payload_hash: str
    disposition: CutoverDisposition
    secret_dispositions: tuple[Mapping[str, object], ...]

    @classmethod
    def from_json(cls, value: Mapping[str, object]) -> ExportedRecord:
        raw_disposition = value.get("disposition")
        if not isinstance(raw_disposition, str):
            raise BundleError("导出记录缺少 disposition。")
        payload = value.get("payload")
        secret_dispositions = value.get("secret_dispositions", [])
        if not isinstance(payload, Mapping) or not isinstance(
            secret_dispositions,
            list,
        ):
            raise BundleError("导出记录 payload 或 secret_dispositions 非法。")
        return cls(
            source_table=str(value["source_table"]),
            source_key=str(value["source_key"]),
            payload=dict(payload),
            payload_hash=str(value["payload_hash"]),
            disposition=CutoverDisposition(raw_disposition),
            secret_dispositions=tuple(
                dict(item) for item in secret_dispositions if isinstance(item, Mapping)
            ),
        )

    def to_json(self) -> Mapping[str, object]:
        return {
            "source_table": self.source_table,
            "source_key": self.source_key,
            "payload": self.payload,
            "payload_hash": self.payload_hash,
            "disposition": self.disposition.value,
            "secret_dispositions": self.secret_dispositions,
        }


@dataclass(frozen=True, slots=True)
class ExportedTable:
    name: str
    columns: tuple[Mapping[str, object], ...]
    primary_key: tuple[str, ...]
    row_count: int
    records_hash: str
    file: str
    file_hash: str

    @classmethod
    def from_json(cls, value: Mapping[str, object]) -> ExportedTable:
        columns = value.get("columns")
        primary_key = value.get("primary_key")
        if not isinstance(columns, list) or not isinstance(primary_key, list):
            raise BundleError("导出表 schema 非法。")
        return cls(
            name=str(value["name"]),
            columns=tuple(dict(item) for item in columns if isinstance(item, Mapping)),
            primary_key=tuple(str(item) for item in primary_key),
            row_count=int(value["row_count"]),
            records_hash=str(value["records_hash"]),
            file=str(value["file"]),
            file_hash=str(value["file_hash"]),
        )

    def to_json(self) -> Mapping[str, object]:
        return {
            "name": self.name,
            "columns": self.columns,
            "primary_key": self.primary_key,
            "row_count": self.row_count,
            "records_hash": self.records_hash,
            "file": self.file,
            "file_hash": self.file_hash,
        }


@dataclass(frozen=True, slots=True)
class ExportManifest:
    schema_version: int
    inventory_hash: str
    source_dialect: str
    tables: tuple[ExportedTable, ...]
    missing_tables: tuple[str, ...]
    manifest_hash: str

    @classmethod
    def build(
        cls,
        *,
        inventory_hash: str,
        source_dialect: str,
        tables: Sequence[ExportedTable],
        missing_tables: Sequence[str],
    ) -> ExportManifest:
        payload = {
            "schema_version": 1,
            "inventory_hash": inventory_hash,
            "source_dialect": source_dialect,
            "tables": [item.to_json() for item in tables],
            "missing_tables": sorted(missing_tables),
        }
        return cls(
            schema_version=1,
            inventory_hash=inventory_hash,
            source_dialect=source_dialect,
            tables=tuple(tables),
            missing_tables=tuple(sorted(missing_tables)),
            manifest_hash=_hash(payload),
        )

    @classmethod
    def from_json(cls, value: Mapping[str, object]) -> ExportManifest:
        tables = value.get("tables")
        missing = value.get("missing_tables")
        if not isinstance(tables, list) or not isinstance(missing, list):
            raise BundleError("导出 manifest 表清单非法。")
        return cls(
            schema_version=int(value["schema_version"]),
            inventory_hash=str(value["inventory_hash"]),
            source_dialect=str(value["source_dialect"]),
            tables=tuple(
                ExportedTable.from_json(item) for item in tables if isinstance(item, Mapping)
            ),
            missing_tables=tuple(str(item) for item in missing),
            manifest_hash=str(value["manifest_hash"]),
        )

    def payload(self) -> Mapping[str, object]:
        return {
            "schema_version": self.schema_version,
            "inventory_hash": self.inventory_hash,
            "source_dialect": self.source_dialect,
            "tables": [item.to_json() for item in self.tables],
            "missing_tables": self.missing_tables,
        }

    def to_json(self) -> Mapping[str, object]:
        return {**self.payload(), "manifest_hash": self.manifest_hash}


class CutoverBundle:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        manifest_path = self.root / "manifest.json"
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise BundleError("无法读取 cutover manifest。") from exc
        if not isinstance(raw, Mapping):
            raise BundleError("cutover manifest 必须是 JSON object。")
        self.manifest = ExportManifest.from_json(raw)
        if self.manifest.schema_version != 1:
            raise BundleError("不支持的 cutover manifest schema_version。")
        if _hash(self.manifest.payload()) != self.manifest.manifest_hash:
            raise BundleError("cutover manifest_hash 不一致。")
        self._validate_files()

    def records(self, table: ExportedTable) -> tuple[ExportedRecord, ...]:
        path = self._safe_file(table.file)
        records: list[ExportedRecord] = []
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(),
            start=1,
        ):
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise BundleError(f"{table.file}:{line_number} 不是合法 JSON。") from exc
            if not isinstance(value, Mapping):
                raise BundleError(f"{table.file}:{line_number} 必须是 JSON object。")
            record = ExportedRecord.from_json(value)
            if record.source_table != table.name:
                raise BundleError(f"{table.file}:{line_number} 表身份不一致。")
            if record.payload_hash != _hash(record.payload):
                raise BundleError(f"{table.file}:{line_number} payload_hash 不一致。")
            records.append(record)
        if len(records) != table.row_count:
            raise BundleError(f"{table.name} 行数与 manifest 不一致。")
        if _hash([item.to_json() for item in records]) != table.records_hash:
            raise BundleError(f"{table.name} records_hash 不一致。")
        return tuple(records)

    def _validate_files(self) -> None:
        for table in self.manifest.tables:
            path = self._safe_file(table.file)
            if not path.is_file() or _file_hash(path) != table.file_hash:
                raise BundleError(f"{table.file} 文件缺失或 hash 不一致。")
            self.records(table)

    def _safe_file(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        if self.root not in path.parents:
            raise BundleError("bundle 文件路径越界。")
        return path


class LegacyBundleExporter:
    def __init__(
        self,
        *,
        connection: Connection,
        inventory_path: Path,
        output_root: Path,
    ) -> None:
        self._connection = connection
        self._inventory_path = inventory_path.resolve()
        self._output_root = output_root.resolve()

    def export(self) -> CutoverBundle:
        inventory = self._load_inventory()
        expected_tables = self._expected_tables(inventory)
        before = self._database_fingerprint(expected_tables)
        temp_root = Path(
            tempfile.mkdtemp(
                prefix=".data-cutover-",
                dir=self._output_root.parent,
            )
        )
        try:
            tables, missing = self._export_tables(temp_root, expected_tables)
            manifest = ExportManifest.build(
                inventory_hash=_hash(inventory),
                source_dialect=self._connection.dialect.name,
                tables=tables,
                missing_tables=missing,
            )
            (temp_root / "manifest.json").write_bytes(_canonical_bytes(manifest.to_json()) + b"\n")
            after = self._database_fingerprint(expected_tables)
            if before != after:
                raise BundleError("导出期间旧数据库发生变化，拒绝冻结 manifest。")
            self._publish(temp_root, manifest)
        except BaseException:
            shutil.rmtree(temp_root, ignore_errors=True)
            raise
        return CutoverBundle(self._output_root)

    def _export_tables(
        self,
        root: Path,
        expected_tables: Sequence[str],
    ) -> tuple[tuple[ExportedTable, ...], tuple[str, ...]]:
        inspector = sa.inspect(self._connection)
        available = set(inspector.get_table_names())
        tables: list[ExportedTable] = []
        missing: list[str] = []
        metadata = sa.MetaData()
        data_root = root / "tables"
        data_root.mkdir(parents=True)
        for table_name in sorted(expected_tables):
            if table_name not in available:
                missing.append(table_name)
                continue
            table = sa.Table(table_name, metadata, autoload_with=self._connection)
            primary_key = tuple(column.name for column in table.primary_key.columns)
            order_columns = (
                [table.c[name] for name in primary_key]
                if primary_key
                else [table.c[name] for name in sorted(table.c.keys())]
            )
            rows = self._connection.execute(sa.select(table).order_by(*order_columns)).mappings()
            records: list[ExportedRecord] = []
            for index, row in enumerate(rows):
                payload, secrets = _sanitize(dict(row))
                assert isinstance(payload, Mapping)
                source_key = self._source_key(
                    payload,
                    primary_key=primary_key,
                    fallback_index=index,
                )
                records.append(
                    ExportedRecord(
                        source_table=table_name,
                        source_key=source_key,
                        payload=dict(payload),
                        payload_hash=_hash(payload),
                        disposition=_disposition(table_name),
                        secret_dispositions=secrets,
                    )
                )
            relative = f"tables/{table_name}.jsonl"
            path = root / relative
            with path.open("wb") as stream:
                for record in records:
                    stream.write(_canonical_bytes(record.to_json()) + b"\n")
            columns = tuple(
                {
                    "name": column["name"],
                    "type": str(column["type"]),
                    "nullable": bool(column["nullable"]),
                }
                for column in inspector.get_columns(table_name)
            )
            tables.append(
                ExportedTable(
                    name=table_name,
                    columns=columns,
                    primary_key=primary_key,
                    row_count=len(records),
                    records_hash=_hash([item.to_json() for item in records]),
                    file=relative,
                    file_hash=_file_hash(path),
                )
            )
        return tuple(tables), tuple(missing)

    def _database_fingerprint(self, expected_tables: Sequence[str]) -> str:
        inspector = sa.inspect(self._connection)
        available = set(inspector.get_table_names())
        state: list[Mapping[str, object]] = []
        metadata = sa.MetaData()
        for table_name in sorted(set(expected_tables) & available):
            table = sa.Table(table_name, metadata, autoload_with=self._connection)
            rows = self._connection.execute(sa.select(table)).mappings()
            row_hashes = sorted(_hash(_sanitize(dict(row))[0]) for row in rows)
            state.append(
                {
                    "table": table_name,
                    "row_count": len(row_hashes),
                    "row_hashes": row_hashes,
                }
            )
        return _hash(state)

    def _publish(self, temp_root: Path, manifest: ExportManifest) -> None:
        if self._output_root.exists():
            existing = CutoverBundle(self._output_root)
            if existing.manifest.manifest_hash != manifest.manifest_hash:
                raise BundleError("目标目录已存在不同的冻结 cutover bundle。")
            shutil.rmtree(temp_root)
            return
        os.replace(temp_root, self._output_root)

    def _load_inventory(self) -> Mapping[str, object]:
        try:
            value = json.loads(self._inventory_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise BundleError("无法读取旧数据模块清单。") from exc
        if not isinstance(value, Mapping):
            raise BundleError("旧数据模块清单必须是 JSON object。")
        return value

    @staticmethod
    def _expected_tables(inventory: Mapping[str, object]) -> tuple[str, ...]:
        groups = inventory.get("legacy_database_groups")
        if not isinstance(groups, list):
            raise BundleError("旧数据模块清单缺少 legacy_database_groups。")
        names: set[str] = set()
        for group in groups:
            if not isinstance(group, Mapping) or not isinstance(
                group.get("tables"),
                list,
            ):
                raise BundleError("legacy_database_groups 条目非法。")
            names.update(str(item) for item in group["tables"])
        if not names:
            raise BundleError("旧数据表清单不能为空。")
        return tuple(sorted(names))

    @staticmethod
    def _source_key(
        payload: Mapping[str, object],
        *,
        primary_key: Sequence[str],
        fallback_index: int,
    ) -> str:
        if primary_key:
            return _hash({key: payload.get(key) for key in primary_key})
        return _hash({"row": fallback_index, "payload_hash": _hash(payload)})
