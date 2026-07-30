from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pytest

from app.application.data import (
    ArrowContractPreflight,
    AssetCheckRunner,
    AssetDefinitionCompiler,
    ConnectorCredentials,
    ConnectorRequest,
    DefinitionRegistry,
    RawEnvelopeStatus,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotSelector,
)
from app.application.data.asset_definitions import (
    CN_A_DAILY_BARS_ASSET_KEY,
    CN_A_INSTRUMENTS_ASSET_KEY,
    InstrumentRegistrySourceBinding,
    build_cn_a_instruments_automation_policy,
    build_cn_a_instruments_check_registry,
    build_cn_a_instruments_definition,
    build_cn_a_instruments_quality_policy,
    build_cn_a_instruments_source_selection_policy,
    build_cn_a_instruments_transform_registry,
    instrument_identity_arrow_schema,
    instrument_registry_source_schema_hash,
    register_cn_a_daily_bars_definition,
    register_cn_a_instruments_definition,
    resolve_instrument_identity,
)
from app.application.data.materialization_runner import (
    LoadedRawInput,
    MaterializationAssetRef,
    MaterializationContext,
    MaterializationContractRef,
    MaterializationDefinitionRef,
    RawObjectInputRef,
    RunClock,
)
from app.application.data.querying import arrow_table_hash
from app.domain.data import (
    AssetCheckResultStatus,
    ContentHash,
    DataScope,
    PartitionKey,
    Purpose,
    ReleaseChannel,
    TimeRange,
)
from app.infrastructure.data import (
    INSTRUMENT_REGISTRY_CONNECTOR_CODE,
    INSTRUMENT_REGISTRY_FIELDS,
    INSTRUMENT_REGISTRY_SCHEMA_HASH,
    INSTRUMENT_REGISTRY_STREAM_KEY,
    DuckDBPointInTimeQueryPort,
    InstrumentRegistryConnector,
    InstrumentRegistryConnectorError,
    instrument_registry_connector_definition,
    instrument_registry_stream_definition,
)
from tests.data_platform_g6_harness import build_frozen_asset_harness

NOW = datetime(2026, 7, 30, 8, tzinfo=UTC)
SOURCE_ID = "7a000000-0000-4000-8000-000000000001"
STREAM_ID = "7a000000-0000-4000-8000-000000000002"
RAW_OBJECT_ID = "7a000000-0000-4000-8000-000000000003"
INSTRUMENT_ID = "7a000000-0000-4000-8000-000000000004"
OTHER_INSTRUMENT_ID = "7a000000-0000-4000-8000-000000000005"
BASELINE = (
    Path(__file__).parent
    / "fixtures/data_platform/g6/cn_a_instruments_baseline.json"
)


class _Reader:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.calls: list[tuple[str, int]] = []

    def read(self, delivery_ref: str, *, max_bytes: int) -> bytes:
        self.calls.append((delivery_ref, max_bytes))
        return self.payload


def _row(
    *,
    instrument_id: str = INSTRUMENT_ID,
    market: str = "CN_A",
    exchange: str = "XSHG",
    identifier_type: str = "provider_code",
    identifier_value: str = "600000.SH",
    provider_code: str = "tushare",
    valid_from: str = "2020-01-01",
    valid_to: str = "2024-05-31",
    status: str = "active",
    known_at: str = "2020-01-01T00:00:00Z",
) -> dict[str, str]:
    values = {
        "instrument_id": instrument_id,
        "market": market,
        "exchange": exchange,
        "currency": "CNY",
        "instrument_type": "equity",
        "name": "示例证券",
        "identifier_type": identifier_type,
        "identifier_value": identifier_value,
        "provider_code": provider_code,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "status": status,
        "known_at": known_at,
    }
    assert tuple(values) == INSTRUMENT_REGISTRY_FIELDS
    return values


def _payload(*rows: dict[str, str]) -> bytes:
    return json.dumps(
        {"schema_version": 1, "rows": list(rows)},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _request(payload: bytes, **parameter_overrides: object) -> ConnectorRequest:
    parameters: dict[str, object] = {
        "delivery_ref": "identity-registry:2026-07-30",
        "content_sha256": f"sha256:{hashlib.sha256(payload).hexdigest()}",
        "published_at": "2026-07-30T07:00:00Z",
    }
    parameters.update(parameter_overrides)
    return ConnectorRequest(
        request_id="7a000000-0000-4000-8000-000000000011",
        source_id=SOURCE_ID,
        source_stream_id=STREAM_ID,
        connector_code=INSTRUMENT_REGISTRY_CONNECTOR_CODE,
        connector_revision=1,
        stream_key=INSTRUMENT_REGISTRY_STREAM_KEY,
        stream_revision=1,
        parameters=parameters,
        page_cursor={},
        expected_schema_hash=INSTRUMENT_REGISTRY_SCHEMA_HASH,
        config={},
        credentials=ConnectorCredentials({}),
        deadline=NOW + timedelta(minutes=1),
    )


def _context(payload: bytes) -> MaterializationContext:
    definition = build_cn_a_instruments_definition()
    materialization = definition.materializations[0]
    assert definition.contract.schema_hash is not None
    assert materialization.definition_hash is not None
    return MaterializationContext(
        asset=MaterializationAssetRef(
            data_asset_id=definition.asset.id,
            asset_key=definition.asset.asset_key,
        ),
        contract=MaterializationContractRef(
            data_contract_id=definition.contract.id,
            version=definition.contract.version,
            schema_hash=definition.contract.schema_hash,
        ),
        definition=MaterializationDefinitionRef(
            materialization_definition_id=materialization.id,
            code=materialization.code,
            version=materialization.version,
            definition_hash=materialization.definition_hash,
        ),
        scope=DataScope(
            time_range=TimeRange(
                datetime(2019, 1, 1, tzinfo=UTC),
                datetime(2030, 1, 1, tzinfo=UTC),
            ),
            partitions=(),
            entity_ids=(INSTRUMENT_ID,),
        ),
        raw_inputs={
            "instrument_registry": LoadedRawInput(
                objects=(
                    RawObjectInputRef(
                        raw_object_id=RAW_OBJECT_ID,
                        content_hash=ContentHash(
                            f"sha256:{hashlib.sha256(payload).hexdigest()}"
                        ),
                        schema_fingerprint=INSTRUMENT_REGISTRY_SCHEMA_HASH,
                        byte_size=len(payload),
                        row_count=3,
                        media_type="application/json",
                    ),
                ),
                payloads=(payload,),
            )
        },
        upstream_inputs={},
        parameters={},
        clock=RunClock(
            started_at=NOW,
            deadline_at=NOW + timedelta(minutes=2),
        ),
        lineage=(),
    )


def _history_payload() -> bytes:
    return _payload(
        _row(),
        _row(
            identifier_value="601000.SH",
            valid_from="2024-06-01",
            valid_to="",
            known_at="2024-05-15T00:00:00Z",
        ),
        _row(
            market="US",
            exchange="XNYS",
            identifier_type="isin",
            identifier_value="US0000000001",
            provider_code="iso",
            valid_from="2020-01-01",
            valid_to="",
        ),
    )


def _transform(payload: bytes | None = None) -> pa.RecordBatch:
    payload = payload or _history_payload()
    definition = build_cn_a_instruments_definition()
    registration = build_cn_a_instruments_transform_registry().resolve(
        definition.materializations[0]
    )
    return tuple(registration.transform(_context(payload)).batches)[0]


def test_connector_stream_verifies_opaque_delivery_checksum_and_schema() -> None:
    payload = _history_payload()
    reader = _Reader(payload)
    connector = InstrumentRegistryConnector(reader=reader, clock=lambda: NOW)

    envelope = connector.fetch(_request(payload))

    assert envelope.status is RawEnvelopeStatus.COMPLETE
    assert envelope.row_count == 3
    assert envelope.schema_fingerprint == INSTRUMENT_REGISTRY_SCHEMA_HASH
    assert envelope.source_checksum is not None
    assert envelope.source_checksum.value == hashlib.sha256(payload).hexdigest()
    assert tuple(envelope.body) == (payload,)
    assert reader.calls == [("identity-registry:2026-07-30", 16 * 1024 * 1024)]
    assert instrument_registry_connector_definition().credential_schema["properties"] == {}
    assert (
        instrument_registry_stream_definition().response_schema_hash
        == instrument_registry_source_schema_hash()
        == INSTRUMENT_REGISTRY_SCHEMA_HASH
    )


def test_connector_rejects_paths_and_fails_closed_on_checksum_drift() -> None:
    payload = _history_payload()
    connector = InstrumentRegistryConnector(
        reader=_Reader(payload),
        clock=lambda: NOW,
    )

    with pytest.raises(InstrumentRegistryConnectorError, match="opaque"):
        connector.fetch(_request(payload, delivery_ref="/tmp/identities.json"))

    envelope = connector.fetch(
        _request(payload, content_sha256=f"sha256:{'0' * 64}")
    )
    assert envelope.status is RawEnvelopeStatus.FAILED
    assert envelope.failure is not None
    assert envelope.failure.safe_code == "delivery_checksum_mismatch"
    assert tuple(envelope.body) == ()


def test_definition_compiles_with_daily_bars_using_real_identity_contract() -> None:
    registry = DefinitionRegistry()
    register_cn_a_instruments_definition(registry)
    register_cn_a_daily_bars_definition(registry)

    catalog = AssetDefinitionCompiler().compile(registry)
    identity = catalog.get(CN_A_INSTRUMENTS_ASSET_KEY)
    daily = catalog.get(CN_A_DAILY_BARS_ASSET_KEY)

    assert identity is not None
    assert daily is not None
    assert identity.direct_dependencies == ()
    assert daily.direct_dependencies == (CN_A_INSTRUMENTS_ASSET_KEY,)
    assert (
        daily.definition.materializations[0].inputs[1].required_schema_hash
        == identity.definition.contract.schema_hash
    )
    assert identity.definition.contract.primary_key[-2:] == ("valid_from", "known_at")
    assert identity.definition.contract.normalization_semantics[
        "instrument_id"
    ] == "authoritative_uuid_never_derived_from_ticker"


def test_transform_preserves_identity_across_code_change_delisting_and_market() -> None:
    batch = _transform()
    rows = batch.to_pylist()

    assert batch.schema == instrument_identity_arrow_schema()
    assert {row["instrument_id"] for row in rows} == {INSTRUMENT_ID}
    assert {row["provider_identifier"] for row in rows} == {
        "600000.SH",
        "601000.SH",
        "US0000000001",
    }
    assert {row["market"] for row in rows} == {"CN_A", "US"}
    assert all(row["ingested_at"] == NOW for row in rows)
    report = ArrowContractPreflight().validate(
        contract=build_cn_a_instruments_definition().contract,
        batches=(batch,),
    )
    assert report.row_count == 3


def test_point_in_time_resolution_uses_validity_known_and_ingested_time() -> None:
    batch = _transform()

    assert (
        resolve_instrument_identity(
            (batch,),
            provider_code="tushare",
            provider_identifier="600000.SH",
            effective_date=datetime(2024, 5, 31).date(),
            decision_time=NOW,
        )
        == INSTRUMENT_ID
    )
    assert (
        resolve_instrument_identity(
            (batch,),
            provider_code="tushare",
            provider_identifier="601000.SH",
            effective_date=datetime(2024, 6, 1).date(),
            decision_time=NOW,
        )
        == INSTRUMENT_ID
    )
    with pytest.raises(LookupError, match="不存在"):
        resolve_instrument_identity(
            (batch,),
            provider_code="tushare",
            provider_identifier="601000.SH",
            effective_date=datetime(2024, 6, 1).date(),
            decision_time=datetime(2024, 5, 1, tzinfo=UTC),
        )


def test_transform_and_quality_gate_reject_cross_instrument_identifier_overlap() -> None:
    payload = _payload(
        _row(valid_to=""),
        _row(
            instrument_id=OTHER_INSTRUMENT_ID,
            valid_from="2021-01-01",
            valid_to="",
        ),
    )
    with pytest.raises(ValueError, match="有效期"):
        _transform(payload)


def test_quality_policy_source_policy_and_automation_are_strict() -> None:
    definition = build_cn_a_instruments_definition()
    batch = _transform()
    policy = build_cn_a_instruments_quality_policy()
    checks = {item.code: item for item in definition.checks}
    results = AssetCheckRunner(build_cn_a_instruments_check_registry()).evaluate(
        contract=definition.contract,
        batches=(batch,),
        partition_key=PartitionKey({"valid_from": "2020-01-01"}),
        coverage=_context(_history_payload()).scope,
        checks=tuple(
            (spec, checks[spec.asset_check_code]) for spec in policy.check_specs
        ),
    )
    source_policy = build_cn_a_instruments_source_selection_policy(
        InstrumentRegistrySourceBinding(
            source_id=SOURCE_ID,
            source_stream_id=STREAM_ID,
        )
    )
    automation = build_cn_a_instruments_automation_policy()

    assert all(result.status is AssetCheckResultStatus.PASSED for result in results)
    assert policy.waiver_policy.enabled is False
    assert source_policy.fallback_policy.enabled is False
    assert len(source_policy.entries) == 1
    assert automation.trigger.config == {
        "expression": "30 6 * * *",
        "timezone": "Asia/Shanghai",
    }


def test_frozen_golden_baseline_has_zero_unapproved_difference() -> None:
    baseline = json.loads(BASELINE.read_text())
    definition = build_cn_a_instruments_definition()
    batch = _transform()

    assert str(definition.definition_hash) == baseline["definition_hash"]
    assert str(definition.contract.schema_hash) == baseline["contract_schema_hash"]
    assert (
        str(definition.materializations[0].definition_hash)
        == baseline["materialization_definition_hash"]
    )
    assert batch.num_rows == baseline["fixture_row_count"]
    assert str(arrow_table_hash(pa.Table.from_batches((batch,)))) == baseline[
        "fixture_result_hash"
    ]


def test_research_snapshot_and_point_in_time_query_use_frozen_identity_history(
    tmp_path: Path,
) -> None:
    definition = build_cn_a_instruments_definition()
    batch = _transform()
    rows_by_date: dict[str, list[dict[str, object]]] = {}
    for row in batch.to_pylist():
        rows_by_date.setdefault(row["valid_from"].isoformat(), []).append(row)
    partitions = tuple(
        (
            PartitionKey({"valid_from": valid_from}),
            DataScope(
                time_range=TimeRange(
                    datetime.fromisoformat(valid_from).replace(tzinfo=UTC),
                    datetime.fromisoformat(valid_from).replace(tzinfo=UTC)
                    + timedelta(days=1),
                ),
                partitions=(PartitionKey({"valid_from": valid_from}),),
                entity_ids=(INSTRUMENT_ID,),
            ),
            pa.RecordBatch.from_pylist(
                rows,
                schema=instrument_identity_arrow_schema(),
            ),
        )
        for valid_from, rows in sorted(rows_by_date.items())
    )
    coverage = DataScope(
        time_range=TimeRange(
            datetime(2019, 1, 1, tzinfo=UTC),
            datetime(2030, 1, 1, tzinfo=UTC),
        ),
        partitions=tuple(item[0] for item in partitions),
        entity_ids=(INSTRUMENT_ID,),
    )
    snapshot_time = NOW + timedelta(minutes=1)
    harness = build_frozen_asset_harness(
        root=tmp_path,
        definition=definition,
        partitions=partitions,
        coverage=coverage,
        as_of=snapshot_time,
    )
    request = SnapshotQueryRequest(
        receipt_id="7a000000-0000-4000-8000-000000000021",
        selector=SnapshotSelector(
            asset_key=CN_A_INSTRUMENTS_ASSET_KEY,
            release_id=harness.resolved.release.id,
        ),
        mode=SnapshotQueryMode.POINT_IN_TIME,
        consumer_type="research_fixture",
        consumer_id="test:cn_a_instruments",
        purpose=Purpose.RESEARCH,
        scope=DataScope(
            time_range=coverage.time_range,
            partitions=(),
            entity_ids=(INSTRUMENT_ID,),
        ),
        decision_time=snapshot_time,
        semantics={
            "instrument_id": "authoritative_uuid_never_derived_from_ticker"
        },
        selected_fields=(
            "instrument_id",
            "market",
            "provider_code",
            "provider_identifier",
            "valid_from",
            "valid_to",
            "known_at",
        ),
        limit=20,
    )

    result = DuckDBPointInTimeQueryPort(locator=harness.locator).query(
        harness.resolved,
        request,
    )

    assert harness.resolved.release.channel is ReleaseChannel.RESEARCH
    assert harness.resolved.snapshot.row_count == 3
    assert result.partition_count == 2
    assert result.table.num_rows == 3
    assert set(result.table["provider_identifier"].to_pylist()) == {
        "600000.SH",
        "601000.SH",
        "US0000000001",
    }
