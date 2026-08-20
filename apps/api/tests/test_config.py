import pytest
from pydantic import ValidationError

from app.core.config import Settings

NON_DEVELOPMENT_QUANT_ADMISSION = {
    "wealth_quant_production_inventory_status": "COMPLETE",
    "wealth_quant_cutover_authorized": True,
    "wealth_quant_cutover_approval_reference": "test-change",
    "wealth_quant_cutover_evidence_hash": "sha256:" + "b" * 64,
}


def test_settings_accept_valid_celery_time_limits() -> None:
    settings = Settings(
        celery_task_soft_time_limit_seconds=60,
        celery_task_time_limit_seconds=90,
    )

    assert settings.celery_task_soft_time_limit_seconds == 60
    assert settings.celery_task_time_limit_seconds == 90


def test_development_allows_loopback_web_ports_without_relaxing_deployments() -> None:
    development = Settings(APP_ENV="development", _env_file=None)
    production = Settings(
        APP_ENV="production",
        _env_file=None,
        **NON_DEVELOPMENT_QUANT_ADMISSION,
    )

    assert development.allowed_origin_regex == (
        r"^https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$"
    )
    assert production.allowed_origin_regex is None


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


def test_settings_rejects_too_short_quant_job_stale_window() -> None:
    with pytest.raises(ValidationError, match="RESEARCH_JOB_STALE_AFTER_SECONDS"):
        Settings(research_job_stale_after_seconds=29)


@pytest.mark.parametrize("runtime_root", ["", "/"])
def test_settings_rejects_unsafe_wealth_quant_runtime_root(runtime_root: str) -> None:
    with pytest.raises(ValidationError, match="WEALTH_QUANT_RUNTIME_ROOT"):
        Settings(wealth_quant_runtime_root=runtime_root)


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
            **NON_DEVELOPMENT_QUANT_ADMISSION,
            strategy_health_alert_enabled=True,
            strategy_health_alert_webhook_url="http://alerts.example.com/wealthquant",
            strategy_health_alert_webhook_secret="a" * 32,
        )

    settings = Settings(
        APP_ENV="production",
        **NON_DEVELOPMENT_QUANT_ADMISSION,
        strategy_health_alert_enabled=True,
        strategy_health_alert_webhook_url="https://alerts.example.com/wealthquant",
        strategy_health_alert_webhook_secret="a" * 32,
    )
    assert settings.strategy_health_alert_enabled is True
    assert "alerts.example.com" not in repr(settings)
    assert "a" * 32 not in repr(settings)


def test_settings_ignores_legacy_broker_configuration_and_stays_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BROKER_LIVE_TRADING_ENABLED", "true")
    monkeypatch.setenv("BROKER_CONNECTOR_ENDPOINTS", '{"connection-1":"https://example.com"}')
    monkeypatch.setenv("BROKER_CONNECTOR_TOKENS", '{"connection-1":"secret"}')
    monkeypatch.setenv("CELERY_BROKER_QUEUE", "legacy-live-queue")

    settings = Settings(_env_file=None)

    for removed_setting in (
        "broker_live_trading_enabled",
        "broker_connector_endpoints",
        "broker_connector_tokens",
        "broker_connection_webhook_secrets",
        "broker_credential_master_keys",
        "broker_credential_current_key_id",
        "celery_broker_queue",
    ):
        assert not hasattr(settings, removed_setting)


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
