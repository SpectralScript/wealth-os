"""固定合成回测复用公开引擎、仓储和宿主制品边界。"""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session
from wealth_quant.artifacts import ArtifactKind, ArtifactRef, LocalArtifactStore
from wealth_quant.backtest import BacktestResult
from wealth_quant.backtest.evaluation.metrics import build_performance_metrics_report
from wealth_quant.data import DataVersionId
from wealth_quant.datasets import Dataset, DatasetSample, DatasetSpec, NamedDataVersion
from wealth_quant.strategy import Runner, hold, quantities, weights

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.execution_identity import canonical
from app.domain.fixed_backtest import FixedBacktestCreate, FixedBacktestInput, backtest_result_view
from app.domain.fixed_backtest_details import backtest_details_view
from app.domain.strategy_applications import (
    StrategyDatasetSnapshot,
    StrategyExecutionPlan,
    StrategyExecutionSnapshot,
    StrategyPolicySnapshot,
    StrategyPreflight,
)
from app.domain.strategy_runs import StrategyRunInput
from app.infrastructure.program_runs.backtest_provenance import read_backtest_provenance
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.infrastructure.wealth_quant.source import verify_source_runtime
from app.models.input_configuration import InputConfiguration
from tests.test_strategy_versions import installed  # noqa: F401

CLOCK = datetime(2026, 11, 25, 12, tzinfo=UTC)
ASSET = "600000.SH"
SOURCE_RUN = UUID("9e5a3e59-e302-4e06-bc6d-07612f48aaf8")
pytest_plugins = ["tests.test_program_run_execution"]


def integer_target(context):
    return quantities({ASSET: 100})


def fractional_target(context):
    return quantities({ASSET: 125.5})


def weight_target(context):
    return weights({ASSET: 0.5})


@pytest.fixture
def source(tmp_path):
    gateway = WealthQuantGateway()
    gateway.require_compatible()
    store = LocalArtifactStore(tmp_path / "source")
    seed = store.put_bytes(
        ArtifactKind.DIAGNOSTICS,
        b"fixed-backtest-fixture",
        media_type="text/plain; charset=utf-8",
        created_at=CLOCK,
    )
    dataset = Dataset.from_samples(
        spec=DatasetSpec(
            name="market",
            source_versions=(NamedDataVersion("market", DataVersionId(str(seed.artifact_hash))),),
            feature_set=None,
            label_definition=None,
            label_output=None,
            universe_snapshot_id=seed.artifact_hash,
            start_date=CLOCK.date(),
            end_date=CLOCK.date(),
        ),
        rows=(
            DatasetSample(
                sample_id="one",
                sample_date=CLOCK.date(),
                entity_id=ASSET,
                decision_at=CLOCK,
                features={},
                feature_known_at=CLOCK,
                universe_known_at=CLOCK,
                label_value=None,
                label_class=None,
                label_observation_start_date=None,
                label_observation_end_at=None,
                label_known_at=None,
            ),
        ),
    )

    def forge(entry=integer_target):
        with Runner() as runner:
            native = runner.run(entry, data=dataset, time=CLOCK)
        assert native.failure is None
        ref = store.put_json(ArtifactKind.STRATEGY_RUN_RESULT, native, created_at=CLOCK)
        return gateway, ref.to_canonical_value(), store.read_json(ref)

    return forge


def setup_for(native, *, delay=1, first_day="2026-11-26"):
    return FixedBacktestCreate.model_validate(
        {
            "expected_record_hash": native["record_hash"],
            "signal_id": native["signals"][0]["signal_id"],
            "asset_id": ASSET,
            "initial_cash": "10000.00",
            "additional_delay_sessions": delay,
            "bars": [
                {
                    "trade_date": day,
                    "open": opening,
                    "close": "11",
                    "volume": 10000,
                    "lower_limit": "9",
                    "upper_limit": "12",
                }
                for day, opening in ((first_day, "10"), ("2026-11-27", "10.5"))
            ],
        }
    )


def freeze(gateway, reference, native, setup):
    return gateway.prepare_fixed_backtest(
        native,
        setup,
        source_run_id=str(SOURCE_RUN),
        artifact_hash=str(reference["artifact_hash"]),
        strategy_name="fixed_sample",
        strategy_version="1.0.0",
    )


def frozen_inputs(gateway, ref, native, setup):
    gateway_environment = verify_source_runtime()["execution_environment_id"]
    # 公共 ArtifactRef 的对象字段经公开 writer 归一化后作为进程线引用。
    reference = {
        **ref,
        "artifact_hash": str(ref["artifact_hash"]),
        "manifest_hash": str(ref["manifest_hash"]),
        "kind": "strategy_run_result",
    }
    return FixedBacktestInput(
        source_run_id=SOURCE_RUN,
        technical_run_id=native["run_id"],
        source_identity=gateway_environment,
        strategy_name="fixed_sample",
        strategy_version="1.0.0",
        source_reference=reference,
        setup=setup,
        request_hash=freeze(gateway, ref, native, setup),
    )


def test_delayed_fill_portfolio_cost_and_native_roundtrip(source, tmp_path):
    gateway, ref, native = source()
    setup = setup_for(native)
    first = freeze(gateway, ref, native, setup)
    assert first == freeze(gateway, ref, native, setup_for(native))
    assert first != freeze(gateway, ref, native, setup_for(native, delay=0))
    inputs = frozen_inputs(gateway, ref, native, setup)
    result = gateway.run_fixed_backtest(inputs, source_store=tmp_path / "source", scratch=tmp_path)
    view = backtest_result_view(dict(result))
    assert view["fills"] == [
        {
            "asset_id": ASSET,
            "trade_date": "2026-11-27",
            "side": "buy",
            "filled_quantity": 100,
            "price": "10.5",
            "status": "filled",
            "reason": None,
            "commission": "5",
            "tax": "0",
        }
    ]
    assert (view["final_positions"], view["final_cash"], view["final_equity"]) == (
        {ASSET: 100},
        "8945",
        "10045",
    )
    saved = gateway.save_fixed_backtest(
        result, store_root=tmp_path / "out", created_at=CLOCK, metadata={}
    )
    persisted = gateway.read_fixed_backtest(saved, store_root=tmp_path / "out")
    assert persisted == result
    verified = BacktestResult.from_dict(persisted)
    assert str(verified.request_hash) == first
    assert datetime.fromisoformat(persisted["execution_policy"]["rule_policy"]["known_at"]) == CLOCK
    from app.infrastructure.wealth_quant.fixed_backtest import return_distribution

    distribution = return_distribution(persisted["performance"])
    assert (distribution.positive_sessions, distribution.flat_sessions) == (1, 1)
    changed = inputs.model_copy(update={"setup": setup_for(native, delay=0)})
    with pytest.raises(QuantGatewayArtifactError, match="摘要"):
        gateway.run_fixed_backtest(changed, source_store=tmp_path / "source", scratch=tmp_path)


def test_从真实原生制品投影冻结代码参数行情及执行版本(
    source,
    tmp_path,
    installed,  # noqa: F811
    monkeypatch,
    database,
):
    gateway, ref, native = source()
    _, _, receipt = installed
    inputs = frozen_inputs(gateway, ref, native, setup_for(native))
    result = gateway.run_fixed_backtest(inputs, source_store=tmp_path / "source", scratch=tmp_path)
    dataset_id = next(iter(native["signals"][0]["dataset_inputs"].values()))
    configuration_id = uuid4()
    configuration_hash = "sha256:" + "b" * 64
    snapshot_id = "sha256:" + "c" * 64
    version_id = "sha256:" + "d" * 64
    workspace_key = "e" * 64
    original = StrategyDatasetSnapshot(
        configuration_id=configuration_id,
        configuration_hash=configuration_hash,
        dataset_id=dataset_id,
        workspace_key=workspace_key,
        snapshot_id=snapshot_id,
        name="market",
        as_of=CLOCK,
        start=CLOCK.date(),
        end=CLOCK.date(),
        source_versions=[version_id],
        input_versions=[],
    )
    plan = StrategyExecutionPlan(
        strategy_version_id=uuid4(),
        strategy_revision=3,
        datasets={"market": {"configuration_id": configuration_id, "dataset_id": dataset_id}},
        random_seed=17,
        logical_time=CLOCK,
    )
    snapshot = StrategyExecutionSnapshot(
        artifact_id=receipt.artifact_id,
        receipt=receipt,
        dataset_mode="single",
        datasets={"market": original},
        parameters={"lookback_sessions": 35},
        logical_time=CLOCK,
        portfolio=None,
        policy=StrategyPolicySnapshot(
            profile="research",
            random_seed=17,
            maximum_observed_steps=16,
            cooperative_timeout_seconds=None,
        ),
    )
    strategy_input = StrategyRunInput(
        **StrategyPreflight.freeze(plan, snapshot).model_dump(),
        application_id=uuid4(),
    )
    environment = canonical(
        {"execution_environment_id": inputs.source_identity, "source_commit": "frozen"}
    )
    strategy = SimpleNamespace(
        input_json=canonical(strategy_input.model_dump(mode="json")),
        environment_json=environment,
        run=SimpleNamespace(environment_hash="3" * 64),
    )
    record = SimpleNamespace(
        input_json=canonical(inputs.model_dump(mode="json")),
        environment_json=environment,
        run=SimpleNamespace(run_id=str(uuid4()), owner_ref="researcher", environment_hash="1" * 64),
        result_reference={"artifact_hash": "sha256:" + "a" * 64},
    )
    monkeypatch.setattr(
        SqlExecutionRepository,
        "owned",
        lambda _, owner, run_id: (
            strategy if (owner, run_id) == ("researcher", str(SOURCE_RUN)) else None
        ),
    )

    class Archive:
        available = True

        def read_dataset(self, dataset, *, workspace_key, include_rows, expanded):
            assert dataset == dataset_id and workspace_key == original.workspace_key
            assert not include_rows and expanded
            if not self.available:
                raise QuantGatewayArtifactError("测试 Dataset 来源不可用。")
            return {
                "snapshot_id": snapshot_id,
                "research_components": [
                    {
                        "kind": "universes",
                        "name": "market_pool",
                        "version_ids": [version_id],
                        "definition_hash": configuration_hash,
                        "content_hash": snapshot_id,
                    },
                ],
            }

    archive = Archive()
    monkeypatch.setattr(
        "app.infrastructure.program_runs.backtest_provenance.get_quant_gateway", lambda: archive
    )
    with Session(database) as db, db.begin():
        db.add(
            InputConfiguration(
                id=str(configuration_id),
                owner_subject="user:researcher",
                name="market",
                configuration_hash=configuration_hash,
                snapshot_json=canonical({"selection": {"observation_profile": "fixed"}}),
            )
        )
        db.flush()
        trace = read_backtest_provenance(db, record, dict(result))
        archive.available = False
        unavailable = read_backtest_provenance(db, record, dict(result))
    assert trace.datasets[0].snapshot_id == unavailable.datasets[0].snapshot_id == snapshot_id
    assert trace.datasets[0].components[0].version_ids == (version_id,)
    assert unavailable.datasets[0].components is None
    assert trace.strategy.id == plan.strategy_version_id and trace.strategy.revision == 3
    assert trace.strategy.random_seed == 17 and trace.strategy.parameters == {
        "lookback_sessions": 35
    }
    assert trace.market.policy == "synthetic_sse_main_v1"
    assert trace.market.first_session.isoformat() == "2026-11-26" and trace.market.archive is None
    assert trace.execution.additional_delay_sessions == 1
    assert trace.execution.fees[0].fee_hash.startswith("sha256:")
    assert trace.execution.slippage_bps == "0"
    assert trace.strategy.code.environment_hash != trace.code.environment_hash
    assert trace.source_record_hash == native["record_hash"]
    assert trace.result_hash == result["result_hash"] and trace.validation_split == "not_applicable"


@pytest.mark.parametrize("entry", [fractional_target, weight_target])
def test_拒绝未准入的股数或权重语义(source, entry):
    gateway, ref, native = source(entry)
    with pytest.raises(QuantGatewayInputError, match="整数"):
        freeze(gateway, ref, native, setup_for(native))


def test_拒绝过早行情和重复会话(source):
    gateway, ref, native = source()
    with pytest.raises(QuantGatewayInputError, match="不生效"):
        freeze(gateway, ref, native, setup_for(native, first_day="2026-11-25"))
    with pytest.raises(ValidationError, match="不得重复"):
        setup_for(native, first_day="2026-11-27")


def test_总览与公开绩效使用同一会话和原生结果(source, tmp_path):
    gateway, ref, native = source()
    setup = setup_for(native)
    third = setup.bars[-1].model_copy(update={"trade_date": date(2026, 11, 30), "close": "9.1"})
    inputs = frozen_inputs(
        gateway, ref, native, setup.model_copy(update={"bars": (*setup.bars, third)})
    )
    result = gateway.run_fixed_backtest(inputs, source_store=tmp_path / "source", scratch=tmp_path)
    overview = gateway.describe_fixed_backtest(result)
    verified = BacktestResult.from_dict(result)
    metrics = build_performance_metrics_report(verified.performance)
    assert overview.result_hash == str(verified.result_hash)
    assert overview.request_hash == inputs.request_hash
    assert overview.performance_hash == str(metrics.performance_hash)
    assert overview.total_return == metrics.total_return
    assert overview.maximum_drawdown == metrics.maximum_drawdown > 0
    assert overview.benchmark_status == "not_bound"
    assert overview.return_summary is not None
    assert overview.return_summary.observations == len(overview.points)
    assert overview.return_summary.mean_excess_return is None
    assert overview.return_summary.mean_log_growth is not None
    same_performance = gateway.compare_fixed_backtest_returns(
        result["performance"], result["performance"]
    )
    assert same_performance.mean_net_return == overview.return_summary.mean_net_return
    assert same_performance.mean_excess_return == 0
    assert overview.risk is not None
    assert overview.risk.report_hash == str(metrics.report_hash)
    assert overview.risk.annualized_volatility == metrics.annualized_volatility
    assert overview.risk.drawdown_episode is not None
    assert overview.risk.drawdown_episode.peak_date == date(2026, 11, 27)
    assert overview.risk.drawdown_episode.trough_date == date(2026, 11, 30)
    assert overview.risk.drawdown_episode.recovery_date is None
    assert [point.total_equity for point in overview.points] == [
        Decimal("10000"),
        Decimal("10045"),
        Decimal("9855"),
    ]
    with pytest.raises(QuantGatewayArtifactError, match="总览契约"):
        gateway.describe_fixed_backtest({**result, "result_hash": "sha256:" + "0" * 64})


def test_单会话原样展示并保留年化波动率缺失(source, tmp_path):
    gateway, ref, native = source()
    setup = setup_for(native, delay=0)
    inputs = frozen_inputs(gateway, ref, native, setup.model_copy(update={"bars": setup.bars[:1]}))
    result = gateway.run_fixed_backtest(inputs, source_store=tmp_path / "source", scratch=tmp_path)
    overview = gateway.describe_fixed_backtest(result)
    assert len(overview.points) == 1
    assert overview.total_return == Decimal("0.0095")
    assert overview.maximum_drawdown == 0
    assert overview.risk is None


def test_原生明细分页与同一账本事件关联():
    root = Path(__file__).resolve().parents[3] / "docs/project/evidence/os-p04-s05/native/drawdown"
    reference = ArtifactRef.from_dict(json.loads((root / "reference.json").read_text()))
    native = LocalArtifactStore(root / "store").read_json(reference)
    BacktestResult.from_dict(native)
    context = {
        "run_id": str(SOURCE_RUN),
        "artifact_hash": str(reference.artifact_hash),
        "page_size": 2,
    }

    first = backtest_details_view(native, section="sessions", page=1, **context)
    second = backtest_details_view(native, section="sessions", page=2, **context)
    assert len(first.items) == 2 and len(second.items) == 1
    assert first.result_hash == second.result_hash == native["result_hash"]
    row = second.items[0]
    assert row.kind == "session" and row.trade_date == date(2026, 11, 30)
    assert row.closing_cash == Decimal("8945") and row.positions[0].closing_price == Decimal("9.1")
    assert row.positions[0].quantity == 100 and row.total_equity == Decimal("9855")

    fill = backtest_details_view(native, section="fills", page=1, **context).items[0]
    ledger = backtest_details_view(native, section="ledger", page=1, **context).items[0]
    assert fill.kind == "fill" and ledger.kind == "ledger"
    assert fill.order_id == ledger.reference_id
    assert fill.evidence is not None and fill.evidence.event_hash == ledger.event_hash
    assert fill.evidence.fee_lines is not None
    assert fill.evidence.fee_lines[0].amount == fill.commission == Decimal("5")
    assert fill.evidence.rule_hash == native["event_trace"][0]["details"]["rule_hash"]
    assert ledger.cash_delta == Decimal("-1055")
    assert not backtest_details_view(native, section="sessions", page=3, **context).items


def hold_target(context):
    return hold(reason="核对空明细")


@pytest.mark.parametrize("entry", [integer_target, hold_target])
def test_未成交原因与保持信号的空明细来自原生引擎(source, tmp_path, entry):
    gateway, ref, native = source(entry)
    setup = setup_for(native, delay=0)
    setup = setup.model_copy(update={"bars": (setup.bars[0].model_copy(update={"volume": 0}),)})
    inputs = frozen_inputs(gateway, ref, native, setup)
    result = dict(
        gateway.run_fixed_backtest(inputs, source_store=tmp_path / "source", scratch=tmp_path)
    )
    context = {
        "run_id": str(SOURCE_RUN),
        "artifact_hash": str(ref["artifact_hash"]),
        "page_size": 2,
    }
    fills = backtest_details_view(result, section="fills", page=1, **context)
    ledger = backtest_details_view(result, section="ledger", page=1, **context)
    assert ledger.total == 0 and not ledger.items
    if entry is hold_target:
        assert fills.total == 0 and not fills.items
    else:
        blocked = fills.items[0]
        assert blocked.kind == "fill" and blocked.status == "blocked"
        assert blocked.reason == "liquidity" and blocked.price is None
        assert blocked.evidence is not None and blocked.evidence.volume_cap_quantity == 0
        assert blocked.evidence.fee_lines is None


@pytest.mark.parametrize("status, expected", [("tradable", "filled"), ("non_tradable", "blocked")])
def test_归档执行证据与交易状态取交集(source, status, expected):
    from wealth_quant.backtest import EventBacktester
    from wealth_quant.data.processing.execution_standard import EXECUTION_SPEC

    from app.domain.fixed_backtest import RealMarketSnapshot, RealMarketSource
    from app.infrastructure.wealth_quant.fixed_backtest import prepare

    _, ref, native = source()
    original = setup_for(native, delay=0)
    setup = FixedBacktestCreate.model_validate(
        {
            **original.model_dump(mode="json"),
            "bars": [],
            "market_reference_id": str(SOURCE_RUN),
        }
    )
    bar = original.bars[0]
    version = native["record_hash"]
    day = bar.trade_date.isoformat()
    evidence = {
        **{field.name: False for field in EXECUTION_SPEC.schema if str(field.type) == "bool"},
        "ts_code": ASSET,
        "trade_date": day,
        "known_at": CLOCK.isoformat(),
        "open": 10.0,
        "close": 11.0,
        "vol": 100.0,
        "up_limit": 12.0,
        "down_limit": 9.0,
        "limit_verified": True,
        "limit_evidence_ready": True,
        "execution_buy_usable": True,
        "execution_sell_usable": True,
        "retain_existing_position": True,
        "execution_restriction": "",
    }
    market = RealMarketSnapshot(
        source=RealMarketSource(
            asset_id=ASSET,
            start=bar.trade_date,
            end=date(2026, 11, 27),
            dataset_id=version,
            prices=version,
            trading=version,
            execution=version,
            calendar=version,
        ),
        dataset_name="archived_execution_market",
        bars=(bar,),
        execution=(evidence,),
        trading=(
            {
                "symbol": ASSET,
                "trade_date": day,
                "known_at": CLOCK.isoformat(),
                "status": status,
                "can_trade": status == "tradable",
                "absence": "present",
                "quote_usable": True,
                "reasons": ["验收引用"],
                "evidence": [version],
                "retain_existing_position": True,
            },
        ),
        open_time="09:30:00",
        session_rule_hash=version,
        calendar_known_at=CLOCK,
    )
    request = prepare(
        native,
        setup,
        market=market,
        source_run_id=str(SOURCE_RUN),
        artifact_hash=str(ref["artifact_hash"]),
        strategy_name="fixed_sample",
        strategy_version="1.0.0",
    )
    result = EventBacktester().run(request=request)
    assert result.fills[0].status == expected
    assert result.spec.parameters["archived_market"]["price_basis"] == "unadjusted"


def test_归档行情拒绝手填价格或延后会话(source):
    _, _, native = source()
    inputs = setup_for(native, delay=0).model_dump(mode="json")
    inputs["market_reference_id"] = str(SOURCE_RUN)
    with pytest.raises(ValidationError, match="归档行情"):
        FixedBacktestCreate.model_validate(inputs)
    with pytest.raises(ValidationError, match="归档行情"):
        FixedBacktestCreate.model_validate({**inputs, "bars": [], "additional_delay_sessions": 1})
