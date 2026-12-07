"""跨 API 与 Worker 进程共享的可重建行情与计算投影。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from functools import lru_cache
from threading import Event, Thread
from typing import cast
from zlib import compress, decompress
from zlib import error as CompressionError

from pydantic import TypeAdapter, ValidationError
from redis import Redis
from redis.exceptions import RedisError
from redis.lock import Lock

from app.core.canonical import stable_hash
from app.core.config import get_settings


@lru_cache(maxsize=1)
def _cache() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=2)


def _read_cache[T](key: str, schema: TypeAdapter[T]) -> T | None:
    try:
        content = cast(bytes | None, _cache().get(key))
        return schema.validate_json(content) if content else None
    except (RedisError, ValidationError):
        return None


def read_cache_batch[T](keys: list[str], schema: TypeAdapter[T]) -> dict[str, T]:
    if not keys:
        return {}
    try:
        rows = cast(list[bytes | None], _cache().mget(keys))
    except RedisError:
        return {}
    values: dict[str, T] = {}
    for key, row in zip(keys, rows, strict=True):
        if row:
            with suppress(ValidationError):
                values[key] = schema.validate_json(row)
    return values


def _write_cache(key: str, content: str | bytes, seconds: int) -> None:
    with suppress(RedisError):
        _cache().set(key, content, ex=seconds)


@contextmanager
def refresh_lock(
    key: str, *, timeout: int = 45, wait: int = 14, allow_uncached: bool = True,
    renewable: bool = False,
) -> Iterator[bool]:
    """同一刷新任务只由一个进程执行，可控制缓存故障时是否直读。"""
    lease = min(30, timeout) if renewable else timeout
    try:
        lock = Lock(
            _cache(), f"{key}:refresh", timeout=lease, blocking_timeout=wait,
            thread_local=not renewable,
        )
        acquired = lock.acquire()
    except RedisError:
        yield allow_uncached
        return
    stop = Event() if acquired and renewable else None
    heartbeat = None
    try:
        if stop is not None:
            heartbeat = Thread(target=_renew_lock, args=(lock, stop, lease / 3), daemon=True)
            heartbeat.start()
        yield acquired
    finally:
        if stop is not None and heartbeat is not None:
            stop.set()
            if heartbeat.ident is not None:
                heartbeat.join()
        if acquired:
            with suppress(RedisError):
                lock.release()


def _renew_lock(lock: Lock, stop: Event, interval: float) -> None:
    # Worker 被强制终止时，续租随进程退出，下一次轮询可等短租约到期后接手。
    with suppress(RedisError):
        while not stop.wait(interval):
            lock.reacquire()


def cached_projection[T](
    operation: str,
    inputs: object,
    schema: TypeAdapter[T],
    calculate: Callable[[], T],
    *,
    ttl: int = 86_400,
    lock_timeout: int = 45,
    when_busy: Callable[[], T] | None = None,
    renewable: bool = False,
) -> T:
    key = _projection_key(operation, inputs)
    cached = _read_projection(key, schema)
    if cached is not None:
        return cached
    with refresh_lock(
        key, timeout=lock_timeout, wait=0 if when_busy else 14, renewable=renewable,
    ) as acquired:
        cached = _read_projection(key, schema)
        if cached is not None:
            return cached
        if not acquired and when_busy is not None:
            return when_busy()
        value = calculate()
        if acquired:
            _write_cache(key, compress(schema.dump_json(value)), ttl)
        return value


def read_cached_projection[T](operation: str, inputs: object, schema: TypeAdapter[T]) -> T | None:
    return _read_projection(_projection_key(operation, inputs), schema)


def _projection_key(operation: str, inputs: object) -> str:
    return f"wealth-os:projections:{operation}:{stable_hash(inputs)}"


def _read_projection[T](key: str, schema: TypeAdapter[T]) -> T | None:
    try:
        content = cast(bytes | None, _cache().get(key))
        return schema.validate_json(decompress(content)) if content else None
    except (RedisError, ValidationError, CompressionError):
        return None
