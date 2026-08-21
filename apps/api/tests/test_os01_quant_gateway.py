from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from wealth_quant import QuantConfig, open_quant
from wealth_quant.backtest import MarketBar
from wealth_quant.data import (
    AssetKey,
    ContentHash,
    ContractVersion,
    DataContract,
    DataLayer,
    DataScope,
    ParquetPartitionWrite,
    PartitionInputRef,
    PartitionKey,
    ProducerKind,
    ProducerRef,
    QualityStatus,
    QualitySummary,
    SnapshotDisposition,
    SnapshotRef,
    SnapshotWriteRequest,
    TimeRange,
    canonical_json,
    stable_hash,
)
from wealth_quant.workflow import PITSignalBacktestRequest

from app.application.quant_gateway import (
    QuantMarketBar,
    QuantPITSignalBacktestRequest,
)
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway

MONTH = PartitionKey({"month": "2026-01"})
JANUARY = TimeRange(
    datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC)
)
DECISION = datetime(2026, 1, 3, 12, tzinfo=UTC)
CREATED = datetime(2026, 1, 3, 13, tzinfo=UTC)
EXECUTION_DATE = date(2026, 1, 4)
GOLDEN_WORKFLOW_HASH = "sha256:32f3f6aee142960728680d02df154304effe736224954dc922508bc96ca8fad6"


def _field(name: str, type_name: str) -> dict[str, object]:
    return {"name": name, "nullable": False, "type": type_name}


def _contract() -> DataContract:
    return DataContract(
        asset_key=AssetKey("os01_standard_prices"),
        layer=DataLayer.STANDARD,
        version=ContractVersion(1),
        schema={
            "format": "arrow",
            "fields": (
                _field("instrument_id", "string"),
                _field("effective_at", "timestamp[us,UTC]"),
                _field("close", "float64"),
                _field("volume", "int64"),
                _field("known_at", "timestamp[us,UTC]"),
                _field("ingested_at", "timestamp[us,UTC]"),
            ),
        },
        primary_key=("instrument_id", "effective_at"),
        partition_dimensions=("month",),
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        metadata={"fixture": "os01"},
    )


def _seed(runtime_root: Path) -> DataContract:
    contract = _contract()
    fake_hash = ContentHash("sha256:" + "1" * 64)
    source = SnapshotRef(
        snapshot_id="os01_source_replica_v1",
        asset_key=AssetKey("os01_source_prices"),
        layer=DataLayer.SOURCE_REPLICA,
        contract_version=ContractVersion(1),
        contract_hash=fake_hash,
        manifest_hash=fake_hash,
    )
    rows = []
    for instrument, closes in (("AAA", (10.0, 11.0)), ("BBB", (20.0, 19.0))):
        for offset, close in enumerate(closes):
            effective = datetime(2026, 1, 1 + offset, 8, tzinfo=UTC)
            known = effective + timedelta(hours=8)
            rows.append(
                {
                    "instrument_id": instrument,
                    "effective_at": effective,
                    "close": close,
                    "volume": 200_000,
                    "known_at": known,
                    "ingested_at": known + timedelta(minutes=1),
                }
            )
    with open_quant(QuantConfig(root=runtime_root)) as quant:
        quant.data.commit(
            SnapshotWriteRequest(
                snapshot_id="os01_standard_prices_v1",
                contract=contract,
                scope=DataScope(JANUARY, partitions=(MONTH,)),
                partitions=(
                    ParquetPartitionWrite(
                        partition_key=MONTH,
                        rows=tuple(rows),
                        effective_time_range=JANUARY,
                        known_time_range=JANUARY,
                        inputs=(
                            PartitionInputRef(
                                snapshot_id=source.snapshot_id,
                                partition_key=MONTH,
                                object_hash=fake_hash,
                            ),
                        ),
                    ),
                ),
                producer=ProducerRef(
                    kind=ProducerKind.TRANSFORM,
                    name="os01_standardize",
                    version="1.0.0",
                    config_hash=stable_hash({"fixture": "os01"}),
                    code_hash=stable_hash({"transform": "identity"}),
                ),
                input_snapshots=(source,),
                quality=QualitySummary(
                    status=QualityStatus.PASS,
                    check_count=1,
                    failed_count=0,
                    warning_count=0,
                    details_hash=stable_hash({"rows": 4}),
                ),
                disposition=SnapshotDisposition.CANONICAL,
                as_of=datetime(2026, 1, 3, 10, tzinfo=UTC),
                created_at=datetime(2026, 1, 3, 10, 5, tzinfo=UTC),
            )
        )
    return contract


def _bars() -> tuple[MarketBar, ...]:
    return (
        MarketBar("AAA", EXECUTION_DATE, Decimal("11.2"), Decimal("11.4"), 100_000),
        MarketBar("BBB", EXECUTION_DATE, Decimal("18.9"), Decimal("19.1"), 100_000),
    )


def test_os01_gateway_matches_direct_wealth_quant_and_replays(tmp_path: Path) -> None:
    direct_root = tmp_path / "direct"
    gateway_root = tmp_path / "gateway"
    direct_contract = _seed(direct_root)
    gateway_contract = _seed(gateway_root)
    scope = DataScope(JANUARY, partitions=(MONTH,))
    direct_request = PITSignalBacktestRequest(
        workflow_id="os01_golden",
        source_contract=direct_contract,
        scope=scope,
        decision_time=DECISION,
        created_at=CREATED,
        execution_date=EXECUTION_DATE,
        bars=_bars(),
        minimum_volume=100_000,
        order_quantity=100,
    )
    with open_quant(QuantConfig(root=direct_root)) as quant:
        direct = quant.workflows.run_pit_signal_backtest(direct_request)

    gateway = WealthQuantGateway(runtime_root=gateway_root)
    gateway_request = QuantPITSignalBacktestRequest(
        workflow_id="os01_golden",
        source_contract=json.loads(canonical_json(gateway_contract)),
        scope=json.loads(canonical_json(scope)),
        decision_time=DECISION,
        created_at=CREATED,
        execution_date=EXECUTION_DATE,
        bars=tuple(
            QuantMarketBar(
                instrument_id=item.instrument_id,
                trade_date=item.trade_date,
                open=item.open,
                close=item.close,
                volume=item.volume,
            )
            for item in _bars()
        ),
        minimum_volume=100_000,
        order_quantity=100,
    )
    adapted = gateway.run_pit_signal_backtest(gateway_request)
    replayed = gateway.run_pit_signal_backtest(gateway_request)

    assert adapted.universe.identity.manifest_hash == str(direct.universe.manifest.manifest_hash)
    assert adapted.feature.identity.manifest_hash == str(direct.feature.manifest.manifest_hash)
    assert adapted.dataset.identity.manifest_hash == str(direct.dataset.manifest.manifest_hash)
    assert adapted.workflow_hash == replayed.workflow_hash == str(direct.workflow_hash)
    assert adapted.workflow_hash == GOLDEN_WORKFLOW_HASH
    assert adapted.backtest.result_hash == str(direct.backtest.result_hash)
    assert tuple((item.instrument_id, item.score) for item in adapted.signals) == tuple(
        (item.instrument_id, item.score) for item in direct.signals
    )
    assert adapted.fill_dates == (EXECUTION_DATE,)
    assert replayed.universe_reused is True
    assert replayed.feature_reused is True
    assert replayed.dataset_reused is True
