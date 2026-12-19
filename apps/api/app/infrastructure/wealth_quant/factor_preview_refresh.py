"""调度用户正在查看的评估，并复用已授权任务进行盘后刷新。"""

import logging
from contextlib import suppress
from typing import cast

from billiard.exceptions import SoftTimeLimitExceeded
from kombu.exceptions import OperationalError  # type: ignore[import-untyped]
from pydantic import BaseModel, TypeAdapter
from redis import Redis
from redis.exceptions import RedisError

from app.application.input_configuration import InputConfigurations
from app.application.source_control_contracts import CatalogPrincipal
from app.core.canonical import stable_hash
from app.core.time import now_china
from app.db.session import SessionLocal
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.market_cache import _cache, refresh_lock
from app.models.auth import User

_QUEUE = "wealth-os:factor-study:refresh:v1"
_TASK = "wealth_os.market_monitor.refresh_factor_previews"
_TTL = 7 * 86_400
_MAX_INTERACTIVE_WAIT = 120
_LOG = logging.getLogger(__name__)


def _owner_key(subject: str) -> str:
    return f"{_QUEUE}:owner:{stable_hash(subject).value}"


class _PreviewRequest(BaseModel):
    subject: str
    factor: str
    object_type: str | None = None


_REQUEST = TypeAdapter(_PreviewRequest)


def _job_key(key: str, quick: bool) -> str:
    return f"{key}:job:v2:{'sample' if quick else 'full'}"


def _failure_key(key: str, quick: bool) -> str:
    return f"{_job_key(key, quick)}:failed"


def remember_factor_preview(
    principal: CatalogPrincipal,
    factor: str,
    *,
    schedule: bool = False,
    quick: bool = False,
    object_type: str | None = None,
) -> bool:
    """登记当前授权请求，返回评估是否可继续等待。"""
    if not principal.subject.startswith("user:"):
        return not schedule
    key = f"{_QUEUE}:{stable_hash((principal.subject, factor, object_type, None)).value}"
    request = _PreviewRequest(subject=principal.subject, factor=factor, object_type=object_type)
    try:
        cache = _cache()
        with cache.pipeline(transaction=True) as store:
            store.set(key, request.model_dump_json(), ex=_TTL)
            store.zadd(_QUEUE, {key: now_china().timestamp() + 600}, nx=True)
            store.sadd(_owner_key(principal.subject), key)
            store.expire(_owner_key(principal.subject), _TTL)
            store.execute()
        if not schedule:
            return True
        if cache.exists(_failure_key(key, quick)):
            return False
        scheduled = _request_refresh(cache, key, quick=quick)
        if quick:
            now = int(now_china().timestamp())
            cache.set(f"{key}:waiting", now, nx=True, ex=600)
            since = cast(bytes | None, cache.get(f"{key}:waiting"))
            if since and now - int(since) >= _MAX_INTERACTIVE_WAIT:
                return False
        return scheduled
    except RedisError:
        return False


def _request_refresh(cache: Redis, key: str, *, quick: bool = False) -> bool:
    from app.workers.celery_app import celery_app

    marker = _job_key(key, quick)
    expires = 90 if quick else 120
    try:
        if cache.exists(f"{marker}:refresh"):
            return True
        if cache.set(marker, "1", ex=expires + 15, nx=True):
            try:
                celery_app.send_task(
                    _TASK,
                    kwargs={"request_key": key, "quick": quick},
                    expires=expires,
                    priority=0 if quick else 6,
                    retry=False,
                )
            except (RedisError, OperationalError):
                cache.delete(marker)
                return False
        return True
    except RedisError:
        return False


def prioritize_factor_close_previews(subjects: tuple[str, ...]) -> None:
    with suppress(RedisError):
        cache = _cache()
        for subject in subjects:
            keys = cast(set[bytes], cache.smembers(_owner_key(subject)))
            if keys:
                cache.zadd(_QUEUE, dict.fromkeys(keys, 0), xx=True)


def refresh_factor_previews(request_key: str | None = None, *, quick: bool = False) -> None:
    """互动任务处理指定因子，盘后任务只负责派发到期的全量计算。"""
    with suppress(RedisError):
        cache = _cache()
        if request_key is not None:
            if request_key.startswith(f"{_QUEUE}:"):
                _run_preview(cache, request_key, quick=quick)
            return
        now = now_china().timestamp()
        keys = cast(list[bytes], cache.zrangebyscore(_QUEUE, float("-inf"), now, start=0, num=6))
        for raw_key in keys:
            key = raw_key.decode()
            if not cache.exists(key):
                cache.zrem(_QUEUE, key)
            elif _request_refresh(cache, key):
                cache.zadd(_QUEUE, {key: now + 600}, xx=True)


def _run_preview(cache: Redis, key: str, *, quick: bool) -> None:
    marker = _job_key(key, quick)
    failure = _failure_key(key, quick)
    try:
        # 全量任务被中断时，残留锁不能阻塞代表性样本的计算。
        with refresh_lock(marker, wait=0, allow_uncached=False, renewable=True) as run:
            if not run:
                return
            cache.delete(marker)
            payload = cast(bytes | None, cache.get(key))
            if payload is None:
                cache.zrem(_QUEUE, key)
                return
            request = _REQUEST.validate_json(payload)
            with SessionLocal() as db:
                user = db.get(User, request.subject.removeprefix("user:"))
                if user is None or not user.is_active:
                    cache.zrem(_QUEUE, key)
                    return
                principal = CatalogPrincipal(
                    request.subject, frozenset(role.code for role in user.roles),
                )
            result = InputConfigurations(SessionLocal, get_quant_gateway()).preview_factor(
                principal, request.factor, object_type=request.object_type, expanded=not quick,
                quick_market=quick,
            )
            if result["state"] != "pending":
                cache.delete(f"{key}:waiting", failure)
            if not quick and result.get("sample_profile") == "sampled":
                # 达到合并容量上限后，避免每次前端轮询都重复发起全市场合并。
                cache.set(failure, "1", ex=600)
            if quick and result.get("sample_profile") in {"sampled", "recent"}:
                if not _request_refresh(cache, key):
                    cache.set(_failure_key(key, False), "1", ex=30)
            _LOG.info(
                "因子评估已处理 %s %s %s",
                request.factor, "样本" if quick else "全量", result["state"],
            )
    except (ValueError, LookupError, RuntimeError, SoftTimeLimitExceeded):
        cache.set(failure, "1", ex=30)
        cache.zadd(_QUEUE, {key: now_china().timestamp() + 60}, xx=True)
        _LOG.warning("因子评估未完成。", exc_info=True)
