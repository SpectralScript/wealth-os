"""将冻结旧事实重建为目标平台不可变对象和可持久化迁移事实。"""

from __future__ import annotations

import base64
import hashlib
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pyarrow as pa

from app.application.data.commands.canonical_commit import (
    CanonicalDisposition,
    CanonicalManifestStageRequest,
    CanonicalParquetStageRequest,
)
from app.application.data.commands.raw_ingestion import RawObjectStageRequest
from app.application.data.contract_preflight import arrow_schema_hash
from app.domain.data import RawRetentionClass, canonical_json_bytes, stable_hash
from app.infrastructure.data.canonical_object_store import LocalCanonicalObjectStore
from app.infrastructure.data.raw_object_store import LocalRawObjectStore
from scripts.data_cutover.bundle import CutoverBundle, ExportedRecord

_RAW_TABLES = frozenset({"data_raw_objects", "data_raw_snapshots"})
_CANONICAL_ASSETS = {
    "daily_bars": "cn_a_daily_bars",
    "adjustment_factors": "cn_a_adjustment_factors",
    "finance_basic": "cn_a_financial_statements",
    "fx_rate_records": "fx_rates",
    "factor_exposure_records": "derived_market_features",
}
_TIME_ALIASES = {
    "effective_at": (
        "effective_at",
        "effective_time",
        "trade_date",
        "report_date",
        "date",
    ),
    "known_at": (
        "known_at",
        "known_time",
        "announced_at",
        "announcement_date",
        "created_at",
    ),
    "ingested_at": (
        "ingested_at",
        "ingested_time",
        "updated_at",
        "created_at",
    ),
}


class DataFactRebuildError(RuntimeError):
    """事实无法无损、确定性地重建时阻断切换。"""


@dataclass(frozen=True, slots=True)
class RebuiltRawFact:
    source_table: str
    source_key: str
    raw_object_id: str
    extraction_event_id: str
    object_uri: str
    object_hash: str
    byte_size: int

    def to_json(self) -> Mapping[str, object]:
        return {
            "source_table": self.source_table,
            "source_key": self.source_key,
            "raw_object_id": self.raw_object_id,
            "extraction_event_id": self.extraction_event_id,
            "object_uri": self.object_uri,
            "object_hash": self.object_hash,
            "byte_size": self.byte_size,
        }


@dataclass(frozen=True, slots=True)
class RebuiltCanonicalFact:
    source_table: str
    asset_key: str
    partition_id: str
    object_uri: str
    file_hash: str
    manifest_uri: str
    manifest_hash: str
    row_count: int
    schema_hash: str
    coverage: Mapping[str, object]
    effective_time_range: Mapping[str, str]
    known_time_range: Mapping[str, str]
    ingested_time_range: Mapping[str, str]

    def to_json(self) -> Mapping[str, object]:
        return {
            "source_table": self.source_table,
            "asset_key": self.asset_key,
            "partition_id": self.partition_id,
            "object_uri": self.object_uri,
            "file_hash": self.file_hash,
            "manifest_uri": self.manifest_uri,
            "manifest_hash": self.manifest_hash,
            "row_count": self.row_count,
            "schema_hash": self.schema_hash,
            "coverage": self.coverage,
            "effective_time_range": self.effective_time_range,
            "known_time_range": self.known_time_range,
            "ingested_time_range": self.ingested_time_range,
        }


@dataclass(frozen=True, slots=True)
class DataFactRebuildReceipt:
    source_manifest_hash: str
    raw_facts: tuple[RebuiltRawFact, ...]
    canonical_facts: tuple[RebuiltCanonicalFact, ...]
    snapshot_manifest: Mapping[str, object]
    releases: tuple[Mapping[str, object], ...]
    lineage: tuple[Mapping[str, object], ...]
    receipt_hash: str

    def payload(self) -> Mapping[str, object]:
        return {
            "schema_version": 1,
            "source_manifest_hash": self.source_manifest_hash,
            "raw_facts": [item.to_json() for item in self.raw_facts],
            "canonical_facts": [item.to_json() for item in self.canonical_facts],
            "snapshot_manifest": self.snapshot_manifest,
            "releases": self.releases,
            "lineage": self.lineage,
        }

    def to_json(self) -> Mapping[str, object]:
        return {**self.payload(), "receipt_hash": self.receipt_hash}


class DataFactRebuilder:
    """只消费冻结 bundle；输出可由目标 Repository 原子导入的迁移事实。"""

    def __init__(
        self,
        *,
        bundle: CutoverBundle,
        object_root: Path,
        public_uri_prefix: str = "https://objects.local/data-platform-cutover",
    ) -> None:
        self._bundle = bundle
        self._root = object_root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._raw_store = LocalRawObjectStore(
            self._root,
            public_uri_prefix=public_uri_prefix,
        )
        self._canonical_store = LocalCanonicalObjectStore(
            self._root,
            public_uri_prefix=public_uri_prefix,
        )

    def rebuild(self) -> DataFactRebuildReceipt:
        raw_facts = self._rebuild_raw()
        canonical_facts = self._rebuild_canonical()
        snapshot = self._snapshot_manifest(canonical_facts)
        releases = self._releases(snapshot, canonical_facts)
        lineage = self._lineage(raw_facts, canonical_facts, snapshot, releases)
        payload = {
            "schema_version": 1,
            "source_manifest_hash": self._bundle.manifest.manifest_hash,
            "raw_facts": [item.to_json() for item in raw_facts],
            "canonical_facts": [item.to_json() for item in canonical_facts],
            "snapshot_manifest": snapshot,
            "releases": releases,
            "lineage": lineage,
        }
        receipt = DataFactRebuildReceipt(
            source_manifest_hash=self._bundle.manifest.manifest_hash,
            raw_facts=raw_facts,
            canonical_facts=canonical_facts,
            snapshot_manifest=snapshot,
            releases=releases,
            lineage=lineage,
            receipt_hash=str(stable_hash(payload)),
        )
        self._publish_receipt(receipt)
        return receipt

    def _rebuild_raw(self) -> tuple[RebuiltRawFact, ...]:
        facts: list[RebuiltRawFact] = []
        for table in self._bundle.manifest.tables:
            if table.name not in _RAW_TABLES:
                continue
            for record in self._bundle.records(table):
                body = self._raw_body(record)
                staged = self._raw_store.stage(
                    RawObjectStageRequest(
                        body=(body,),
                        media_type="application/json",
                        content_encoding="identity",
                        retention_class=RawRetentionClass.ARCHIVE,
                        max_bytes=max(1, len(body)),
                    )
                )
                committed = self._raw_store.commit(staged)
                facts.append(
                    RebuiltRawFact(
                        source_table=table.name,
                        source_key=record.source_key,
                        raw_object_id=self._id("raw-object", record.source_key),
                        extraction_event_id=self._id(
                            "extraction-event",
                            record.source_key,
                        ),
                        object_uri=committed.object_uri,
                        object_hash=str(staged.sha256),
                        byte_size=staged.byte_size,
                    )
                )
        return tuple(sorted(facts, key=lambda item: (item.source_table, item.source_key)))

    def _rebuild_canonical(self) -> tuple[RebuiltCanonicalFact, ...]:
        facts: list[RebuiltCanonicalFact] = []
        for table in self._bundle.manifest.tables:
            asset_key = _CANONICAL_ASSETS.get(table.name)
            if asset_key is None or table.row_count == 0:
                continue
            records = self._bundle.records(table)
            rows = tuple(self._canonical_row(item) for item in records)
            batch = pa.RecordBatch.from_pylist(list(rows))
            ranges = {
                name: self._time_range(rows, name)
                for name in ("effective_at", "known_at", "ingested_at")
            }
            coverage = self._coverage(asset_key, rows, ranges["effective_at"])
            partition_id = self._id("canonical-partition", table.name)
            contract_hash = stable_hash(
                {
                    "asset_key": asset_key,
                    "columns": table.columns,
                    "migration": "G8",
                }
            )
            staged = self._canonical_store.stage_parquet(
                CanonicalParquetStageRequest(
                    partition_id=partition_id,
                    disposition=CanonicalDisposition.CANONICAL,
                    batches=(batch,),
                    contract_id=self._id("contract", asset_key),
                    contract_version=1,
                    contract_schema_hash=arrow_schema_hash(batch.schema),
                    contract_definition_hash=contract_hash,
                    partition_key_hash=stable_hash(coverage),
                    max_bytes=512 * 1024 * 1024,
                )
            )
            committed = self._canonical_store.commit(staged)
            manifest_body = canonical_json_bytes(
                {
                    "schema_version": 1,
                    "source_manifest_hash": self._bundle.manifest.manifest_hash,
                    "source_table": table.name,
                    "source_records_hash": table.records_hash,
                    "asset_key": asset_key,
                    "partition_id": partition_id,
                    "object_uri": committed.object_uri,
                    "file_hash": str(staged.file_hash),
                    "row_count": staged.row_count,
                    "schema_hash": str(staged.arrow_schema_hash),
                    "coverage": coverage,
                    "effective_time_range": ranges["effective_at"],
                    "known_time_range": ranges["known_at"],
                    "ingested_time_range": ranges["ingested_at"],
                }
            )
            manifest = self._canonical_store.stage_manifest(
                CanonicalManifestStageRequest(
                    partition_id=partition_id,
                    disposition=CanonicalDisposition.CANONICAL,
                    body=manifest_body,
                    max_bytes=4 * 1024 * 1024,
                )
            )
            manifest_commit = self._canonical_store.commit(manifest)
            facts.append(
                RebuiltCanonicalFact(
                    source_table=table.name,
                    asset_key=asset_key,
                    partition_id=partition_id,
                    object_uri=committed.object_uri,
                    file_hash=str(staged.file_hash),
                    manifest_uri=manifest_commit.object_uri,
                    manifest_hash=str(manifest.file_hash),
                    row_count=staged.row_count or 0,
                    schema_hash=str(staged.arrow_schema_hash),
                    coverage=coverage,
                    effective_time_range=ranges["effective_at"],
                    known_time_range=ranges["known_at"],
                    ingested_time_range=ranges["ingested_at"],
                )
            )
        return tuple(sorted(facts, key=lambda item: item.asset_key))

    def _snapshot_manifest(
        self,
        facts: Sequence[RebuiltCanonicalFact],
    ) -> Mapping[str, object]:
        payload: dict[str, object] = {
            "schema_version": 1,
            "snapshot_id": self._id("snapshot", self._bundle.manifest.manifest_hash),
            "source_manifest_hash": self._bundle.manifest.manifest_hash,
            "partitions": [item.to_json() for item in facts],
            "row_count": sum(item.row_count for item in facts),
        }
        payload["manifest_hash"] = str(stable_hash(payload))
        return payload

    def _releases(
        self,
        snapshot: Mapping[str, object],
        facts: Sequence[RebuiltCanonicalFact],
    ) -> tuple[Mapping[str, object], ...]:
        return tuple(
            {
                "release_id": self._id("release", item.asset_key),
                "asset_key": item.asset_key,
                "snapshot_id": snapshot["snapshot_id"],
                "channel": "production",
                "generation": 1,
                "manifest_hash": snapshot["manifest_hash"],
                "publication_reason": "G8_offline_rebuild_verified",
            }
            for item in facts
        )

    def _lineage(
        self,
        raw_facts: Sequence[RebuiltRawFact],
        canonical_facts: Sequence[RebuiltCanonicalFact],
        snapshot: Mapping[str, object],
        releases: Sequence[Mapping[str, object]],
    ) -> tuple[Mapping[str, object], ...]:
        nodes: list[Mapping[str, object]] = []
        for raw in raw_facts:
            nodes.append(
                {
                    "lineage_id": self._id("lineage", raw.raw_object_id),
                    "kind": "legacy_record_to_raw_object",
                    "input_ref": f"{raw.source_table}:{raw.source_key}",
                    "output_ref": f"raw_object:{raw.raw_object_id}",
                    "evidence_hash": raw.object_hash,
                }
            )
        for fact in canonical_facts:
            nodes.append(
                {
                    "lineage_id": self._id("lineage", fact.partition_id),
                    "kind": "legacy_table_to_canonical_partition",
                    "input_ref": f"legacy_table:{fact.source_table}",
                    "output_ref": f"canonical_partition:{fact.partition_id}",
                    "evidence_hash": fact.manifest_hash,
                }
            )
        for release in releases:
            release_id = str(release["release_id"])
            nodes.append(
                {
                    "lineage_id": self._id("lineage", release_id),
                    "kind": "snapshot_to_release",
                    "input_ref": f"snapshot:{snapshot['snapshot_id']}",
                    "output_ref": f"release:{release_id}",
                    "evidence_hash": snapshot["manifest_hash"],
                }
            )
        return tuple(nodes)

    def _publish_receipt(self, receipt: DataFactRebuildReceipt) -> None:
        target = self._root / "cutover-data-facts.json"
        body = canonical_json_bytes(receipt.to_json()) + b"\n"
        if target.exists():
            if target.read_bytes() != body:
                raise DataFactRebuildError("目标已存在不同的数据事实重建 receipt。")
            return
        temporary = self._root / ".cutover-data-facts.json.part"
        with temporary.open("xb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)

    def _raw_body(self, record: ExportedRecord) -> bytes:
        payload = record.payload.get("payload", record.payload)
        if isinstance(payload, Mapping) and payload.get("encoding") == "base64":
            encoded = payload.get("body")
            expected = payload.get("sha256")
            if not isinstance(encoded, str) or not isinstance(expected, str):
                raise DataFactRebuildError("base64 raw payload 缺少 body 或 sha256。")
            body = base64.b64decode(encoded, validate=True)
            actual = f"sha256:{hashlib.sha256(body).hexdigest()}"
            if actual != expected:
                raise DataFactRebuildError("base64 raw payload hash 与冻结证据不一致。")
            return body
        return canonical_json_bytes(payload)

    @staticmethod
    def _canonical_row(record: ExportedRecord) -> Mapping[str, object]:
        row: dict[str, object] = {"source_record_hash": record.payload_hash}
        for key, value in sorted(record.payload.items()):
            if isinstance(value, (Mapping, list, tuple)):
                raise DataFactRebuildError(
                    f"{record.source_table}.{key} 是嵌套 JSON，必须由资产专用转换器处理。"
                )
            row[key] = value
        for target, aliases in _TIME_ALIASES.items():
            value = next((row[name] for name in aliases if row.get(name) is not None), None)
            if value is None:
                raise DataFactRebuildError(
                    f"{record.source_table} 缺少 {target} 的可验证时间来源。"
                )
            row[target] = DataFactRebuilder._normalize_time(value, field=target)
        return row

    @staticmethod
    def _normalize_time(value: object, *, field: str) -> str:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str):
            candidate = value.replace("Z", "+00:00")
            try:
                parsed = datetime.fromisoformat(candidate)
            except ValueError:
                try:
                    parsed = datetime.fromisoformat(f"{value}T00:00:00+00:00")
                except ValueError as exc:
                    raise DataFactRebuildError(f"{field} 不是 ISO 日期或时间。") from exc
        else:
            raise DataFactRebuildError(f"{field} 必须是 ISO 日期或时间。")
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _time_range(
        rows: Sequence[Mapping[str, object]],
        field: str,
    ) -> Mapping[str, str]:
        values = sorted(str(row[field]) for row in rows)
        return {"start": values[0], "end": values[-1]}

    @staticmethod
    def _coverage(
        asset_key: str,
        rows: Sequence[Mapping[str, object]],
        effective_range: Mapping[str, str],
    ) -> Mapping[str, object]:
        identifiers = sorted(
            {
                str(row[field])
                for row in rows
                for field in ("security_id", "instrument_id", "symbol", "ts_code", "pair")
                if row.get(field) is not None
            }
        )
        return {
            "asset_key": asset_key,
            "identifiers": identifiers,
            "time_range": effective_range,
        }

    def _id(self, kind: str, value: str) -> str:
        return str(
            uuid5(
                NAMESPACE_URL,
                f"wealth-quant:data-cutover:{self._bundle.manifest.manifest_hash}:{kind}:{value}",
            )
        )


__all__ = [
    "DataFactRebuildError",
    "DataFactRebuildReceipt",
    "DataFactRebuilder",
    "RebuiltCanonicalFact",
    "RebuiltRawFact",
]
