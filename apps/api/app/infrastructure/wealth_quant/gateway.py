"""WealthQuant 公共 Python API 的唯一 WealthOS adapter。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from types import MappingProxyType
from typing import Any

from app.application.quant_gateway import (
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
    QuantDataSnapshotSummary,
    QuantExperimentDefinitionRequest,
    QuantExperimentDefinitionResult,
    QuantFactorRiskRequest,
    QuantFactorRiskResult,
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
    QuantInputDefinitions,
    QuantModelRegistrationResult,
    QuantModelTrainingRequest,
    QuantModelTrainingResult,
    QuantModelTransitionRequest,
    QuantOptimizationRequest,
    QuantOptimizationResult,
    QuantPITSignalBacktestRequest,
    QuantPITSignalBacktestResult,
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
from app.infrastructure.wealth_quant.source import verify_source_runtime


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

    def _require_risk_operation(self) -> bool:
        try:
            if version("wealth-quant") != "0.2.0":
                raise QuantGatewayIncompatibleError("该进程不属于已准入的 WealthQuant 源码环境。")
            current = verify_source_runtime(self._source_root, self._expected_environment_id)
            identity = current["execution_environment_id"]
            if self._loaded_environment_id is not None and self._loaded_environment_id != identity:
                raise ValueError("量化模块加载后源码已经变化，请重启进程。")
            self._loaded_environment_id = identity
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
                "risk.covariance",
                "artifact.risk",
                "data.sources.catalog",
                "data.fixed.browse",
                "data.prepare",
                "data.inputs.definitions",
                "data.fixed.inspect",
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

    def _call_fixed_data(
        self,
        operation: Callable[[Any, str], Any],
        *,
        workspace_key: str = "",
        bounded_namespace: bool = False,
    ) -> Any:
        from app.infrastructure.wealth_quant.data_preparation import workspace_root
        from app.infrastructure.wealth_quant.fixed_data import workspace

        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("固定版本读取不支持旧版 WealthQuant 环境。")
        try:
            selected = workspace_root(self._runtime_root, workspace_key)
            if workspace_key or bounded_namespace:
                from app.infrastructure.wealth_quant.data_preparation import preflight

                preflight(selected)
            with workspace(selected) as opened:
                result = operation(opened.data, str(self._loaded_environment_id))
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
        self, version_id: str, *, workspace_key: str = ""
    ) -> QuantFixedDataVersion:
        from app.infrastructure.wealth_quant.fixed_data import describe

        return self._call_fixed_data(  # type: ignore[no-any-return]
            lambda data, identity: describe(data, version_id, identity), workspace_key=workspace_key
        )

    def query_data_version(self, request: QuantFixedDataQuery) -> QuantFixedDataResult:
        from app.infrastructure.wealth_quant.fixed_data import query

        return self._call_fixed_data(  # type: ignore[no-any-return]
            lambda data, identity: query(data, request, identity),
            workspace_key=getattr(request, "workspace_key", ""),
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
        """通过公共字节制品契约保存宿主 DTO，不声明库领域风险报告编码。"""
        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("风险结果制品仅允许源码环境调用。")
        try:
            from wealth_quant.artifacts import (
                ArtifactKind,
                LocalArtifactStore,
            )
            from wealth_quant.errors import WealthQuantError
        except ImportError as error:
            raise QuantGatewayDependencyError("风险结果制品的公共依赖不可用。") from error
        try:
            reference = LocalArtifactStore(store_root, maximum_object_bytes=32768).put_json(
                ArtifactKind.RISK_REPORT,
                payload,
                created_at=created_at,
                metadata=metadata,
            )
        except (WealthQuantError, OSError, TypeError, ValueError) as error:
            raise QuantGatewayArtifactError("风险结果制品保存失败，请核对宿主存储。") from error
        self._require_risk_operation()
        return {
            "artifact_hash": str(reference.artifact_hash),
            "kind": reference.kind.value,
            "media_type": reference.media_type,
            "byte_count": reference.byte_count,
            "locator": reference.locator,
            "manifest_hash": str(reference.manifest_hash),
        }

    def read_risk_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]:
        """读取已由宿主授权并完成容量预检的风险 DTO 字节制品。"""
        if not self._require_risk_operation():
            raise QuantGatewayIncompatibleError("风险结果制品仅允许源码环境调用。")
        try:
            from wealth_quant.artifacts import (
                ArtifactKind,
                ArtifactRef,
                LocalArtifactStore,
            )
            from wealth_quant.errors import WealthQuantError
        except ImportError as error:
            raise QuantGatewayDependencyError("风险结果制品的公共依赖不可用。") from error
        try:
            public_reference = ArtifactRef.from_dict(reference)
            if (
                public_reference.kind != ArtifactKind.RISK_REPORT
                or public_reference.media_type != "application/json"
                or public_reference.byte_count > 32768
            ):
                raise ValueError("风险结果制品种类、媒体类型或大小不符合宿主契约。")
            value = LocalArtifactStore(store_root, maximum_object_bytes=32768).read_json(
                public_reference
            )
            if not isinstance(value, dict):
                raise ValueError("风险结果制品必须是 JSON object。")
        except (WealthQuantError, OSError, TypeError, ValueError) as error:
            raise QuantGatewayArtifactError("风险结果制品缺失或未通过完整性校验。") from error
        self._require_risk_operation()
        return value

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
