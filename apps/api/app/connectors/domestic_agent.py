from __future__ import annotations

import os
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field, SecretStr

from app.api.error_handlers import register_api_error_handlers
from app.schemas.broker import BrokerAccountSnapshotCreate, BrokerSnapshotCoverage

DomesticProviderCode = Literal["qmt", "ptrade"]

_FORBIDDEN_PROCESS_ENVIRONMENT = frozenset(
    {
        "DATABASE_URL",
        "JWT_SECRET_KEY",
        "REDIS_URL",
        "BROKER_CREDENTIAL_MASTER_KEYS",
        "BROKER_CREDENTIAL_CURRENT_KEY_ID",
        "BROKER_CONNECTION_WEBHOOK_SECRETS",
        "BROKER_EVENT_WEBHOOK_SECRET",
        "RESEARCH_SANDBOX_GATEWAY_TOKEN",
        "STRATEGY_HEALTH_ALERT_WEBHOOK_SECRET",
        "TUSHARE_TOKEN",
    }
)
_FORBIDDEN_PROCESS_ENVIRONMENT_PREFIXES = (
    "ARTIFACT_",
    "CELERY_",
    "POSTGRES_",
    "RESEARCH_",
)


class DomesticConnectorError(RuntimeError):
    """国内券商 connector 无法证明 SDK、账户或快照覆盖可信。"""


@dataclass(frozen=True)
class DomesticConnectorSettings:
    provider_code: DomesticProviderCode
    internal_token: SecretStr
    allowed_accounts: frozenset[str]

    def __post_init__(self) -> None:
        if len(self.internal_token.get_secret_value()) < 32:
            raise DomesticConnectorError("connector 内部 token 长度必须至少为 32 个字符。")
        if not self.allowed_accounts:
            raise DomesticConnectorError("connector 必须配置至少一个外部账户白名单。")
        if any(
            not account.strip() or account != account.strip() or len(account) > 160
            for account in self.allowed_accounts
        ):
            raise DomesticConnectorError("connector 外部账户白名单包含无效账户。")

    @classmethod
    def from_env(
        cls,
        provider_code: DomesticProviderCode,
        *,
        environ: Mapping[str, str] | None = None,
    ) -> DomesticConnectorSettings:
        source = os.environ if environ is None else environ
        forbidden = sorted(
            name
            for name, value in source.items()
            if value.strip()
            and (
                name in _FORBIDDEN_PROCESS_ENVIRONMENT
                or name.startswith(_FORBIDDEN_PROCESS_ENVIRONMENT_PREFIXES)
            )
        )
        if forbidden:
            raise DomesticConnectorError(
                "connector 进程禁止注入核心系统密钥或数据访问变量：" + "、".join(forbidden) + "。"
            )
        prefix = provider_code.upper()
        token = source.get(f"{prefix}_CONNECTOR_INTERNAL_TOKEN", "")
        accounts = frozenset(
            account.strip()
            for account in source.get(f"{prefix}_CONNECTOR_ALLOWED_ACCOUNTS", "").split(",")
            if account.strip()
        )
        return cls(
            provider_code=provider_code,
            internal_token=SecretStr(token),
            allowed_accounts=accounts,
        )


class DomesticProviderHealth(BaseModel):
    provider_code: DomesticProviderCode
    sdk_loaded: bool
    logged_in: bool
    available_accounts: list[str] = Field(default_factory=list)
    verified_coverage: BrokerSnapshotCoverage = Field(
        default_factory=lambda: BrokerSnapshotCoverage(
            cash=False,
            positions=False,
            orders=False,
            executions=False,
        )
    )
    detail: str

    @property
    def ready(self) -> bool:
        return self.sdk_loaded and self.logged_in


@dataclass(frozen=True)
class DomesticSnapshotResult:
    external_account_id: str
    snapshot: BrokerAccountSnapshotCreate
    verified_coverage: BrokerSnapshotCoverage


class DomesticSnapshotProvider(Protocol):
    def health(self) -> DomesticProviderHealth:
        """返回 SDK 登录、可见账户与已验证覆盖域，不返回任何凭证。"""

    def get_snapshot(self, external_account_id: str) -> DomesticSnapshotResult:
        """从供应商 SDK 读取并归一化一个账户快照。"""


class UnavailableDomesticSnapshotProvider:
    def __init__(self, provider_code: DomesticProviderCode) -> None:
        self._provider_code = provider_code

    def health(self) -> DomesticProviderHealth:
        return DomesticProviderHealth(
            provider_code=self._provider_code,
            sdk_loaded=False,
            logged_in=False,
            detail="尚未安装并验收供应商 SDK bridge。",
        )

    def get_snapshot(self, external_account_id: str) -> DomesticSnapshotResult:
        del external_account_id
        raise DomesticConnectorError("供应商 SDK bridge 尚未可用。")


class DomesticConnectorHealthRead(BaseModel):
    service: str
    provider_code: DomesticProviderCode
    status: Literal["OK"]
    allowed_account_count: int
    visible_account_count: int
    verified_coverage: BrokerSnapshotCoverage


SettingsFactory = Callable[[], DomesticConnectorSettings]
ProviderFactory = Callable[[], DomesticSnapshotProvider]


def create_domestic_connector_app(
    *,
    provider_code: DomesticProviderCode,
    settings_factory: SettingsFactory,
    provider_factory: ProviderFactory,
) -> FastAPI:
    app = FastAPI(
        title=f"WealthQuant {provider_code.upper()} Connector",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    register_api_error_handlers(app)

    def require_internal_token(
        authorization: Annotated[str | None, Header()] = None,
    ) -> None:
        try:
            connector_settings = settings_factory()
        except DomesticConnectorError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="国内券商 connector 尚未完成安全配置。",
            ) from exc
        supplied = ""
        if authorization and authorization.startswith("Bearer "):
            supplied = authorization.removeprefix("Bearer ")
        expected = connector_settings.internal_token.get_secret_value()
        if not supplied or not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="国内券商 connector 认证失败。",
                headers={"WWW-Authenticate": "Bearer"},
            )

    def require_allowed_account(external_account_id: str) -> DomesticConnectorSettings:
        connector_settings = settings_factory()
        if external_account_id not in connector_settings.allowed_accounts:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="目标账户不在 connector 白名单内。",
            )
        return connector_settings

    def checked_provider_health(
        connector_settings: DomesticConnectorSettings,
    ) -> DomesticProviderHealth:
        if connector_settings.provider_code != provider_code:
            raise DomesticConnectorError("connector 配置的供应商身份不匹配。")
        provider_health = provider_factory().health()
        if provider_health.provider_code != provider_code:
            raise DomesticConnectorError("SDK bridge 返回了错误的供应商身份。")
        if not provider_health.ready:
            raise DomesticConnectorError(provider_health.detail)
        visible_accounts = set(provider_health.available_accounts)
        if not connector_settings.allowed_accounts.issubset(visible_accounts):
            raise DomesticConnectorError("SDK 当前可见账户未完整覆盖 connector 白名单。")
        return provider_health

    @app.get("/health", response_model=DomesticConnectorHealthRead)
    def health() -> DomesticConnectorHealthRead:
        try:
            connector_settings = settings_factory()
            provider_health = checked_provider_health(connector_settings)
        except DomesticConnectorError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        return DomesticConnectorHealthRead(
            service=f"wealthquant-{provider_code}-connector",
            provider_code=provider_code,
            status="OK",
            allowed_account_count=len(connector_settings.allowed_accounts),
            visible_account_count=len(provider_health.available_accounts),
            verified_coverage=provider_health.verified_coverage,
        )

    @app.get(
        "/v1/accounts/{external_account_id}/snapshot",
        response_model=BrokerAccountSnapshotCreate,
        dependencies=[Depends(require_internal_token)],
    )
    def get_account_snapshot(
        external_account_id: str,
    ) -> BrokerAccountSnapshotCreate:
        try:
            connector_settings = require_allowed_account(external_account_id)
            provider_health = checked_provider_health(connector_settings)
            result = provider_factory().get_snapshot(external_account_id)
            _validate_snapshot_result(
                expected_account_id=external_account_id,
                result=result,
                health=provider_health,
            )
            return result.snapshot
        except HTTPException:
            raise
        except DomesticConnectorError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

    return app


def _validate_snapshot_result(
    *,
    expected_account_id: str,
    result: DomesticSnapshotResult,
    health: DomesticProviderHealth,
) -> None:
    if result.external_account_id != expected_account_id:
        raise DomesticConnectorError("SDK bridge 返回的账户身份与请求不一致。")
    if result.snapshot.as_of.tzinfo is None:
        raise DomesticConnectorError("SDK bridge 返回的快照时间缺少明确时区。")
    for domain in ("cash", "positions", "orders", "executions"):
        snapshot_claim = getattr(result.snapshot.coverage, domain)
        result_verified = getattr(result.verified_coverage, domain)
        health_verified = getattr(health.verified_coverage, domain)
        if snapshot_claim and not (result_verified and health_verified):
            raise DomesticConnectorError(f"SDK bridge 未证明 {domain} 的完整覆盖。")
