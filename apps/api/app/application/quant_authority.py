"""WealthOS 的单一量化权威声明与运行时预检。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Literal

from app.application.quant_gateway import QuantCompatibilityReport, QuantGateway
from app.core.config import Settings


class QuantCapability(StrEnum):
    """WealthOS 允许经 QuantGateway 消费的 WealthQuant 公共能力。"""

    DATA_SNAPSHOT_BUILD = "data.snapshot_build"
    DATA_SNAPSHOT_READ = "data.snapshot_read"
    EXPERIMENT_REGISTRY = "research.experiment_registry"
    ARTIFACT_READ = "research.artifact_read"
    MODEL_TRAINING = "research.model_training"
    QLIB_WORKFLOW = "research.qlib_workflow"
    EVENT_BACKTEST = "backtest.event"
    VECTORBT_SCREEN = "backtest.vectorbt_screen"
    RISK_PROJECTION = "risk.projection"
    FACTOR_RISK = "risk.factor"
    PORTFOLIO_OPTIMIZATION = "portfolio.optimization"


class QuantAuthorityBlockedError(RuntimeError):
    """WealthQuant 公共契约或运行时依赖不满足；不得回退到平台实现。"""


@dataclass(frozen=True, slots=True)
class QuantCapabilityAuthority:
    capability: QuantCapability
    selected_backend: str
    ready: bool
    blockers: tuple[str, ...]
    required_public_capability: str
    required_optional_dependencies: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QuantAuthorityReport:
    schema_version: str
    environment: str
    authority: Literal["wealth_quant"]
    package_version: str
    public_api_version: str
    compatible: bool
    capabilities: tuple[QuantCapabilityAuthority, ...]
    excluded_platform_responsibilities: tuple[str, ...]


_PUBLIC_CAPABILITY = MappingProxyType(
    {
        QuantCapability.DATA_SNAPSHOT_BUILD: "data.l1_l4",
        QuantCapability.DATA_SNAPSHOT_READ: "data.l1_l4",
        QuantCapability.EXPERIMENT_REGISTRY: "experiment.local",
        QuantCapability.ARTIFACT_READ: "runtime.facade",
        QuantCapability.MODEL_TRAINING: "models.ridge",
        QuantCapability.QLIB_WORKFLOW: "research.qlib_native",
        QuantCapability.EVENT_BACKTEST: "backtest.event",
        QuantCapability.VECTORBT_SCREEN: "backtest.vectorbt_screen",
        QuantCapability.RISK_PROJECTION: "risk.covariance",
        QuantCapability.FACTOR_RISK: "risk.factor",
        QuantCapability.PORTFOLIO_OPTIMIZATION: "portfolio.cvxpy",
    }
)

_OPTIONAL_DEPENDENCIES = MappingProxyType(
    {
        QuantCapability.QLIB_WORKFLOW: ("qlib",),
        QuantCapability.VECTORBT_SCREEN: ("vectorbt",),
        QuantCapability.PORTFOLIO_OPTIMIZATION: ("cvxpy",),
    }
)

QUANT_AUTHORITY_CAPABILITIES = tuple(QuantCapability)

EXCLUDED_PLATFORM_RESPONSIBILITIES = (
    "外部数据源凭证、授权、调度和资产目录",
    "任意 Python 源码沙箱与平台研究编排",
    "用户、权限、任务、审计、组合账本和业务决策事实",
    "候选模型人工采用、调仓审批、订单和券商写入",
)


def build_quant_authority_report(
    settings: Settings,
    gateway: QuantGateway,
) -> QuantAuthorityReport:
    compatibility = gateway.compatibility()
    return QuantAuthorityReport(
        schema_version="wealth-os.quant-authority/v2",
        environment=settings.environment,
        authority="wealth_quant",
        package_version=compatibility.package_version,
        public_api_version=compatibility.public_api_version,
        compatible=compatibility.compatible,
        capabilities=tuple(
            _assess_capability(settings, compatibility, capability)
            for capability in QUANT_AUTHORITY_CAPABILITIES
        ),
        excluded_platform_responsibilities=EXCLUDED_PLATFORM_RESPONSIBILITIES,
    )


def require_quant_authority(
    settings: Settings,
    gateway: QuantGateway,
    capability: QuantCapability,
) -> QuantCapabilityAuthority:
    assessment = _assess_capability(settings, gateway.compatibility(), capability)
    if not assessment.ready:
        raise QuantAuthorityBlockedError(
            f"{capability.value} 的 WealthQuant 权威运行时不可用："
            + "；".join(assessment.blockers)
        )
    return assessment


def _assess_capability(
    settings: Settings,
    compatibility: QuantCompatibilityReport,
    capability: QuantCapability,
) -> QuantCapabilityAuthority:
    blockers: list[str] = []
    if not compatibility.compatible:
        blockers.append("WealthQuant public/v1 兼容预检失败")

    required_public_capability = _PUBLIC_CAPABILITY[capability]
    if required_public_capability not in compatibility.capabilities:
        blockers.append(f"缺少公共能力 {required_public_capability}")
    required_dependencies = _OPTIONAL_DEPENDENCIES.get(capability, ())
    for dependency in required_dependencies:
        if not compatibility.optional_dependencies.get(dependency, False):
            blockers.append(f"可选依赖 {dependency} 不可用")
    if capability is QuantCapability.QLIB_WORKFLOW and not settings.wealth_quant_qlib_provider_uri:
        blockers.append("未配置 WEALTH_QUANT_QLIB_PROVIDER_URI")

    return QuantCapabilityAuthority(
        capability=capability,
        selected_backend="wealth_quant",
        ready=not blockers,
        blockers=tuple(blockers),
        required_public_capability=required_public_capability,
        required_optional_dependencies=required_dependencies,
    )
