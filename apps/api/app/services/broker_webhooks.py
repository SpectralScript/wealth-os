import hashlib
import hmac
from datetime import datetime

from app.core.time import now_china


class BrokerWebhookError(ValueError):
    """券商回调缺少有效签名或已超出允许时间窗。"""


def verify_broker_webhook_signature(
    *,
    body: bytes,
    path: str,
    timestamp_header: str | None,
    signature_header: str | None,
    secret: str | None,
    tolerance_seconds: int,
    checked_at: datetime | None = None,
) -> None:
    verify_broker_webhook_signatures(
        body=body,
        path=path,
        timestamp_header=timestamp_header,
        signature_header=signature_header,
        secrets=[secret] if secret else [],
        tolerance_seconds=tolerance_seconds,
        checked_at=checked_at,
    )


def verify_broker_webhook_signatures(
    *,
    body: bytes,
    path: str,
    timestamp_header: str | None,
    signature_header: str | None,
    secrets: list[str],
    tolerance_seconds: int,
    checked_at: datetime | None = None,
) -> None:
    if not secrets:
        raise BrokerWebhookError("券商回调验签尚未配置。")
    if not timestamp_header or not signature_header:
        raise BrokerWebhookError("券商回调缺少时间戳或签名。")
    try:
        timestamp = int(timestamp_header)
    except ValueError as exc:
        raise BrokerWebhookError("券商回调时间戳格式无效。") from exc
    now = checked_at or now_china()
    if abs(int(now.timestamp()) - timestamp) > tolerance_seconds:
        raise BrokerWebhookError("券商回调已超出允许时间窗。")

    supplied_signature = signature_header.removeprefix("sha256=")
    signed_payload = timestamp_header.encode("utf-8") + b"." + path.encode("utf-8") + b"." + body
    signature_comparisons = [
        hmac.compare_digest(
            supplied_signature,
            hmac.new(
                secret.encode("utf-8"),
                signed_payload,
                hashlib.sha256,
            ).hexdigest(),
        )
        for secret in secrets
    ]
    if not any(signature_comparisons):
        raise BrokerWebhookError("券商回调签名无效。")
