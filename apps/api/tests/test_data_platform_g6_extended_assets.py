from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pyarrow as pa
import pytest

from app.application.data import (
    AssetDefinitionCompiler,
    DefinitionRegistry,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotSelector,
)
from app.application.data.asset_definitions import (
    G6_EXTENDED_ASSET_SPECS,
    asset_arrow_schema,
    build_extended_asset_definition,
    build_extended_quality_policy,
    build_extended_source_selection_policy,
    build_extended_transform_registry,
    is_production_tradable,
    register_cn_a_daily_bars_definition,
    register_cn_a_instruments_definition,
    register_cn_a_trade_calendar_definition,
    register_extended_asset_definitions,
    resolve_adjustment_factor,
    resolve_point_in_time,
)
from app.application.data.asset_definitions.cn_a_daily_bars import (
    canonical_daily_bar_arrow_schema,
)
from app.application.data.materialization_runner import (
    LoadedRawInput,
    LoadedSnapshotInput,
    MaterializationAssetRef,
    MaterializationContext,
    MaterializationContractRef,
    MaterializationDefinitionRef,
    RawObjectInputRef,
    RunClock,
    SnapshotInputRef,
)
from app.application.data.querying import arrow_table_hash
from app.domain.data import (
    ContentHash,
    DataScope,
    PartitionKey,
    Purpose,
    TimeRange,
    stable_hash,
)
from app.domain.data.materializations import MaterializationInputKind
from app.infrastructure.data import (
    G6_EXTENDED_STREAM_SPECS,
    G6_EXTENDED_STREAM_SPECS_BY_KEY,
    DuckDBPointInTimeQueryPort,
    g6_extended_connector_definitions,
    g6_extended_stream_definitions,
)
from tests.data_platform_g6_harness import build_frozen_asset_harness

NOW = datetime(2026, 7, 30, 8, tzinfo=UTC)
INSTRUMENT_ID = "69000000-0000-4000-8000-000000000001"
ETF_ID = "69000000-0000-4000-8000-000000000002"
ACTION_ID = "69000000-0000-4000-8000-000000000003"
DOCUMENT_ID = "69000000-0000-4000-8000-000000000004"
HASH = f"sha256:{'a' * 64}"
BASELINE = Path(__file__).parent / "fixtures/data_platform/g6/extended_assets_baseline.json"


def _values(asset_key: str) -> dict[str, str]:
    values = {
        "cn_a_trading_status": {
            "instrument_id": INSTRUMENT_ID,
            "session_date": "2026-07-30",
            "status": "tradable",
            "reason": "",
            "known_at": "2026-07-29T08:00:00Z",
        },
        "cn_a_adjustment_factors": {
            "instrument_id": INSTRUMENT_ID,
            "effective_date": "2026-07-30",
            "raw_factor": "1",
            "qfq_factor": "0.8",
            "hfq_factor": "1.2",
            "known_at": "2026-07-29T08:00:00Z",
        },
        "cn_a_corporate_actions": {
            "action_id": ACTION_ID,
            "instrument_id": INSTRUMENT_ID,
            "event_type": "dividend",
            "ex_date": "2026-07-30",
            "record_date": "2026-07-29",
            "pay_date": "2026-08-05",
            "cash_amount": "0.2",
            "ratio": "0",
            "known_at": "2026-07-20T08:00:00Z",
        },
        "fx_rates": {
            "currency_pair": "USD/CNY",
            "base_currency": "USD",
            "quote_currency": "CNY",
            "rate": "7.15",
            "rate_at": "2026-07-30T07:00:00Z",
            "known_at": "2026-07-30T07:00:00Z",
        },
        "interest_rates": {
            "curve_code": "CNY_GOVT",
            "currency": "CNY",
            "tenor": "10Y",
            "rate": "0.0185",
            "rate_at": "2026-07-30T07:00:00Z",
            "day_count": "ACT/365",
            "known_at": "2026-07-30T07:00:00Z",
        },
        "gics_classifications": {
            "instrument_id": INSTRUMENT_ID,
            "gics_code": "40101010",
            "classification_level": "sub_industry",
            "classification_name": "Diversified Banks",
            "valid_from": "2026-01-01",
            "valid_to": "",
            "file_hash": HASH,
            "license_ref": "license:gics:2026",
            "known_at": "2026-01-01T00:00:00Z",
        },
        "etf_holdings": {
            "etf_instrument_id": ETF_ID,
            "component_instrument_id": INSTRUMENT_ID,
            "disclosure_date": "2026-07-30",
            "weight": "0.25",
            "quantity": "1000",
            "market_value": "10000",
            "currency": "CNY",
            "known_at": "2026-07-30T07:00:00Z",
        },
        "market_documents": {
            "document_id": DOCUMENT_ID,
            "instrument_id": INSTRUMENT_ID,
            "event_type": "announcement",
            "title": "年度报告",
            "source_url": "https://www.sse.com.cn/disclosure/a.pdf",
            "archive_hash": HASH,
            "body_access": "restricted",
            "occurred_at": "2026-07-29T06:00:00Z",
            "published_at": "2026-07-29T06:00:00Z",
            "known_at": "2026-07-29T06:00:00Z",
        },
    }
    if asset_key == "cn_a_financial_facts":
        raise AssertionError("财务资产按三个 required stream 构造。")
    return values[asset_key]


def _financial_values(stream: str) -> dict[str, str]:
    statement = {
        "income_statement": "income",
        "balance_sheet": "balance_sheet",
        "cash_flow_statement": "cash_flow",
    }[stream]
    return {
        "instrument_id": INSTRUMENT_ID,
        "period_end": "2026-06-30",
        "statement_type": statement,
        "line_item": f"{statement}_total",
        "value": "1000",
        "currency": "CNY",
        "published_at": "2026-07-20T08:00:00Z",
        "known_at": "2026-07-20T08:00:00Z",
    }


def _payload(row: dict[str, str]) -> bytes:
    return json.dumps(
        {"schema_version": 1, "rows": [row]},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _source_context(
    asset_key: str,
    overrides: dict[str, str] | None = None,
) -> MaterializationContext:
    spec = next(item for item in G6_EXTENDED_ASSET_SPECS if item.key == asset_key)
    definition = build_extended_asset_definition(asset_key)
    materialization = definition.materializations[0]
    assert definition.contract.schema_hash is not None
    assert materialization.definition_hash is not None
    raw_inputs: dict[str, LoadedRawInput] = {}
    for index, stream in enumerate(spec.streams, start=1):
        values = (
            _financial_values(stream.stream_key)
            if asset_key == "cn_a_financial_facts"
            else dict(_values(asset_key))
        )
        if overrides:
            values.update(overrides)
        assert tuple(values) == stream.fields
        body = _payload(values)
        raw_inputs[stream.stream_key] = LoadedRawInput(
            (
                RawObjectInputRef(
                    str(uuid5(NAMESPACE_URL, f"test:g6:{asset_key}:{index}")),
                    ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}"),
                    stream.schema_hash,
                    len(body),
                    1,
                    "application/json",
                ),
            ),
            (body,),
        )
    return MaterializationContext(
        MaterializationAssetRef(definition.asset.id, definition.asset.asset_key),
        MaterializationContractRef(
            definition.contract.id,
            definition.contract.version,
            definition.contract.schema_hash,
        ),
        MaterializationDefinitionRef(
            materialization.id,
            materialization.code,
            materialization.version,
            materialization.definition_hash,
        ),
        DataScope(
            TimeRange(datetime(2026, 1, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)),
            (),
            (),
        ),
        raw_inputs,
        {},
        {},
        RunClock(NOW, NOW + timedelta(minutes=5)),
        (),
    )


def _transform(asset_key: str, context: MaterializationContext | None = None) -> pa.RecordBatch:
    definition = build_extended_asset_definition(asset_key)
    transform = build_extended_transform_registry().resolve(definition.materializations[0])
    output = transform.transform(context or _source_context(asset_key))
    return tuple(output.batches)[0]


def _loaded_snapshot(
    name: str,
    asset_id: str,
    schema: pa.Schema,
    batch: pa.RecordBatch,
) -> LoadedSnapshotInput:
    return LoadedSnapshotInput(
        SnapshotInputRef(
            str(uuid5(NAMESPACE_URL, f"test:g6:snapshot:{name}")),
            asset_id,
            stable_hash({"snapshot": name}),
            stable_hash({"arrow_schema": str(schema)}),
            batch.num_rows,
        ),
        (batch,),
    )


def _derived_context() -> MaterializationContext:
    definition = build_extended_asset_definition("derived_market_features")
    materialization = definition.materializations[0]
    assert definition.contract.schema_hash is not None
    assert materialization.definition_hash is not None
    daily_schema = canonical_daily_bar_arrow_schema()
    daily = pa.RecordBatch.from_pylist(
        [
            {
                "instrument_id": INSTRUMENT_ID,
                "trade_date": date(2026, 7, 30),
                "open": Decimal("10"),
                "high": Decimal("11"),
                "low": Decimal("9"),
                "close": Decimal("10"),
                "volume": 1000,
                "amount": Decimal("10000"),
                "known_at": datetime(2026, 7, 30, 7, tzinfo=UTC),
                "ingested_at": datetime(2026, 7, 30, 7, 30, tzinfo=UTC),
            }
        ],
        schema=daily_schema,
    )
    factor = _transform("cn_a_adjustment_factors")
    financial = _transform("cn_a_financial_facts")
    status = _transform("cn_a_trading_status")
    upstreams = {
        "daily_bars": _loaded_snapshot(
            "daily",
            str(uuid5(NAMESPACE_URL, "wealth-quant:data-asset:cn_a_daily_bars")),
            daily.schema,
            daily,
        ),
        "adjustment_factors": _loaded_snapshot(
            "factor",
            build_extended_asset_definition("cn_a_adjustment_factors").asset.id,
            factor.schema,
            factor,
        ),
        "financial_facts": _loaded_snapshot(
            "financial",
            build_extended_asset_definition("cn_a_financial_facts").asset.id,
            financial.schema,
            financial,
        ),
        "trading_status": _loaded_snapshot(
            "status",
            build_extended_asset_definition("cn_a_trading_status").asset.id,
            status.schema,
            status,
        ),
    }
    return MaterializationContext(
        MaterializationAssetRef(definition.asset.id, definition.asset.asset_key),
        MaterializationContractRef(
            definition.contract.id,
            definition.contract.version,
            definition.contract.schema_hash,
        ),
        MaterializationDefinitionRef(
            materialization.id,
            materialization.code,
            materialization.version,
            materialization.definition_hash,
        ),
        DataScope(
            TimeRange(datetime(2026, 7, 30, tzinfo=UTC), datetime(2026, 7, 31, tzinfo=UTC)),
            (),
            (INSTRUMENT_ID,),
        ),
        {},
        upstreams,
        {
            "feature_name": "adjusted_close",
            "parameters_hash": str(stable_hash({"mode": "qfq"})),
        },
        RunClock(NOW, NOW + timedelta(minutes=5)),
        (),
    )


def test_catalog_streams_and_dag_are_complete_and_acyclic() -> None:
    registry = DefinitionRegistry()
    register_cn_a_instruments_definition(registry)
    register_cn_a_trade_calendar_definition(registry)
    register_cn_a_daily_bars_definition(registry)
    register_extended_asset_definitions(registry)
    catalog = AssetDefinitionCompiler().compile(registry)

    assert len(G6_EXTENDED_STREAM_SPECS) == 11
    connectors = {connector.code: connector for connector in g6_extended_connector_definitions()}
    assert len(connectors) == 9
    assert len(g6_extended_stream_definitions()) == 11
    assert len(catalog.assets) == 13
    for spec in G6_EXTENDED_ASSET_SPECS:
        compiled = catalog.get(spec.asset_key)
        assert compiled is not None
        assert compiled.definition.contract.default_quality_policy_version_id
        assert compiled.definition.materializations
        for stream in spec.streams:
            assert (
                G6_EXTENDED_STREAM_SPECS_BY_KEY[stream.stream_key].schema_hash == stream.schema_hash
            )
            stream_spec = G6_EXTENDED_STREAM_SPECS_BY_KEY[stream.stream_key]
            properties = connectors[stream_spec.connector_code].capability_schema["properties"]
            assert stream.capability in properties
    derived_key = build_extended_asset_definition("derived_market_features").asset.asset_key
    derived = catalog.get(derived_key)
    assert derived is not None
    assert {key.value for key in derived.direct_dependencies} == {
        "cn_a_daily_bars",
        "cn_a_adjustment_factors",
        "cn_a_financial_facts",
        "cn_a_trading_status",
    }
    assert all(
        item.input_kind is MaterializationInputKind.ASSET_SNAPSHOT
        for item in derived.definition.materializations[0].inputs
    )


@pytest.mark.parametrize(
    "asset_key",
    [spec.key for spec in G6_EXTENDED_ASSET_SPECS if spec.streams],
)
def test_each_source_asset_has_transform_policy_quality_and_consumer_fixture(
    asset_key: str,
) -> None:
    spec = next(item for item in G6_EXTENDED_ASSET_SPECS if item.key == asset_key)
    definition = build_extended_asset_definition(asset_key)
    batch = _transform(asset_key)
    policy = build_extended_quality_policy(asset_key)
    bindings = {
        stream.stream_key: (
            str(uuid5(NAMESPACE_URL, f"test:g6:source:{asset_key}")),
            str(uuid5(NAMESPACE_URL, f"test:g6:stream:{asset_key}:{stream.stream_key}")),
        )
        for stream in spec.streams
    }
    source_policy = build_extended_source_selection_policy(
        asset_key,
        source_bindings=bindings,
    )

    assert batch.schema == asset_arrow_schema(asset_key)
    assert batch.num_rows == len(spec.streams)
    assert len(policy.check_specs) == 3
    assert policy.waiver_policy.enabled is False
    assert len(source_policy.entries) == len(spec.streams)
    assert source_policy.fallback_policy.enabled is False
    assert all(item.required for item in definition.materializations[0].inputs)


def test_asset_specific_semantics_fail_closed() -> None:
    invalid = (
        ("cn_a_trading_status", {"status": "unknown"}, "交易状态"),
        ("cn_a_adjustment_factors", {"qfq_factor": "0"}, "复权因子"),
        ("cn_a_corporate_actions", {"cash_amount": "-1"}, "公司行动"),
        ("cn_a_financial_facts", {"published_at": "2026-07-21T08:00:00Z"}, "财务事实"),
        ("fx_rates", {"currency_pair": "CNY/USD"}, "货币对"),
        ("interest_rates", {"day_count": "BAD"}, "利率"),
        ("gics_classifications", {"file_hash": "bad"}, "GICS"),
        ("etf_holdings", {"weight": "1.1"}, "ETF"),
        ("market_documents", {"source_url": "http://evil.test/a.pdf"}, "文档"),
    )
    for asset_key, overrides, message in invalid:
        with pytest.raises(ValueError, match=message):
            _transform(asset_key, _source_context(asset_key, overrides))


def test_trading_gate_adjustment_modes_and_financial_future_guard() -> None:
    status = _transform("cn_a_trading_status")
    factors = _transform("cn_a_adjustment_factors")
    financial = _transform("cn_a_financial_facts")
    assert is_production_tradable(
        (status,),
        instrument_id=INSTRUMENT_ID,
        session_date=date(2026, 7, 30),
        decision_time=NOW,
    )
    assert resolve_adjustment_factor(
        (factors,),
        instrument_id=INSTRUMENT_ID,
        effective_date=date(2026, 7, 30),
        mode="qfq",
        decision_time=NOW,
    ) == pytest.approx(0.8)
    with pytest.raises(LookupError):
        resolve_point_in_time(
            "cn_a_financial_facts",
            (financial,),
            identity={
                "instrument_id": INSTRUMENT_ID,
                "period_end": date(2026, 6, 30),
                "statement_type": "income",
                "line_item": "income_total",
            },
            decision_time=datetime(2026, 7, 10, tzinfo=UTC),
        )


def test_corporate_action_zero_event_partition_is_explicitly_valid() -> None:
    context = _source_context("cn_a_corporate_actions")
    stream = next(
        item for item in G6_EXTENDED_ASSET_SPECS if item.key == "cn_a_corporate_actions"
    ).streams[0]
    body = json.dumps(
        {"schema_version": 1, "rows": []},
        separators=(",", ":"),
    ).encode()
    original = context.raw_inputs[stream.stream_key].objects[0]
    empty = LoadedRawInput(
        (
            replace(
                original,
                content_hash=ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}"),
                byte_size=len(body),
                row_count=0,
            ),
        ),
        (body,),
    )
    batch = _transform(
        "cn_a_corporate_actions",
        MaterializationContext(
            context.asset,
            context.contract,
            context.definition,
            context.scope,
            {stream.stream_key: empty},
            {},
            {},
            context.clock,
            (),
        ),
    )
    definition = build_extended_asset_definition("cn_a_corporate_actions")
    assert batch.num_rows == 0
    assert definition.checks[0].parameters["min_rows"] == 0


def test_derived_features_use_only_all_frozen_upstream_snapshots() -> None:
    context = _derived_context()
    batch = _transform("derived_market_features", context)
    definition = build_extended_asset_definition("derived_market_features")

    assert batch.num_rows == 1
    assert batch.to_pylist()[0]["value"] == pytest.approx(8.0)
    assert not any(
        item.input_kind is MaterializationInputKind.SOURCE_STREAM
        for item in definition.materializations[0].inputs
    )
    with pytest.raises(ValueError, match="全部 required"):
        _transform(
            "derived_market_features",
            MaterializationContext(
                context.asset,
                context.contract,
                context.definition,
                context.scope,
                {},
                {
                    key: value
                    for key, value in context.upstream_inputs.items()
                    if key != "financial_facts"
                },
                context.parameters,
                context.clock,
                (),
            ),
        )


@pytest.mark.parametrize("asset_key", [spec.key for spec in G6_EXTENDED_ASSET_SPECS])
def test_each_asset_has_frozen_baseline_research_snapshot_and_query(
    asset_key: str,
    tmp_path: Path,
) -> None:
    definition = build_extended_asset_definition(asset_key)
    batch = (
        _transform(asset_key, _derived_context())
        if asset_key == "derived_market_features"
        else _transform(asset_key)
    )
    baseline = json.loads(BASELINE.read_text())[asset_key]
    assert str(definition.definition_hash) == baseline["definition_hash"]
    assert str(definition.contract.schema_hash) == baseline["contract_schema_hash"]
    assert (
        str(definition.materializations[0].definition_hash)
        == baseline["materialization_definition_hash"]
    )
    assert str(arrow_table_hash(pa.Table.from_batches((batch,)))) == baseline["fixture_result_hash"]
    partition = PartitionKey({definition.contract.partition_spec["fields"][0]: "2026-07-30"})
    coverage = DataScope(
        TimeRange(datetime(2026, 1, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)),
        (partition,),
        (),
    )
    harness = build_frozen_asset_harness(
        root=tmp_path / asset_key,
        definition=definition,
        partitions=((partition, coverage, batch),),
        coverage=coverage,
        as_of=NOW + timedelta(minutes=1),
    )
    selected = tuple(batch.schema.names[: min(4, len(batch.schema))])
    result = DuckDBPointInTimeQueryPort(locator=harness.locator).query(
        harness.resolved,
        SnapshotQueryRequest(
            receipt_id=str(uuid5(NAMESPACE_URL, f"test:g6:query:{asset_key}")),
            selector=SnapshotSelector(
                asset_key=definition.asset.asset_key,
                release_id=harness.resolved.release.id,
            ),
            mode=SnapshotQueryMode.POINT_IN_TIME,
            consumer_type="research_fixture",
            consumer_id=f"test:{asset_key}",
            purpose=Purpose.RESEARCH,
            scope=coverage,
            decision_time=NOW + timedelta(minutes=1),
            semantics={"point_in_time": "known_at_and_ingested_at"},
            selected_fields=selected,
            limit=20,
        ),
    )
    assert result.table.num_rows >= 1
