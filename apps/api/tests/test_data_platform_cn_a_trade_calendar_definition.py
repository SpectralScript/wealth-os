from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pytest

from app.application.data import (
    AssetCheckRunner,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotSelector,
)
from app.application.data.asset_definitions import (
    CN_A_TRADE_CALENDAR_ASSET_KEY,
    TradeCalendarSourceBinding,
    build_cn_a_daily_bars_automation_policy,
    build_cn_a_trade_calendar_check_registry,
    build_cn_a_trade_calendar_definition,
    build_cn_a_trade_calendar_quality_policy,
    build_cn_a_trade_calendar_source_selection_policy,
    build_cn_a_trade_calendar_transform_registry,
    resolve_market_session,
    trade_calendar_arrow_schema,
    trade_calendar_source_schema_hash,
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
    CN_A_MARKET_CALENDAR_STREAM_SPEC,
    ControlledJsonDeliveryConnector,
    DuckDBPointInTimeQueryPort,
)
from tests.data_platform_g6_harness import build_frozen_asset_harness

NOW = datetime(2026, 7, 30, 8, tzinfo=UTC)
SOURCE_ID = "38000000-0000-4000-8000-000000000011"
STREAM_ID = "38000000-0000-4000-8000-000000000012"
RAW_ID = "38000000-0000-4000-8000-000000000013"
FIELDS = CN_A_MARKET_CALENDAR_STREAM_SPEC.fields
BASELINE = Path(__file__).parent / "fixtures/data_platform/g6/cn_a_trade_calendar_baseline.json"


def _row(
    session_date: str,
    *,
    session_type: str = "open",
    opens_at: str = "2026-07-30T01:30:00Z",
    closes_at: str = "2026-07-30T07:00:00Z",
    known_at: str = "2026-01-01T00:00:00Z",
) -> dict[str, str]:
    values = {
        "market": "CN_A",
        "session_date": session_date,
        "session_type": session_type,
        "opens_at": opens_at,
        "closes_at": closes_at,
        "settlement_date": session_date,
        "rule_code": "price_limit",
        "rule_value": "0.10",
        "rule_effective_from": "2026-01-01",
        "rule_effective_to": "",
        "known_at": known_at,
    }
    assert tuple(values) == FIELDS
    return values


def _payload(*rows: dict[str, str]) -> bytes:
    return json.dumps(
        {"schema_version": 1, "rows": rows},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _fixture_payload() -> bytes:
    return _payload(
        _row("2026-07-29"),
        _row(
            "2026-07-30",
            session_type="half_day",
            closes_at="2026-07-30T03:30:00Z",
        ),
        _row(
            "2026-10-01",
            session_type="open",
            known_at="2026-01-01T00:00:00Z",
        ),
        _row(
            "2026-10-01",
            session_type="closed",
            opens_at="",
            closes_at="",
            known_at="2026-07-01T00:00:00Z",
        ),
    )


def _context(payload: bytes, *, started_at: datetime = NOW) -> MaterializationContext:
    definition = build_cn_a_trade_calendar_definition()
    materialization = definition.materializations[0]
    assert definition.contract.schema_hash is not None
    assert materialization.definition_hash is not None
    return MaterializationContext(
        asset=MaterializationAssetRef(definition.asset.id, definition.asset.asset_key),
        contract=MaterializationContractRef(
            definition.contract.id,
            definition.contract.version,
            definition.contract.schema_hash,
        ),
        definition=MaterializationDefinitionRef(
            materialization.id,
            materialization.code,
            materialization.version,
            materialization.definition_hash,
        ),
        scope=DataScope(
            TimeRange(
                datetime(2026, 1, 1, tzinfo=UTC),
                datetime(2027, 1, 1, tzinfo=UTC),
            ),
            (),
            (),
        ),
        raw_inputs={
            "market_sessions": LoadedRawInput(
                objects=(
                    RawObjectInputRef(
                        RAW_ID,
                        ContentHash(f"sha256:{hashlib.sha256(payload).hexdigest()}"),
                        trade_calendar_source_schema_hash(),
                        len(payload),
                        4,
                        "application/json",
                    ),
                ),
                payloads=(payload,),
            )
        },
        upstream_inputs={},
        parameters={},
        clock=RunClock(started_at, started_at + timedelta(minutes=2)),
        lineage=(),
    )


def _transform(
    payload: bytes | None = None,
    *,
    started_at: datetime = NOW,
) -> pa.RecordBatch:
    definition = build_cn_a_trade_calendar_definition()
    registration = build_cn_a_trade_calendar_transform_registry().resolve(
        definition.materializations[0]
    )
    return tuple(
        registration.transform(
            _context(payload or _fixture_payload(), started_at=started_at)
        ).batches
    )[0]


def test_stream_schema_and_controlled_connector_are_closed() -> None:
    class Reader:
        def read(self, delivery_ref: str, *, max_bytes: int) -> bytes:
            assert delivery_ref == "calendar:2026"
            assert max_bytes == CN_A_MARKET_CALENDAR_STREAM_SPEC.max_delivery_bytes
            return _fixture_payload()

    connector = ControlledJsonDeliveryConnector(
        spec=CN_A_MARKET_CALENDAR_STREAM_SPEC,
        reader=Reader(),
        clock=lambda: NOW,
    )

    assert connector.connector_code == CN_A_MARKET_CALENDAR_STREAM_SPEC.connector_code
    assert CN_A_MARKET_CALENDAR_STREAM_SPEC.schema_hash == trade_calendar_source_schema_hash()


def test_half_day_holiday_revision_and_historical_clock() -> None:
    batch = _transform()
    assert batch.schema == trade_calendar_arrow_schema()
    rows = batch.to_pylist()
    assert len(rows) == 4
    assert next(row for row in rows if row["session_type"] == "half_day")["closes_at"] == datetime(
        2026, 7, 30, 3, 30, tzinfo=UTC
    )
    initial_batch = _transform(
        _payload(
            _row(
                "2026-10-01",
                session_type="open",
                known_at="2026-01-01T00:00:00Z",
            )
        ),
        started_at=datetime(2026, 2, 1, tzinfo=UTC),
    )
    revised_batch = _transform(
        _payload(
            _row(
                "2026-10-01",
                session_type="closed",
                opens_at="",
                closes_at="",
                known_at="2026-07-01T00:00:00Z",
            )
        ),
        started_at=NOW,
    )
    early = resolve_market_session(
        (initial_batch, revised_batch),
        market="CN_A",
        session_date=date(2026, 10, 1),
        decision_time=datetime(2026, 6, 1, tzinfo=UTC),
    )
    revised = resolve_market_session(
        (initial_batch, revised_batch),
        market="CN_A",
        session_date=date(2026, 10, 1),
        decision_time=NOW,
    )
    assert early["session_type"] == "open"
    assert revised["session_type"] == "closed"


def test_invalid_session_fails_closed_and_policies_are_strict() -> None:
    with pytest.raises(ValueError, match="交易时段"):
        _transform(_payload(_row("2026-07-30", opens_at="", closes_at="")))

    definition = build_cn_a_trade_calendar_definition()
    policy = build_cn_a_trade_calendar_quality_policy()
    checks = {check.code: check for check in definition.checks}
    results = AssetCheckRunner(build_cn_a_trade_calendar_check_registry()).evaluate(
        contract=definition.contract,
        batches=(_transform(),),
        partition_key=PartitionKey({"session_date": "2026-07-30"}),
        coverage=_context(_fixture_payload()).scope,
        checks=tuple((spec, checks[spec.asset_check_code]) for spec in policy.check_specs),
    )
    source = build_cn_a_trade_calendar_source_selection_policy(
        TradeCalendarSourceBinding(SOURCE_ID, STREAM_ID)
    )
    automation = build_cn_a_daily_bars_automation_policy(
        calendar_asset_id=definition.asset.id
    )
    assert all(result.status is AssetCheckResultStatus.PASSED for result in results)
    assert policy.waiver_policy.enabled is False
    assert source.fallback_policy.enabled is False
    assert automation.trigger.config["calendar_asset_id"] == definition.asset.id


def test_frozen_baseline_snapshot_and_query(tmp_path: Path) -> None:
    definition = build_cn_a_trade_calendar_definition()
    batch = _transform()
    baseline = json.loads(BASELINE.read_text())
    assert str(definition.definition_hash) == baseline["definition_hash"]
    assert str(definition.contract.schema_hash) == baseline["contract_schema_hash"]
    assert str(definition.materializations[0].definition_hash) == baseline[
        "materialization_definition_hash"
    ]
    assert str(arrow_table_hash(pa.Table.from_batches((batch,)))) == baseline[
        "fixture_result_hash"
    ]
    partition = PartitionKey({"session_date": "2026-07-30"})
    coverage = DataScope(
        TimeRange(
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2027, 1, 1, tzinfo=UTC),
        ),
        (partition,),
        (),
    )
    harness = build_frozen_asset_harness(
        root=tmp_path,
        definition=definition,
        partitions=((partition, coverage, batch),),
        coverage=coverage,
        as_of=NOW + timedelta(minutes=1),
    )
    result = DuckDBPointInTimeQueryPort(locator=harness.locator).query(
        harness.resolved,
        SnapshotQueryRequest(
            receipt_id="38000000-0000-4000-8000-000000000021",
            selector=SnapshotSelector(
                asset_key=CN_A_TRADE_CALENDAR_ASSET_KEY,
                release_id=harness.resolved.release.id,
            ),
            mode=SnapshotQueryMode.POINT_IN_TIME,
            consumer_type="research_fixture",
            consumer_id="test:cn_a_trade_calendar",
            purpose=Purpose.RESEARCH,
            scope=coverage,
            decision_time=NOW + timedelta(minutes=1),
            semantics={"timestamp_timezone": "UTC"},
            selected_fields=("market", "session_date", "session_type", "known_at"),
            limit=20,
        ),
    )
    assert harness.resolved.release.channel is ReleaseChannel.RESEARCH
    assert result.table.num_rows == 3
    assert "closed" in result.table["session_type"].to_pylist()
