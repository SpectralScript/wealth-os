from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlparse

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_KNOWN_DEVELOPMENT_QUANT_CAPABILITIES = frozenset(
    {
        "data.snapshot_build",
        "data.snapshot_read",
        "research.experiment_registry",
        "research.artifact_read",
        "research.model_training",
        "research.qlib_workflow",
        "backtest.event",
        "backtest.vectorbt_screen",
        "risk.projection",
        "risk.factor",
        "portfolio.optimization",
    }
)


class Settings(BaseSettings):
    app_name: str = "WealthOS API"
    app_version: str = "0.1.0"
    environment: str = Field(default="development", validation_alias="APP_ENV")
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    database_url: str = "sqlite:///./wealth_quant.db"

    jwt_secret_key: str = "dev-only-change-me-please-rotate-before-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "wealth_quant"
    postgres_user: str = "wealth_quant"

    redis_url: str = "redis://localhost:6379/0"
    celery_research_queue: str = "research"
    celery_data_queue: str = "data"
    data_metrics_port: int = 9101
    fx_auto_sync_enabled: bool = True
    fx_auto_sync_lookback_days: int = 45
    instrument_master_auto_sync_enabled: bool = True
    trading_status_auto_sync_enabled: bool = True
    trading_status_auto_sync_lookback_days: int = 7
    celery_task_soft_time_limit_seconds: int = 840
    celery_task_time_limit_seconds: int = 900
    research_job_max_attempts: int = 2
    research_job_stale_after_seconds: int = 300
    strategy_health_scan_enabled: bool = True
    strategy_health_scan_hour: int = 7
    strategy_health_scan_minute: int = 30
    strategy_health_alert_enabled: bool = False
    strategy_health_alert_webhook_url: SecretStr | None = None
    strategy_health_alert_webhook_secret: SecretStr | None = None
    strategy_health_alert_failure_threshold: int = 2
    strategy_health_alert_max_attempts: int = 5
    strategy_health_alert_timeout_seconds: int = 5

    wealth_quant_portfolio_optimization_mode: Literal["legacy", "shadow", "wealth_quant"] = "legacy"
    wealth_quant_production_inventory_status: Literal[
        "BLOCKED_NO_TARGET", "NOT_APPLICABLE_GREENFIELD", "COMPLETE"
    ] = "BLOCKED_NO_TARGET"
    wealth_quant_cutover_authorized: bool = False
    wealth_quant_cutover_approval_reference: str | None = None
    wealth_quant_cutover_evidence_hash: str | None = None
    wealth_quant_development_authority_enabled: bool = False
    wealth_quant_development_authority_capabilities: str = ""
    wealth_quant_development_authority_decision_reference: str | None = None
    wealth_quant_development_authority_evidence_hash: str | None = None
    wealth_quant_runtime_root: str = "/tmp/wealthquant-runtime"
    wealth_quant_qlib_provider_uri: str | None = None
    wealth_quant_qlib_region: Literal["cn", "us"] = "cn"

    artifact_storage_backend: Literal["local", "s3"] = "local"
    artifact_local_root: str = "/tmp/wealthquant-artifacts"
    artifact_s3_endpoint_url: str | None = None
    artifact_s3_region: str = "us-east-1"
    artifact_s3_bucket: str = "wealthquant-artifacts"
    artifact_s3_access_key: str | None = None
    artifact_s3_secret_key: SecretStr | None = None
    artifact_download_limit_bytes: int = 128 * 1024 * 1024
    data_object_public_uri_prefix: str = "https://data-objects.local"
    data_query_cache_root: str = "/tmp/wealthquant-data-query-cache"
    data_vault_url: str | None = None
    data_vault_token: SecretStr | None = None
    data_vault_timeout_seconds: int = 5
    data_source_credential_secret: SecretStr | None = None
    data_query_receipt_signing_secret: SecretStr | None = None
    document_archive_enabled: bool = False
    document_archive_allowed_hosts: str = ""
    document_archive_max_bytes: int = 16 * 1024 * 1024
    document_archive_timeout_seconds: int = 10
    document_archive_max_attempts: int = 3
    document_archive_retry_minutes: int = 30
    document_extraction_timeout_seconds: int = 20
    document_extraction_max_pages: int = 300
    document_extraction_max_chars: int = 1_000_000
    document_extraction_max_attempts: int = 2

    tushare_token: str | None = None
    tushare_base_url: str = "https://api.tushare.pro"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_origin_regex(self) -> str | None:
        """开发环境允许任意本机回环端口，部署环境仍使用精确白名单。"""

        if self.environment != "development":
            return None
        return r"^https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$"

    @property
    def allowed_document_archive_hosts(self) -> frozenset[str]:
        return frozenset(
            host.strip() for host in self.document_archive_allowed_hosts.split(",") if host.strip()
        )

    @property
    def development_quant_authority_capabilities(self) -> frozenset[str]:
        return frozenset(
            item.strip()
            for item in self.wealth_quant_development_authority_capabilities.split(",")
            if item.strip()
        )

    @model_validator(mode="after")
    def validate_celery_time_limits(self) -> Self:
        runtime_root = Path(self.wealth_quant_runtime_root).expanduser()
        if not self.wealth_quant_runtime_root.strip() or runtime_root == Path(runtime_root.anchor):
            raise ValueError("WEALTH_QUANT_RUNTIME_ROOT 不能为空或指向文件系统根目录。")
        if (
            self.wealth_quant_qlib_provider_uri is not None
            and not self.wealth_quant_qlib_provider_uri.strip()
        ):
            raise ValueError("WEALTH_QUANT_QLIB_PROVIDER_URI 不能是空白字符串。")
        if (
            self.wealth_quant_production_inventory_status == "NOT_APPLICABLE_GREENFIELD"
            and self.environment != "development"
        ):
            raise ValueError(
                "NOT_APPLICABLE_GREENFIELD 仅允许从未部署 staging/production 的 development 环境。"
            )
        if self.wealth_quant_portfolio_optimization_mode == "wealth_quant":
            if self.wealth_quant_production_inventory_status == "BLOCKED_NO_TARGET":
                raise ValueError("WealthQuant 权威切换前必须完成生产只读盘点或冻结绿地决策。")
            if not self.wealth_quant_cutover_authorized:
                raise ValueError("WealthQuant 权威切换必须取得显式授权。")
            if not self.wealth_quant_cutover_approval_reference:
                raise ValueError("WealthQuant 权威切换必须记录审批引用。")
            if not _is_sha256(self.wealth_quant_cutover_evidence_hash):
                raise ValueError("WealthQuant 权威切换必须绑定有效的 shadow 证据报告哈希。")
        if self.wealth_quant_development_authority_enabled:
            if self.environment != "development":
                raise ValueError("development 权威清单只能在 APP_ENV=development 时启用。")
            if self.wealth_quant_production_inventory_status != "NOT_APPLICABLE_GREENFIELD":
                raise ValueError("development 权威切换必须绑定绿地盘点决策。")
            configured_capabilities = self.development_quant_authority_capabilities
            unknown_capabilities = sorted(
                configured_capabilities - _KNOWN_DEVELOPMENT_QUANT_CAPABILITIES
            )
            if not configured_capabilities:
                raise ValueError("development 权威切换必须配置至少一个能力。")
            if unknown_capabilities:
                raise ValueError(
                    "development 权威清单包含未知能力：" + ",".join(unknown_capabilities)
                )
            if not self.wealth_quant_development_authority_decision_reference:
                raise ValueError("development 权威切换必须记录决策引用。")
            if not _is_sha256(self.wealth_quant_development_authority_evidence_hash):
                raise ValueError("development 权威切换必须绑定有效的决策证据哈希。")
        if self.celery_task_soft_time_limit_seconds < 1:
            raise ValueError("CELERY_TASK_SOFT_TIME_LIMIT_SECONDS 必须大于 0。")
        if self.celery_task_time_limit_seconds <= self.celery_task_soft_time_limit_seconds:
            raise ValueError("CELERY_TASK_TIME_LIMIT_SECONDS 必须大于软超时。")
        if not 1024 <= self.data_metrics_port <= 65535:
            raise ValueError("DATA_METRICS_PORT 必须在 1024 到 65535 之间。")
        if not 14 <= self.fx_auto_sync_lookback_days <= 365:
            raise ValueError("FX_AUTO_SYNC_LOOKBACK_DAYS 必须位于 14 到 365 之间。")
        if not 1 <= self.trading_status_auto_sync_lookback_days <= 31:
            raise ValueError("TRADING_STATUS_AUTO_SYNC_LOOKBACK_DAYS 必须位于 1 到 31 之间。")
        if self.research_job_max_attempts < 1:
            raise ValueError("RESEARCH_JOB_MAX_ATTEMPTS 必须大于 0。")
        if self.research_job_stale_after_seconds < 30:
            raise ValueError("RESEARCH_JOB_STALE_AFTER_SECONDS 不能小于 30。")
        if not 0 <= self.strategy_health_scan_hour <= 23:
            raise ValueError("STRATEGY_HEALTH_SCAN_HOUR 必须位于 0 到 23 之间。")
        if not 0 <= self.strategy_health_scan_minute <= 59:
            raise ValueError("STRATEGY_HEALTH_SCAN_MINUTE 必须位于 0 到 59 之间。")
        if not 2 <= self.strategy_health_alert_failure_threshold <= 30:
            raise ValueError("STRATEGY_HEALTH_ALERT_FAILURE_THRESHOLD 必须位于 2 到 30 之间。")
        if not 1 <= self.strategy_health_alert_max_attempts <= 10:
            raise ValueError("STRATEGY_HEALTH_ALERT_MAX_ATTEMPTS 必须位于 1 到 10 之间。")
        if not 1 <= self.strategy_health_alert_timeout_seconds <= 30:
            raise ValueError("STRATEGY_HEALTH_ALERT_TIMEOUT_SECONDS 必须位于 1 到 30 之间。")
        alert_url = (
            self.strategy_health_alert_webhook_url.get_secret_value()
            if self.strategy_health_alert_webhook_url
            else None
        )
        alert_secret = (
            self.strategy_health_alert_webhook_secret.get_secret_value()
            if self.strategy_health_alert_webhook_secret
            else None
        )
        if bool(alert_url) != bool(alert_secret):
            raise ValueError("策略健康告警 webhook 地址与验签密钥必须成对配置。")
        if self.strategy_health_alert_enabled and not alert_url:
            raise ValueError("启用策略健康外部告警时必须配置 webhook 地址与验签密钥。")
        if alert_url:
            parsed_alert_url = urlparse(alert_url)
            if (
                parsed_alert_url.scheme not in {"http", "https"}
                or not parsed_alert_url.netloc
                or parsed_alert_url.username is not None
                or parsed_alert_url.password is not None
                or parsed_alert_url.query
                or parsed_alert_url.fragment
            ):
                raise ValueError("策略健康告警 webhook 必须是无凭证、查询和片段的 HTTP(S) 地址。")
            if self.environment == "production" and parsed_alert_url.scheme != "https":
                raise ValueError("生产环境策略健康告警 webhook 必须使用 HTTPS。")
        if alert_secret is not None and len(alert_secret) < 32:
            raise ValueError("策略健康告警 webhook 验签密钥长度必须至少为 32 个字符。")
        if self.artifact_download_limit_bytes < 1024:
            raise ValueError("ARTIFACT_DOWNLOAD_LIMIT_BYTES 不能小于 1024。")
        data_object_uri = urlparse(self.data_object_public_uri_prefix)
        if (
            data_object_uri.scheme != "https"
            or not data_object_uri.netloc
            or data_object_uri.username is not None
            or data_object_uri.password is not None
            or data_object_uri.query
            or data_object_uri.fragment
        ):
            raise ValueError("DATA_OBJECT_PUBLIC_URI_PREFIX 必须是无凭证的 HTTPS 地址。")
        if not 1 <= self.data_vault_timeout_seconds <= 30:
            raise ValueError("DATA_VAULT_TIMEOUT_SECONDS 必须在 1 到 30 之间。")
        if self.data_vault_url is not None:
            vault_url = urlparse(self.data_vault_url)
            if (
                vault_url.scheme != "https"
                or not vault_url.netloc
                or vault_url.username is not None
                or vault_url.password is not None
                or vault_url.query
                or vault_url.fragment
            ):
                raise ValueError("DATA_VAULT_URL 必须是无凭证的 HTTPS 根地址。")
        if bool(self.data_vault_url) != bool(self.data_vault_token):
            raise ValueError("DATA_VAULT_URL 与 DATA_VAULT_TOKEN 必须成对配置。")
        signing_secret = (
            self.data_query_receipt_signing_secret.get_secret_value()
            if self.data_query_receipt_signing_secret
            else None
        )
        if signing_secret is not None and len(signing_secret) < 32:
            raise ValueError("DATA_QUERY_RECEIPT_SIGNING_SECRET 长度必须至少为 32。")
        archive_hosts = self.allowed_document_archive_hosts
        if self.document_archive_enabled and not archive_hosts:
            raise ValueError("启用原文归档时必须配置 DOCUMENT_ARCHIVE_ALLOWED_HOSTS。")
        for host in archive_hosts:
            parsed_archive_host = urlparse(f"https://{host}")
            if (
                parsed_archive_host.hostname != host
                or parsed_archive_host.port is not None
                or host != host.lower()
            ):
                raise ValueError("DOCUMENT_ARCHIVE_ALLOWED_HOSTS 只能包含小写纯主机名。")
        if not 1024 <= self.document_archive_max_bytes <= 64 * 1024 * 1024:
            raise ValueError("DOCUMENT_ARCHIVE_MAX_BYTES 必须位于 1 KiB 到 64 MiB 之间。")
        if not 1 <= self.document_archive_timeout_seconds <= 60:
            raise ValueError("DOCUMENT_ARCHIVE_TIMEOUT_SECONDS 必须位于 1 到 60 秒之间。")
        if not 1 <= self.document_archive_max_attempts <= 10:
            raise ValueError("DOCUMENT_ARCHIVE_MAX_ATTEMPTS 必须位于 1 到 10 之间。")
        if not 1 <= self.document_archive_retry_minutes <= 1440:
            raise ValueError("DOCUMENT_ARCHIVE_RETRY_MINUTES 必须位于 1 到 1440 分钟之间。")
        if not 1 <= self.document_extraction_timeout_seconds <= 120:
            raise ValueError("DOCUMENT_EXTRACTION_TIMEOUT_SECONDS 必须位于 1 到 120 秒之间。")
        if not 1 <= self.document_extraction_max_pages <= 1000:
            raise ValueError("DOCUMENT_EXTRACTION_MAX_PAGES 必须位于 1 到 1000 之间。")
        if not 1000 <= self.document_extraction_max_chars <= 5_000_000:
            raise ValueError("DOCUMENT_EXTRACTION_MAX_CHARS 必须位于 1000 到 5000000 之间。")
        if not 1 <= self.document_extraction_max_attempts <= 5:
            raise ValueError("DOCUMENT_EXTRACTION_MAX_ATTEMPTS 必须位于 1 到 5 之间。")
        if (
            self.data_source_credential_secret is not None
            and len(self.data_source_credential_secret.get_secret_value()) < 32
        ):
            raise ValueError("DATA_SOURCE_CREDENTIAL_SECRET 长度必须至少为 32 个字符。")
        if self.artifact_storage_backend == "s3":
            if not self.artifact_s3_endpoint_url:
                raise ValueError("S3 制品存储必须配置 ARTIFACT_S3_ENDPOINT_URL。")
            if not self.artifact_s3_bucket:
                raise ValueError("S3 制品存储必须配置 ARTIFACT_S3_BUCKET。")
            if not self.artifact_s3_access_key or not self.artifact_s3_secret_key:
                raise ValueError("S3 制品存储必须配置访问凭证。")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def _is_sha256(value: str | None) -> bool:
    if value is None or not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    return len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)
