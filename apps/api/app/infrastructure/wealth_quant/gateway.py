"""WealthQuant 公共 Python API 的唯一 WealthOS adapter。"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import monotonic
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from wealth_quant import QuantConfig
    from wealth_quant.adapters import QlibExecutor, QlibWorkflowRequest
    from wealth_quant.data import SnapshotManifest
    from wealth_quant.experiment import ArtifactRef, ExperimentDefinition, ResearchRunRecord
    from wealth_quant.models import ModelRegistration, TrainingDataset


from app.application.quant_gateway import (
    REQUIRED_PUBLIC_API_VERSION,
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
    QuantDataPartitionSummary,
    QuantDataReadRequest,
    QuantDataReadResult,
    QuantDataSnapshotSummary,
    QuantExperimentDefinitionRequest,
    QuantExperimentDefinitionResult,
    QuantFactorRiskRequest,
    QuantFactorRiskResult,
    QuantForwardRiskRequest,
    QuantForwardRiskResult,
    QuantGateway,
    QuantGatewayArtifactError,
    QuantGatewayDependencyError,
    QuantGatewayError,
    QuantGatewayIncompatibleError,
    QuantGatewayInputError,
    QuantMetricResult,
    QuantModelApproval,
    QuantModelRegistrationResult,
    QuantModelTrainingRequest,
    QuantModelTrainingResult,
    QuantModelTransitionRequest,
    QuantOptimizationEngine,
    QuantOptimizationRequest,
    QuantOptimizationResult,
    QuantOrderIntent,
    QuantPITSignalBacktestRequest,
    QuantPITSignalBacktestResult,
    QuantQlibWorkflowRequest,
    QuantQlibWorkflowResult,
    QuantResearchRunResult,
    QuantRiskRequest,
    QuantRiskResult,
    QuantSignalResult,
    QuantSnapshotIdentity,
    QuantSourceProbeRequest,
    QuantSourceProbeResult,
    QuantTailRiskRequest,
    QuantTailRiskResult,
    QuantVectorbtScreenRequest,
    QuantVectorbtScreenResult,
    missing_capabilities,
)


class WealthQuantGateway(QuantGateway):
    """只依赖 WealthQuant 公共命名空间，不感知第三方 adapter 内部对象。"""

    def __init__(
        self,
        *,
        runtime_root: str | Path = ".wealth-quant",
        qlib_provider_uri: str | None = None,
        qlib_region: str = "cn",
        qlib_executor: QlibExecutor | None = None,
        environment_root: Path | None = None,
        expected_environment_id: str | None = None,
    ) -> None:
        self._runtime_root = runtime_root
        self._environment_root = environment_root
        self._expected_environment_id = expected_environment_id
        self._qlib_provider_uri = qlib_provider_uri
        self._qlib_region = qlib_region
        self._qlib_executor = qlib_executor

    @property
    def _config(self) -> QuantConfig:
        # 只有已通过旧接口守卫的 I/O 调用才装配配置，不持有常驻 Workspace。
        from wealth_quant import QuantConfig

        return QuantConfig(root=self._runtime_root)

    def _require_risk_operation(self) -> bool:
        try:
            installed = version("wealth-quant")
        except PackageNotFoundError as error:
            raise QuantGatewayDependencyError("未安装 WealthQuant，请重建执行环境。") from error
        if installed == "0.1.0a6":
            if self._environment_root is not None or self._expected_environment_id is not None:
                raise QuantGatewayIncompatibleError("固定候选环境的调用不能由旧版进程执行。")
            self.require_compatible()
            return False
        if (
            installed != "0.2.0"
            or self._environment_root is None
            or not self._expected_environment_id
        ):
            raise QuantGatewayIncompatibleError("风险操作缺少已核验的执行环境身份。")
        from app.infrastructure.wealth_quant.environment import check

        try:
            readiness = check(self._environment_root, "risk.calculate")
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise QuantGatewayIncompatibleError("候选环境证据无法读取，请重新装配。") from error
        if readiness["status"] != "ready_for_candidate_validation":
            if any(str(item).startswith("dependency_") for item in readiness["errors"]):
                raise QuantGatewayDependencyError("风险操作的固定依赖缺失或版本不符，请重建环境。")
            raise QuantGatewayIncompatibleError("风险操作的执行环境未就绪，请重新核验。")
        if readiness["execution_environment_id"] != self._expected_environment_id:
            raise QuantGatewayIncompatibleError("执行环境身份与调用方固定身份不一致。")
        return True

    def compatibility(self) -> QuantCompatibilityReport:
        try:
            if version("wealth-quant") != "0.1.0a6":
                raise QuantGatewayIncompatibleError("该操作尚未完成新版 WealthQuant 消费准入。")
            from wealth_quant.integration import get_compatibility_manifest
        except ImportError as error:
            raise QuantGatewayIncompatibleError(
                "已安装的 WealthQuant 不提供当前操作契约。"
            ) from error

        manifest = get_compatibility_manifest()
        missing = missing_capabilities(manifest.capabilities)
        compatible = (
            manifest.public_api_version == REQUIRED_PUBLIC_API_VERSION
            and not missing
            and not manifest.broker_write_capability
            and not manifest.automatic_model_adoption
        )
        return QuantCompatibilityReport(
            package_version=manifest.package_version,
            public_api_version=manifest.public_api_version,
            capabilities=manifest.capabilities,
            schema_versions=MappingProxyType(dict(manifest.schema_versions)),
            optional_dependencies=MappingProxyType(dict(manifest.optional_dependencies)),
            compatible=compatible,
            missing_capabilities=missing,
            broker_write_capability=manifest.broker_write_capability,
            automatic_model_adoption=manifest.automatic_model_adoption,
        )

    def require_compatible(self) -> QuantCompatibilityReport:
        report = self.compatibility()
        if not report.compatible:
            raise QuantGatewayIncompatibleError(
                "WealthQuant 与当前 WealthOS 不兼容："
                f"api={report.public_api_version}，missing={report.missing_capabilities}。"
            )
        return report

    def list_data_snapshots(
        self, request: QuantDataCatalogRequest
    ) -> tuple[QuantDataSnapshotSummary, ...]:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.data import AssetKey, DataLayer, ManifestCatalogQuery

        try:
            query = ManifestCatalogQuery(
                layer=None if request.layer is None else DataLayer(request.layer),
                asset_key=None if request.asset_key is None else AssetKey(request.asset_key),
                as_of_lte=request.as_of_lte,
                include_quarantine=request.include_quarantine,
                limit=request.limit,
            )
            with open_quant(self._config) as quant:
                entries = quant.data.catalog(query)
        except (OSError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Snapshot 目录读取失败。") from error
        return tuple(_snapshot_summary(item.manifest) for item in entries)

    def build_data_snapshot(self, request: QuantDataBuildRequest) -> QuantDataBuildResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.data import SnapshotWriteRequest

        try:
            write_request = SnapshotWriteRequest.from_dict(request.snapshot_write)
            with open_quant(self._config) as quant:
                result = quant.data.commit(write_request)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Snapshot 构建失败，请检查写入契约。") from error
        return QuantDataBuildResult(
            snapshot=_snapshot_summary(result.manifest),
            reused_existing_manifest=result.reused_existing_manifest,
        )

    def read_data_snapshot(self, request: QuantDataReadRequest) -> QuantDataReadResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.data import (
            BoundedPartitionReadRequest,
            DataContract,
            PartitionKey,
            TimeRange,
        )

        if (request.effective_start is None) != (request.effective_end is None):
            raise QuantGatewayError("effective_start 与 effective_end 必须同时提供。")
        try:
            contract = DataContract.from_dict(request.contract)
            time_range = (
                None
                if request.effective_start is None or request.effective_end is None
                else TimeRange(request.effective_start, request.effective_end)
            )
            read_request = BoundedPartitionReadRequest(
                snapshot_id=request.snapshot_id,
                partition_keys=tuple(PartitionKey(item) for item in request.partition_keys),
                columns=request.columns,
                effective_time_range=time_range,
                known_at_lte=request.known_at_lte,
                ingested_at_lte=request.ingested_at_lte,
                max_rows=request.max_rows,
            )
            with open_quant(self._config) as quant:
                result = quant.data.read(contract, read_request)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Snapshot 有界读取失败。") from error
        return QuantDataReadResult(
            snapshot=_snapshot_summary(result.manifest),
            columns=result.columns,
            rows=tuple(MappingProxyType(dict(row)) for row in result.rows),
            candidate_row_count=result.candidate_row_count,
            returned_row_count=result.returned_row_count,
        )

    def read_canonical_data(
        self, request: QuantCanonicalDataReadRequest
    ) -> QuantCanonicalDataReadResult:
        """从运行目录契约注册表读取最新 canonical 数据，不依赖 WealthOS ORM。"""

        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.data import (
            BoundedPartitionReadRequest,
            DataContract,
            ManifestCatalogQuery,
            TimeRange,
        )

        contract_path = self._config.root_path / "contracts" / f"{request.asset_key}.json"
        try:
            contract = DataContract.from_dict(
                cast(dict[str, object], json.loads(contract_path.read_text(encoding="utf-8")))
            )
            if str(contract.asset_key) != request.asset_key:
                raise ValueError("契约 asset_key 与请求不一致。")
            with open_quant(self._config) as quant:
                entries = quant.data.catalog(
                    ManifestCatalogQuery(
                        layer=contract.layer,
                        asset_key=contract.asset_key,
                        as_of_lte=request.known_at_lte,
                        include_quarantine=False,
                        limit=100,
                    )
                )
                entry = next(
                    (
                        item
                        for item in entries
                        if item.manifest.disposition.value == "canonical"
                        and item.manifest.quality.status.value == "pass"
                    ),
                    None,
                )
                if entry is None:
                    raise ValueError("没有质量通过的 canonical Snapshot。")
                partition_keys = tuple(
                    partition.partition_key
                    for partition in entry.manifest.partitions
                    if partition.effective_time_range.end > request.effective_start
                    and partition.effective_time_range.start < request.effective_end
                )
                if not partition_keys:
                    raise ValueError("canonical Snapshot 没有覆盖请求时间范围的分区。")
                result = quant.data.read(
                    contract,
                    BoundedPartitionReadRequest(
                        snapshot_id=entry.manifest.snapshot_id,
                        partition_keys=partition_keys,
                        columns=request.columns,
                        effective_time_range=TimeRange(
                            request.effective_start,
                            request.effective_end,
                        ),
                        known_at_lte=request.known_at_lte,
                        max_rows=request.max_rows,
                    ),
                )
        except (OSError, RuntimeError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise QuantGatewayError(
                f"WealthQuant canonical 数据读取失败：{request.asset_key}。"
            ) from error
        return QuantCanonicalDataReadResult(
            snapshot=_snapshot_summary(result.manifest),
            columns=result.columns,
            rows=tuple(MappingProxyType(dict(row)) for row in result.rows),
            candidate_row_count=result.candidate_row_count,
            returned_row_count=result.returned_row_count,
        )

    def probe_source(self, request: QuantSourceProbeRequest) -> QuantSourceProbeResult:
        """通过 WealthQuant 公共来源 adapter 执行不持久化的最小读取探测。"""
        report = self.require_compatible()
        from wealth_quant.adapters import (
            AdapterFailureKind,
            MappingSecretProvider,
            NativeAkshareClient,
            NativeTushareClient,
            ProductionAdapterError,
            SecretRef,
        )

        capability_code = f"data.source.{request.connector_code}"
        if capability_code not in report.capabilities:
            raise QuantGatewayDependencyError(f"WealthQuant 未发布来源能力：{capability_code}。")
        started = monotonic()
        try:
            if request.connector_code == "akshare":
                NativeAkshareClient().call(
                    "stock_zh_a_hist",
                    {
                        "symbol": "600000",
                        "period": "daily",
                        "start_date": "20240102",
                        "end_date": "20240102",
                        "adjust": "",
                    },
                )
            elif request.connector_code == "tushare":
                token = request.credentials.get("access_token", "")
                NativeTushareClient(
                    MappingSecretProvider({"source_control_token": token}),
                    SecretRef("source_control_token"),
                ).call(
                    "daily",
                    {"ts_code": "600000.SH", "trade_date": "20240102"},
                )
            else:
                raise QuantGatewayDependencyError(
                    f"WealthOS 未配置来源控制面适配：{request.connector_code}。"
                )
        except ProductionAdapterError as error:
            return QuantSourceProbeResult(
                capability_code=capability_code,
                kind=(
                    "authentication"
                    if error.kind is AdapterFailureKind.AUTHENTICATION
                    else "connectivity"
                ),
                status="unhealthy",
                latency_ms=max(0, round((monotonic() - started) * 1000)),
                error_category=error.kind.value,
                error_code=f"wealth_quant_{error.kind.value}",
            )
        except QuantGatewayError:
            raise
        except (RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 来源探测失败。") from error
        return QuantSourceProbeResult(
            capability_code=capability_code,
            kind="connectivity",
            status="healthy",
            latency_ms=max(0, round((monotonic() - started) * 1000)),
        )

    def define_experiment(
        self, request: QuantExperimentDefinitionRequest
    ) -> QuantExperimentDefinitionResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.experiment import ExperimentDefinition

        try:
            definition = ExperimentDefinition(
                experiment_id=request.experiment_id,
                name=request.name,
                objective=request.objective,
                tags=request.tags,
                created_at=request.created_at,
            )
            with open_quant(self._config) as quant:
                quant.experiments.define(definition)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Experiment 定义失败。") from error
        return _experiment_result(definition)

    def get_research_run(self, experiment_id: str, run_id: str) -> QuantResearchRunResult:
        self.require_compatible()
        from wealth_quant import open_quant

        try:
            with open_quant(self._config) as quant:
                result = quant.experiments.get_run(experiment_id, run_id)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant ResearchRun 读取失败。") from error
        return _research_run_result(result)

    def list_research_runs(self, experiment_id: str) -> tuple[QuantResearchRunResult, ...]:
        self.require_compatible()
        from wealth_quant import open_quant

        try:
            with open_quant(self._config) as quant:
                results = quant.experiments.list_runs(experiment_id)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant ResearchRun 列表读取失败。") from error
        return tuple(_research_run_result(item) for item in results)

    def compare_research_runs(
        self,
        experiment_id: str,
        *,
        metric_name: str,
        split: str,
        minimize: bool,
    ) -> tuple[QuantResearchRunResult, ...]:
        self.require_compatible()
        from wealth_quant import open_quant

        try:
            with open_quant(self._config) as quant:
                results = quant.experiments.compare_runs(
                    experiment_id,
                    metric_name=metric_name,
                    split=split,
                    minimize=minimize,
                )
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant ResearchRun 比较失败。") from error
        return tuple(_research_run_result(item) for item in results)

    def inspect_artifact(self, reference: QuantArtifactReference) -> QuantArtifactManifestResult:
        self.require_compatible()
        from wealth_quant import open_quant

        try:
            public_reference = _artifact_reference(reference)
            with open_quant(self._config) as quant:
                manifest = quant.artifacts.inspect(public_reference)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Artifact 检查失败。") from error
        return QuantArtifactManifestResult(
            reference=_artifact_result(manifest.to_ref()),
            created_at=manifest.created_at,
            metadata=MappingProxyType(dict(manifest.metadata)),
        )

    def read_artifact_json(self, reference: QuantArtifactReference) -> QuantArtifactReadResult:
        self.require_compatible()
        from wealth_quant import open_quant

        try:
            public_reference = _artifact_reference(reference)
            if public_reference.media_type != "application/json":
                raise ValueError("仅允许通过 JSON 读取入口读取 JSON Artifact。")
            with open_quant(self._config) as quant:
                value = quant.artifacts.read_json(public_reference)
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant JSON Artifact 读取失败。") from error
        return QuantArtifactReadResult(reference=reference, value=value)

    def train_model(self, request: QuantModelTrainingRequest) -> QuantModelTrainingResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.models import ModelTrainingRequest

        if request.register_candidate and not (request.model_id and request.model_version):
            raise QuantGatewayError("登记候选模型时必须同时提供 model_id 与 model_version。")
        try:
            training = ModelTrainingRequest.from_dict(request.training)
            with open_quant(self._config) as quant:
                result = quant.models.train(training)
                registration = (
                    quant.models.register_candidate(
                        model_id=cast(str, request.model_id),
                        model_version=cast(str, request.model_version),
                        result=result,
                        created_at=training.run_spec.started_at,
                    )
                    if request.register_candidate
                    else None
                )
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 模型训练失败，请检查 L4 与训练契约。") from error
        assert result.model.state_hash is not None
        return QuantModelTrainingResult(
            run=_research_run_result(result.run),
            validation_status=result.validation.status.value,
            model_state_hash=str(result.model.state_hash),
            model_artifact=_artifact_result(result.model_artifact),
            prediction_artifact=_artifact_result(result.prediction_artifact),
            validation_artifact=_artifact_result(result.validation_artifact),
            trials_artifact=_artifact_result(result.trials_artifact),
            registration_hash=(
                None
                if registration is None or registration.registration_hash is None
                else str(registration.registration_hash)
            ),
            registration_status=None if registration is None else registration.status.value,
        )

    def get_model_registration(
        self, model_id: str, model_version: str
    ) -> QuantModelRegistrationResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.models import ModelRegistryError

        try:
            with open_quant(self._config) as quant:
                registration = quant.models.get_current(model_id, model_version)
        except (ModelRegistryError, OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Model registration 读取失败。") from error
        return _model_registration_result(registration)

    def list_model_registration_history(
        self, model_id: str, model_version: str
    ) -> tuple[QuantModelRegistrationResult, ...]:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.models import ModelRegistryError

        try:
            with open_quant(self._config) as quant:
                history = quant.models.list_history(model_id, model_version)
        except (ModelRegistryError, OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Model registration 历史读取失败。") from error
        return tuple(_model_registration_result(item) for item in history)

    def transition_model(
        self, request: QuantModelTransitionRequest
    ) -> QuantModelRegistrationResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.models import HumanApproval, ModelRegistryError, ModelStatus

        try:
            with open_quant(self._config) as quant:
                current = quant.models.get_current(request.model_id, request.model_version)
                if str(current.registration_hash) != request.expected_registration_hash:
                    raise ValueError("Model registration 已变化，请刷新后重试。")
                approval = (
                    None
                    if request.approval is None
                    else HumanApproval(
                        actor_ref=request.approval.actor_ref,
                        purpose=request.approval.purpose,
                        approved_at=request.approval.approved_at,
                        valid_until=request.approval.valid_until,
                        rollback_model_version=request.approval.rollback_model_version,
                    )
                )
                registration = quant.models.transition(
                    request.model_id,
                    request.model_version,
                    ModelStatus(request.target),
                    created_at=request.created_at,
                    approval=approval,
                )
        except (ModelRegistryError, OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Model registration 状态迁移失败。") from error
        return _model_registration_result(registration)

    def run_qlib_workflow(self, request: QuantQlibWorkflowRequest) -> QuantQlibWorkflowResult:
        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.adapters import (
            NativeQlibConfig,
            NativeQlibExecutor,
            OptionalQlibDependencyError,
            QlibAdapterError,
            QlibResearchAdapter,
        )
        from wealth_quant.data import stable_hash
        from wealth_quant.experiment import ArtifactKind

        try:
            dataset = _training_dataset(request.dataset)
            workflow = _qlib_workflow_request(request.workflow)
            executor = self._qlib_executor
            if executor is None:
                if self._qlib_provider_uri is None:
                    raise OptionalQlibDependencyError("未配置 Qlib provider_uri。")
                executor = NativeQlibExecutor(
                    NativeQlibConfig(
                        provider_uri=self._qlib_provider_uri,
                        region=self._qlib_region,
                    )
                )
            result = QlibResearchAdapter(executor, engine_version="0.9.7").run(
                dataset,
                workflow,
            )
            result_hash = stable_hash(result.to_canonical_value())
            with open_quant(self._config) as quant:
                artifact = quant.artifacts.put_json(
                    ArtifactKind.QLIB_RECORDER,
                    result.to_canonical_value(),
                    created_at=request.created_at,
                    metadata={
                        "dataset_snapshot_id": result.dataset_snapshot_id,
                        "result_hash": str(result_hash),
                    },
                )
        except OptionalQlibDependencyError as error:
            raise QuantGatewayDependencyError(
                "当前部署缺少或未配置 WealthQuant Qlib 运行时。"
            ) from error
        except QlibAdapterError as error:
            raise QuantGatewayError("WealthQuant Qlib workflow 执行失败。") from error
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant Qlib workflow 输入或制品写入失败。") from error
        return QuantQlibWorkflowResult(
            contract=result.contract,
            engine=result.engine,
            dataset_snapshot_id=result.dataset_snapshot_id,
            promotion_eligible=result.promotion_eligible,
            prediction_count=len(result.predictions),
            result_hash=str(result_hash),
            artifact=_artifact_result(artifact),
            recorder=MappingProxyType(dict(result.recorder)),
        )

    def calculate_risk(self, request: QuantRiskRequest) -> QuantRiskResult:
        candidate = self._require_risk_operation()
        try:
            from wealth_quant.risk import calculate_portfolio_risk

            parameters: dict[str, Any] = {"annualization_factor": request.annualization_factor}
            if candidate:
                parameters.update(covariance_scale="daily", allow_short=False)
            result = calculate_portfolio_risk(request.covariance, request.weights, **parameters)
        except ImportError as error:
            raise QuantGatewayDependencyError("风险操作的公共依赖不可用，请重建环境。") from error
        except (TypeError, ValueError) as error:
            raise QuantGatewayInputError(
                "风险计算输入无效，请检查日协方差、权重和年化参数。"
            ) from error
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
            raise QuantGatewayIncompatibleError("风险结果制品仅允许固定候选环境调用。")
        try:
            from wealth_quant.artifacts import (  # type: ignore[import-not-found]
                ArtifactKind,
                LocalArtifactStore,
            )
            from wealth_quant.errors import WealthQuantError  # type: ignore[import-not-found]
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
            raise QuantGatewayIncompatibleError("风险结果制品仅允许固定候选环境调用。")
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
        return value

    def estimate_covariance(self, request: QuantCovarianceRequest) -> QuantCovarianceResult:
        self.require_compatible()
        from wealth_quant.risk import estimate_shrunk_covariance

        try:
            result = estimate_shrunk_covariance(
                request.returns,
                shrinkage=request.shrinkage,
                annualization_factor=request.annualization_factor,
                minimum_observations=request.minimum_observations,
            )
        except (TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 协方差估计失败，请检查收益序列。") from error
        return QuantCovarianceResult(
            assets=result.assets,
            covariance=_nested_float_mapping(result.covariance),
            correlation=_nested_float_mapping(result.correlation),
            observation_count=result.observation_count,
            shrinkage=result.shrinkage,
            annualization_factor=result.annualization_factor,
            model_version=result.model_version,
        )

    def calculate_tail_risk(self, request: QuantTailRiskRequest) -> QuantTailRiskResult:
        self.require_compatible()
        from wealth_quant.risk import calculate_historical_tail_risk

        try:
            result = calculate_historical_tail_risk(
                request.returns,
                request.weights,
                minimum_observations=request.minimum_observations,
                scenario_count=request.scenario_count,
            )
        except (TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 历史尾部风险计算失败。") from error
        return QuantTailRiskResult(
            observation_count=result.observation_count,
            tail_observation_count=result.tail_observation_count,
            historical_var_95=result.historical_var_95,
            historical_expected_shortfall_95=result.historical_expected_shortfall_95,
            worst_daily_loss=result.worst_daily_loss,
            maximum_drawdown=result.maximum_drawdown,
            worst_observation_index=result.worst_observation_index,
            return_semantics=result.return_semantics,
        )

    def calculate_forward_risk(self, request: QuantForwardRiskRequest) -> QuantForwardRiskResult:
        self.require_compatible()
        from wealth_quant.risk import calculate_forward_scenario_risk

        try:
            result = calculate_forward_scenario_risk(
                request.returns,
                request.weights,
                request.covariance,
                total_equity=request.total_equity,
                minimum_observations=request.minimum_observations,
                horizon_days=request.horizon_days,
                paths_per_engine=request.paths_per_engine,
            )
        except (TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 前瞻情景风险计算失败。") from error
        return QuantForwardRiskResult(
            model_version=result.model_version,
            horizon_days=result.horizon_days,
            paths_per_engine=result.paths_per_engine,
            total_path_count=result.total_path_count,
            seed=result.seed,
            conservative=MappingProxyType(dict(result.conservative)),
        )

    def optimize(self, request: QuantOptimizationRequest) -> QuantOptimizationResult:
        self.require_compatible()
        from wealth_quant.portfolio import (
            CvxpyMinimumVarianceOptimizer,
            DeterministicMinimumVarianceOptimizer,
            LinearConstraint,
            OptimizationRequest,
            PortfolioOptimizer,
        )

        optimizer: PortfolioOptimizer
        if request.engine is QuantOptimizationEngine.DETERMINISTIC:
            if request.solver is not None:
                raise QuantGatewayError("确定性优化器不接受 solver 参数。")
            optimizer = DeterministicMinimumVarianceOptimizer()
        elif request.engine is QuantOptimizationEngine.CVXPY:
            optimizer = CvxpyMinimumVarianceOptimizer(solver=request.solver)
        else:
            raise QuantGatewayError("不支持的 WealthQuant 优化引擎。")
        try:
            result = optimizer.optimize(
                OptimizationRequest(
                    covariance=request.covariance,
                    anchor_weights=request.anchor_weights,
                    asset_bounds=request.asset_bounds,
                    max_turnover=request.max_turnover,
                    l2_gamma=request.l2_gamma,
                    linear_constraints=tuple(
                        LinearConstraint(
                            code=item.code,
                            label=item.label,
                            coefficients=item.coefficients,
                            minimum=item.minimum,
                            maximum=item.maximum,
                        )
                        for item in request.linear_constraints
                    ),
                )
            )
        except RuntimeError as error:
            raise QuantGatewayDependencyError(
                "当前部署缺少 WealthQuant 优化器所需的可选运行时。"
            ) from error
        except (TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 组合优化失败，请检查输入与约束。") from error
        return QuantOptimizationResult(
            weights=MappingProxyType(dict(result.weights)),
            annualized_volatility=result.annualized_volatility,
            turnover=result.turnover,
            objective_value=result.objective_value,
            constraint_statuses=MappingProxyType(
                {item.code: item.status for item in result.constraint_evidence}
            ),
            optimizer=result.optimizer,
        )

    def estimate_factor_risk(self, request: QuantFactorRiskRequest) -> QuantFactorRiskResult:
        self.require_compatible()
        from wealth_quant.risk import estimate_linear_factor_risk

        try:
            result = estimate_linear_factor_risk(
                request.asset_returns,
                request.factor_returns,
                ridge=request.ridge,
                minimum_observations=request.minimum_observations,
                annualization_factor=request.annualization_factor,
            )
        except RuntimeError as error:
            raise QuantGatewayDependencyError(
                "当前部署缺少 WealthQuant 因子风险所需的可选运行时。"
            ) from error
        except (TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 因子风险计算失败，请检查输入契约。") from error
        return QuantFactorRiskResult(
            assets=result.assets,
            factors=result.factors,
            exposures=_nested_float_mapping(result.exposures),
            factor_covariance=_nested_float_mapping(result.factor_covariance),
            specific_variance=MappingProxyType(dict(result.specific_variance)),
            asset_covariance=_nested_float_mapping(result.asset_covariance),
            r_squared=MappingProxyType(dict(result.r_squared)),
            observation_count=result.observation_count,
            annualization_factor=result.annualization_factor,
            model_version=result.model_version,
        )

    def screen_vectorbt(self, request: QuantVectorbtScreenRequest) -> QuantVectorbtScreenResult:
        self.require_compatible()
        from wealth_quant.adapters import (
            VectorbtExecutionError,
            VectorbtUnavailableError,
            run_vectorbt_screen,
        )

        try:
            result = run_vectorbt_screen(
                close=request.close,
                entries=request.entries,
                exits=request.exits,
                fees=request.fees,
                frequency=request.frequency,
            )
        except VectorbtUnavailableError as error:
            raise QuantGatewayDependencyError(
                "当前部署缺少 WealthQuant vectorbt 快速筛选运行时。"
            ) from error
        except (VectorbtExecutionError, TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant vectorbt 快速筛选失败。") from error
        return QuantVectorbtScreenResult(
            contract=result.contract,
            engine_version=result.engine_version,
            metrics=MappingProxyType(dict(result.metrics)),
            promotion_eligible=result.promotion_eligible,
        )

    def run_backtest(self, request: QuantBacktestRequest) -> QuantBacktestResult:
        self.require_compatible()
        from wealth_quant.backtest import (
            BacktestSpec,
            EventBacktester,
            MarketBar,
            OrderIntent,
            Side,
        )
        from wealth_quant.data import AssetKey, ContentHash, ContractVersion, DataLayer, SnapshotRef

        dataset = request.spec.dataset
        try:
            result = EventBacktester().run(
                spec=BacktestSpec(
                    backtest_id=request.spec.backtest_id,
                    dataset=SnapshotRef(
                        snapshot_id=dataset.snapshot_id,
                        asset_key=AssetKey(dataset.asset_key),
                        layer=DataLayer(dataset.layer),
                        contract_version=ContractVersion(dataset.contract_version),
                        contract_hash=ContentHash(dataset.contract_hash),
                        manifest_hash=ContentHash(dataset.manifest_hash),
                    ),
                    strategy_name=request.spec.strategy_name,
                    strategy_version=request.spec.strategy_version,
                    start_date=request.spec.start_date,
                    end_date=request.spec.end_date,
                    initial_cash=request.spec.initial_cash,
                    seed=request.spec.seed,
                ),
                bars=tuple(
                    MarketBar(
                        instrument_id=item.instrument_id,
                        trade_date=item.trade_date,
                        open=item.open,
                        close=item.close,
                        volume=item.volume,
                        suspended=item.suspended,
                        upper_limit=item.upper_limit,
                        lower_limit=item.lower_limit,
                        split_factor=item.split_factor,
                        cash_dividend=item.cash_dividend,
                    )
                    for item in request.bars
                ),
                orders=tuple(
                    OrderIntent(
                        order_id=item.order_id,
                        signal_id=item.signal_id,
                        instrument_id=item.instrument_id,
                        side=Side(item.side),
                        quantity=item.quantity,
                        generated_on=item.generated_on,
                        execute_on=item.execute_on,
                    )
                    for item in request.orders
                ),
            )
        except (TypeError, ValueError) as error:
            raise QuantGatewayError("WealthQuant 回测失败，请检查输入契约。") from error
        assert result.result_hash is not None
        return QuantBacktestResult(
            result_hash=str(result.result_hash),
            total_return=result.report.total_return,
            maximum_drawdown=result.report.maximum_drawdown,
            turnover=result.report.turnover,
            fill_count=result.report.fill_count,
            blocked_count=result.report.blocked_count,
            final_equity=result.report.final_equity,
            final_positions=MappingProxyType(dict(result.final_positions)),
            fill_reasons=tuple(
                None if item.reason is None else item.reason.value for item in result.fills
            ),
        )

    def run_pit_signal_backtest(
        self, request: QuantPITSignalBacktestRequest
    ) -> QuantPITSignalBacktestResult:
        """执行 WealthQuant 固定纵向切片；WealthOS 只映射契约与投影结果。"""

        self.require_compatible()
        from wealth_quant import open_quant
        from wealth_quant.backtest import MarketBar
        from wealth_quant.data import DataContract, DataScope
        from wealth_quant.workflow import PITSignalBacktestRequest

        try:
            with open_quant(self._config) as quant:
                result = quant.workflows.run_pit_signal_backtest(
                    PITSignalBacktestRequest(
                        workflow_id=request.workflow_id,
                        source_contract=DataContract.from_dict(request.source_contract),
                        scope=DataScope.from_dict(request.scope),
                        decision_time=request.decision_time,
                        created_at=request.created_at,
                        execution_date=request.execution_date,
                        bars=tuple(
                            MarketBar(
                                instrument_id=item.instrument_id,
                                trade_date=item.trade_date,
                                open=item.open,
                                close=item.close,
                                volume=item.volume,
                                suspended=item.suspended,
                                upper_limit=item.upper_limit,
                                lower_limit=item.lower_limit,
                                split_factor=item.split_factor,
                                cash_dividend=item.cash_dividend,
                            )
                            for item in request.bars
                        ),
                        minimum_history=request.minimum_history,
                        minimum_volume=request.minimum_volume,
                        signal_threshold=request.signal_threshold,
                        order_quantity=request.order_quantity,
                        initial_cash=request.initial_cash,
                    )
                )
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            raise QuantGatewayError(
                "WealthQuant PIT→DatasetSnapshot→信号→T+1 纵向切片失败。"
            ) from error
        backtest = result.backtest
        assert result.workflow_hash is not None and backtest.result_hash is not None
        return QuantPITSignalBacktestResult(
            universe=_snapshot_summary(result.universe.manifest),
            feature=_snapshot_summary(result.feature.manifest),
            dataset=_snapshot_summary(result.dataset.manifest),
            universe_reused=result.universe.reused_existing_manifest,
            feature_reused=result.feature.reused_existing_manifest,
            dataset_reused=result.dataset.reused_existing_manifest,
            universe_query_receipt_hash=str(result.universe_query_receipt_hash),
            feature_query_receipt_hash=str(result.feature_query_receipt_hash),
            signals=tuple(
                QuantSignalResult(
                    signal_id=item.signal_id,
                    instrument_id=item.instrument_id,
                    generated_on=item.generated_on,
                    score=item.score,
                )
                for item in result.signals
            ),
            orders=tuple(
                QuantOrderIntent(
                    order_id=item.order_id,
                    signal_id=item.signal_id,
                    instrument_id=item.instrument_id,
                    side=item.side.value,
                    quantity=item.quantity,
                    generated_on=item.generated_on,
                    execute_on=item.execute_on,
                )
                for item in result.orders
            ),
            backtest=QuantBacktestResult(
                result_hash=str(backtest.result_hash),
                total_return=backtest.report.total_return,
                maximum_drawdown=backtest.report.maximum_drawdown,
                turnover=backtest.report.turnover,
                fill_count=backtest.report.fill_count,
                blocked_count=backtest.report.blocked_count,
                final_equity=backtest.report.final_equity,
                final_positions=MappingProxyType(dict(backtest.final_positions)),
                fill_reasons=tuple(
                    None if item.reason is None else item.reason.value for item in backtest.fills
                ),
            ),
            fill_dates=tuple(item.trade_date for item in backtest.fills),
            workflow_hash=str(result.workflow_hash),
        )


def _nested_float_mapping(
    value: Mapping[str, Mapping[str, float]],
) -> MappingProxyType[str, MappingProxyType[str, float]]:
    return MappingProxyType({key: MappingProxyType(dict(row)) for key, row in value.items()})


def _snapshot_summary(manifest: SnapshotManifest) -> QuantDataSnapshotSummary:
    assert manifest.contract_hash is not None
    assert manifest.manifest_hash is not None
    return QuantDataSnapshotSummary(
        identity=QuantSnapshotIdentity(
            snapshot_id=manifest.snapshot_id,
            asset_key=str(manifest.asset_key),
            layer=manifest.layer.value,
            contract_version=int(manifest.contract_version),
            contract_hash=str(manifest.contract_hash),
            manifest_hash=str(manifest.manifest_hash),
        ),
        disposition=manifest.disposition.value,
        quality_status=manifest.quality.status.value,
        as_of=manifest.as_of,
        created_at=manifest.created_at,
        row_count=sum(item.row_count for item in manifest.partitions),
        partition_count=len(manifest.partitions),
        byte_count=sum(item.byte_count for item in manifest.partitions),
        input_snapshot_ids=tuple(item.snapshot_id for item in manifest.input_snapshots),
        partitions=tuple(
            QuantDataPartitionSummary(
                partition_key=MappingProxyType(dict(partition.partition_key.to_canonical_value())),
                object_hash=str(partition.object_hash),
                schema_hash=str(partition.schema_hash),
                row_count=partition.row_count,
                byte_count=partition.byte_count,
                effective_start=partition.effective_time_range.start,
                effective_end=partition.effective_time_range.end,
                known_start=partition.known_time_range.start,
                known_end=partition.known_time_range.end,
                input_snapshot_ids=tuple(sorted({item.snapshot_id for item in partition.inputs})),
            )
            for partition in manifest.partitions
        ),
    )


def _experiment_result(
    definition: ExperimentDefinition,
) -> QuantExperimentDefinitionResult:
    assert definition.experiment_hash is not None
    return QuantExperimentDefinitionResult(
        experiment_id=definition.experiment_id,
        name=definition.name,
        objective=definition.objective,
        tags=definition.tags,
        created_at=definition.created_at,
        experiment_hash=str(definition.experiment_hash),
    )


def _artifact_result(reference: ArtifactRef) -> QuantArtifactReference:
    return QuantArtifactReference(
        artifact_hash=str(reference.artifact_hash),
        kind=reference.kind.value,
        media_type=reference.media_type,
        byte_count=reference.byte_count,
        locator=reference.locator,
        manifest_hash=str(reference.manifest_hash),
    )


def _artifact_reference(reference: QuantArtifactReference) -> ArtifactRef:
    from wealth_quant.data import ContentHash
    from wealth_quant.experiment import ArtifactKind, ArtifactRef

    return ArtifactRef(
        artifact_hash=ContentHash(reference.artifact_hash),
        kind=ArtifactKind(reference.kind),
        media_type=reference.media_type,
        byte_count=reference.byte_count,
        locator=reference.locator,
        manifest_hash=ContentHash(reference.manifest_hash),
    )


def _research_run_result(record: ResearchRunRecord) -> QuantResearchRunResult:
    assert record.run_hash is not None
    return QuantResearchRunResult(
        run_id=record.spec.run_id,
        experiment_id=record.spec.experiment_id,
        dataset_snapshot_id=record.spec.dataset_snapshot.snapshot_id,
        status=record.status.value,
        run_hash=str(record.run_hash),
        completed_at=record.completed_at,
        metrics=tuple(
            QuantMetricResult(
                name=item.name,
                split=item.split,
                value=item.value,
                direction=item.direction.value,
            )
            for item in record.metrics
        ),
        artifacts=tuple(_artifact_result(item) for item in record.artifacts),
        failure_code=None if record.failure is None else record.failure.code,
        failure_message=None if record.failure is None else record.failure.message,
    )


def _model_registration_result(
    registration: ModelRegistration,
) -> QuantModelRegistrationResult:
    assert registration.registration_hash is not None
    snapshot = registration.dataset_snapshot
    approval = registration.approval
    return QuantModelRegistrationResult(
        model_id=registration.model_id,
        model_version=registration.model_version,
        status=registration.status.value,
        role=registration.role.value,
        validation_status=registration.validation_status.value,
        research_run_id=registration.research_run_id,
        research_run_hash=str(registration.research_run_hash),
        registration_hash=str(registration.registration_hash),
        previous_registration_hash=(
            None
            if registration.previous_registration_hash is None
            else str(registration.previous_registration_hash)
        ),
        created_at=registration.created_at,
        model_artifact=_artifact_result(registration.model_artifact),
        validation_artifact=_artifact_result(registration.validation_artifact),
        dataset_snapshot=QuantSnapshotIdentity(
            snapshot_id=snapshot.snapshot_id,
            asset_key=str(snapshot.asset_key),
            layer=snapshot.layer.value,
            contract_version=int(snapshot.contract_version),
            contract_hash=str(snapshot.contract_hash),
            manifest_hash=str(snapshot.manifest_hash),
        ),
        metrics=tuple(
            QuantMetricResult(
                name=item.name,
                split=item.split,
                value=item.value,
                direction=item.direction.value,
            )
            for item in registration.metrics
        ),
        approval=(
            None
            if approval is None
            else QuantModelApproval(
                actor_ref=approval.actor_ref,
                purpose=approval.purpose,
                approved_at=approval.approved_at,
                valid_until=approval.valid_until,
                rollback_model_version=approval.rollback_model_version,
            )
        ),
    )


def _required_mapping(value: Mapping[str, object], name: str) -> Mapping[str, object]:
    item = value.get(name)
    if not isinstance(item, Mapping):
        raise TypeError(f"{name} 必须是 object。")
    return cast(Mapping[str, object], item)


def _required_string(value: Mapping[str, object], name: str) -> str:
    item = value.get(name)
    if not isinstance(item, str):
        raise TypeError(f"{name} 必须是字符串。")
    return item


def _required_integer(value: Mapping[str, object], name: str) -> int:
    item = value.get(name)
    if isinstance(item, bool) or not isinstance(item, int):
        raise TypeError(f"{name} 必须是整数。")
    return item


def _mapping_sequence(value: object, name: str) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"{name} 必须是 object 数组。")
    if any(not isinstance(item, Mapping) for item in value):
        raise TypeError(f"{name} 必须只包含 object。")
    return tuple(cast(Mapping[str, object], item) for item in value)


def _string_sequence(value: object, name: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"{name} 必须是字符串数组。")
    if any(not isinstance(item, str) for item in value):
        raise TypeError(f"{name} 必须只包含字符串。")
    return tuple(cast(Sequence[str], value))


def _training_dataset(value: Mapping[str, object]) -> TrainingDataset:
    from wealth_quant.data import SnapshotRef
    from wealth_quant.models import TrainingDataset

    return TrainingDataset(
        reference=SnapshotRef.from_dict(_required_mapping(value, "reference")),
        rows=_mapping_sequence(value.get("rows"), "dataset.rows"),
    )


def _qlib_workflow_request(value: Mapping[str, object]) -> QlibWorkflowRequest:
    from wealth_quant.adapters import QlibModelKind, QlibWorkflowRequest

    parameters = value.get("model_parameters", {})
    if not isinstance(parameters, Mapping):
        raise TypeError("workflow.model_parameters 必须是 object。")
    return QlibWorkflowRequest(
        experiment_name=_required_string(value, "experiment_name"),
        model=QlibModelKind(_required_string(value, "model")),
        feature_fields=_string_sequence(value.get("feature_fields"), "feature_fields"),
        label_field=_required_string(value, "label_field"),
        split_field=_required_string(value, "split_field"),
        identity_fields=_string_sequence(value.get("identity_fields"), "identity_fields"),
        model_parameters=cast(Mapping[str, object], parameters),
        purge_sessions=_required_integer(value, "purge_sessions"),
        label_horizon_sessions=_required_integer(value, "label_horizon_sessions"),
    )
