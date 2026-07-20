import hashlib
import hmac
from datetime import datetime

import pytest

from app.services.broker_webhooks import (
    BrokerWebhookError,
    verify_broker_webhook_signature,
    verify_broker_webhook_signatures,
)

SECRET = "broker-webhook-test-secret-at-least-32-characters"
PATH = "/api/v1/brokers/webhooks/paper/sandbox/users/user-1/orders/order-1"
BODY = b'{"event_id":"event-1"}'
TIMESTAMP = "1784378400"
CHECKED_AT = datetime.fromtimestamp(int(TIMESTAMP)).astimezone()


def signature_for(*, body: bytes = BODY, path: str = PATH) -> str:
    signed_payload = TIMESTAMP.encode() + b"." + path.encode() + b"." + body
    return hmac.new(
        SECRET.encode(),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()


def test_webhook_signature_covers_timestamp_path_and_raw_body() -> None:
    verify_broker_webhook_signature(
        body=BODY,
        path=PATH,
        timestamp_header=TIMESTAMP,
        signature_header=f"sha256={signature_for()}",
        secret=SECRET,
        tolerance_seconds=300,
        checked_at=CHECKED_AT,
    )

    with pytest.raises(BrokerWebhookError, match="签名无效"):
        verify_broker_webhook_signature(
            body=b'{"event_id":"changed"}',
            path=PATH,
            timestamp_header=TIMESTAMP,
            signature_header=f"sha256={signature_for()}",
            secret=SECRET,
            tolerance_seconds=300,
            checked_at=CHECKED_AT,
        )


def test_webhook_signature_rejects_stale_timestamp_and_missing_secret() -> None:
    with pytest.raises(BrokerWebhookError, match="时间窗"):
        verify_broker_webhook_signature(
            body=BODY,
            path=PATH,
            timestamp_header=TIMESTAMP,
            signature_header=f"sha256={signature_for()}",
            secret=SECRET,
            tolerance_seconds=300,
            checked_at=datetime.fromtimestamp(int(TIMESTAMP) + 301).astimezone(),
        )

    with pytest.raises(BrokerWebhookError, match="尚未配置"):
        verify_broker_webhook_signature(
            body=BODY,
            path=PATH,
            timestamp_header=TIMESTAMP,
            signature_header=f"sha256={signature_for()}",
            secret=None,
            tolerance_seconds=300,
            checked_at=CHECKED_AT,
        )


def test_webhook_signature_accepts_previous_secret_during_rotation() -> None:
    verify_broker_webhook_signatures(
        body=BODY,
        path=PATH,
        timestamp_header=TIMESTAMP,
        signature_header=f"sha256={signature_for()}",
        secrets=[
            "new-broker-webhook-secret-at-least-32-characters",
            SECRET,
        ],
        tolerance_seconds=300,
        checked_at=CHECKED_AT,
    )

    with pytest.raises(BrokerWebhookError, match="签名无效"):
        verify_broker_webhook_signatures(
            body=BODY,
            path=PATH,
            timestamp_header=TIMESTAMP,
            signature_header=f"sha256={signature_for()}",
            secrets=["unrelated-webhook-secret-at-least-32-characters"],
            tolerance_seconds=300,
            checked_at=CHECKED_AT,
        )
