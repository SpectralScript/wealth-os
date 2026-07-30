from __future__ import annotations

import ast
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pyarrow as pa
import pytest

from app.application.data.asset_definitions import (
    build_cn_a_daily_bars_definition,
    build_cn_a_trade_calendar_definition,
    build_extended_asset_definition,
)
from app.application.data.asset_definitions.cn_a_daily_bars import (
    canonical_daily_bar_arrow_schema,
)
from app.application.data.fitness import (
    FitnessEvaluationRequest,
    StrictProductionDataGate,
)
from app.application.data_consumers import (
    BacktestDataConsumer,
    ConsumerDataError,
    ConsumerImpactProjector,
    FrozenConsumerDataset,
    PerformanceDataConsumer,
    ResearchDataConsumer,
    RiskDataConsumer,
    TradingDataConsumer,
)
from app.domain.data import (
    DataScope,
    FitnessDecision,
    FitnessEvaluation,
    PartitionKey,
    Purpose,
    ReleaseChannel,
    TimeRange,
    stable_hash,
)
from tests.data_platform_g7_harness import (
    CHECK_ID,
    DECISION_TIME,
    SOURCE_ID,
    ArtifactStore,
    FrozenQueryPort,
    frozen_dataset,
    request_map,
)
from tests.test_data_platform_cn_a_trade_calendar_definition import (
    _transform as calendar_batch,
)
from tests.test_data_platform_g6_extended_assets import (
    INSTRUMENT_ID,
    _derived_context,
)
from tests.test_data_platform_g6_extended_assets import (
    _transform as extended_batch,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
CONSUMER_ROOT = REPO_ROOT / "apps/api/app/application/data_consumers"


def _daily_batch() -> pa.RecordBatch:
    return pa.RecordBatch.from_pylist(
        [
            {
                "instrument_id": INSTRUMENT_ID,
                "trade_date": datetime(2026, 7, 30).date(),
                "known_at": datetime(2026, 7, 30, 7, tzinfo=UTC),
                "ingested_at": datetime(2026, 7, 30, 7, 30, tzinfo=UTC),
                "open": Decimal("10"),
                "high": Decimal("11"),
                "low": Decimal("9"),
                "close": Decimal("10"),
                "volume": 1000,
                "amount": Decimal("10000"),
            }
        ],
        schema=canonical_daily_bar_arrow_schema(),
    )


def _dataset(
    tmp_path: Path,
    *,
    name: str,
    asset_key: str,
    channel: ReleaseChannel,
    purpose: Purpose,
    semantics: dict[str, object] | None = None,
    scope: DataScope | None = None,
) -> FrozenConsumerDataset:
    if asset_key == "cn_a_daily_bars":
        definition = build_cn_a_daily_bars_definition()
        batch = _daily_batch()
    elif asset_key == "cn_a_trade_calendar":
        definition = build_cn_a_trade_calendar_definition()
        batch = calendar_batch()
    else:
        definition = build_extended_asset_definition(asset_key)
        batch = (
            extended_batch(asset_key, _derived_context())
            if asset_key == "derived_market_features"
            else extended_batch(asset_key)
        )
    return frozen_dataset(
        root=tmp_path,
        input_name=name,
        definition=definition,
        batch=batch,
        channel=channel,
        purpose=purpose,
        semantics=semantics or {"point_in_time": "known_at_and_ingested_at"},
        scope=scope,
    )


def _research_inputs(tmp_path: Path) -> dict[str, FrozenConsumerDataset]:
    return {
        name: _dataset(
            tmp_path,
            name=name,
            asset_key="derived_market_features",
            channel=ReleaseChannel.RESEARCH,
            purpose=Purpose.RESEARCH,
        )
        for name in ("features", "labels")
    }


def _backtest_inputs(tmp_path: Path) -> dict[str, FrozenConsumerDataset]:
    mapping = {
        "daily_bars": "cn_a_daily_bars",
        "adjustment_factors": "cn_a_adjustment_factors",
        "corporate_actions": "cn_a_corporate_actions",
        "trading_status": "cn_a_trading_status",
    }
    return {
        name: _dataset(
            tmp_path,
            name=name,
            asset_key=asset,
            channel=ReleaseChannel.RESEARCH,
            purpose=Purpose.BACKTEST,
            semantics=(
                {
                    "point_in_time": "known_at_and_ingested_at",
                    "zero_event_coverage": "explicit_partition",
                }
                if name == "corporate_actions"
                else None
            ),
        )
        for name, asset in mapping.items()
    }


def _risk_inputs(tmp_path: Path) -> dict[str, FrozenConsumerDataset]:
    mapping = {
        "daily_bars": "cn_a_daily_bars",
        "adjustment_factors": "cn_a_adjustment_factors",
        "corporate_actions": "cn_a_corporate_actions",
        "fx_rates": "fx_rates",
        "derived_features": "derived_market_features",
    }
    return {
        name: _dataset(
            tmp_path,
            name=name,
            asset_key=asset,
            channel=ReleaseChannel.PRODUCTION,
            purpose=Purpose.RISK,
        )
        for name, asset in mapping.items()
    }


def _performance_inputs(tmp_path: Path) -> dict[str, FrozenConsumerDataset]:
    mapping = {
        "daily_bars": "cn_a_daily_bars",
        "fx_rates": "fx_rates",
        "corporate_actions": "cn_a_corporate_actions",
        "benchmark": "cn_a_daily_bars",
    }
    return {
        name: _dataset(
            tmp_path,
            name=name,
            asset_key=asset,
            channel=ReleaseChannel.PRODUCTION,
            purpose=Purpose.PERFORMANCE,
        )
        for name, asset in mapping.items()
    }


def _trading_inputs(
    tmp_path: Path,
    *,
    channel: ReleaseChannel = ReleaseChannel.PRODUCTION,
    scope: DataScope | None = None,
) -> dict[str, FrozenConsumerDataset]:
    mapping = {
        "trading_status": "cn_a_trading_status",
        "daily_bars": "cn_a_daily_bars",
        "fx_rates": "fx_rates",
        "corporate_actions": "cn_a_corporate_actions",
        "market_rules": "cn_a_trade_calendar",
    }
    return {
        name: _dataset(
            tmp_path,
            name=name,
            asset_key=asset,
            channel=channel,
            purpose=Purpose.TRADING,
            scope=scope,
        )
        for name, asset in mapping.items()
    }


def _id(name: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"g7:{name}"))


def test_frozen_consumer_dataset_rejects_receipt_and_result_drift(
    tmp_path: Path,
) -> None:
    dataset = _dataset(
        tmp_path,
        name="features",
        asset_key="derived_market_features",
        channel=ReleaseChannel.RESEARCH,
        purpose=Purpose.RESEARCH,
    )
    with pytest.raises(ConsumerDataError, match="行数"):
        replace(
            dataset,
            receipt=replace(
                dataset.receipt,
                result_row_count=99,
                receipt_hash=None,
            ),
        )
    with pytest.raises(ConsumerDataError, match="身份"):
        replace(
            dataset,
            receipt=replace(
                dataset.receipt,
                snapshot_id=_id("other-snapshot"),
                query_hash=None,
                receipt_hash=None,
            ),
        )


def test_research_parameter_scan_and_qlib_freeze_reproducible_pit_manifest(
    tmp_path: Path,
) -> None:
    datasets = _research_inputs(tmp_path)
    store = ArtifactStore()
    port = FrozenQueryPort(datasets)
    ids = iter((_id("research"), _id("research-replay"), _id("scan"), _id("qlib")))
    consumer = ResearchDataConsumer(
        query_port=port,
        artifacts=store,
        id_factory=lambda: next(ids),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    requests = request_map(datasets)
    code_hash = stable_hash({"code": "factor_v1"})

    research = consumer.create_research_run(
        owner_id="research:test",
        decision_time=DECISION_TIME,
        requests=requests,
        code_hash=code_hash,
        parameters={"window": 20},
    )
    research_replay = consumer.create_research_run(
        owner_id="research:test",
        decision_time=DECISION_TIME,
        requests=requests,
        code_hash=code_hash,
        parameters={"window": 20},
    )
    scan = consumer.create_parameter_scan(
        owner_id="research:test",
        decision_time=DECISION_TIME,
        requests=requests,
        code_hash=code_hash,
        parameter_grid={"window": [10, 20]},
    )
    qlib = consumer.create_qlib_workflow(
        owner_id="research:test",
        decision_time=DECISION_TIME,
        requests=requests,
        code_hash=code_hash,
        qlib_config={"model": "LGBModel"},
    )

    assert len(store.items) == 4
    assert research.payload["point_in_time_labels"] is True
    assert research.payload["reproducibility_key"] == research_replay.payload["reproducibility_key"]
    assert qlib.payload["dataset_mode"] == "frozen_arrow_snapshot"
    assert research.payload["input_manifest_hash"] == scan.payload["input_manifest_hash"]
    assert all("snapshot_id" in evidence for evidence in qlib.inputs.values())
    assert all("receipt_hash" in evidence for evidence in qlib.inputs.values())


def test_research_rejects_future_label_and_missing_required_input(
    tmp_path: Path,
) -> None:
    datasets = _research_inputs(tmp_path)
    future_table = datasets["labels"].table.set_column(
        datasets["labels"].table.schema.get_field_index("known_at"),
        "known_at",
        pa.array(
            [DECISION_TIME + timedelta(days=1)],
            type=pa.timestamp("us", tz="UTC"),
        ),
    )
    from app.application.data.querying import arrow_table_hash

    future_receipt = replace(
        datasets["labels"].receipt,
        result_hash=arrow_table_hash(future_table),
        query_hash=None,
        receipt_hash=None,
    )
    datasets["labels"] = replace(
        datasets["labels"],
        receipt=future_receipt,
        table=future_table,
    )
    consumer = ResearchDataConsumer(
        query_port=FrozenQueryPort(datasets),
        artifacts=ArtifactStore(),
        id_factory=lambda: _id("future"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    with pytest.raises(ConsumerDataError, match="决策时点"):
        consumer.create_research_run(
            owner_id="research:test",
            decision_time=DECISION_TIME,
            requests=request_map(datasets),
            code_hash=stable_hash({"code": 1}),
            parameters={},
        )
    with pytest.raises(ConsumerDataError, match="missing"):
        consumer.create_research_run(
            owner_id="research:test",
            decision_time=DECISION_TIME,
            requests={"features": datasets["features"].request},
            code_hash=stable_hash({"code": 1}),
            parameters={},
        )


def test_consumer_rejects_purpose_and_artifact_clock_mismatch(
    tmp_path: Path,
) -> None:
    purpose_drift = _research_inputs(tmp_path / "purpose")
    features = purpose_drift["features"]
    purpose_drift["features"] = replace(
        features,
        request=replace(features.request, purpose=Purpose.BACKTEST),
        receipt=replace(
            features.receipt,
            purpose=Purpose.BACKTEST,
            query_hash=None,
            receipt_hash=None,
        ),
    )
    with pytest.raises(ConsumerDataError, match="research purpose"):
        ResearchDataConsumer(
            query_port=FrozenQueryPort(purpose_drift),
            artifacts=ArtifactStore(),
            id_factory=lambda: _id("purpose-drift"),
            clock=lambda: DECISION_TIME + timedelta(minutes=1),
        ).create_research_run(
            owner_id="research:test",
            decision_time=DECISION_TIME,
            requests=request_map(purpose_drift),
            code_hash=stable_hash({"code": 1}),
            parameters={},
        )

    clock_drift = _research_inputs(tmp_path / "clock")
    labels = clock_drift["labels"]
    shifted = DECISION_TIME + timedelta(seconds=10)
    clock_drift["labels"] = replace(
        labels,
        request=replace(labels.request, decision_time=shifted),
        receipt=replace(
            labels.receipt,
            decision_time=shifted,
            created_at=shifted + timedelta(seconds=1),
            query_hash=None,
            receipt_hash=None,
        ),
    )
    with pytest.raises(ConsumerDataError, match="业务制品"):
        ResearchDataConsumer(
            query_port=FrozenQueryPort(clock_drift),
            artifacts=ArtifactStore(),
            id_factory=lambda: _id("clock-drift"),
            clock=lambda: DECISION_TIME + timedelta(minutes=1),
        ).create_research_run(
            owner_id="research:test",
            decision_time=DECISION_TIME,
            requests=request_map(clock_drift),
            code_hash=stable_hash({"code": 1}),
            parameters={},
        )


@pytest.mark.parametrize("engine", ["event_driven", "vectorized"])
def test_backtest_uses_corporate_actions_and_read_only_sandbox(
    tmp_path: Path,
    engine: str,
) -> None:
    datasets = _backtest_inputs(tmp_path)
    store = ArtifactStore()
    consumer = BacktestDataConsumer(
        query_port=FrozenQueryPort(datasets),
        artifacts=store,
        id_factory=lambda: _id(f"backtest:{engine}"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    artifact, policy = consumer.create_run(
        owner_id="backtest:test",
        engine=engine,
        decision_time=DECISION_TIME,
        requests=request_map(datasets),
        strategy_code_hash=stable_hash({"strategy": engine}),
        parameters={"cash": 1_000_000},
    )
    assert artifact.payload["corporate_action_mode"] == "event_entitlement"
    assert all(mount.read_only for mount in policy.mounts)
    assert set(policy.denied_capabilities) == {
        "database",
        "object_store_write",
        "network",
        "host_filesystem",
    }
    assert all(
        path.startswith("/data/inputs/") for path in consumer.mounted_inputs(policy).values()
    )


def test_backtest_rejects_implicit_zero_event_semantics(tmp_path: Path) -> None:
    datasets = _backtest_inputs(tmp_path)
    action = datasets["corporate_actions"]
    bad_request = replace(
        action.request,
        semantics={"point_in_time": "known_at_and_ingested_at"},
    )
    bad_receipt = replace(
        action.receipt,
        semantics=bad_request.semantics,
        query_hash=None,
        receipt_hash=None,
    )
    datasets["corporate_actions"] = replace(
        action,
        request=bad_request,
        receipt=bad_receipt,
    )
    consumer = BacktestDataConsumer(
        query_port=FrozenQueryPort(datasets),
        artifacts=ArtifactStore(),
        id_factory=lambda: _id("bad-backtest"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    with pytest.raises(ConsumerDataError, match="零事件"):
        consumer.create_run(
            owner_id="backtest:test",
            engine="event_driven",
            decision_time=DECISION_TIME,
            requests=request_map(datasets),
            strategy_code_hash=stable_hash({"strategy": 1}),
            parameters={},
        )


def test_risk_snapshot_freezes_five_actual_evidence_chains(tmp_path: Path) -> None:
    datasets = _risk_inputs(tmp_path)
    store = ArtifactStore()
    consumer = RiskDataConsumer(
        query_port=FrozenQueryPort(datasets),
        artifacts=store,
        id_factory=lambda: _id("risk"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    artifact = consumer.create_snapshot(
        owner_id="risk:portfolio-1",
        decision_time=DECISION_TIME,
        requests=request_map(datasets),
        portfolio_hash=stable_hash({"positions": 3}),
    )
    assert set(artifact.inputs) == {
        "daily_bars",
        "adjustment_factors",
        "corporate_actions",
        "fx_rates",
        "derived_features",
    }
    assert all(
        {
            "snapshot_id",
            "release_id",
            "receipt_id",
            "manifest_hash",
            "result_hash",
        }
        <= set(evidence)
        for evidence in artifact.inputs.values()
    )


def test_risk_scope_difference_fails_closed(tmp_path: Path) -> None:
    datasets = _risk_inputs(tmp_path)
    different_scope = DataScope(
        TimeRange(
            datetime(2025, 1, 1, tzinfo=UTC),
            datetime(2025, 2, 1, tzinfo=UTC),
        ),
        (PartitionKey({"trade_date": "2025-01-01"}),),
        (),
    )
    datasets["fx_rates"] = _dataset(
        tmp_path / "different",
        name="fx_rates",
        asset_key="fx_rates",
        channel=ReleaseChannel.PRODUCTION,
        purpose=Purpose.RISK,
        scope=different_scope,
    )
    consumer = RiskDataConsumer(
        query_port=FrozenQueryPort(datasets),
        artifacts=ArtifactStore(),
        id_factory=lambda: _id("risk-drift"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    with pytest.raises(ConsumerDataError, match="范围"):
        consumer.create_snapshot(
            owner_id="risk:test",
            decision_time=DECISION_TIME,
            requests=request_map(datasets),
            portfolio_hash=stable_hash({"positions": 3}),
        )


def test_performance_history_saves_fixed_versions_without_channel_head(
    tmp_path: Path,
) -> None:
    datasets = _performance_inputs(tmp_path)
    store = ArtifactStore()
    port = FrozenQueryPort(datasets)
    artifact = PerformanceDataConsumer(
        query_port=port,
        artifacts=store,
        id_factory=lambda: _id("performance"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    ).create_daily_attribution(
        owner_id="performance:portfolio-1",
        decision_time=DECISION_TIME,
        requests=request_map(datasets),
        ledger_snapshot_hash=stable_hash({"ledger": 1}),
    )
    assert artifact.payload["historical_rebuild_selector"] == "fixed_snapshot_and_release"
    assert len(port.calls) == 4
    assert all(call.snapshot_id and call.release_id for call in port.calls)
    assert all("receipt_id" in value for value in artifact.inputs.values())


class _Fitness:
    def __init__(
        self,
        datasets: dict[str, FrozenConsumerDataset],
        *,
        drift_snapshot: bool = False,
    ) -> None:
        self._by_release_id = {dataset.release.id: dataset for dataset in datasets.values()}
        self._drift_snapshot = drift_snapshot
        self.calls: list[FitnessEvaluationRequest] = []

    def evaluate(
        self,
        request: FitnessEvaluationRequest,
    ) -> FitnessEvaluation:
        self.calls.append(request)
        assert request.release_id is not None
        dataset = self._by_release_id[request.release_id]
        assert dataset.snapshot.manifest_hash is not None
        evaluation = FitnessEvaluation(
            data_asset_id=dataset.snapshot.data_asset_id,
            purpose=request.purpose,
            required_scope=request.required_scope,
            decision_time=request.decision_time,
            requested_semantics=request.requested_semantics,
            decision=FitnessDecision.ALLOWED,
            findings=(),
            snapshot_id=dataset.snapshot.id,
            release_id=dataset.release.id,
            release_channel=dataset.release.channel,
            release_generation=dataset.release.generation,
            manifest_hash=dataset.snapshot.manifest_hash,
            degraded=False,
            evaluated_at=DECISION_TIME + timedelta(seconds=30),
        )
        if self._drift_snapshot:
            return replace(
                evaluation,
                snapshot_id=_id("fitness-drift"),
                evaluation_hash=None,
            )
        return evaluation


def test_trading_only_accepts_production_and_reevaluates_each_fitness(
    tmp_path: Path,
) -> None:
    datasets = _trading_inputs(tmp_path)
    fitness = _Fitness(datasets)
    store = ArtifactStore()
    consumer = TradingDataConsumer(
        query_port=FrozenQueryPort(datasets),
        fitness_evaluator=fitness,
        production_gate=StrictProductionDataGate(),
        artifacts=store,
        id_factory=lambda: _id("trading"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    scope = next(iter(datasets.values())).request.scope
    artifact = consumer.create_production_bundle(
        owner_id="trading:portfolio-1",
        decision_time=DECISION_TIME,
        scope=scope,
        requests=request_map(datasets),
    )
    assert len(fitness.calls) == 5
    assert all(
        call.required_scope == datasets[name].request.scope
        and call.decision_time == DECISION_TIME
        and call.release_id == datasets[name].release.id
        for name, call in zip(
            ("trading_status", "daily_bars", "fx_rates", "corporate_actions", "market_rules"),
            fitness.calls,
            strict=True,
        )
    )
    assert artifact.payload["release_policy"] == "production_only"
    assert set(artifact.payload["fitness_evidence"]) == set(datasets)

    research = _trading_inputs(
        tmp_path / "research",
        channel=ReleaseChannel.RESEARCH,
    )
    with pytest.raises(ConsumerDataError, match="production"):
        TradingDataConsumer(
            query_port=FrozenQueryPort(research),
            fitness_evaluator=_Fitness(research),
            production_gate=StrictProductionDataGate(),
            artifacts=store,
            id_factory=lambda: _id("trading-research"),
            clock=lambda: DECISION_TIME + timedelta(minutes=1),
        ).create_production_bundle(
            owner_id="trading:test",
            decision_time=DECISION_TIME,
            scope=next(iter(research.values())).request.scope,
            requests=request_map(research),
        )

    with pytest.raises(ConsumerDataError, match="FitnessEvaluation"):
        TradingDataConsumer(
            query_port=FrozenQueryPort(datasets),
            fitness_evaluator=_Fitness(datasets, drift_snapshot=True),
            production_gate=StrictProductionDataGate(),
            artifacts=store,
            id_factory=lambda: _id("trading-drift"),
            clock=lambda: DECISION_TIME + timedelta(minutes=1),
        ).create_production_bundle(
            owner_id="trading:test",
            decision_time=DECISION_TIME,
            scope=scope,
            requests=request_map(datasets),
        )


def test_dashboard_and_reverse_impact_are_bounded_and_cross_domain(
    tmp_path: Path,
) -> None:
    research_data = _research_inputs(tmp_path / "research")
    risk_data = _risk_inputs(tmp_path / "risk")
    performance_data = _performance_inputs(tmp_path / "performance")
    trading_data = _trading_inputs(tmp_path / "trading")
    store = ArtifactStore()
    ResearchDataConsumer(
        query_port=FrozenQueryPort(research_data),
        artifacts=store,
        id_factory=lambda: _id("impact-research"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    ).create_research_run(
        owner_id="research:test",
        decision_time=DECISION_TIME,
        requests=request_map(research_data),
        code_hash=stable_hash({"code": 1}),
        parameters={},
    )
    RiskDataConsumer(
        query_port=FrozenQueryPort(risk_data),
        artifacts=store,
        id_factory=lambda: _id("impact-risk"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    ).create_snapshot(
        owner_id="risk:test",
        decision_time=DECISION_TIME,
        requests=request_map(risk_data),
        portfolio_hash=stable_hash({"portfolio": 1}),
    )
    PerformanceDataConsumer(
        query_port=FrozenQueryPort(performance_data),
        artifacts=store,
        id_factory=lambda: _id("impact-performance"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    ).create_daily_attribution(
        owner_id="performance:test",
        decision_time=DECISION_TIME,
        requests=request_map(performance_data),
        ledger_snapshot_hash=stable_hash({"ledger": 1}),
    )
    trading_scope = next(iter(trading_data.values())).request.scope
    TradingDataConsumer(
        query_port=FrozenQueryPort(trading_data),
        fitness_evaluator=_Fitness(trading_data),
        production_gate=StrictProductionDataGate(),
        artifacts=store,
        id_factory=lambda: _id("impact-trading"),
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    ).create_production_bundle(
        owner_id="trading:test",
        decision_time=DECISION_TIME,
        scope=trading_scope,
        requests=request_map(trading_data),
    )
    projector = ConsumerImpactProjector(artifacts=store)
    dashboard = projector.dashboard(limit=2)
    source = projector.impacted_by_source(SOURCE_ID)
    check = projector.impacted_by_check(CHECK_ID)
    snapshot_id = risk_data["adjustment_factors"].snapshot.id
    snapshot = projector.impacted_by_snapshot(snapshot_id)

    assert len(dashboard.items) == 2
    assert dashboard.truncated is True
    assert {item.kind for item in source.consumers} >= {
        "research_run_data_manifest",
        "risk_snapshot",
        "performance_attribution",
        "production_trading_data_bundle",
    }
    assert len(check.consumers) == 4
    assert {item.kind for item in snapshot.consumers} == {"risk_snapshot"}
    with pytest.raises(ValueError, match="1..100"):
        projector.dashboard(limit=101)


def test_g7_consumer_package_has_no_legacy_or_infrastructure_imports() -> None:
    forbidden = (
        "app.datahub",
        "app.models",
        "app.services",
        "app.infrastructure",
        "app.application.data_background",
        "app.application.data_imports",
        "app.application.data_jobs",
        "app.application.data_providers",
        "sqlalchemy",
    )
    violations: list[str] = []
    source_text = ""
    for path in CONSUMER_ROOT.rglob("*.py"):
        source = path.read_text()
        source_text += source
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            modules: tuple[str, ...] = ()
            if isinstance(node, ast.Import):
                modules = tuple(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = (node.module,)
            for module in modules:
                if module.startswith(forbidden):
                    violations.append(f"{path.name}:{module}")
    assert violations == []
    assert "SourceConnector" not in source_text
    assert "release_head" not in source_text
    assert "fallback_policy" not in source_text.lower()
    assert "dual_read" not in source_text.lower()
    assert "hot_table" not in source_text.lower()
