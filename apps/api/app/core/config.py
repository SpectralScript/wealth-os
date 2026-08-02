from functools import lru_cache
from typing import Literal, Self
from urllib.parse import urlparse

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.security.broker_vault import BrokerVaultError, decode_master_key


class Settings(BaseSettings):
    app_name: str = "WealthQuant API"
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
    celery_broker_queue: str = "broker"
    broker_reconciliation_scan_interval_seconds: int = 900
    broker_fx_scan_interval_seconds: int = 15
    fx_auto_sync_enabled: bool = True
    fx_auto_sync_lookback_days: int = 45
    instrument_master_auto_sync_enabled: bool = True
    trading_status_auto_sync_enabled: bool = True
    trading_status_auto_sync_lookback_days: int = 7
    celery_task_soft_time_limit_seconds: int = 840
    celery_task_time_limit_seconds: int = 900
    research_sandbox_backend: Literal["subprocess", "gateway"] = "subprocess"
    research_execution_enabled: bool = False
    research_environment_id: str = "wealthquant-python-research-v1"
    research_sandbox_gateway_url: str | None = None
    research_sandbox_gateway_token: str | None = None
    research_sandbox_timeout_seconds: int = 120
    research_sandbox_cpu_seconds: int = 120
    research_sandbox_memory_mb: int = 1024
    research_sandbox_input_limit_bytes: int = 64 * 1024 * 1024
    research_sandbox_output_limit_bytes: int = 16 * 1024 * 1024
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

    broker_live_trading_enabled: bool = False
    broker_event_webhook_secret: SecretStr | None = None
    broker_connection_webhook_secrets: dict[str, list[SecretStr]] = Field(default_factory=dict)
    broker_event_webhook_tolerance_seconds: int = 300
    broker_connector_endpoints: dict[str, str] = Field(default_factory=dict)
    broker_connector_tokens: dict[str, SecretStr] = Field(default_factory=dict)
    broker_connector_timeout_seconds: int = 15
    broker_connector_response_limit_bytes: int = 4 * 1024 * 1024
    broker_credential_master_keys: dict[str, SecretStr] = Field(default_factory=dict)
    broker_credential_current_key_id: str | None = None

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
    def allowed_document_archive_hosts(self) -> frozenset[str]:
        return frozenset(
            host.strip() for host in self.document_archive_allowed_hosts.split(",") if host.strip()
        )

    @model_validator(mode="after")
    def validate_celery_time_limits(self) -> Self:
        if self.celery_task_soft_time_limit_seconds < 1:
            raise ValueError("CELERY_TASK_SOFT_TIME_LIMIT_SECONDS 必须大于 0。")
        if self.celery_task_time_limit_seconds <= self.celery_task_soft_time_limit_seconds:
            raise ValueError("CELERY_TASK_TIME_LIMIT_SECONDS 必须大于软超时。")
        if not 1024 <= self.data_metrics_port <= 65535:
            raise ValueError("DATA_METRICS_PORT 必须在 1024 到 65535 之间。")
        if self.broker_reconciliation_scan_interval_seconds < 60:
            raise ValueError("BROKER_RECONCILIATION_SCAN_INTERVAL_SECONDS 不能小于 60。")
        if self.broker_fx_scan_interval_seconds < 5:
            raise ValueError("BROKER_FX_SCAN_INTERVAL_SECONDS 不能小于 5。")
        if not 14 <= self.fx_auto_sync_lookback_days <= 365:
            raise ValueError("FX_AUTO_SYNC_LOOKBACK_DAYS 必须位于 14 到 365 之间。")
        if not 1 <= self.trading_status_auto_sync_lookback_days <= 31:
            raise ValueError("TRADING_STATUS_AUTO_SYNC_LOOKBACK_DAYS 必须位于 1 到 31 之间。")
        if self.research_sandbox_timeout_seconds < 1:
            raise ValueError("RESEARCH_SANDBOX_TIMEOUT_SECONDS 必须大于 0。")
        if self.research_sandbox_backend == "gateway":
            if not self.research_sandbox_gateway_url:
                raise ValueError("gateway 沙箱必须配置 RESEARCH_SANDBOX_GATEWAY_URL。")
            if not self.research_sandbox_gateway_token:
                raise ValueError("gateway 沙箱必须配置 RESEARCH_SANDBOX_GATEWAY_TOKEN。")
            if len(self.research_sandbox_gateway_token) < 32:
                raise ValueError("RESEARCH_SANDBOX_GATEWAY_TOKEN 长度必须至少为 32 个字符。")
        if self.research_sandbox_cpu_seconds < 1:
            raise ValueError("RESEARCH_SANDBOX_CPU_SECONDS 必须大于 0。")
        if self.research_sandbox_memory_mb < 256:
            raise ValueError("RESEARCH_SANDBOX_MEMORY_MB 不能小于 256。")
        if self.research_sandbox_input_limit_bytes < 1024:
            raise ValueError("RESEARCH_SANDBOX_INPUT_LIMIT_BYTES 不能小于 1024。")
        if self.research_sandbox_output_limit_bytes < 1024:
            raise ValueError("RESEARCH_SANDBOX_OUTPUT_LIMIT_BYTES 不能小于 1024。")
        if self.research_job_max_attempts < 1:
            raise ValueError("RESEARCH_JOB_MAX_ATTEMPTS 必须大于 0。")
        if self.research_job_stale_after_seconds < 30:
            raise ValueError("RESEARCH_JOB_STALE_AFTER_SECONDS 不能小于 30。")
        if self.research_job_stale_after_seconds <= self.research_sandbox_timeout_seconds + 30:
            raise ValueError("RESEARCH_JOB_STALE_AFTER_SECONDS 必须比沙箱墙钟上限至少多 30 秒。")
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
        if self.broker_event_webhook_tolerance_seconds < 30:
            raise ValueError("BROKER_EVENT_WEBHOOK_TOLERANCE_SECONDS 不能小于 30。")
        for connection_id, secrets in self.broker_connection_webhook_secrets.items():
            if not connection_id.strip():
                raise ValueError("BROKER_CONNECTION_WEBHOOK_SECRETS 的 connection ID 不能为空。")
            if not 1 <= len(secrets) <= 2:
                raise ValueError("每个券商连接必须配置 1 至 2 个回调密钥。")
            secret_values = [secret.get_secret_value() for secret in secrets]
            if any(len(secret) < 32 for secret in secret_values):
                raise ValueError("券商连接回调密钥长度必须至少为 32 个字符。")
            if len(set(secret_values)) != len(secret_values):
                raise ValueError("同一券商连接不能配置重复的回调密钥。")
        if (
            self.environment == "production"
            and self.broker_live_trading_enabled
            and not self.broker_connection_webhook_secrets
        ):
            raise ValueError("生产实盘必须配置连接级券商回调验签密钥。")
        if set(self.broker_connector_endpoints) != set(self.broker_connector_tokens):
            raise ValueError("券商 connector 地址与 token 必须按 connection ID 成对配置。")
        for connection_id, endpoint in self.broker_connector_endpoints.items():
            parsed = urlparse(endpoint)
            if (
                not connection_id.strip()
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("券商 connector 地址必须是无凭证、查询和片段的 HTTP(S) 根地址。")
            if self.environment == "production" and parsed.scheme != "https":
                raise ValueError("生产环境券商 connector 必须使用 HTTPS。")
            if len(self.broker_connector_tokens[connection_id].get_secret_value()) < 32:
                raise ValueError("券商 connector token 长度必须至少为 32 个字符。")
        if self.broker_connector_timeout_seconds < 1:
            raise ValueError("BROKER_CONNECTOR_TIMEOUT_SECONDS 必须大于 0。")
        if self.broker_connector_response_limit_bytes < 1024:
            raise ValueError("BROKER_CONNECTOR_RESPONSE_LIMIT_BYTES 不能小于 1024。")
        if bool(self.broker_credential_master_keys) != bool(self.broker_credential_current_key_id):
            raise ValueError("券商凭证主密钥与当前 key ID 必须同时配置。")
        if self.broker_credential_master_keys:
            if not 1 <= len(self.broker_credential_master_keys) <= 3:
                raise ValueError("券商凭证主密钥必须配置 1 至 3 个版本。")
            current_key_id = (self.broker_credential_current_key_id or "").strip()
            if current_key_id not in self.broker_credential_master_keys:
                raise ValueError("当前券商凭证 key ID 不在主密钥集合中。")
            decoded_keys: list[bytes] = []
            for key_id, master_key in self.broker_credential_master_keys.items():
                if key_id != key_id.strip() or not key_id or len(key_id) > 80:
                    raise ValueError("券商凭证 key ID 必须为 1 至 80 个字符。")
                try:
                    decoded_keys.append(decode_master_key(master_key.get_secret_value()))
                except BrokerVaultError as exc:
                    raise ValueError(str(exc)) from exc
            if len(set(decoded_keys)) != len(decoded_keys):
                raise ValueError("不同券商凭证 key ID 不能使用相同主密钥。")
        if (
            self.environment == "production"
            and self.broker_live_trading_enabled
            and not self.broker_credential_master_keys
        ):
            raise ValueError("生产实盘必须配置券商凭证加密主密钥。")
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
