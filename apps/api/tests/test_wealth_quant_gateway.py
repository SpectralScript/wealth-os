from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from wealth_quant.adapters import (
    QlibExecutionOutput,
    VectorbtUnavailableError,
    run_vectorbt_screen,
)
from wealth_quant.data import (
    AssetKey,
    ContractVersion,
    DataContract,
    DataLayer,
    DataScope,
    ParquetPartitionWrite,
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
from wealth_quant.portfolio import (
    CvxpyMinimumVarianceOptimizer,
    DeterministicMinimumVarianceOptimizer,
    LinearConstraint,
    OptimizationRequest,
)
from wealth_quant.risk import calculate_portfolio_risk, estimate_linear_factor_risk

from app.api.v1.system import get_wealth_quant_compatibility
from app.application.quant_gateway import (
    QuantBacktestRequest,
    QuantBacktestSpec,
    QuantCanonicalDataReadRequest,
    QuantDataBuildRequest,
    QuantDataCatalogRequest,
    QuantDataReadRequest,
    QuantExperimentDefinitionRequest,
    QuantFactorRiskRequest,
    QuantGatewayDependencyError,
    QuantLinearConstraint,
    QuantMarketBar,
    QuantOptimizationEngine,
    QuantOptimizationRequest,
    QuantOrderIntent,
    QuantQlibWorkflowRequest,
    QuantRiskRequest,
    QuantSnapshotIdentity,
    QuantVectorbtScreenRequest,
)
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway


def _hash(seed: str) -> str:
    import hashlib

    return f"sha256:{hashlib.sha256(seed.encode()).hexdigest()}"


def test_gateway_compatibility_is_exposed_through_system_projection() -> None:
    gateway = WealthQuantGateway()
    report = gateway.compatibility()
    response = get_wealth_quant_compatibility(object(), gateway)  # type: ignore[arg-type]

    assert report.compatible is True
    assert report.package_version == "0.1.0a6"
    assert report.missing_capabilities == ()
    assert "storage.fsspec" in report.capabilities
    assert "risk.factor" in report.capabilities
    assert report.optional_dependencies["cvxpy"] is True
    assert response.optional_dependencies == dict(report.optional_dependencies)
    assert response.public_api_version == "wealth-quant.public/v1"
    assert response.compatible is True
    assert response.broker_write_capability is False
    assert response.automatic_model_adoption is False


def test_gateway_risk_and_optimization_preserve_public_results() -> None:
    gateway = WealthQuantGateway()
    covariance = {
        "asset-a": {"asset-a": 0.04, "asset-b": 0.01},
        "asset-b": {"asset-a": 0.01, "asset-b": 0.09},
    }
    risk = gateway.calculate_risk(
        QuantRiskRequest(covariance=covariance, weights={"asset-a": 0.6, "asset-b": 0.3})
    )
    optimized = gateway.optimize(
        QuantOptimizationRequest(
            covariance=covariance,
            anchor_weights={"asset-a": 0.45, "asset-b": 0.45, "__cash__": 0.10},
            asset_bounds={
                "asset-a": (0.0, 0.70),
                "asset-b": (0.0, 0.70),
                "__cash__": (0.10, 0.10),
            },
            max_turnover=0.20,
            linear_constraints=(
                QuantLinearConstraint(
                    code="risky-weight",
                    label="风险资产权重",
                    coefficients={"asset-a": 1.0, "asset-b": 1.0},
                    minimum=0.90,
                    maximum=0.90,
                ),
            ),
        )
    )
    direct_risk = calculate_portfolio_risk(
        covariance,
        {"asset-a": 0.6, "asset-b": 0.3},
    )
    direct_optimization = DeterministicMinimumVarianceOptimizer().optimize(
        OptimizationRequest(
            covariance=covariance,
            anchor_weights={"asset-a": 0.45, "asset-b": 0.45, "__cash__": 0.10},
            asset_bounds={
                "asset-a": (0.0, 0.70),
                "asset-b": (0.0, 0.70),
                "__cash__": (0.10, 0.10),
            },
            max_turnover=0.20,
            linear_constraints=(
                LinearConstraint(
                    code="risky-weight",
                    label="风险资产权重",
                    coefficients={"asset-a": 1.0, "asset-b": 1.0},
                    minimum=0.90,
                    maximum=0.90,
                ),
            ),
        )
    )

    assert risk.annualized_volatility == direct_risk.annualized_volatility
    assert sum(risk.variance_contributions.values()) == pytest.approx(1)
    assert optimized.weights == direct_optimization.weights
    assert optimized.objective_value == direct_optimization.objective_value
    assert sum(optimized.weights.values()) == pytest.approx(1)
    assert optimized.weights["__cash__"] == pytest.approx(0.10)
    assert optimized.constraint_statuses == {
        "risky-weight": "passed",
        "turnover": "passed",
    }


def test_gateway_cvxpy_and_factor_risk_match_public_results() -> None:
    gateway = WealthQuantGateway()
    covariance = {
        "asset-a": {"asset-a": 0.04, "asset-b": 0.01},
        "asset-b": {"asset-a": 0.01, "asset-b": 0.09},
    }
    optimization_request = QuantOptimizationRequest(
        covariance=covariance,
        anchor_weights={"asset-a": 0.45, "asset-b": 0.45, "__cash__": 0.10},
        asset_bounds={
            "asset-a": (0.0, 0.70),
            "asset-b": (0.0, 0.70),
            "__cash__": (0.10, 0.10),
        },
        max_turnover=0.20,
        engine=QuantOptimizationEngine.CVXPY,
    )
    optimized = gateway.optimize(optimization_request)
    direct_optimized = CvxpyMinimumVarianceOptimizer().optimize(
        OptimizationRequest(
            covariance=optimization_request.covariance,
            anchor_weights=optimization_request.anchor_weights,
            asset_bounds=optimization_request.asset_bounds,
            max_turnover=optimization_request.max_turnover,
        )
    )

    factor_one = tuple((index - 20) / 1000 for index in range(40))
    factor_two = tuple(((index % 7) - 3) / 500 for index in range(40))
    factor_request = QuantFactorRiskRequest(
        asset_returns={
            "asset-a": tuple(
                1.2 * left + 0.3 * right
                for left, right in zip(factor_one, factor_two, strict=True)
            ),
            "asset-b": tuple(
                -0.2 * left + 0.8 * right
                for left, right in zip(factor_one, factor_two, strict=True)
            ),
        },
        factor_returns={"market": factor_one, "style": factor_two},
    )
    factor_risk = gateway.estimate_factor_risk(factor_request)
    direct_factor_risk = estimate_linear_factor_risk(
        factor_request.asset_returns,
        factor_request.factor_returns,
    )

    assert optimized.optimizer.startswith("cvxpy_minimum_variance/")
    assert optimized.weights == pytest.approx(direct_optimized.weights)
    assert factor_risk.model_version == direct_factor_risk.model_version
    assert factor_risk.exposures["asset-a"] == pytest.approx(
        direct_factor_risk.exposures["asset-a"]
    )
    assert factor_risk.asset_covariance["asset-b"] == pytest.approx(
        direct_factor_risk.asset_covariance["asset-b"]
    )


def test_gateway_vectorbt_returns_stable_platform_contract() -> None:
    gateway = WealthQuantGateway()
    screen_request = QuantVectorbtScreenRequest(
        close={"asset-a": (10.0, 10.2, 10.1, 10.5, 10.4)},
        entries={"asset-a": (True, False, False, False, False)},
        exits={"asset-a": (False, False, False, True, False)},
    )
    if not gateway.compatibility().optional_dependencies.get("vectorbt", False):
        with pytest.raises(QuantGatewayDependencyError, match="vectorbt"):
            gateway.screen_vectorbt(screen_request)
        with pytest.raises(VectorbtUnavailableError):
            run_vectorbt_screen(
                close=screen_request.close,
                entries=screen_request.entries,
                exits=screen_request.exits,
            )
        return

    screen = gateway.screen_vectorbt(screen_request)
    direct_screen = run_vectorbt_screen(
        close=screen_request.close,
        entries=screen_request.entries,
        exits=screen_request.exits,
    )
    assert screen.metrics == direct_screen.metrics
    assert screen.promotion_eligible is False


def test_gateway_normalizes_optional_dependency_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(**_: object) -> object:
        raise VectorbtUnavailableError("vendor detail")

    monkeypatch.setattr(
        "app.infrastructure.wealth_quant.gateway.run_vectorbt_screen",
        unavailable,
    )

    with pytest.raises(QuantGatewayDependencyError, match="可选|运行时") as captured:
        WealthQuantGateway().screen_vectorbt(
            QuantVectorbtScreenRequest(
                close={"asset-a": (1.0, 1.1)},
                entries={"asset-a": (True, False)},
                exits={"asset-a": (False, True)},
            )
        )
    assert "vendor detail" not in str(captured.value)


def test_gateway_backtest_matches_stable_result_identity() -> None:
    first_day = date(2026, 1, 5)
    second_day = date(2026, 1, 6)
    request = QuantBacktestRequest(
        spec=QuantBacktestSpec(
            backtest_id="wos-m6-golden",
            dataset=QuantSnapshotIdentity(
                snapshot_id="m6_gateway_snapshot_v1",
                asset_key="gateway_market",
                layer="application_dataset",
                contract_version=1,
                contract_hash=_hash("contract"),
                manifest_hash=_hash("manifest"),
            ),
            strategy_name="fixed-order",
            strategy_version="1",
            start_date=first_day,
            end_date=second_day,
            initial_cash=Decimal("100000"),
        ),
        bars=(
            QuantMarketBar("asset-a", first_day, Decimal("10"), Decimal("10"), 100_000),
            QuantMarketBar("asset-a", second_day, Decimal("10"), Decimal("10.2"), 100_000),
        ),
        orders=(
            QuantOrderIntent(
                "order-1",
                "signal-1",
                "asset-a",
                "buy",
                1_000,
                first_day,
                second_day,
            ),
        ),
    )
    gateway = WealthQuantGateway()

    first = gateway.run_backtest(request)
    second = gateway.run_backtest(request)

    assert first == second
    assert first.result_hash.startswith("sha256:")
    assert first.fill_count == 1
    assert first.blocked_count == 0
    assert first.final_positions == {"asset-a": 1_000}


def test_gateway_data_catalog_build_and_bounded_read(tmp_path) -> None:  # type: ignore[no-untyped-def]
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = datetime(2026, 2, 1, tzinfo=UTC)
    partition = PartitionKey({"month": "2026-01"})
    contract = DataContract(
        asset_key=AssetKey("m6_7_prices"),
        layer=DataLayer.SOURCE_REPLICA,
        version=ContractVersion(1),
        schema={
            "format": "arrow",
            "fields": (
                {"name": "instrument_id", "nullable": False, "type": "utf8"},
                {"name": "effective_at", "nullable": False, "type": "timestamp[us,UTC]"},
                {"name": "known_at", "nullable": False, "type": "timestamp[us,UTC]"},
                {"name": "ingested_at", "nullable": False, "type": "timestamp[us,UTC]"},
                {"name": "close", "nullable": False, "type": "float64"},
            ),
        },
        primary_key=("instrument_id", "effective_at", "known_at"),
        partition_dimensions=("month",),
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
    )
    request = SnapshotWriteRequest(
        snapshot_id="m6_7_prices_v1",
        contract=contract,
        scope=DataScope(TimeRange(start, end), partitions=(partition,)),
        partitions=(
            ParquetPartitionWrite(
                partition_key=partition,
                rows=(
                    {
                        "instrument_id": "SYN0001.XSYN",
                        "effective_at": start,
                        "known_at": start,
                        "ingested_at": start,
                        "close": 10.5,
                    },
                ),
                effective_time_range=TimeRange(start, end),
                known_time_range=TimeRange(start, end),
            ),
        ),
        producer=ProducerRef(
            kind=ProducerKind.SOURCE,
            name="m6_7_synthetic",
            version="1",
            config_hash=stable_hash({"m6.7": True}),
        ),
        input_snapshots=(),
        quality=QualitySummary(
            status=QualityStatus.PASS,
            check_count=1,
            failed_count=0,
            warning_count=0,
            details_hash=stable_hash({"rows": 1}),
        ),
        disposition=SnapshotDisposition.CANONICAL,
        as_of=start,
        created_at=start,
    )
    gateway = WealthQuantGateway(runtime_root=tmp_path)

    built = gateway.build_data_snapshot(
        QuantDataBuildRequest(snapshot_write=json.loads(canonical_json(request)))
    )
    contract_dir = tmp_path / "contracts"
    contract_dir.mkdir()
    (contract_dir / "m6_7_prices.json").write_text(
        canonical_json(contract),
        encoding="utf-8",
    )
    catalog = gateway.list_data_snapshots(QuantDataCatalogRequest(limit=10))
    read = gateway.read_data_snapshot(
        QuantDataReadRequest(
            contract=json.loads(canonical_json(contract)),
            snapshot_id=request.snapshot_id,
            partition_keys=({"month": "2026-01"},),
            max_rows=10,
        )
    )
    canonical_read = gateway.read_canonical_data(
        QuantCanonicalDataReadRequest(
            asset_key="m6_7_prices",
            columns=("instrument_id", "effective_at", "close"),
            effective_start=start,
            effective_end=end,
            known_at_lte=end,
            max_rows=10,
        )
    )

    assert built.snapshot.identity.snapshot_id == request.snapshot_id
    assert built.reused_existing_manifest is False
    assert catalog == (built.snapshot,)
    assert built.snapshot.byte_count > 0
    assert built.snapshot.input_snapshot_ids == ()
    assert built.snapshot.partitions[0].partition_key == {"month": "2026-01"}
    assert built.snapshot.partitions[0].effective_start == start
    assert built.snapshot.partitions[0].input_snapshot_ids == ()
    assert read.returned_row_count == 1
    assert read.rows[0]["close"] == 10.5
    assert canonical_read.snapshot.identity.snapshot_id == request.snapshot_id
    assert canonical_read.returned_row_count == 1
    assert canonical_read.rows[0]["instrument_id"] == "SYN0001.XSYN"


class _FakeQlibExecutor:
    def execute(self, records, request):  # type: ignore[no-untyped-def]
        return QlibExecutionOutput(
            predictions=({"identity": {"instrument_id": "SYN"}, "prediction": 0.2},),
            model_state={
                "format": "wealth-quant.linear-model-state/v1",
                "model_kind": request.model,
            },
            recorder={"status": "succeeded", "qlib_version": "test"},
        )


def test_gateway_experiment_qlib_and_artifact_contracts(tmp_path) -> None:  # type: ignore[no-untyped-def]
    created_at = datetime(2026, 1, 1, tzinfo=UTC)
    gateway = WealthQuantGateway(runtime_root=tmp_path, qlib_executor=_FakeQlibExecutor())
    experiment = gateway.define_experiment(
        QuantExperimentDefinitionRequest(
            experiment_id="m6_7_qlib",
            name="M6.7 Qlib",
            objective="验证平台边界",
            tags=("synthetic",),
            created_at=created_at,
        )
    )
    reference = SnapshotRef(
        snapshot_id="m6_7_l4_v1",
        asset_key=AssetKey("m6_7_l4"),
        layer=DataLayer.APPLICATION_DATASET,
        contract_version=ContractVersion(1),
        contract_hash=stable_hash({"contract": "m6.7"}),
        manifest_hash=stable_hash({"snapshot": "m6.7"}),
    )
    result = gateway.run_qlib_workflow(
        QuantQlibWorkflowRequest(
            dataset={
                "reference": json.loads(canonical_json(reference)),
                "rows": (
                    {
                        "instrument_id": "SYN",
                        "feature": 1.0,
                        "target": 0.2,
                        "split": "test",
                    },
                ),
            },
            workflow={
                "experiment_name": experiment.experiment_id,
                "model": "linear_ridge",
                "feature_fields": ("feature",),
                "label_field": "target",
                "split_field": "split",
                "identity_fields": ("instrument_id",),
                "model_parameters": {"alpha": 0.1},
                "purge_sessions": 1,
                "label_horizon_sessions": 1,
            },
            created_at=created_at,
        )
    )
    manifest = gateway.inspect_artifact(result.artifact)
    artifact = gateway.read_artifact_json(result.artifact)

    assert result.promotion_eligible is False
    assert result.prediction_count == 1
    assert manifest.reference == result.artifact
    assert isinstance(artifact.value, dict)
