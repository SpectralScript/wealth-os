import hashlib
import hmac
import json
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, timedelta

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.time import ensure_china_timezone, now_china
from app.db.base import Base
from app.models import StrategyHealthAlertDelivery, StrategyHealthScanRun
from app.services.strategy_health_alerts import (
    deliver_due_strategy_health_alerts,
    schedule_strategy_health_alert,
)


@contextmanager
def build_test_session() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield session_local
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def _settings(*, max_attempts: int = 5) -> Settings:
    return Settings(
        APP_ENV="test",
        strategy_health_alert_enabled=True,
        strategy_health_alert_webhook_url="https://alerts.example.com/wealthquant",
        strategy_health_alert_webhook_secret="strategy-health-alert-secret-at-least-32",
        strategy_health_alert_failure_threshold=2,
        strategy_health_alert_max_attempts=max_attempts,
    )


def _scan_run(
    *,
    scheduled_for: date,
    status: str,
    error_message: str | None = None,
) -> StrategyHealthScanRun:
    finished_at = now_china()
    return StrategyHealthScanRun(
        policy_version="personal-strategy-health-v1",
        scheduled_for=scheduled_for,
        status=status,
        started_at=finished_at,
        finished_at=finished_at,
        error_message=error_message,
    )


def test_alert_is_scheduled_once_when_consecutive_failures_reach_threshold() -> None:
    with build_test_session() as session_local:
        with session_local() as db:
            first = _scan_run(
                scheduled_for=date(2026, 7, 18),
                status="failed",
                error_message="内部错误包含敏感上下文",
            )
            second = _scan_run(
                scheduled_for=date(2026, 7, 19),
                status="failed",
                error_message="第二次内部错误",
            )
            db.add(first)
            db.flush()
            assert schedule_strategy_health_alert(db, scan_run=first, settings=_settings()) is None

            db.add(second)
            db.flush()
            delivery = schedule_strategy_health_alert(db, scan_run=second, settings=_settings())
            assert delivery is not None
            assert delivery.event_type == "failure_threshold_reached"
            assert delivery.consecutive_failure_count == 2
            assert delivery.status == "pending"
            assert "内部错误" not in json.dumps(delivery.payload, ensure_ascii=False)
            assert delivery.payload["strategy_health"] == {
                "scan_run_id": second.id,
                "policy_version": "personal-strategy-health-v1",
                "scheduled_for": "2026-07-19",
                "status": "failed",
                "consecutive_failure_count": 2,
                "failure_threshold": 2,
            }
            assert (
                schedule_strategy_health_alert(db, scan_run=second, settings=_settings()).id
                == delivery.id
            )


def test_signed_webhook_delivery_is_idempotent_and_auditable() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.content
        captured["headers"] = dict(request.headers)
        return httpx.Response(204)

    with build_test_session() as session_local:
        with session_local() as db:
            for day in (18, 19):
                scan_run = _scan_run(
                    scheduled_for=date(2026, 7, day),
                    status="failed",
                )
                db.add(scan_run)
                db.flush()
            delivery = schedule_strategy_health_alert(
                db,
                scan_run=scan_run,
                settings=_settings(),
            )
            assert delivery is not None
            attempted_at = now_china()
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                attempted = deliver_due_strategy_health_alerts(
                    db,
                    settings=_settings(),
                    current_time=attempted_at,
                    http_client=client,
                )
                assert [item.id for item in attempted] == [delivery.id]
                assert (
                    deliver_due_strategy_health_alerts(
                        db,
                        settings=_settings(),
                        current_time=attempted_at,
                        http_client=client,
                    )
                    == []
                )

            db.refresh(delivery)
            body = captured["body"]
            headers = captured["headers"]
            assert isinstance(body, bytes)
            assert isinstance(headers, dict)
            timestamp = headers["x-wealthquant-timestamp"]
            expected_signature = hmac.new(
                b"strategy-health-alert-secret-at-least-32",
                timestamp.encode() + b"." + body,
                hashlib.sha256,
            ).hexdigest()
            assert headers["x-wealthquant-event-id"] == delivery.id
            assert headers["x-wealthquant-signature"] == f"sha256={expected_signature}"
            assert delivery.status == "delivered"
            assert delivery.response_status == 204
            assert delivery.attempt_count == 1
            assert delivery.delivered_at is not None
            assert ensure_china_timezone(delivery.delivered_at) == attempted_at


def test_failed_delivery_retries_with_backoff_and_exhausts_attempts() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    with build_test_session() as session_local:
        with session_local() as db:
            for day in (18, 19):
                scan_run = _scan_run(
                    scheduled_for=date(2026, 7, day),
                    status="failed",
                )
                db.add(scan_run)
                db.flush()
            delivery = schedule_strategy_health_alert(
                db,
                scan_run=scan_run,
                settings=_settings(max_attempts=2),
            )
            assert delivery is not None
            first_attempt = now_china()
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                deliver_due_strategy_health_alerts(
                    db,
                    settings=_settings(max_attempts=2),
                    current_time=first_attempt,
                    http_client=client,
                )
                assert delivery.status == "failed"
                assert delivery.next_attempt_at == first_attempt + timedelta(minutes=5)
                deliver_due_strategy_health_alerts(
                    db,
                    settings=_settings(max_attempts=2),
                    current_time=first_attempt + timedelta(minutes=5),
                    http_client=client,
                )

            assert delivery.status == "exhausted"
            assert delivery.attempt_count == 2
            assert delivery.response_status == 503
            assert delivery.error_message == "webhook 返回 HTTP 503。"


def test_recovery_event_is_created_after_threshold_level_failure_streak() -> None:
    with build_test_session() as session_local:
        with session_local() as db:
            for day in (17, 18):
                failed = _scan_run(
                    scheduled_for=date(2026, 7, day),
                    status="failed",
                )
                db.add(failed)
                db.flush()
            recovered = _scan_run(
                scheduled_for=date(2026, 7, 19),
                status="completed",
            )
            db.add(recovered)
            db.flush()

            delivery = schedule_strategy_health_alert(
                db,
                scan_run=recovered,
                settings=_settings(),
            )

            assert delivery is not None
            assert delivery.event_type == "recovered"
            assert delivery.consecutive_failure_count == 2
            assert db.get(StrategyHealthAlertDelivery, delivery.id) == delivery
