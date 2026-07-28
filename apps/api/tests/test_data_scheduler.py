from celery.schedules import crontab

from app.workers.data_celery_app import build_data_beat_schedule


def test_data_scheduler_routes_official_fx_to_dedicated_queue() -> None:
    schedule = build_data_beat_schedule(
        fx_auto_sync_enabled=True,
        instrument_master_auto_sync_enabled=False,
        trading_status_auto_sync_enabled=False,
        queue="official-data",
        strategy_health_scan_enabled=False,
    )

    task = schedule["sync-federal-reserve-h10-fx"]
    assert task["task"] == "wealth_quant.fx.sync_fred_h10"
    assert task["options"] == {"queue": "official-data"}

    timing = task["schedule"]
    assert isinstance(timing, crontab)
    assert timing.hour == {8}
    assert timing.minute == {30}
    assert timing.day_of_week == {2}


def test_data_scheduler_can_disable_official_fx_sync() -> None:
    schedule = build_data_beat_schedule(
        fx_auto_sync_enabled=False,
        instrument_master_auto_sync_enabled=False,
        trading_status_auto_sync_enabled=False,
        queue="data",
        strategy_health_scan_enabled=False,
    )
    assert set(schedule) == {
        "apply-instrument-lifecycle-events",
        "dispatch-data-pipeline-outbox",
    }
    outbox_task = schedule["dispatch-data-pipeline-outbox"]
    assert outbox_task["task"] == "wealth_quant.data.dispatch_outbox"
    assert outbox_task["options"] == {"queue": "data"}
    task = schedule["apply-instrument-lifecycle-events"]
    assert task["task"] == "wealth_quant.market.apply_instrument_lifecycle_events"
    assert task["options"] == {"queue": "data"}
    timing = task["schedule"]
    assert isinstance(timing, crontab)
    assert timing.hour == {6}
    assert timing.minute == {35}
    assert timing.day_of_week == {1, 2, 3, 4, 5}


def test_data_scheduler_routes_document_archive_to_data_queue() -> None:
    schedule = build_data_beat_schedule(
        fx_auto_sync_enabled=False,
        instrument_master_auto_sync_enabled=False,
        trading_status_auto_sync_enabled=False,
        queue="research-data",
        strategy_health_scan_enabled=False,
        document_archive_enabled=True,
    )

    task = schedule["archive-research-source-documents"]
    assert task["task"] == "wealth_quant.research.archive_source_documents"
    assert task["options"] == {"queue": "research-data"}
    timing = task["schedule"]
    assert isinstance(timing, crontab)
    assert timing.minute == {0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}


def test_data_scheduler_runs_trading_status_refreshes_before_and_during_session() -> None:
    schedule = build_data_beat_schedule(
        fx_auto_sync_enabled=False,
        instrument_master_auto_sync_enabled=False,
        trading_status_auto_sync_enabled=True,
        queue="official-data",
        strategy_health_scan_enabled=False,
    )

    assert set(schedule) == {
        "apply-instrument-lifecycle-events",
        "dispatch-data-pipeline-outbox",
        "sync-cn-a-trading-statuses-preopen-0845",
        "sync-cn-a-trading-statuses-preopen-0920",
        "sync-cn-a-trading-statuses-midday-1250",
    }
    expected_times = {
        "sync-cn-a-trading-statuses-preopen-0845": ({8}, {45}),
        "sync-cn-a-trading-statuses-preopen-0920": ({9}, {20}),
        "sync-cn-a-trading-statuses-midday-1250": ({12}, {50}),
    }
    for name, (hour, minute) in expected_times.items():
        entry = schedule[name]
        assert entry["task"] == "wealth_quant.market.sync_cn_a_trading_statuses"
        assert entry["options"] == {"queue": "official-data"}
        timing = entry["schedule"]
        assert isinstance(timing, crontab)
        assert timing.hour == hour
        assert timing.minute == minute
        assert timing.day_of_week == {1, 2, 3, 4, 5}


def test_data_scheduler_routes_strategy_health_scan_to_core_queue() -> None:
    schedule = build_data_beat_schedule(
        fx_auto_sync_enabled=False,
        instrument_master_auto_sync_enabled=False,
        trading_status_auto_sync_enabled=False,
        queue="core-data",
        strategy_health_scan_enabled=True,
        strategy_health_scan_hour=7,
        strategy_health_scan_minute=30,
    )

    task = schedule["scan-strategy-version-health"]
    assert task["task"] == "wealth_quant.strategy_health.scan"
    assert task["options"] == {"queue": "core-data"}
    timing = task["schedule"]
    assert isinstance(timing, crontab)
    assert timing.hour == {7}
    assert timing.minute == {30}
    retry = schedule["retry-strategy-health-alerts"]
    assert retry["task"] == "wealth_quant.strategy_health.alert_retry"
    assert retry["options"] == {"queue": "core-data"}
    retry_timing = retry["schedule"]
    assert isinstance(retry_timing, crontab)
    assert retry_timing.minute == {0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}


def test_data_scheduler_runs_instrument_master_before_market_open() -> None:
    schedule = build_data_beat_schedule(
        fx_auto_sync_enabled=False,
        instrument_master_auto_sync_enabled=True,
        trading_status_auto_sync_enabled=False,
        queue="official-data",
        strategy_health_scan_enabled=False,
    )

    task = schedule["sync-cn-a-instrument-master"]
    assert task["task"] == "wealth_quant.market.sync_cn_a_instrument_master"
    assert task["options"] == {"queue": "official-data"}
    timing = task["schedule"]
    assert isinstance(timing, crontab)
    assert timing.hour == {6}
    assert timing.minute == {30}
    assert timing.day_of_week == {1, 2, 3, 4, 5}
