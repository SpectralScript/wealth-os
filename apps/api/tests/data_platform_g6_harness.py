"""G6 资产 Snapshot/Query 共用的纯测试装配；不接旧 DataHub。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pyarrow as pa
import pyarrow.parquet as pq

from app.application.data import ResolvedSnapshot
from app.application.data.contract_preflight import arrow_schema_hash
from app.domain.data import (
    AssetMaterialization,
    AssetMaterializationStatus,
    AssetRelease,
    CanonicalInputKind,
    CanonicalInputRef,
    CanonicalPartition,
    ContentHash,
    DataRun,
    DataScope,
    DatasetSnapshot,
    PartitionKey,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
)
from app.domain.data.asset_definitions import AssetDefinition
from app.domain.data.materializations import MaterializationInputKind
from app.domain.data.runs import (
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
)
from app.infrastructure.data import LocalCanonicalObjectLocator


@dataclass(frozen=True, slots=True)
class FrozenAssetHarness:
    resolved: ResolvedSnapshot
    locator: LocalCanonicalObjectLocator


def build_frozen_asset_harness(
    *,
    root: Path,
    definition: AssetDefinition,
    partitions: tuple[tuple[PartitionKey, DataScope, pa.RecordBatch], ...],
    coverage: DataScope,
    as_of: datetime,
    channel: ReleaseChannel = ReleaseChannel.RESEARCH,
) -> FrozenAssetHarness:
    """把正式定义与 Arrow fixture 装配为真实 Parquet Snapshot/Release。"""

    if not partitions:
        raise ValueError("G6 Snapshot harness 至少需要一个分区。")
    materialization_definition = definition.materializations[0]
    if definition.contract.definition_hash is None:
        raise ValueError("DataContract 缺少 definition_hash。")
    if materialization_definition.definition_hash is None:
        raise ValueError("MaterializationDefinition 缺少 definition_hash。")
    ids = {
        name: _id(definition.asset.asset_key.value, name)
        for name in (
            "run",
            "materialization",
            "source",
            "stream",
            "raw",
            "snapshot",
            "release",
        )
    }
    object_root = root / "objects"
    schema_hash: ContentHash | None = None
    canonical_partitions: list[CanonicalPartition] = []
    total_bytes = 0
    total_rows = 0
    for index, (partition_key, partition_scope, batch) in enumerate(
        partitions,
        start=1,
    ):
        table = pa.Table.from_batches((batch,))
        current_schema_hash = arrow_schema_hash(table.schema)
        if schema_hash is None:
            schema_hash = current_schema_hash
        elif current_schema_hash != schema_hash:
            raise ValueError("同一 Snapshot 的 Arrow schema 必须一致。")
        relative = Path("canonical") / definition.asset.asset_key.value / f"{index}.parquet"
        path = object_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(
            table,
            path,
            compression="zstd",
            use_dictionary=False,
            version="2.6",
        )
        body = path.read_bytes()
        file_hash = ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")
        partition_id = _id(definition.asset.asset_key.value, f"partition:{index}")
        rows = batch.to_pylist()
        known_values = [row[definition.contract.known_time_field] for row in rows]
        ingested_values = [row[definition.contract.ingested_time_field] for row in rows]
        assert all(isinstance(item, datetime) for item in known_values)
        assert all(isinstance(item, datetime) for item in ingested_values)
        canonical_partitions.append(
            CanonicalPartition(
                id=partition_id,
                asset_materialization_id=ids["materialization"],
                run_id=ids["run"],
                run_partition_id=_id(
                    definition.asset.asset_key.value,
                    f"run-partition:{index}",
                ),
                created_by_task_run_id=_id(
                    definition.asset.asset_key.value,
                    f"task:{index}",
                ),
                data_asset_id=definition.asset.id,
                data_contract_id=definition.contract.id,
                data_contract_version=definition.contract.version.value,
                data_contract_hash=definition.contract.definition_hash,
                materialization_definition_id=materialization_definition.id,
                materialization_code=materialization_definition.code,
                materialization_version=materialization_definition.version,
                materialization_definition_hash=(materialization_definition.definition_hash),
                transform_code_hash=materialization_definition.code_hash,
                inputs=(
                    CanonicalInputRef(
                        kind=(
                            CanonicalInputKind.RAW_OBJECT
                            if any(
                                item.input_kind is MaterializationInputKind.SOURCE_STREAM
                                for item in materialization_definition.inputs
                            )
                            else CanonicalInputKind.DATASET_SNAPSHOT
                        ),
                        object_id=(
                            ids["raw"]
                            if any(
                                item.input_kind is MaterializationInputKind.SOURCE_STREAM
                                for item in materialization_definition.inputs
                            )
                            else ids["snapshot"]
                        ),
                        content_hash=ContentHash(
                            f"sha256:{hashlib.sha256((str(index)).encode()).hexdigest()}"
                        ),
                    ),
                ),
                partition_key=partition_key,
                coverage=partition_scope,
                statistics={"row_count": batch.num_rows},
                arrow_schema_hash=current_schema_hash,
                file_hash=file_hash,
                object_uri=f"https://objects.local/{relative.as_posix()}",
                row_count=batch.num_rows,
                byte_size=len(body),
                effective_time_range=partition_scope.time_range,
                known_time_range=TimeRange(min(known_values), as_of),
                ingested_time_range=TimeRange(min(ingested_values), as_of),
                source_provenance=(
                    {
                        "source_id": ids["source"],
                        "source_stream_id": ids["stream"],
                        "connector_code": "g6_fixture",
                        "connector_revision": 1,
                    },
                ),
                quality_summary={"blocked": False, "decision": "allow"},
                created_at=as_of,
            )
        )
        total_bytes += len(body)
        total_rows += batch.num_rows
    assert schema_hash is not None
    run = DataRun(
        id=ids["run"],
        data_asset_id=definition.asset.id,
        data_contract_id=definition.contract.id,
        source_selection_policy_id=_id(
            definition.asset.asset_key.value,
            "source-policy",
        ),
        quality_policy_version_id=(
            definition.contract.default_quality_policy_version_id
            or _id(definition.asset.asset_key.value, "quality-policy")
        ),
        automation_policy_id=None,
        automation_policy_revision=None,
        firing_key=None,
        trigger_origin=TriggerOrigin.MANUAL,
        selection_mode=SelectionMode.RANGE,
        run_target=RunTarget.END_TO_END,
        scope=coverage,
        frozen_materializations=(
            FrozenMaterializationDefinition(
                id=materialization_definition.id,
                code=materialization_definition.code,
                version=materialization_definition.version,
                definition_hash=materialization_definition.definition_hash,
            ),
        ),
        frozen_source_bindings=(
            FrozenSourceBinding(
                policy_entry_priority=1,
                materialization_definition_id=materialization_definition.id,
                source_id=ids["source"],
                source_lock_version=1,
                source_stream_id=ids["stream"],
                source_stream_lock_version=1,
            ),
        ),
        frozen_input_refs=(),
        idempotency_namespace=f"asset:{definition.asset.asset_key.value}",
        idempotency_key="g6-fixture",
        request_hash=ContentHash(
            f"sha256:{hashlib.sha256(definition.asset.asset_key.value.encode()).hexdigest()}"
        ),
        parent_run_id=None,
        status=RunStatus.SUCCEEDED,
        degraded=False,
        degradation_reasons=(),
        trigger_context={"fixture": "g6_snapshot_query"},
        summary={"row_count": total_rows},
        error_code=None,
        error_message=None,
        requested_by="test:g6-harness",
        created_at=as_of - timedelta(minutes=10),
        started_at=as_of - timedelta(minutes=9),
        finished_at=as_of - timedelta(minutes=1),
        lock_version=4,
    )
    materialization = AssetMaterialization(
        id=ids["materialization"],
        run_id=run.id,
        data_asset_id=definition.asset.id,
        data_contract_id=definition.contract.id,
        quality_policy_version_id=run.quality_policy_version_id,
        materialization_definition_id=materialization_definition.id,
        status=AssetMaterializationStatus.COMMITTED,
        coverage=coverage,
        partition_manifest_uri=(
            f"https://objects.local/manifests/{definition.asset.asset_key.value}.json"
        ),
        partition_manifest_hash=ContentHash(
            f"sha256:{hashlib.sha256(b'g6-partition-manifest').hexdigest()}"
        ),
        row_count=total_rows,
        byte_count=total_bytes,
        file_count=len(canonical_partitions),
        schema_hash=schema_hash,
        input_hash=run.request_hash,
        final_check_summary={"blocked": False, "decision": "allow"},
        created_at=run.started_at or run.created_at,
        finalized_at=run.finished_at,
        lock_version=4,
    )
    source_provenance = canonical_partitions[0].source_provenance
    snapshot = DatasetSnapshot(
        id=ids["snapshot"],
        data_asset_id=definition.asset.id,
        data_contract_id=definition.contract.id,
        data_contract_version=definition.contract.version.value,
        data_contract_hash=definition.contract.definition_hash,
        materialization_definition_id=materialization_definition.id,
        materialization_code=materialization_definition.code,
        materialization_version=materialization_definition.version,
        materialization_definition_hash=materialization_definition.definition_hash,
        asset_materialization_id=materialization.id,
        created_by_run_id=run.id,
        source_selection_policy_id=run.source_selection_policy_id,
        quality_policy_version_id=run.quality_policy_version_id,
        automation_policy_id=None,
        automation_policy_revision=None,
        canonical_partition_ids=tuple(item.id for item in canonical_partitions),
        coverage=coverage,
        effective_time_range=coverage.time_range,
        known_time_range=TimeRange(
            min(item.known_time_range.start for item in canonical_partitions),
            as_of,
        ),
        ingested_time_range=TimeRange(
            min(item.ingested_time_range.start for item in canonical_partitions),
            as_of,
        ),
        row_count=total_rows,
        byte_count=total_bytes,
        file_count=len(canonical_partitions),
        schema_hash=schema_hash,
        input_snapshot_refs=(),
        source_provenance=source_provenance,
        watermark_before={},
        watermark_after={"as_of": as_of.isoformat()},
        quality_summary={"blocked": False, "decision": "allow"},
        degraded=False,
        degradation_reasons=(),
        fallback_details={},
        as_of=as_of,
        creation_reason="g6_asset_fixture",
        manifest_uri=(f"https://objects.local/snapshots/{definition.asset.asset_key.value}.json"),
        created_at=as_of,
    )
    release = AssetRelease(
        id=ids["release"],
        data_asset_id=definition.asset.id,
        snapshot_id=snapshot.id,
        channel=channel,
        generation=1,
        previous_release_id=None,
        previous_generation=None,
        publication_reason="g6_quality_gate_passed",
        fitness_evidence={"blocked": False, "decision": "allowed"},
        requested_by="test:g6-harness",
        approved_by="test:g6-harness",
        published_by="test:g6-harness",
        published_at=as_of + timedelta(seconds=1),
    )
    return FrozenAssetHarness(
        resolved=ResolvedSnapshot(
            asset=definition.asset,
            contract=definition.contract,
            release=release,
            snapshot=snapshot,
            materialization=materialization,
            run=run,
            partitions=tuple(canonical_partitions),
            resolved_at=as_of + timedelta(seconds=2),
        ),
        locator=LocalCanonicalObjectLocator(object_root),
    )


def _id(asset_key: str, name: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"wealth-quant:g6:{asset_key}:{name}"))
