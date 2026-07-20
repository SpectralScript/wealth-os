from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import ensure_china_timezone, now_china
from app.models import StrategyHealthAlertDelivery, StrategyHealthScanRun
from app.services.auth import write_audit

ALERT_CONTRACT = "wealthquant.strategy-health-alert.v1"
ALERT_CHANNEL = "signed_webhook"
ALERT_RETRY_BASE_MINUTES = 5
ALERT_RETRY_MAX_HOURS = 6


def schedule_strategy_health_alert(
    db: Session,
    *,
    scan_run: StrategyHealthScanRun,
    settings: Settings,
) -> StrategyHealthAlertDelivery | None:
    """在失败达到阈值或阈值级故障恢复时创建一次不可变告警事件。"""

    if not settings.strategy_health_alert_enabled:
        return None
    webhook_url = _webhook_url(settings)
    if scan_run.status == "failed":
        consecutive_failures = _consecutive_failures_through(db, scan_run=scan_run)
        if consecutive_failures != settings.strategy_health_alert_failure_threshold:
            return None
        event_type = "failure_threshold_reached"
    elif scan_run.status == "completed":
        consecutive_failures = _consecutive_failures_before(db, scan_run=scan_run)
        if consecutive_failures < settings.strategy_health_alert_failure_threshold:
            return None
        event_type = "recovered"
    else:
        return None

    existing = db.scalar(
        select(StrategyHealthAlertDelivery).where(
            StrategyHealthAlertDelivery.scan_run_id == scan_run.id,
            StrategyHealthAlertDelivery.event_type == event_type,
        )
    )
    if existing is not None:
        return existing

    delivery_id = str(uuid4())
    occurred_at = scan_run.finished_at or now_china()
    payload: dict[str, object] = {
        "contract": ALERT_CONTRACT,
        "event_id": delivery_id,
        "event_type": event_type,
        "channel": ALERT_CHANNEL,
        "environment": settings.environment,
        "occurred_at": occurred_at.isoformat(),
        "strategy_health": {
            "scan_run_id": scan_run.id,
            "policy_version": scan_run.policy_version,
            "scheduled_for": scan_run.scheduled_for.isoformat(),
            "status": scan_run.status,
            "consecutive_failure_count": consecutive_failures,
            "failure_threshold": settings.strategy_health_alert_failure_threshold,
        },
    }
    payload_bytes = _serialize_payload(payload)
    delivery = StrategyHealthAlertDelivery(
        id=delivery_id,
        scan_run_id=scan_run.id,
        event_type=event_type,
        status="pending",
        consecutive_failure_count=consecutive_failures,
        failure_threshold=settings.strategy_health_alert_failure_threshold,
        payload=payload,
        payload_hash=hashlib.sha256(payload_bytes).hexdigest(),
        endpoint_fingerprint=hashlib.sha256(webhook_url.encode()).hexdigest(),
        attempt_count=0,
        max_attempts=settings.strategy_health_alert_max_attempts,
        next_attempt_at=now_china(),
    )
    db.add(delivery)
    db.flush()
    write_audit(
        db,
        action="strategy.health_alert_scheduled",
        entity_type="strategy_health_alert_delivery",
        entity_id=delivery.id,
        user_id=None,
        message=(
            "策略健康连续失败已达到外部告警阈值。"
            if event_type == "failure_threshold_reached"
            else "策略健康扫描已从连续失败中恢复。"
        ),
        details={
            "event_type": event_type,
            "scan_run_id": scan_run.id,
            "consecutive_failure_count": consecutive_failures,
            "failure_threshold": settings.strategy_health_alert_failure_threshold,
            "endpoint_fingerprint": delivery.endpoint_fingerprint,
        },
    )
    return delivery


def deliver_due_strategy_health_alerts(
    db: Session,
    *,
    settings: Settings,
    current_time: datetime | None = None,
    http_client: httpx.Client | None = None,
    limit: int = 20,
) -> list[StrategyHealthAlertDelivery]:
    """投递到期告警；失败只更新投递状态，不覆盖原始扫描结果。"""

    if not settings.strategy_health_alert_enabled:
        return []
    webhook_url = _webhook_url(settings)
    webhook_secret = _webhook_secret(settings)
    attempted_at = ensure_china_timezone(current_time or now_china())
    deliveries = list(
        db.scalars(
            select(StrategyHealthAlertDelivery)
            .where(
                StrategyHealthAlertDelivery.status.in_(("pending", "failed")),
                StrategyHealthAlertDelivery.next_attempt_at <= attempted_at,
                StrategyHealthAlertDelivery.attempt_count
                < StrategyHealthAlertDelivery.max_attempts,
            )
            .order_by(
                StrategyHealthAlertDelivery.next_attempt_at,
                StrategyHealthAlertDelivery.created_at,
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    owned_client = http_client is None
    client = http_client or httpx.Client(
        timeout=settings.strategy_health_alert_timeout_seconds,
        follow_redirects=False,
    )
    try:
        for delivery in deliveries:
            _deliver_one(
                db,
                delivery=delivery,
                webhook_url=webhook_url,
                webhook_secret=webhook_secret,
                attempted_at=attempted_at,
                http_client=client,
            )
    finally:
        if owned_client:
            client.close()
    return deliveries


def _deliver_one(
    db: Session,
    *,
    delivery: StrategyHealthAlertDelivery,
    webhook_url: str,
    webhook_secret: str,
    attempted_at: datetime,
    http_client: httpx.Client,
) -> None:
    payload_bytes = _serialize_payload(delivery.payload)
    if hashlib.sha256(payload_bytes).hexdigest() != delivery.payload_hash:
        delivery.status = "exhausted"
        delivery.error_message = "告警载荷哈希校验失败，已停止投递。"
        delivery.last_attempt_at = attempted_at
        delivery.next_attempt_at = attempted_at
        db.flush()
        _write_delivery_audit(db, delivery=delivery)
        return

    timestamp = str(int(attempted_at.timestamp()))
    signature = hmac.new(
        webhook_secret.encode(),
        timestamp.encode() + b"." + payload_bytes,
        hashlib.sha256,
    ).hexdigest()
    delivery.attempt_count += 1
    delivery.last_attempt_at = attempted_at
    delivery.response_status = None
    delivery.error_message = None
    try:
        response = http_client.post(
            webhook_url,
            content=payload_bytes,
            headers={
                "Content-Type": "application/json",
                "X-WealthQuant-Event-Id": delivery.id,
                "X-WealthQuant-Timestamp": timestamp,
                "X-WealthQuant-Signature": f"sha256={signature}",
            },
        )
        delivery.response_status = response.status_code
        if 200 <= response.status_code < 300:
            delivery.status = "delivered"
            delivery.delivered_at = attempted_at
            delivery.next_attempt_at = attempted_at
        else:
            delivery.error_message = f"webhook 返回 HTTP {response.status_code}。"
            _mark_retry_or_exhausted(delivery, attempted_at=attempted_at)
    except httpx.HTTPError as exc:
        delivery.error_message = f"webhook 投递失败：{type(exc).__name__}。"
        _mark_retry_or_exhausted(delivery, attempted_at=attempted_at)
    db.flush()
    if delivery.status in {"delivered", "exhausted"}:
        _write_delivery_audit(db, delivery=delivery)


def _mark_retry_or_exhausted(
    delivery: StrategyHealthAlertDelivery,
    *,
    attempted_at: datetime,
) -> None:
    if delivery.attempt_count >= delivery.max_attempts:
        delivery.status = "exhausted"
        delivery.next_attempt_at = attempted_at
        return
    delivery.status = "failed"
    retry_minutes = min(
        ALERT_RETRY_BASE_MINUTES * (2 ** max(0, delivery.attempt_count - 1)),
        ALERT_RETRY_MAX_HOURS * 60,
    )
    delivery.next_attempt_at = attempted_at + timedelta(minutes=retry_minutes)


def _write_delivery_audit(
    db: Session,
    *,
    delivery: StrategyHealthAlertDelivery,
) -> None:
    write_audit(
        db,
        action=f"strategy.health_alert_{delivery.status}",
        entity_type="strategy_health_alert_delivery",
        entity_id=delivery.id,
        user_id=None,
        message=(
            "策略健康外部告警投递成功。"
            if delivery.status == "delivered"
            else "策略健康外部告警已耗尽重试次数，需要人工处理。"
        ),
        details={
            "event_type": delivery.event_type,
            "scan_run_id": delivery.scan_run_id,
            "attempt_count": delivery.attempt_count,
            "max_attempts": delivery.max_attempts,
            "response_status": delivery.response_status,
            "endpoint_fingerprint": delivery.endpoint_fingerprint,
        },
    )


def _consecutive_failures_through(
    db: Session,
    *,
    scan_run: StrategyHealthScanRun,
) -> int:
    runs = list(
        db.scalars(
            select(StrategyHealthScanRun)
            .where(
                StrategyHealthScanRun.policy_version == scan_run.policy_version,
                StrategyHealthScanRun.scheduled_for <= scan_run.scheduled_for,
            )
            .order_by(StrategyHealthScanRun.scheduled_for.desc())
        )
    )
    return _count_leading_failures(runs)


def _consecutive_failures_before(
    db: Session,
    *,
    scan_run: StrategyHealthScanRun,
) -> int:
    runs = list(
        db.scalars(
            select(StrategyHealthScanRun)
            .where(
                StrategyHealthScanRun.policy_version == scan_run.policy_version,
                StrategyHealthScanRun.scheduled_for < scan_run.scheduled_for,
            )
            .order_by(StrategyHealthScanRun.scheduled_for.desc())
        )
    )
    return _count_leading_failures(runs)


def _count_leading_failures(runs: list[StrategyHealthScanRun]) -> int:
    count = 0
    for run in runs:
        if run.status != "failed":
            break
        count += 1
    return count


def _serialize_payload(payload: dict[str, object]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()


def _webhook_url(settings: Settings) -> str:
    if settings.strategy_health_alert_webhook_url is None:
        raise ValueError("未配置策略健康告警 webhook 地址。")
    return settings.strategy_health_alert_webhook_url.get_secret_value()


def _webhook_secret(settings: Settings) -> str:
    if settings.strategy_health_alert_webhook_secret is None:
        raise ValueError("未配置策略健康告警 webhook 验签密钥。")
    return settings.strategy_health_alert_webhook_secret.get_secret_value()
