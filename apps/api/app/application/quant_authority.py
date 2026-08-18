"""development 环境的 WealthQuant 能力权威决策。"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

from app.application.quant_gateway import QuantCompatibilityReport, QuantGateway
from app.application.quant_shadow import QuantCapability, QuantCapabilityMode
from app.core.config import Settings


class QuantAuthorityBlockedError(RuntimeError):
    """能力未被 development 权威清单授权或运行时不满足。"""


class QuantLegacyEndpointSupersededError(RuntimeError):
    """旧量化执行入口已被 development 权威清单替代。"""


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
    enabled: bool
    decision_reference: str | None
    evidence_hash: str | None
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
        QuantCapability.LEGACY_IMPORT_PLAN: "compatibility.legacy_readonly",
    }
)

_OPTIONAL_DEPENDENCIES = MappingProxyType(
    {
        QuantCapability.QLIB_WORKFLOW: ("qlib",),
        QuantCapability.VECTORBT_SCREEN: ("vectorbt",),
        QuantCapability.PORTFOLIO_OPTIMIZATION: ("cvxpy",),
    }
)

DEVELOPMENT_AUTHORITY_CAPABILITIES = tuple(
    capability
    for capability in QuantCapability
    if capability is not QuantCapability.LEGACY_IMPORT_PLAN
)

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
        schema_version="wealth-os.quant-development-authority/v1",
        environment=settings.environment,
        enabled=settings.wealth_quant_development_authority_enabled,
        decision_reference=(settings.wealth_quant_development_authority_decision_reference),
        evidence_hash=settings.wealth_quant_development_authority_evidence_hash,
        package_version=compatibility.package_version,
        public_api_version=compatibility.public_api_version,
        compatible=compatibility.compatible,
        capabilities=tuple(
            _assess_capability(settings, compatibility, capability)
            for capability in DEVELOPMENT_AUTHORITY_CAPABILITIES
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
            f"{capability.value} 未取得可执行的 development 权威：" + "；".join(assessment.blockers)
        )
    return assessment


def effective_capability_mode(
    settings: Settings,
    capability: QuantCapability,
    configured_mode: QuantCapabilityMode,
) -> QuantCapabilityMode:
    """development 清单优先；未启用时保留 M6.4 原有单能力策略。"""

    if (
        settings.environment == "development"
        and settings.wealth_quant_development_authority_enabled
        and capability.value in settings.development_quant_authority_capabilities
    ):
        return QuantCapabilityMode.WEALTH_QUANT
    return configured_mode


def reject_superseded_legacy_entrypoint(
    settings: Settings,
    capability: QuantCapability,
) -> None:
    """切换后禁止重开同能力旧执行路径，避免静默回退和双写。"""

    if (
        settings.environment == "development"
        and settings.wealth_quant_development_authority_enabled
        and capability.value in settings.development_quant_authority_capabilities
    ):
        raise QuantLegacyEndpointSupersededError(
            f"{capability.value} 已由 WealthQuant 权威执行；"
            "旧入口仅保留历史结果读取，请改用 /api/v1/quant。"
        )


def _assess_capability(
    settings: Settings,
    compatibility: QuantCompatibilityReport,
    capability: QuantCapability,
) -> QuantCapabilityAuthority:
    blockers: list[str] = []
    selected = (
        settings.environment == "development"
        and settings.wealth_quant_development_authority_enabled
        and capability.value in settings.development_quant_authority_capabilities
    )
    if settings.environment != "development":
        blockers.append("仅允许 APP_ENV=development")
    if not settings.wealth_quant_development_authority_enabled:
        blockers.append("development 权威总开关未启用")
    if capability.value not in settings.development_quant_authority_capabilities:
        blockers.append("能力未进入显式权威清单")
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
        selected_backend="wealth_quant" if selected else "legacy_or_unassigned",
        ready=selected and not blockers,
        blockers=tuple(blockers),
        required_public_capability=required_public_capability,
        required_optional_dependencies=required_dependencies,
    )
