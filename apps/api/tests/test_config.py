import base64

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _master_key(value: bytes = b"a" * 32) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def test_settings_accept_valid_celery_time_limits() -> None:
    settings = Settings(
        celery_task_soft_time_limit_seconds=60,
        celery_task_time_limit_seconds=90,
    )

    assert settings.celery_task_soft_time_limit_seconds == 60
    assert settings.celery_task_time_limit_seconds == 90


def test_settings_treats_empty_optional_environment_values_as_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_VAULT_URL", "")
    monkeypatch.setenv("DATA_VAULT_TOKEN", "")

    settings = Settings(_env_file=None)

    assert settings.data_vault_url is None
    assert settings.data_vault_token is None


@pytest.mark.parametrize(
    ("soft_limit", "hard_limit"),
    [
        (0, 10),
        (60, 60),
        (90, 60),
    ],
)
def test_settings_rejects_invalid_celery_time_limits(
    soft_limit: int,
    hard_limit: int,
) -> None:
    with pytest.raises(ValidationError):
        Settings(
            celery_task_soft_time_limit_seconds=soft_limit,
            celery_task_time_limit_seconds=hard_limit,
        )


def test_settings_requires_complete_gateway_configuration() -> None:
    with pytest.raises(ValidationError):
        Settings(research_sandbox_backend="gateway")

    settings = Settings(
        research_sandbox_backend="gateway",
        research_sandbox_gateway_url="http://sandbox-gateway:8090",
        research_sandbox_gateway_token="a" * 32,
    )

    assert settings.research_sandbox_backend == "gateway"


def test_settings_keeps_stale_recovery_after_sandbox_timeout() -> None:
    with pytest.raises(ValidationError):
        Settings(
            research_sandbox_timeout_seconds=300,
            research_job_stale_after_seconds=300,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("strategy_health_scan_hour", -1),
        ("strategy_health_scan_hour", 24),
        ("strategy_health_scan_minute", -1),
        ("strategy_health_scan_minute", 60),
    ],
)
def test_settings_rejects_invalid_strategy_health_schedule(
    field: str,
    value: int,
) -> None:
    with pytest.raises(ValidationError, match="STRATEGY_HEALTH_SCAN"):
        Settings(**{field: value})


def test_settings_requires_complete_signed_strategy_health_alert_webhook() -> None:
    with pytest.raises(ValidationError, match="必须配置 webhook"):
        Settings(strategy_health_alert_enabled=True)
    with pytest.raises(ValidationError, match="必须成对配置"):
        Settings(strategy_health_alert_webhook_url="https://alerts.example.com/wealthquant")
    with pytest.raises(ValidationError, match="长度必须至少"):
        Settings(
            strategy_health_alert_webhook_url="https://alerts.example.com/wealthquant",
            strategy_health_alert_webhook_secret="short",
        )
    with pytest.raises(ValidationError, match="必须使用 HTTPS"):
        Settings(
            APP_ENV="production",
            strategy_health_alert_enabled=True,
            strategy_health_alert_webhook_url="http://alerts.example.com/wealthquant",
            strategy_health_alert_webhook_secret="a" * 32,
        )

    settings = Settings(
        APP_ENV="production",
        strategy_health_alert_enabled=True,
        strategy_health_alert_webhook_url="https://alerts.example.com/wealthquant",
        strategy_health_alert_webhook_secret="a" * 32,
    )
    assert settings.strategy_health_alert_enabled is True
    assert "alerts.example.com" not in repr(settings)
    assert "a" * 32 not in repr(settings)


def test_settings_rejects_too_frequent_broker_reconciliation_scan() -> None:
    with pytest.raises(ValidationError):
        Settings(broker_reconciliation_scan_interval_seconds=59)


def test_settings_rejects_too_frequent_broker_fx_scan() -> None:
    with pytest.raises(ValidationError):
        Settings(broker_fx_scan_interval_seconds=4)


@pytest.mark.parametrize("lookback_days", [13, 366])
def test_settings_rejects_invalid_fx_auto_sync_lookback(
    lookback_days: int,
) -> None:
    with pytest.raises(ValidationError, match="FX_AUTO_SYNC_LOOKBACK_DAYS"):
        Settings(fx_auto_sync_lookback_days=lookback_days)


@pytest.mark.parametrize("lookback_days", [0, 32])
def test_settings_rejects_invalid_trading_status_auto_sync_lookback(
    lookback_days: int,
) -> None:
    with pytest.raises(ValidationError, match="TRADING_STATUS_AUTO_SYNC_LOOKBACK_DAYS"):
        Settings(trading_status_auto_sync_lookback_days=lookback_days)


def test_settings_requires_complete_s3_artifact_configuration() -> None:
    with pytest.raises(ValidationError):
        Settings(artifact_storage_backend="s3")


def test_document_archive_requires_explicit_valid_host_allowlist() -> None:
    with pytest.raises(ValidationError, match="DOCUMENT_ARCHIVE_ALLOWED_HOSTS"):
        Settings(document_archive_enabled=True)
    with pytest.raises(ValidationError, match="小写纯主机名"):
        Settings(document_archive_allowed_hosts="Disclosure.Example.com")
    with pytest.raises(ValidationError, match="小写纯主机名"):
        Settings(document_archive_allowed_hosts="disclosure.example.com:443")

    settings = Settings(
        document_archive_enabled=True,
        document_archive_allowed_hosts="disclosure.example.com,notice.example.cn",
    )

    assert settings.allowed_document_archive_hosts == frozenset(
        {"disclosure.example.com", "notice.example.cn"}
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("document_extraction_timeout_seconds", 0),
        ("document_extraction_max_pages", 0),
        ("document_extraction_max_chars", 999),
        ("document_extraction_max_attempts", 0),
    ],
)
def test_settings_rejects_invalid_document_extraction_limits(
    field: str,
    value: int,
) -> None:
    with pytest.raises(ValidationError, match="DOCUMENT_EXTRACTION"):
        Settings(**{field: value})


def test_settings_validates_connection_webhook_secret_rotation() -> None:
    connection_id = "connection-1"
    settings = Settings(broker_connection_webhook_secrets={connection_id: ["a" * 32, "b" * 32]})

    assert [
        secret.get_secret_value()
        for secret in settings.broker_connection_webhook_secrets[connection_id]
    ] == [
        "a" * 32,
        "b" * 32,
    ]
    assert "a" * 32 not in repr(settings)

    with pytest.raises(ValidationError, match="1 至 2"):
        Settings(broker_connection_webhook_secrets={connection_id: ["a" * 32, "b" * 32, "c" * 32]})
    with pytest.raises(ValidationError, match="至少为 32"):
        Settings(broker_connection_webhook_secrets={connection_id: ["too-short"]})


def test_production_live_trading_requires_connection_webhook_secrets() -> None:
    with pytest.raises(ValidationError, match="连接级"):
        Settings(
            APP_ENV="production",
            broker_live_trading_enabled=True,
            broker_event_webhook_secret="legacy-global-secret-at-least-32-characters",
        )

    settings = Settings(
        APP_ENV="production",
        broker_live_trading_enabled=True,
        broker_connection_webhook_secrets={
            "connection-1": ["production-secret-at-least-32-characters"]
        },
        broker_credential_master_keys={"2026-07": _master_key()},
        broker_credential_current_key_id="2026-07",
    )

    assert settings.environment == "production"


def test_settings_validates_broker_credential_master_key_ring() -> None:
    settings = Settings(
        broker_credential_master_keys={
            "previous": _master_key(b"a" * 32),
            "current": _master_key(b"b" * 32),
        },
        broker_credential_current_key_id="current",
    )

    assert settings.broker_credential_current_key_id == "current"
    assert _master_key(b"b" * 32) not in repr(settings)

    with pytest.raises(ValidationError, match="必须同时配置"):
        Settings(broker_credential_master_keys={"current": _master_key()})
    with pytest.raises(ValidationError, match="不在主密钥集合"):
        Settings(
            broker_credential_master_keys={"previous": _master_key()},
            broker_credential_current_key_id="current",
        )
    with pytest.raises(ValidationError, match="32 字节"):
        Settings(
            broker_credential_master_keys={"current": _master_key(b"too-short")},
            broker_credential_current_key_id="current",
        )
    with pytest.raises(ValidationError, match="不能使用相同主密钥"):
        Settings(
            broker_credential_master_keys={
                "previous": _master_key(),
                "current": _master_key(),
            },
            broker_credential_current_key_id="current",
        )


def test_production_live_trading_requires_broker_credential_vault() -> None:
    with pytest.raises(ValidationError, match="加密主密钥"):
        Settings(
            APP_ENV="production",
            broker_live_trading_enabled=True,
            broker_connection_webhook_secrets={
                "connection-1": ["production-secret-at-least-32-characters"]
            },
        )


def test_settings_validates_broker_connector_pairs_and_production_https() -> None:
    with pytest.raises(ValidationError, match="成对配置"):
        Settings(broker_connector_endpoints={"connection-1": "https://broker-agent.internal"})

    with pytest.raises(ValidationError, match="必须使用 HTTPS"):
        Settings(
            APP_ENV="production",
            broker_connector_endpoints={"connection-1": "http://broker-agent.internal"},
            broker_connector_tokens={"connection-1": "connector-token-at-least-32-characters"},
        )

    settings = Settings(
        APP_ENV="production",
        broker_connector_endpoints={"connection-1": "https://broker-agent.internal"},
        broker_connector_tokens={"connection-1": "connector-token-at-least-32-characters"},
    )

    assert settings.broker_connector_timeout_seconds == 15
