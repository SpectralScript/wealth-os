"""WealthQuant 公共 Python API 的唯一 WealthOS adapter。"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from types import MappingProxyType
from typing import Any, TypeVar

from app.application.quant_gateway import (
    FactorPublicationKind,
    QuantArtifactManifestResult,
    QuantArtifactReadResult,
    QuantArtifactReference,
    QuantBacktestRequest,
    QuantBacktestResult,
    QuantCanonicalDataReadRequest,
    QuantCanonicalDataReadResult,
    QuantCompatibilityReport,
    QuantCovarianceRequest,
    QuantCovarianceResult,
    QuantDataBuildRequest,
    QuantDataBuildResult,
    QuantDataCatalogRequest,
    QuantDataPreparationRequest,
    QuantDataReadRequest,
    QuantDataReadResult,
    QuantDatasetInspectionRequest,
    QuantDatasetRequest,
    QuantDataSnapshotSummary,
    QuantExperimentDefinitionRequest,
    QuantExperimentDefinitionResult,
    QuantFactorCatalog,
    QuantFactorDetail,
    QuantFactorEvaluationRequest,
    QuantFactorRiskRequest,
    QuantFactorRiskResult,
    QuantFactorValuesRequest,
    QuantFixedDataInspection,
    QuantFixedDataQuery,
    QuantFixedDataResult,
    QuantFixedDataVersion,
    QuantForwardRiskRequest,
    QuantForwardRiskResult,
    QuantGateway,
    QuantGatewayArtifactError,
    QuantGatewayDependencyError,
    QuantGatewayError,
    QuantGatewayIncompatibleError,
    QuantGatewayInputError,
    QuantInputDefinition,
    QuantInputDefinitions,
    QuantModelRegistrationResult,
    QuantModelTrainingRequest,
    QuantModelTrainingResult,
    QuantModelTransitionRequest,
    QuantOptimizationRequest,
    QuantOptimizationResult,
    QuantPITSignalBacktestRequest,
    QuantPITSignalBacktestResult,
    QuantPortfolioPerformanceRequest,
    QuantPortfolioValuationRequest,
    QuantPortfolioValuationResult,
    QuantQlibWorkflowRequest,
    QuantQlibWorkflowResult,
    QuantResearchRunResult,
    QuantRiskRequest,
    QuantRiskResult,
    QuantSourceCapability,
    QuantSourceDataCapability,
    QuantSourceField,
    QuantSourceProbeRequest,
    QuantSourceProbeResult,
    QuantTailRiskRequest,
    QuantTailRiskResult,
    QuantVectorbtScreenRequest,
    QuantVectorbtScreenResult,
)
from app.domain.adjustment_proposals import (
    AdjustmentAlternative,
    AdjustmentConstraint,
    AdjustmentInput,
    AdjustmentNative,
    AdjustmentResult,
    Scenario,
)
from app.domain.execution_identity import content_hash
from app.domain.fixed_backtest import ARTIFACT_KIND as BACKTEST_ARTIFACT_KIND
from app.domain.fixed_backtest import (
    FixedBacktestCreate,
    FixedBacktestInput,
    FixedBacktestOverview,
    RealMarketSnapshot,
    RealMarketSource,
)
from app.domain.model_baseline import ModelBaselineInput
from app.domain.model_experiments import ModelExperimentPlan, ModelExperimentReceipt
from app.domain.model_validation import ModelDevelopmentValidation, ModelValidationInput
from app.domain.portfolio_admission import AdmissionResult, AdmissionSource, AdmissionStudyRequest
from app.domain.portfolio_risk import CASH_ASSET
from app.domain.strategy_applications import (
    PortfolioInput,
    StrategyPolicySnapshot,
    StrategyPortfolioSnapshot,
)
from app.domain.strategy_certification import (
    CertificationPlan,
    CertificationReport,
    CertificationSubmission,
)
from app.domain.strategy_comparison import StrategyRelativeReturns
from app.domain.strategy_runs import ARTIFACT_KIND, StrategyRunInput
from app.domain.trading_edge import (
    EarningsValuationRead,
    EarningsValuationScenario,
    ExpectancyRead,
    ExpectancyScenario,
    FundamentalRepricingRead,
    FundamentalRepricingScenario,
    ResidualReturnRead,
    ResidualReturnScenario,
)
from app.infrastructure.wealth_quant.source import verify_source_runtime

T = TypeVar("T")


class WealthQuantGateway(QuantGateway):
    """仅准入已验证操作；未迁移的旧端口在导入库领域代码前拒绝。"""

    def __init__(
        self,
        *,
        runtime_root: str | Path = ".wealth-quant",
        qlib_provider_uri: str | None = None,
        qlib_region: str = "cn",
        qlib_executor: object | None = None,
        environment_root: Path | None = None,
        expected_environment_id: str | None = None,
    ) -> None:
        self._runtime_root = Path(runtime_root).expanduser().resolve()
        self._source_root = environment_root
        self._expected_environment_id = expected_environment_id
        self._loaded_environment_id: str | None = None
        self._loaded_source: AdmissionSource | None = None

    def _require_risk_operation(self) -> bool:
        try:
            if version("wealth-quant") != "0.2.0":
                raise QuantGatewayIncompatibleError("该进程不属于已准入的 WealthQuant 源码环境。")
            current = verify_source_runtime(self._source_root, self._expected_environment_id)
            identity = current["execution_environment_id"]
            if self._loaded_environment_id is not None and self._loaded_environment_id != identity:
                raise ValueError("量化模块加载后源码已经变化，请重启进程。")
            self._loaded_environment_id = identity
            self._loaded_source = AdmissionSource(
                git_commit=current["git_commit"],
                source_tree_sha256=current["source_tree_sha256"],
                execution_environment_id=identity,
            )
        except (PackageNotFoundError, ImportError) as error:
            raise QuantGatewayDependencyError(
                "WealthQuant 源码依赖不可用，请同步开发环境。"
            ) from error
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise QuantGatewayIncompatibleError(
                "量化源码身份无效或已漂移，请核验环境后重新提交。"
            ) from error
        return True

    def compatibility(self) -> QuantCompatibilityReport:
        self._require_risk_operation()
        return QuantCompatibilityReport(
            package_version="0.2.0",
            public_api_version="wealth-os.quant-consumption/v2",
            capabilities=(
                "risk.calculate",
                "research.strategy_certification",
                "risk.portfolio_admission",
                "risk.covariance",
                "risk.close_covariance",
                "artifact.risk",
                "data.sources.catalog",
                "data.fixed.browse",
                "data.prepare",
                "data.inputs.definitions",
                "data.fixed.inspect",
                "data.dataset.fixed",
                "data.dataset.readiness",
                "factor.catalog",
                "factor.evaluate",
                "factor.values",
                "portfolio.adjust",
                "portfolio.value",
                "portfolio.performance",
            ),
            schema_versions=MappingProxyType({"fact_ownership": "wealth-quant.fact-ownership/v2"}),
            optional_dependencies=MappingProxyType({}),
            compatible=True,
            missing_capabilities=(),
            broker_write_capability=False,
            automatic_model_adoption=False,
        )

    def require_compatible(self) -> QuantCompatibilityReport:
        return self.compatibility()

    def certification_windows(self, plan: CertificationPlan) -> dict[str, tuple[date, ...]]:
        from app.infrastructure.wealth_quant.strategy_certification import windows

        self._require_risk_operation()
        try:
            return windows(plan)
        except ImportError as exc:
            raise QuantGatewayDependencyError("认证窗口需要对应的 WealthQuant 公共接口。") from exc
        except (ValueError, ArithmeticError) as exc:
            raise QuantGatewayInputError(str(exc)) from exc

    def evaluate_certification(
        self, plan: CertificationPlan, packet: CertificationSubmission
    ) -> tuple[CertificationReport, str]:
        from app.infrastructure.wealth_quant.strategy_certification import evaluate

        self._require_risk_operation()
        assert self._loaded_environment_id is not None
        try:
            return evaluate(plan, packet), self._loaded_environment_id
        except ImportError as exc:
            raise QuantGatewayDependencyError(
                "交易优势认证需要对应的 WealthQuant 公共接口。"
            ) from exc
        except (ValueError, ArithmeticError) as exc:
            raise QuantGatewayInputError(str(exc)) from exc

    def assess_portfolio_admission(
        self, request: AdmissionStudyRequest
    ) -> tuple[AdmissionResult, AdmissionSource]:
        from app.infrastructure.wealth_quant.portfolio_admission import assess

        self._require_risk_operation()
        assert self._loaded_source is not None
        try:
            return assess(request), self._loaded_source
        except ImportError as error:
            raise QuantGatewayDependencyError(
                "组合风控模拟需要对应的 WealthQuant 公共接口。"
            ) from error
        except (ValueError, ArithmeticError) as error:
            raise QuantGatewayInputError(str(error)) from error

    def simulate_trade_expectancy(self, scenario: ExpectancyScenario) -> ExpectancyRead:
        from app.infrastructure.wealth_quant.trading_edge import simulate_expectancy

        try:
            return simulate_expectancy(scenario)
        except ImportError as error:
            raise QuantGatewayDependencyError(
                "交易优势演示需要对应的 WealthQuant 公共接口。"
            ) from error
        except (ValueError, ArithmeticError) as error:
            raise QuantGatewayInputError(str(error)) from error

    def compare_fixed_backtest_returns(
        self, baseline: Mapping[str, object], variant: Mapping[str, object]
    ) -> StrategyRelativeReturns:
        from app.infrastructure.wealth_quant.fixed_backtest import compare_returns

        return compare_returns(baseline, variant)

    def simulate_earnings_valuation(
        self, scenario: EarningsValuationScenario
    ) -> EarningsValuationRead:
        from app.infrastructure.wealth_quant.trading_edge import simulate_earnings_valuation

        try:
            return simulate_earnings_valuation(scenario)
        except ImportError as error:
            raise QuantGatewayDependencyError(
                "收益分解演示需要对应的 WealthQuant 公共接口。"
            ) from error
        except (ValueError, ArithmeticError) as error:
            raise QuantGatewayInputError(str(error)) from error

    def simulate_residual_return(self, scenario: ResidualReturnScenario) -> ResidualReturnRead:
        from app.infrastructure.wealth_quant.trading_edge import simulate_residual_return

        try:
            return simulate_residual_return(scenario)
        except (ValueError, ArithmeticError) as error:
            raise QuantGatewayInputError(str(error)) from error

    def simulate_fundamental_repricing(
        self, scenario: FundamentalRepricingScenario
    ) -> FundamentalRepricingRead:
        from app.infrastructure.wealth_quant.trading_edge import simulate_fundamental_repricing

        try:
            return simulate_fundamental_repricing(scenario)
        except ImportError as error:
            raise QuantGatewayDependencyError(
                "产业重估演示需要对应的 WealthQuant 公共接口。"
            ) from error
        except (ValueError, ArithmeticError) as error:
            raise QuantGatewayInputError(str(error)) from error

    def evaluate_portfolio_performance(
        self, request: QuantPortfolioPerformanceRequest
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.portfolio_performance import evaluate

        self._require_risk_operation()
        if request.source_identity != self._loaded_environment_id:
            raise QuantGatewayIncompatibleError("基准版本的计算环境已变化，请重试。")
        try:
            result = evaluate(request)
        except ImportError as error:
            raise QuantGatewayDependencyError("组合绩效公共契约不可用，请同步源码。") from error
        except (ValueError, TypeError, ArithmeticError) as error:
            raise QuantGatewayInputError(str(error)) from error
        self._require_risk_operation()
        return result

    def value_portfolio(
        self, request: QuantPortfolioValuationRequest
    ) -> QuantPortfolioValuationResult:
        self._require_risk_operation()
        if request.source_identity != self._loaded_environment_id:
            raise QuantGatewayIncompatibleError("冻结价格来源与当前源码环境不一致。")
        try:
            from wealth_quant.portfolio import (
                PortfolioState,
                PortfolioValuationSnapshot,
                build_portfolio_valuation,
            )

            state = PortfolioState.from_fixed_inputs(
                portfolio_id=request.account_id,
                as_of=request.valued_at,
                price_data_version_id=request.price_version_id,
                positions=request.positions,
                cash=request.cash,
                prices=request.prices,
                attributes={"business_input_hash": request.business_input_hash},
            )
            snapshot = build_portfolio_valuation(state, base_currency=request.base_currency)
            state_json, valuation_json = state.to_dict(), snapshot.to_dict()
            PortfolioState.from_dict(state_json)
            PortfolioValuationSnapshot.from_dict(valuation_json)
        except ImportError as error:
            raise QuantGatewayDependencyError("组合估值公共契约不可用，请同步源码。") from error
        except (ValueError, TypeError, ArithmeticError) as error:
            raise QuantGatewayInputError("固定账本与价格不满足 WealthQuant 估值契约。") from error
        self._require_risk_operation()
        return QuantPortfolioValuationResult(state_json, valuation_json)

    def _factor_metadata(self, read: Callable[[str], T]) -> T:
        self._require_risk_operation()
        try:
            result = read(str(self._loaded_environment_id))
            self._require_risk_operation()
        except QuantGatewayError:
            raise
        except ImportError as error:
            raise QuantGatewayDependencyError("因子目录的 WealthQuant 依赖不可用。") from error
        except Exception as error:
            raise QuantGatewayIncompatibleError(
                "因子目录暂时无法读取，请检查量化源码环境。"
            ) from error
        return result

    def run_strategy(
        self,
        entry: object,
        inputs: StrategyRunInput,
        *,
        scratch: Path,
        source_store: Path | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.strategy_execution import run

        self._require_risk_operation()
        result = run(
            self._runtime_root,
            entry,
            inputs,
            str(self._loaded_environment_id),
            scratch=scratch,
            source_store=source_store,
        )
        self._require_risk_operation()
        return result

    def save_strategy_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.strategy_execution import verify_result

        self._require_risk_operation()
        verify_result(payload)
        return self._save_result(
            payload,
            store_root=store_root,
            kind=ARTIFACT_KIND,
            created_at=created_at,
            metadata=metadata,
        )

    def read_strategy_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.strategy_execution import verify_result

        value = self._read_result(reference, store_root=store_root, kind=ARTIFACT_KIND)
        verify_result(value)
        return value

    def prepare_fixed_backtest(
        self,
        native: Mapping[str, object],
        setup: FixedBacktestCreate,
        *,
        source_run_id: str,
        artifact_hash: str,
        strategy_name: str,
        strategy_version: str,
        market: RealMarketSnapshot | None = None,
    ) -> str:
        from app.infrastructure.wealth_quant.fixed_backtest import prepare

        self._require_risk_operation()
        request = prepare(
            native,
            setup,
            source_run_id=source_run_id,
            artifact_hash=artifact_hash,
            strategy_name=strategy_name,
            strategy_version=strategy_version,
            market=market,
        )
        self._require_risk_operation()
        return str(request.request_hash)

    def run_fixed_backtest(
        self, inputs: FixedBacktestInput, *, source_store: Path, scratch: Path
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.fixed_backtest import prepare, run

        native = self.read_strategy_result(inputs.source_reference, store_root=source_store)
        if (
            inputs.source_identity != self._loaded_environment_id
            or native.get("run_id") != inputs.technical_run_id
        ):
            raise QuantGatewayArtifactError("策略来源与冻结回测身份不同。")
        request = prepare(
            native,
            inputs.setup,
            source_run_id=str(inputs.source_run_id),
            artifact_hash=inputs.source_reference["artifact_hash"],
            strategy_name=inputs.strategy_name,
            strategy_version=inputs.strategy_version,
            market=inputs.market,
        )
        if str(request.request_hash) != inputs.request_hash:
            raise QuantGatewayArtifactError("重建的公开回测请求摘要与冻结输入不同。")
        result = run(request, scratch=scratch)
        self._require_risk_operation()
        return result

    def save_fixed_backtest(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.fixed_backtest import verify_result

        self._require_risk_operation()
        verify_result(payload)
        return self._save_result(
            payload,
            store_root=store_root,
            kind=BACKTEST_ARTIFACT_KIND,
            created_at=created_at,
            metadata=metadata,
        )

    def describe_fixed_backtest(self, payload: Mapping[str, object]) -> FixedBacktestOverview:
        from app.infrastructure.wealth_quant.fixed_backtest import describe_overview

        self._require_risk_operation()
        overview = describe_overview(payload)
        self._require_risk_operation()
        return overview

    def read_fixed_backtest(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.fixed_backtest import verify_result

        value = self._read_result(reference, store_root=store_root, kind=BACKTEST_ARTIFACT_KIND)
        verify_result(value)
        return value

    def prepare_strategy_context(
        self, random_seed: int, logical_time: datetime, portfolio: PortfolioInput | None
    ) -> tuple[StrategyPolicySnapshot, StrategyPortfolioSnapshot | None]:
        self._require_risk_operation()
        from wealth_quant.strategy import Policy, PortfolioView

        view_snapshot = None
        try:
            policy = StrategyPolicySnapshot.model_validate(
                asdict(Policy(profile="research", random_seed=random_seed))
            )
            if portfolio is not None:
                view = PortfolioView(
                    as_of=portfolio.as_of,
                    positions={key: Decimal(value) for key, value in portfolio.positions.items()},
                    cash={key: Decimal(value) for key, value in portfolio.cash.items()},
                    exposures=portfolio.exposures,
                )
                if view.as_of > logical_time:
                    raise QuantGatewayInputError("组合快照时点不能晚于策略逻辑时间。")
                view_snapshot = StrategyPortfolioSnapshot(
                    as_of=view.as_of,
                    positions={key: format(value, "f") for key, value in view.positions.items()},
                    cash={key: format(value, "f") for key, value in view.cash.items()},
                    exposures=dict(view.exposures),
                    view_hash=str(view.view_hash),
                )
        except (TypeError, ValueError) as error:
            raise QuantGatewayInputError("种子或组合快照未满足 WealthQuant 公共契约。") from error
        return policy, view_snapshot

    def bind_strategy_entry(
        self,
        entry: object,
        *,
        name: str,
        version: str,
        parameters: Mapping[str, object],
        package_hash: str,
    ) -> tuple[str, Mapping[str, object]]:
        self._require_risk_operation()
        from wealth_quant.strategy.identity import StrategyIdentity

        identity = str(self._loaded_environment_id)
        try:
            reference = StrategyIdentity.from_strategy(
                entry,
                name=name,
                version=version,
                configuration=dict(parameters),
                dependencies={"host_package": package_hash, "host_environment": identity},
            ).to_ref()
            value = json.loads(json.dumps(reference.to_canonical_value(), default=str))
        except (TypeError, ValueError) as error:
            raise QuantGatewayInputError("策略入口未满足 WealthQuant 公共身份契约。") from error
        self._require_risk_operation()
        return identity, value

    def list_factors(self) -> QuantFactorCatalog:
        from app.infrastructure.wealth_quant.factor_catalog import list_definitions

        return self._factor_metadata(list_definitions)

    def describe_factor(
        self, name: str, *, window: str | None = None, value_transform: str | None = None
    ) -> QuantFactorDetail | None:
        from app.infrastructure.wealth_quant.factor_catalog import describe_definition

        return self._factor_metadata(
            lambda identity: describe_definition(
                identity, name, window=window, value_transform=value_transform
            )
        )

    def _call_fixed_data(
        self,
        operation: Callable[[Any, str], Any],
        *,
        workspace_key: str = "",
        bounded_namespace: bool = False,
        expanded: bool = False,
    ) -> Any:
        return self._call_fixed_workspace(
            lambda opened, identity: operation(opened.data, identity),
            workspace_key=workspace_key,
            bounded_namespace=bounded_namespace,
            expanded=expanded,
        )

    def _call_fixed_workspace(
        self,
        operation: Callable[[Any, str], Any],
        *,
        workspace_key: str,
        bounded_namespace: bool = False,
        expanded: bool = False,
    ) -> Any:
        from app.infrastructure.wealth_quant.data_preparation import workspace_root
        from app.infrastructure.wealth_quant.fixed_data import workspace

        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("固定版本读取不支持旧版 WealthQuant 环境。")
        try:
            selected = workspace_root(self._runtime_root, workspace_key)
            if workspace_key or bounded_namespace:
                from app.infrastructure.wealth_quant.data_preparation import preflight

                preflight(selected, expanded=expanded)
            with workspace(selected) as opened:
                result = operation(opened, str(self._loaded_environment_id))
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except (ImportError, ModuleNotFoundError) as error:
            raise QuantGatewayDependencyError("固定数据读取依赖不可用。") from error
        except Exception as error:
            from wealth_quant.data.arrow_stream import ArrowPartitionError
            from wealth_quant.data.storage import DataStorageError

            if isinstance(error, (DataStorageError, ArrowPartitionError, OSError)):
                raise QuantGatewayArtifactError(
                    "固定版本或其上游、分区缺失或损坏，请恢复受管数据。"
                ) from error
            if isinstance(error, (ValueError, TypeError, KeyError)):
                raise QuantGatewayInputError(
                    "查询不满足版本契约或浏览预算，请检查修订视图、时点和范围。"
                ) from error
            raise QuantGatewayError("固定数据读取失败。") from error

    def catalog_data_versions(self, data_name: str) -> tuple[str, ...]:
        def read(data: Any, _identity: str) -> tuple[str, ...]:
            versions = data.catalog_versions(data_name=data_name)
            if len(versions) > 256:
                raise QuantGatewayInputError("受管目录超过轻量版本发现预算。")
            return tuple(str(v.version_id) for v in versions)

        return self._call_fixed_data(read)  # type: ignore[no-any-return]

    def freeze_backtest_market(
        self, source: RealMarketSource, *, workspace_key: str = ""
    ) -> RealMarketSnapshot:
        from app.infrastructure.wealth_quant.backtest_market import read_market

        return self._call_fixed_workspace(  # type: ignore[no-any-return]
            lambda opened, _identity: read_market(opened, source), workspace_key=workspace_key
        )

    def describe_input_definitions(self) -> QuantInputDefinitions:
        from app.infrastructure.wealth_quant.input_configuration import definitions

        self._require_risk_operation()
        try:
            result = definitions(str(self._loaded_environment_id))
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except (ImportError, ModuleNotFoundError) as error:
            raise QuantGatewayDependencyError("研究输入定义依赖尚未就绪。") from error
        except Exception as error:
            raise QuantGatewayIncompatibleError("研究输入定义未满足当前公共契约。") from error

    def describe_data_version(
        self, version_id: str, *, workspace_key: str = "", expanded: bool = False
    ) -> QuantFixedDataVersion:
        from app.infrastructure.wealth_quant.fixed_data import describe

        return self._call_fixed_data(  # type: ignore[no-any-return]
            lambda data, identity: describe(data, version_id, identity),
            workspace_key=workspace_key,
            expanded=expanded,
        )

    def query_data_version(self, request: QuantFixedDataQuery) -> QuantFixedDataResult:
        from app.infrastructure.wealth_quant.fixed_data import query

        return self._call_fixed_data(  # type: ignore[no-any-return]
            lambda data, identity: query(data, request, identity),
            workspace_key=request.workspace_key,
            expanded=request.expanded,
        )

    def inspect_data_version(
        self, version_id: str, *, workspace_key: str = ""
    ) -> QuantFixedDataInspection:
        from app.infrastructure.wealth_quant.fixed_data import inspect

        return self._call_fixed_data(  # type: ignore[no-any-return]
            lambda data, identity: inspect(data, version_id, identity),
            workspace_key=workspace_key,
            bounded_namespace=True,
        )

    def prepare_data(self, request: QuantDataPreparationRequest) -> Mapping[str, object]:
        import json

        from app.domain.data_preparation import DataPreparationSubmission
        from app.infrastructure.wealth_quant.data_preparation import prepare

        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("数据准备不支持旧版 WealthQuant 环境。")
        try:
            DataPreparationSubmission(
                request.input_json, "sha256:" + "0" * 64, "gateway-validation"
            )
        except (ValueError, TypeError, KeyError) as error:
            raise QuantGatewayInputError("数据准备输入未满足冻结契约。") from error
        try:
            result = prepare(
                self._runtime_root, json.loads(request.input_json), str(self._loaded_environment_id)
            )
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except (ValueError, TypeError, KeyError, LookupError) as error:
            raise QuantGatewayArtifactError(
                "受管归档、冻结计划或公共准备结果未通过契约校验。"
            ) from error
        except Exception as error:
            raise QuantGatewayArtifactError(
                "公共准备未完成，请检查受管归档和数据完整性。"
            ) from error

    def create_dataset(self, request: QuantDatasetRequest) -> Mapping[str, object]:
        import json

        from app.infrastructure.wealth_quant.dataset_execution import create

        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("固定 Dataset 只在源码开发环境准入。")
        try:
            result = create(
                self._runtime_root, json.loads(request.input_json), str(self._loaded_environment_id)
            )
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except Exception as error:
            raise QuantGatewayArtifactError(
                "公共固定 Dataset 创建失败，请核对精确依赖和受管归档。"
            ) from error

    def read_dataset(
        self,
        dataset_id: str,
        *,
        workspace_key: str,
        include_rows: bool = True,
        expanded: bool = False,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.dataset_execution import read

        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("固定 Dataset 回读只在源码开发环境准入。")
        try:
            result = read(
                self._runtime_root,
                dataset_id,
                workspace_key,
                str(self._loaded_environment_id),
                include_rows=include_rows,
                expanded=expanded,
            )
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except Exception as error:
            raise QuantGatewayArtifactError(
                "固定 Dataset 回读失败；不会重新采集、计算或替换版本。"
            ) from error

    def run_model_validation(
        self, inputs: ModelValidationInput, *, source_store: Path, scratch: Path
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.model_validation import run

        self._require_risk_operation()
        result = run(
            self._runtime_root,
            inputs,
            str(self._loaded_environment_id),
            source_store=source_store,
            scratch=scratch,
        )
        self._require_risk_operation()
        return result

    def save_model_validation(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        ModelDevelopmentValidation.model_validate(payload)
        return self._save_result(
            payload,
            store_root=store_root,
            kind="diagnostics",
            created_at=created_at,
            metadata=metadata,
        )

    def read_model_validation(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        value = self._read_result(reference, store_root=store_root, kind="diagnostics")
        ModelDevelopmentValidation.model_validate(value)
        return value

    def run_model_baseline(
        self, inputs: ModelBaselineInput, *, scratch: Path
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.model_baseline import run

        self._require_risk_operation()
        result = run(self._runtime_root, inputs, str(self._loaded_environment_id), scratch=scratch)
        self._require_risk_operation()
        return result

    def save_model_baseline(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        from wealth_quant.errors import WealthQuantError

        from app.infrastructure.wealth_quant.model_baseline import save

        self._require_risk_operation()
        try:
            return save(store_root, payload, created_at=created_at, metadata=metadata)
        except (WealthQuantError, OSError, KeyError, TypeError, ValueError) as error:
            raise QuantGatewayArtifactError("模型基线制品保存失败。") from error

    def read_model_baseline(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        from wealth_quant.errors import WealthQuantError

        from app.infrastructure.wealth_quant.model_baseline import read

        self._require_risk_operation()
        try:
            return read(store_root, reference)
        except (WealthQuantError, OSError, KeyError, TypeError, ValueError) as error:
            raise QuantGatewayArtifactError("模型基线制品读回失败。") from error

    def describe_model_experiment(
        self, plan: ModelExperimentPlan, *, workspace_key: str
    ) -> ModelExperimentReceipt:
        from app.infrastructure.wealth_quant.model_experiment import describe

        self._require_risk_operation()
        try:
            receipt = describe(
                self._runtime_root,
                plan,
                workspace_key=workspace_key,
                source_identity=str(self._loaded_environment_id),
            )
        except QuantGatewayError:
            raise
        except ImportError as error:
            raise QuantGatewayDependencyError("内置模型或时间切分公共契约不可用。") from error
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            raise QuantGatewayArtifactError(
                "训练输入的固定 Dataset 或证据无法完整回读。"
            ) from error
        self._require_risk_operation()
        return receipt

    def describe_prepared_dataset(
        self, dataset_id: str, *, workspace_key: str
    ) -> tuple[QuantInputDefinition, ...]:
        from app.infrastructure.wealth_quant.dataset_execution import describe_prepared

        return self._call_fixed_workspace(  # type: ignore[no-any-return]
            lambda opened, _identity: describe_prepared(opened.datasets.load(dataset_id)),
            workspace_key=workspace_key,
            expanded=True,
        )

    def preview_factor(
        self,
        name: str,
        *,
        workspace_key: str,
        allowed_versions: tuple[str, ...],
        bounds: tuple[date, date] | None,
        authorized_symbols: tuple[str, ...],
        expanded: bool = False,
        closed_through: date | None = None,
        object_type: str | None = None,
        defer_market: bool = False,
        quick_market: bool = False,
        horizon: int | None = None,
    ) -> Mapping[str, object]:
        from wealth_quant.workspace import FactorParameterSelectionError

        from app.infrastructure.wealth_quant.factor_publications import preview

        self._require_risk_operation()
        try:
            return preview(
                self._runtime_root,
                name,
                workspace_key=workspace_key,
                allowed_versions=allowed_versions,
                bounds=bounds,
                authorized_symbols=authorized_symbols,
                execution_identity=self._loaded_environment_id,
                expanded=expanded,
                closed_through=closed_through,
                object_type=object_type,
                defer_market=defer_market,
                quick_market=quick_market,
                horizon=horizon,
            )
        except FactorParameterSelectionError as error:
            raise QuantGatewayInputError(str(error)) from error
        except (OSError, ValueError, RuntimeError, LookupError) as error:
            raise QuantGatewayArtifactError("因子自动预览未完成，请检查标准数据。") from error

    def model_publications(
        self,
        *,
        workspace_key: str,
        allowed_versions: tuple[str, ...],
        through: date,
        authorization: str,
        task: str | None = None,
        horizon: int | None = None,
        variant: str | None = None,
        publication_id: str | None = None,
        include_result: bool = False,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        from app.infrastructure.wealth_quant.prediction_research import publications

        self._require_risk_operation()
        return publications(
            self._runtime_root,
            workspace_key=workspace_key,
            allowed_versions=allowed_versions,
            through=through,
            authorization=authorization,
            task=task,
            horizon=horizon,
            variant=variant,
            publication_id=publication_id,
            include_result=include_result,
            limit=limit,
        )

    def factor_input_readiness(
        self,
        sources: tuple[tuple[str, tuple[str, ...]], ...],
    ) -> dict[str, list[str]]:
        from app.infrastructure.wealth_quant.factor_publications import input_readiness

        self._require_risk_operation()
        try:
            return input_readiness(self._runtime_root, sources, self._loaded_environment_id)
        except (OSError, ValueError, RuntimeError, LookupError) as error:
            raise QuantGatewayArtifactError("授权标准输入目录暂不可读。") from error

    def factor_publications(
        self,
        kind: FactorPublicationKind,
        *,
        workspace_key: str,
        allowed_versions: tuple[str, ...],
        bounds: tuple[date, date] | None,
        authorized_symbols: tuple[str, ...],
        subject: str | None = None,
        identifier: str | None = None,
    ) -> Sequence[Mapping[str, object]]:
        from app.infrastructure.wealth_quant.factor_publications import read

        self._require_risk_operation()
        try:
            return read(
                self._runtime_root,
                kind,
                workspace_key=workspace_key,
                allowed_versions=allowed_versions,
                bounds=bounds,
                authorized_symbols=authorized_symbols,
                subject=subject,
                identifier=identifier,
            )
        except (OSError, ValueError, RuntimeError) as error:
            raise QuantGatewayArtifactError("因子研究报告读取失败，请核对发布制品。") from error

    def read_factor_values(self, request: QuantFactorValuesRequest) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.factor_values import read

        self._require_risk_operation()
        try:
            result = read(self._runtime_root, request, str(self._loaded_environment_id))
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except Exception as error:
            raise QuantGatewayArtifactError(
                "无法校验固定因子值及覆盖，请恢复受管 Dataset。"
            ) from error

    def evaluate_factor(self, request: QuantFactorEvaluationRequest) -> Mapping[str, object]:
        from app.domain.factor_execution import refreeze_factor_input
        from app.infrastructure.wealth_quant.factor_execution import evaluate

        self._require_risk_operation()
        values = json.loads(request.input_json)
        if refreeze_factor_input(values) != request.input_json:
            raise QuantGatewayInputError("因子评估输入与冻结契约不同。")
        try:
            result = evaluate(self._runtime_root, values, str(self._loaded_environment_id))
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except Exception as error:
            raise QuantGatewayArtifactError("固定 Dataset 或公共评估结果无法核验。") from error

    def inspect_dataset(self, request: QuantDatasetInspectionRequest) -> Mapping[str, object]:
        return self._inspect_dataset(request)

    def require_dataset_ready(self, request: QuantDatasetInspectionRequest) -> Mapping[str, object]:
        return self._inspect_dataset(request, require_ready=True)

    def _inspect_dataset(
        self, request: QuantDatasetInspectionRequest, *, require_ready: bool = False
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.dataset_inspection import inspect

        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("Dataset 就绪检查只在源码开发环境准入。")
        try:
            result = inspect(
                self._runtime_root,
                request,
                str(self._loaded_environment_id),
                require_ready=require_ready,
            )
            self._require_risk_operation()
            return result
        except QuantGatewayError:
            raise
        except Exception as error:
            raise QuantGatewayArtifactError(
                "固定 Dataset 检查失败，请恢复受管组成项；不会替换来源或重新计算。"
            ) from error

    def describe_sources(self) -> tuple[QuantSourceCapability, ...]:
        """只映射库公开目录；不装配 Workspace、不解析凭证、不探测网络。"""
        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("来源能力目录不支持旧版 WealthQuant 环境。")
        try:
            from wealth_quant.data.processing.catalog import STANDARD_SPECS
            from wealth_quant.providers import optional_dependency_status
            from wealth_quant.providers.akshare.provider import SUPPORTED_ENDPOINTS
            from wealth_quant.providers.tushare import TushareConfig

            provider = TushareConfig().create_provider()
            resources = provider.capabilities.resources
            if len(resources) > 256 or len(provider.native_endpoints) > 256:
                raise QuantGatewayIncompatibleError("来源目录超过当前有界消费范围。")
            data_types = []
            for resource in resources:
                spec = STANDARD_SPECS[resource.data_name]
                if spec.spec_hash != resource.spec_hash or len(spec.schema) > 256:
                    raise QuantGatewayIncompatibleError("来源能力与公开标准 schema 不一致。")
                data_types.append(
                    QuantSourceDataCapability(
                        name=resource.data_name,
                        schema_hash=str(spec.spec_hash),
                        history_mode=str(resource.history_mode),
                        fields=tuple(
                            QuantSourceField(
                                name=item.name,
                                type=str(item.type),
                                nullable=item.nullable,
                                unit=(item.metadata or {}).get(b"unit", b"").decode() or None,
                            )
                            for item in spec.schema
                        ),
                    )
                )
            installed = {
                item.name: item.installed
                for item in optional_dependency_status(("tushare", "akshare"))
            }
            self._require_risk_operation()
            assert self._loaded_environment_id is not None
            result = []
            for code in ("tushare", "akshare"):
                try:
                    dependency_version = version(code) if installed[code] else None
                except PackageNotFoundError:
                    dependency_version = None
                result.append(
                    QuantSourceCapability(
                        connector_code=code,
                        dependency_installed=installed[code],
                        dependency_version=dependency_version,
                        data_types=tuple(data_types) if code == "tushare" else (),
                        native_methods=provider.native_endpoints
                        if code == "tushare"
                        else tuple(sorted(SUPPORTED_ENDPOINTS)),
                        source_identity=self._loaded_environment_id,
                    )
                )
            return tuple(result)
        except QuantGatewayError:
            raise
        except ImportError as error:
            raise QuantGatewayDependencyError(
                "来源目录的公共依赖不可用，请同步源码开发环境。"
            ) from error
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            raise QuantGatewayIncompatibleError(
                "来源公共目录或 schema 不兼容，请核对源码契约。"
            ) from error

    def list_data_snapshots(
        self, request: QuantDataCatalogRequest
    ) -> tuple[QuantDataSnapshotSummary, ...]:
        raise QuantGatewayIncompatibleError(
            "list_data_snapshots 未准入；请按消费清单后续轮次接入。"
        )

    def build_data_snapshot(self, request: QuantDataBuildRequest) -> QuantDataBuildResult:
        raise QuantGatewayIncompatibleError(
            "build_data_snapshot 未准入；请按消费清单后续轮次接入。"
        )

    def read_data_snapshot(self, request: QuantDataReadRequest) -> QuantDataReadResult:
        raise QuantGatewayIncompatibleError("read_data_snapshot 未准入；请按消费清单后续轮次接入。")

    def read_canonical_data(
        self, request: QuantCanonicalDataReadRequest
    ) -> QuantCanonicalDataReadResult:
        raise QuantGatewayIncompatibleError(
            "read_canonical_data 未准入；请按消费清单后续轮次接入。"
        )

    def probe_source(self, request: QuantSourceProbeRequest) -> QuantSourceProbeResult:
        raise QuantGatewayIncompatibleError("probe_source 未准入；请按消费清单后续轮次接入。")

    def define_experiment(
        self, request: QuantExperimentDefinitionRequest
    ) -> QuantExperimentDefinitionResult:
        raise QuantGatewayIncompatibleError("define_experiment 未准入；请按消费清单后续轮次接入。")

    def get_research_run(self, experiment_id: str, run_id: str) -> QuantResearchRunResult:
        raise QuantGatewayIncompatibleError("get_research_run 未准入；请按消费清单后续轮次接入。")

    def list_research_runs(self, experiment_id: str) -> tuple[QuantResearchRunResult, ...]:
        raise QuantGatewayIncompatibleError("list_research_runs 未准入；请按消费清单后续轮次接入。")

    def compare_research_runs(
        self, experiment_id: str, *, metric_name: str, split: str, minimize: bool
    ) -> tuple[QuantResearchRunResult, ...]:
        raise QuantGatewayIncompatibleError(
            "compare_research_runs 未准入；请按消费清单后续轮次接入。"
        )

    def inspect_artifact(self, reference: QuantArtifactReference) -> QuantArtifactManifestResult:
        raise QuantGatewayIncompatibleError("inspect_artifact 未准入；请按消费清单后续轮次接入。")

    def read_artifact_json(self, reference: QuantArtifactReference) -> QuantArtifactReadResult:
        raise QuantGatewayIncompatibleError("read_artifact_json 未准入；请按消费清单后续轮次接入。")

    def train_model(self, request: QuantModelTrainingRequest) -> QuantModelTrainingResult:
        raise QuantGatewayIncompatibleError("train_model 未准入；请按消费清单后续轮次接入。")

    def get_model_registration(
        self, model_id: str, model_version: str
    ) -> QuantModelRegistrationResult:
        raise QuantGatewayIncompatibleError(
            "get_model_registration 未准入；请按消费清单后续轮次接入。"
        )

    def list_model_registration_history(
        self, model_id: str, model_version: str
    ) -> tuple[QuantModelRegistrationResult, ...]:
        raise QuantGatewayIncompatibleError(
            "list_model_registration_history 未准入；请按消费清单后续轮次接入。"
        )

    def transition_model(
        self, request: QuantModelTransitionRequest
    ) -> QuantModelRegistrationResult:
        raise QuantGatewayIncompatibleError("transition_model 未准入；请按消费清单后续轮次接入。")

    def run_qlib_workflow(self, request: QuantQlibWorkflowRequest) -> QuantQlibWorkflowResult:
        raise QuantGatewayIncompatibleError("run_qlib_workflow 未准入；请按消费清单后续轮次接入。")

    def propose_adjustments(self, inputs: AdjustmentInput) -> AdjustmentResult:
        self._require_risk_operation()
        try:
            from wealth_quant.portfolio.adjustment import estimate_linear_rebalance_cost
            from wealth_quant.portfolio.optimization import (
                DeterministicMinimumVarianceOptimizer,
                OptimizationRequest,
                PortfolioOptimizationError,
            )

            securities = set(inputs.weights) - {CASH_ASSET}
            covariance = {
                asset: {key: inputs.covariance[asset][key] for key in securities}
                for asset in securities
            }
            bounds = {
                asset: (0.0, float(inputs.evidence.limits.single_security_weight))
                for asset in securities
            }
            bounds[CASH_ASSET] = (0.0, float(inputs.policy.cash_ceiling))
            alternatives = []
            scenarios: tuple[tuple[Scenario, Decimal], ...] = (
                ("minimum_variance", inputs.policy.turnover_ceiling),
                ("limited_turnover", inputs.policy.limited_turnover_ceiling),
            )
            for scenario, turnover in scenarios:
                request = OptimizationRequest(covariance, inputs.weights, bounds, float(turnover))
                try:
                    result = DeterministicMinimumVarianceOptimizer().optimize(request)
                except PortfolioOptimizationError as error:
                    if error.request_hash is None:
                        raise
                    alternatives.append(
                        AdjustmentAlternative(
                            scenario=scenario,
                            request_hash=str(error.request_hash),
                            constraints=[
                                AdjustmentConstraint.model_validate(row, from_attributes=True)
                                for row in error.constraint_evaluations
                            ],
                            failure_hash=str(error.failure_hash),
                            reason_code=error.reason_code,
                            reason=str(error),
                        )
                    )
                    continue
                cost = estimate_linear_rebalance_cost(
                    request,
                    result,
                    equity=inputs.evidence.total_equity,
                    rate_bps=inputs.policy.linear_cost_bps,
                )
                alternatives.append(
                    AdjustmentAlternative(
                        scenario=scenario,
                        request_hash=str(request.request_hash),
                        constraints=[
                            AdjustmentConstraint.model_validate(row, from_attributes=True)
                            for row in result.constraint_evaluations
                        ],
                        native=AdjustmentNative(
                            optimization_hash=str(result.result_hash),
                            cost_hash=str(cost.estimate_hash),
                            optimizer=result.optimizer,
                            objective_value=result.objective_value,
                            annualized_volatility=result.annualized_volatility,
                            turnover=result.turnover,
                            weights=dict(result.weights),
                            traded_notional=cost.traded_notional,
                            estimated_cost=cost.estimated_cost,
                        ),
                    )
                )
            self._require_risk_operation()
        except ImportError as error:
            raise QuantGatewayDependencyError("调整建议的源码公共能力不可用。") from error
        except (KeyError, TypeError, ValueError) as error:
            raise QuantGatewayInputError("调整建议的固定矩阵、权重或约束无效。") from error
        return AdjustmentResult(
            input_hash="sha256:" + content_hash(inputs.model_dump(mode="json")),
            alternatives=alternatives,
            contract="wealth-os.adjustment-result/v1",
        )

    def calculate_risk(self, request: QuantRiskRequest) -> QuantRiskResult:
        self._require_risk_operation()
        try:
            from wealth_quant.risk import calculate_portfolio_risk

            result = calculate_portfolio_risk(
                request.covariance,
                request.weights,
                annualization_factor=request.annualization_factor,
                covariance_scale="daily",
                allow_short=False,
            )
            self._require_risk_operation()
        except ImportError as error:
            raise QuantGatewayDependencyError("风险操作的公共依赖不可用，请重建环境。") from error
        except (TypeError, ValueError) as error:
            raise QuantGatewayInputError(
                "风险计算输入无效，请检查日协方差、权重和年化参数。"
            ) from error
        except QuantGatewayError:
            raise
        except RuntimeError as error:
            raise QuantGatewayError("风险计算执行失败，请联系管理员核对运行记录。") from error
        return QuantRiskResult(
            daily_variance=result.daily_variance,
            annualized_volatility=result.annualized_volatility,
            daily_var_95=result.daily_var_95,
            daily_expected_shortfall_95=result.daily_expected_shortfall_95,
            concentration_hhi=result.concentration_hhi,
            variance_contributions=MappingProxyType(
                {item.asset_id: item.variance_contribution for item in result.contributions}
            ),
        )

    def save_risk_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        return self._save_result(
            payload,
            store_root=store_root,
            created_at=created_at,
            metadata=metadata,
            kind="risk_report",
        )

    def read_risk_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        return self._read_result(reference, store_root=store_root, kind="risk_report")

    def save_factor_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        return self._save_result(
            payload,
            store_root=store_root,
            created_at=created_at,
            metadata=metadata,
            kind="diagnostics",
        )

    def read_factor_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        return self._read_result(reference, store_root=store_root, kind="diagnostics")

    def _save_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        kind: str,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]:
        """通过公共字节制品契约保存宿主 DTO，不声明库领域风险报告编码。"""
        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("运行结果制品仅允许源码环境调用。")
        try:
            from wealth_quant.artifacts import (
                ArtifactKind,
                LocalArtifactStore,
            )
            from wealth_quant.errors import WealthQuantError
        except ImportError as error:
            raise QuantGatewayDependencyError("运行结果制品的公共依赖不可用。") from error
        try:
            reference = LocalArtifactStore(store_root, maximum_object_bytes=32768).put_json(
                ArtifactKind(kind),
                payload,
                created_at=created_at,
                metadata=metadata,
            )
        except (WealthQuantError, OSError, TypeError, ValueError) as error:
            raise QuantGatewayArtifactError("运行结果制品保存失败，请核对宿主存储。") from error
        self._require_risk_operation()
        return {
            "artifact_hash": str(reference.artifact_hash),
            "kind": reference.kind.value,
            "media_type": reference.media_type,
            "byte_count": reference.byte_count,
            "locator": reference.locator,
            "manifest_hash": str(reference.manifest_hash),
        }

    def _read_result(
        self, reference: Mapping[str, object], *, store_root: Path, kind: str
    ) -> Mapping[str, object]:
        """读取已由宿主授权并完成容量预检的结果 DTO 字节制品。"""
        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("运行结果制品仅允许源码环境调用。")
        try:
            from wealth_quant.artifacts import (
                ArtifactKind,
                ArtifactRef,
                LocalArtifactStore,
            )
            from wealth_quant.errors import WealthQuantError
        except ImportError as error:
            raise QuantGatewayDependencyError("运行结果制品的公共依赖不可用。") from error
        try:
            public_reference = ArtifactRef.from_dict(reference)
            if (
                public_reference.kind != ArtifactKind(kind)
                or public_reference.media_type != "application/json"
                or public_reference.byte_count > 32768
            ):
                raise ValueError("运行结果制品种类、媒体类型或大小不符合宿主契约。")
            value = LocalArtifactStore(store_root, maximum_object_bytes=32768).read_json(
                public_reference
            )
            if not isinstance(value, dict):
                raise ValueError("运行结果制品必须是 JSON object。")
        except (WealthQuantError, OSError, TypeError, ValueError) as error:
            raise QuantGatewayArtifactError("运行结果制品缺失或未通过完整性校验。") from error
        self._require_risk_operation()
        return value

    def estimate_close_covariance(
        self,
        closes: Mapping[str, tuple[float, ...]],
        *,
        cash_asset_id: str,
        minimum_observations: int,
        source_identity: str,
    ) -> Mapping[str, Mapping[str, float]]:
        self._require_risk_operation()
        if source_identity != self._loaded_environment_id:
            raise QuantGatewayIncompatibleError("收盘价输入与当前计算环境不一致。")
        try:
            from wealth_quant.risk import estimate_portfolio_close_covariance

            matrix = estimate_portfolio_close_covariance(
                closes, minimum_observations=minimum_observations, cash_asset_id=cash_asset_id
            )
        except ImportError as error:
            raise QuantGatewayDependencyError("收盘价风险公共契约不可用。") from error
        except (ValueError, TypeError, ArithmeticError) as error:
            raise QuantGatewayInputError("固定收盘价不足以估计有效的证券协方差。") from error
        self._require_risk_operation()
        return matrix

    def estimate_covariance(self, request: QuantCovarianceRequest) -> QuantCovarianceResult:
        raise QuantGatewayIncompatibleError(
            "estimate_covariance 未准入；请按消费清单后续轮次接入。"
        )

    def calculate_tail_risk(self, request: QuantTailRiskRequest) -> QuantTailRiskResult:
        raise QuantGatewayIncompatibleError(
            "calculate_tail_risk 未准入；请按消费清单后续轮次接入。"
        )

    def calculate_forward_risk(self, request: QuantForwardRiskRequest) -> QuantForwardRiskResult:
        raise QuantGatewayIncompatibleError(
            "calculate_forward_risk 未准入；请按消费清单后续轮次接入。"
        )

    def optimize(self, request: QuantOptimizationRequest) -> QuantOptimizationResult:
        raise QuantGatewayIncompatibleError("optimize 未准入；请按消费清单后续轮次接入。")

    def estimate_factor_risk(self, request: QuantFactorRiskRequest) -> QuantFactorRiskResult:
        raise QuantGatewayIncompatibleError(
            "estimate_factor_risk 未准入；请按消费清单后续轮次接入。"
        )

    def screen_vectorbt(self, request: QuantVectorbtScreenRequest) -> QuantVectorbtScreenResult:
        raise QuantGatewayIncompatibleError("screen_vectorbt 未准入；请按消费清单后续轮次接入。")

    def run_backtest(self, request: QuantBacktestRequest) -> QuantBacktestResult:
        raise QuantGatewayIncompatibleError("run_backtest 未准入；请按消费清单后续轮次接入。")

    def run_pit_signal_backtest(
        self, request: QuantPITSignalBacktestRequest
    ) -> QuantPITSignalBacktestResult:
        raise QuantGatewayIncompatibleError(
            "run_pit_signal_backtest 未准入；请按消费清单后续轮次接入。"
        )
