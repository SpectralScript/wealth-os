"""G7 消费者的正式 Snapshot/Release/QueryReceipt 测试装配。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pyarrow as pa

from app.application.data.querying import arrow_table_hash
from app.application.data_consumers import (
    ConsumerArtifact,
    ConsumerDataRequest,
    FrozenConsumerDataset,
)
from app.domain.data import (
    AssetDefinition,
    AssetKey,
    DataScope,
    PartitionKey,
    Purpose,
    QueryReceipt,
    ReleaseChannel,
    TimeRange,
)
from tests.data_platform_g6_harness import build_frozen_asset_harness

DECISION_TIME = datetime(2026, 7, 30, 8, 5, tzinfo=UTC)
SOURCE_ID = "77000000-0000-4000-8000-000000000001"
CHECK_ID = "77000000-0000-4000-8000-000000000002"


def frozen_dataset(
    *,
    root: Path,
    input_name: str,
    definition: AssetDefinition,
    batch: pa.RecordBatch,
    channel: ReleaseChannel,
    purpose: Purpose,
    semantics: dict[str, object],
    scope: DataScope | None = None,
) -> FrozenConsumerDataset:
    partition_field = definition.contract.partition_spec["fields"][0]
    assert isinstance(partition_field, str)
    partition = PartitionKey({partition_field: "2026-07-30"})
    scope = scope or DataScope(
        TimeRange(
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2027, 1, 1, tzinfo=UTC),
        ),
        (partition,),
        (),
    )
    harness = build_frozen_asset_harness(
        root=root / input_name,
        definition=definition,
        partitions=((partition, scope, batch),),
        coverage=scope,
        as_of=DECISION_TIME - timedelta(minutes=1),
        channel=channel,
    )
    snapshot = harness.resolved.snapshot
    release = harness.resolved.release
    assert snapshot.manifest_hash is not None
    assert release.release_hash is not None
    fields = tuple(batch.schema.names)
    request = ConsumerDataRequest(
        input_name=input_name,
        asset_key=definition.asset.asset_key,
        snapshot_id=snapshot.id,
        release_id=release.id,
        purpose=purpose,
        scope=scope,
        decision_time=DECISION_TIME,
        semantics=semantics,
        selected_fields=fields,
    )
    table = pa.Table.from_batches((batch,))
    receipt = QueryReceipt(
        id=str(uuid5(NAMESPACE_URL, f"g7:receipt:{input_name}:{channel.value}")),
        consumer_type="g7_consumer",
        consumer_id="test:g7",
        purpose=purpose,
        data_asset_id=snapshot.data_asset_id,
        data_contract_id=snapshot.data_contract_id,
        data_contract_version=snapshot.data_contract_version,
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_channel=release.channel,
        release_generation=release.generation,
        release_hash=release.release_hash,
        scope=scope,
        decision_time=DECISION_TIME,
        semantics=semantics,
        selected_fields=fields,
        manifest_hash=snapshot.manifest_hash,
        result_row_count=table.num_rows,
        result_truncated=False,
        result_hash=arrow_table_hash(table),
        quality_findings=(),
        degraded=False,
        fallback_details={},
        created_at=DECISION_TIME + timedelta(seconds=1),
    )
    return FrozenConsumerDataset(
        request=request,
        snapshot=snapshot,
        release=release,
        receipt=receipt,
        table=table,
        source_ids=(SOURCE_ID,),
        check_result_ids=(CHECK_ID,),
    )


def request_map(
    datasets: dict[str, FrozenConsumerDataset],
) -> dict[str, ConsumerDataRequest]:
    return {name: dataset.request for name, dataset in datasets.items()}


class FrozenQueryPort:
    def __init__(self, datasets: dict[str, FrozenConsumerDataset]) -> None:
        self.datasets = datasets
        self.calls: list[ConsumerDataRequest] = []

    def query(self, request: ConsumerDataRequest) -> FrozenConsumerDataset:
        self.calls.append(request)
        dataset = self.datasets[request.input_name]
        if request != dataset.request:
            raise AssertionError("消费者必须原样提交已冻结请求。")
        return dataset


class ArtifactStore:
    def __init__(self) -> None:
        self.items: list[ConsumerArtifact] = []

    def append(self, artifact: ConsumerArtifact) -> None:
        self.items.append(artifact)

    def list_recent(self, *, limit: int) -> list[ConsumerArtifact]:
        return list(reversed(self.items))[:limit]


def asset_key(value: str) -> AssetKey:
    return AssetKey(value)
