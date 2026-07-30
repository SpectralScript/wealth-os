from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pyarrow as pa

from app.application.data import (
    ArrowContractPreflight,
    AssetCheckRunner,
    AssetDefinitionCompiler,
    DefinitionRegistry,
)
from app.application.data.asset_definitions.cn_a_daily_bars import (
    CN_A_DAILY_BARS_ASSET_KEY,
    DailyBarsSourceBinding,
    build_cn_a_daily_bars_automation_policy,
    build_cn_a_daily_bars_check_registry,
    build_cn_a_daily_bars_definition,
    build_cn_a_daily_bars_quality_policy,
    build_cn_a_daily_bars_source_selection_policy,
    build_cn_a_daily_bars_transform_registry,
    canonical_daily_bar_arrow_schema,
    daily_bar_source_schema_hashes,
    instrument_identity_arrow_schema,
    instrument_identity_schema_definition,
    instrument_identity_schema_hash,
    register_cn_a_daily_bars_definition,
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
from app.domain.data import (
    AssetCheckResultStatus,
    AssetDefinition,
    AssetKey,
    AssetKind,
    ContentHash,
    DataScope,
    DefinitionCode,
    PartitionKey,
    SourceSelectionRole,
    TimeRange,
    stable_hash,
)
from app.infrastructure.data import (
    AKSHARE_HIST_SCHEMA_HASH,
    TUSHARE_DAILY_SCHEMA_HASH,
)

API_ROOT = Path(__file__).resolve().parents[1]
MODULE = (
    API_ROOT
    / "app/application/data/asset_definitions/cn_a_daily_bars.py"
)
NOW = datetime(2026, 7, 30, 10, tzinfo=UTC)
RAW_OBJECT_ID = "fa000000-0000-0000-0000-000000000001"
IDENTITY_SNAPSHOT_ID = "fa000000-0000-0000-0000-000000000002"
IDENTITY_ASSET_ID = "fa000000-0000-0000-0000-000000000003"
CALENDAR_ASSET_ID = "fa000000-0000-0000-0000-000000000002"
INSTRUMENT_ID = "fa000000-0000-0000-0000-000000000004"
SOURCE_BINDING = DailyBarsSourceBinding(
    tushare_source_id="fa000000-0000-0000-0000-000000000011",
    tushare_stream_id="fa000000-0000-0000-0000-000000000012",
    akshare_source_id="fa000000-0000-0000-0000-000000000021",
    akshare_stream_id="fa000000-0000-0000-0000-000000000022",
)


def _content_hash(value: bytes) -> str:
    return f"sha256:{hashlib.sha256(value).hexdigest()}"


def _tushare_payload() -> bytes:
    return json.dumps(
        {
            "request_id": "dm27-tushare",
            "code": 0,
            "msg": None,
            "data": {
                "fields": [
                    "ts_code",
                    "trade_date",
                    "open",
                    "high",
                    "low",
                    "close",
                    "pre_close",
                    "change",
                    "pct_chg",
                    "vol",
                    "amount",
                ],
                "items": [
                    [
                        "600000.SH",
                        "20260727",
                        10.1,
                        10.5,
                        10.0,
                        10.3,
                        9.9,
                        0.4,
                        4.04,
                        1234.56,
                        1234.5678,
                    ]
                ],
            },
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _akshare_payload() -> bytes:
    return json.dumps(
        {
            "columns": [
                "日期",
                "股票代码",
                "开盘",
                "收盘",
                "最高",
                "最低",
                "成交量",
                "成交额",
                "振幅",
                "涨跌幅",
                "涨跌额",
                "换手率",
            ],
            "data": [
                [
                    "2026-07-27T00:00:00.000000",
                    "600000",
                    10.1,
                    10.3,
                    10.5,
                    10.0,
                    123456,
                    1234567.8,
                    4.95,
                    1.98,
                    0.2,
                    0.42,
                ]
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _context(
    definition_code: str,
    *,
    input_name: str,
    payload: bytes,
) -> MaterializationContext:
    definition = build_cn_a_daily_bars_definition()
    materialization = next(
        item
        for item in definition.materializations
        if item.code == DefinitionCode(definition_code)
    )
    assert definition.contract.schema_hash is not None
    assert materialization.definition_hash is not None
    raw_ref = RawObjectInputRef(
        raw_object_id=RAW_OBJECT_ID,
        content_hash=ContentHash(_content_hash(payload)),
        schema_fingerprint=materialization.inputs[0].required_schema_hash,
        byte_size=len(payload),
        row_count=1,
        media_type="application/json",
    )
    identity_batch = pa.RecordBatch.from_pylist(
        [
            {
                "instrument_id": INSTRUMENT_ID,
                "market": "CN_A",
                "exchange": "XSHG",
                "currency": "CNY",
                "instrument_type": "equity",
                "name": "浦发银行",
                "identifier_type": "provider_code",
                "provider_code": "tushare",
                "provider_identifier": "600000.SH",
                "valid_from": datetime(1999, 11, 10).date(),
                "valid_to": None,
                "known_at": datetime(1999, 11, 10, tzinfo=UTC),
                "ingested_at": datetime(2026, 7, 1, tzinfo=UTC),
            },
            {
                "instrument_id": INSTRUMENT_ID,
                "market": "CN_A",
                "exchange": "XSHG",
                "currency": "CNY",
                "instrument_type": "equity",
                "name": "浦发银行",
                "identifier_type": "provider_code",
                "provider_code": "akshare",
                "provider_identifier": "600000",
                "valid_from": datetime(1999, 11, 10).date(),
                "valid_to": None,
                "known_at": datetime(1999, 11, 10, tzinfo=UTC),
                "ingested_at": datetime(2026, 7, 1, tzinfo=UTC),
            },
        ],
        schema=instrument_identity_arrow_schema(),
    )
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
                datetime(2026, 7, 26, 16, tzinfo=UTC),
                datetime(2026, 7, 27, 16, tzinfo=UTC),
            ),
            partitions=(PartitionKey({"trade_date": "2026-07-27"}),),
            entity_ids=(INSTRUMENT_ID,),
        ),
        raw_inputs={
            input_name: LoadedRawInput(
                objects=(raw_ref,),
                payloads=(payload,),
            )
        },
        upstream_inputs={
            "instrument_identities": LoadedSnapshotInput(
                snapshot=SnapshotInputRef(
                    snapshot_id=IDENTITY_SNAPSHOT_ID,
                    data_asset_id=IDENTITY_ASSET_ID,
                    manifest_hash=stable_hash({"snapshot": "identity-fixture"}),
                    schema_hash=instrument_identity_schema_hash(),
                    row_count=2,
                ),
                batches=(identity_batch,),
            )
        },
        parameters={},
        clock=RunClock(
            started_at=NOW,
            deadline_at=NOW + timedelta(minutes=5),
        ),
        lineage=(),
    )


def _transform(definition_code: str, context: MaterializationContext) -> pa.RecordBatch:
    definition = build_cn_a_daily_bars_definition()
    materialization = next(
        item
        for item in definition.materializations
        if item.code == DefinitionCode(definition_code)
    )
    registration = build_cn_a_daily_bars_transform_registry().resolve(materialization)
    output = registration.transform(context)
    return tuple(output.batches)[0]


def _identity_dependency_definition() -> AssetDefinition:
    daily = build_cn_a_daily_bars_definition()
    identity_asset = replace(
        daily.asset,
        id=IDENTITY_ASSET_ID,
        asset_key=AssetKey("cn_a_instruments"),
        name="A 股证券身份测试依赖",
        asset_kind=AssetKind.REFERENCE,
    )
    identity_contract = replace(
        daily.contract,
        id="fa000000-0000-0000-0000-000000000005",
        data_asset_id=IDENTITY_ASSET_ID,
        schema_definition=instrument_identity_schema_definition(),
        primary_key=(
            "instrument_id",
            "provider_code",
            "identifier_type",
            "provider_identifier",
            "valid_from",
            "known_at",
        ),
        entity_keys=("instrument_id",),
        effective_time_field="valid_from",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        default_quality_policy_version_id=None,
        schema_hash=None,
        definition_hash=None,
    )
    assert identity_contract.schema_hash is not None
    identity_materialization = replace(
        daily.materializations[0],
        id="fa000000-0000-0000-0000-000000000006",
        data_contract_id=identity_contract.id,
        code=DefinitionCode("cn_a_instruments_fixture"),
        code_hash=stable_hash({"fixture": "cn_a_instruments"}),
        output_schema_hash=identity_contract.schema_hash,
        asset_check_codes=(),
        inputs=(daily.materializations[0].inputs[0],),
        definition_hash=None,
    )
    return AssetDefinition(
        asset=identity_asset,
        contract=identity_contract,
        materializations=(identity_materialization,),
        checks=(),
    )


def test_formal_asset_definition_compiles_with_identity_dependency_and_stable_contract() -> None:
    registry = DefinitionRegistry()
    identity = _identity_dependency_definition()
    registry.register(identity.asset.asset_key, lambda: identity)
    register_cn_a_daily_bars_definition(registry)

    first = AssetDefinitionCompiler().compile(registry)
    second = AssetDefinitionCompiler().compile(registry)
    compiled = first.get(CN_A_DAILY_BARS_ASSET_KEY)

    assert compiled is not None
    definition = compiled.definition
    assert first.catalog_hash == second.catalog_hash
    assert compiled.direct_dependencies == (AssetKey("cn_a_instruments"),)
    assert definition.contract.primary_key == ("instrument_id", "trade_date")
    assert definition.contract.entity_keys == ("instrument_id",)
    assert definition.contract.effective_time_field == "trade_date"
    assert definition.contract.known_time_field == "known_at"
    assert definition.contract.ingested_time_field == "ingested_at"
    assert definition.contract.timezone == "Asia/Shanghai"
    assert definition.contract.normalization_semantics == {
        "adjustment": "unadjusted",
        "amount_unit": "CNY",
        "identity_mapping": "frozen_cn_a_instruments_snapshot",
        "source_fields_exposed": False,
        "volume_unit": "share",
    }
    assert {item.code.value for item in definition.materializations} == {
        "cn_a_daily_bars_tushare",
        "cn_a_daily_bars_akshare",
    }
    assert {item.code.value for item in definition.checks} == {
        "daily_bar_partition_non_empty",
        "daily_bar_required_fields",
        "daily_bar_key_unique",
        "daily_bar_ohlc_consistent",
        "daily_bar_scope_coverage",
    }
    assert all(
        item.output_schema_hash == definition.contract.schema_hash
        for item in definition.materializations
    )
    assert all(
        item.inputs[1].upstream_asset_key == AssetKey("cn_a_instruments")
        and item.inputs[1].required_schema_hash == instrument_identity_schema_hash()
        for item in definition.materializations
    )


def test_source_wire_schema_hashes_match_published_connector_contracts() -> None:
    hashes = daily_bar_source_schema_hashes()

    assert hashes["tushare.daily"] == TUSHARE_DAILY_SCHEMA_HASH
    assert hashes["akshare.stock_zh_a_hist"] == AKSHARE_HIST_SCHEMA_HASH


def test_two_source_transforms_produce_identical_canonical_schema_and_values() -> None:
    tushare = _transform(
        "cn_a_daily_bars_tushare",
        _context(
            "cn_a_daily_bars_tushare",
            input_name="tushare_daily",
            payload=_tushare_payload(),
        ),
    )
    akshare = _transform(
        "cn_a_daily_bars_akshare",
        _context(
            "cn_a_daily_bars_akshare",
            input_name="akshare_hist",
            payload=_akshare_payload(),
        ),
    )

    assert tushare.schema == canonical_daily_bar_arrow_schema()
    assert akshare.schema == canonical_daily_bar_arrow_schema()
    assert tushare.to_pylist() == akshare.to_pylist()
    row = tushare.to_pylist()[0]
    assert row["instrument_id"] == INSTRUMENT_ID
    assert row["trade_date"].isoformat() == "2026-07-27"
    assert row["known_at"] == NOW
    assert row["ingested_at"] == NOW
    assert row["volume"] == 123456
    assert row["amount"] == Decimal("1234567.8000")
    assert row["low"] <= min(row["open"], row["close"])
    assert max(row["open"], row["close"]) <= row["high"]

    contract = build_cn_a_daily_bars_definition().contract
    report = ArrowContractPreflight().validate(
        contract=contract,
        batches=(tushare,),
    )
    assert report.row_count == 1


def test_quality_policy_executes_identity_uniqueness_ohlc_and_coverage_checks() -> None:
    definition = build_cn_a_daily_bars_definition()
    batch = _transform(
        "cn_a_daily_bars_tushare",
        _context(
            "cn_a_daily_bars_tushare",
            input_name="tushare_daily",
            payload=_tushare_payload(),
        ),
    )
    policy = build_cn_a_daily_bars_quality_policy()
    checks_by_code = {item.code: item for item in definition.checks}
    results = AssetCheckRunner(build_cn_a_daily_bars_check_registry()).evaluate(
        contract=definition.contract,
        batches=(batch,),
        partition_key=PartitionKey({"trade_date": "2026-07-27"}),
        coverage=_context(
            "cn_a_daily_bars_tushare",
            input_name="tushare_daily",
            payload=_tushare_payload(),
        ).scope,
        checks=tuple(
            (spec, checks_by_code[spec.asset_check_code])
            for spec in policy.check_specs
        ),
    )

    assert {result.definition.quality_dimension for result in results} == set(
        policy.production_gate.required_dimensions
    )
    assert all(result.status is AssetCheckResultStatus.PASSED for result in results)


def test_quality_checks_reject_duplicate_inconsistent_and_out_of_scope_rows() -> None:
    definition = build_cn_a_daily_bars_definition()
    good_batch = _transform(
        "cn_a_daily_bars_tushare",
        _context(
            "cn_a_daily_bars_tushare",
            input_name="tushare_daily",
            payload=_tushare_payload(),
        ),
    )
    good_row = good_batch.to_pylist()[0]
    bad_row = {
        **good_row,
        "high": Decimal("9.000000"),
    }
    bad_batch = pa.RecordBatch.from_pylist(
        [good_row, bad_row],
        schema=canonical_daily_bar_arrow_schema(),
    )
    policy = build_cn_a_daily_bars_quality_policy()
    checks_by_code = {item.code: item for item in definition.checks}
    out_of_scope = DataScope(
        time_range=TimeRange(
            datetime(2026, 7, 26, 16, tzinfo=UTC),
            datetime(2026, 7, 27, 16, tzinfo=UTC),
        ),
        partitions=(PartitionKey({"trade_date": "2026-07-27"}),),
        entity_ids=("fa000000-0000-0000-0000-000000000099",),
    )

    results = AssetCheckRunner(build_cn_a_daily_bars_check_registry()).evaluate(
        contract=definition.contract,
        batches=(bad_batch,),
        partition_key=PartitionKey({"trade_date": "2026-07-27"}),
        coverage=out_of_scope,
        checks=tuple(
            (spec, checks_by_code[spec.asset_check_code])
            for spec in policy.check_specs
        ),
    )
    status_by_code = {
        result.definition.code.value: result.status for result in results
    }

    assert status_by_code["daily_bar_key_unique"] is AssetCheckResultStatus.FAILED
    assert (
        status_by_code["daily_bar_ohlc_consistent"]
        is AssetCheckResultStatus.FAILED
    )
    assert (
        status_by_code["daily_bar_scope_coverage"]
        is AssetCheckResultStatus.FAILED
    )


def test_source_selection_and_market_calendar_automation_templates_are_explicit() -> None:
    policy = build_cn_a_daily_bars_source_selection_policy(SOURCE_BINDING)
    automation = build_cn_a_daily_bars_automation_policy(
        calendar_asset_id=CALENDAR_ASSET_ID
    )

    assert [entry.role for entry in policy.entries] == [
        SourceSelectionRole.PRIMARY,
        SourceSelectionRole.FALLBACK,
        SourceSelectionRole.CROSS_CHECK,
    ]
    assert policy.fallback_policy.mark_degraded is True
    assert policy.mixed_source_policy.field_level_mixing_allowed is False
    assert automation.trigger.trigger_type.value == "market_calendar"
    assert automation.trigger.config["session_event"] == "close"
    assert automation.trigger.config["offset_seconds"] == 10_800
    assert automation.release_channel is not None
    assert automation.release_channel.value == "production"
    assert automation.source_selection_policy_id == policy.id
    assert (
        automation.quality_policy_version_id
        == build_cn_a_daily_bars_quality_policy().id
    )


def test_formal_definition_does_not_import_or_delegate_to_legacy_datahub() -> None:
    source = MODULE.read_text(encoding="utf-8")

    assert "app.datahub" not in source
    assert "DailyBarRecord" not in source
    assert "daily_bars" not in source.replace("cn_a_daily_bars", "")
