"""数据平台安全 JSON 日志。"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Final

_ALLOWED_FIELDS: Final = frozenset(
    {
        "asset",
        "attempt_number",
        "component",
        "count",
        "duration_ms",
        "error_code",
        "event",
        "partition_key_hash",
        "result",
        "selection_mode",
        "source",
        "status",
        "stream",
        "task_kind",
    }
)
_FORBIDDEN_FRAGMENTS: Final = (
    "authorization",
    "credential",
    "password",
    "run_id",
    "secret",
    "symbol",
    "task_run_id",
    "token",
    "user_id",
)


class SafeJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        context = getattr(record, "data_context", None)
        if isinstance(context, dict):
            payload.update(context)
        for key in ("request_id", "method", "route", "exception_type"):
            value = getattr(record, key, None)
            if isinstance(value, str):
                payload[key] = value
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_structured_logging() -> None:
    root = logging.getLogger()
    if any(isinstance(handler.formatter, SafeJsonFormatter) for handler in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(SafeJsonFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def log_data_event(
    logger: logging.Logger,
    event: str,
    **context: str | int | float | bool | None,
) -> None:
    if not event or len(event) > 96:
        raise ValueError("日志 event 必须是长度不超过 96 的非空值。")
    values: dict[str, object] = {"event": event}
    for key, value in context.items():
        lowered = key.lower()
        if key not in _ALLOWED_FIELDS or any(
            fragment in lowered for fragment in _FORBIDDEN_FRAGMENTS
        ):
            raise ValueError(f"数据日志字段不在低基数安全清单：{key}。")
        if isinstance(value, str) and len(value) > 160:
            raise ValueError(f"数据日志字段 {key} 超过长度上限。")
        values[key] = value
    logger.info(event, extra={"data_context": values})


__all__ = ("SafeJsonFormatter", "configure_structured_logging", "log_data_event")
