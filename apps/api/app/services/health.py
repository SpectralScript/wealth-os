from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from redis import Redis
from sqlalchemy import text

from app.artifacts import ObjectStorageError, build_object_storage
from app.core.config import Settings
from app.db.session import engine
from app.schemas.health import ComponentHealth, HealthStatus

_MIGRATIONS = Path(__file__).resolve().parents[2] / "alembic"
_VERSIONS = _MIGRATIONS / "versions"


class DatabaseSchemaNotReady(RuntimeError):
    pass


STATUS_TEXT = {
    HealthStatus.OK: "正常",
    HealthStatus.DEGRADED: "降级",
    HealthStatus.FAILED: "失败",
}


def probe_runtime_components(settings: Settings) -> list[ComponentHealth]:
    return [
        probe_database(),
        probe_cache(settings),
        probe_object_storage(settings),
    ]


def probe_database() -> ComponentHealth:
    return run_probe(
        name="database",
        display_name="数据库",
        ok_message="数据库连接正常，迁移版本已同步。",
        failure_status=HealthStatus.FAILED,
        failure_prefix="数据库未就绪",
        operation=_ping_database,
    )


def probe_cache(settings: Settings) -> ComponentHealth:
    return run_probe(
        name="cache",
        display_name="缓存与任务队列",
        ok_message="Redis 连接正常。",
        failure_status=HealthStatus.DEGRADED,
        failure_prefix="Redis 连接失败",
        operation=lambda: _ping_cache(settings.redis_url),
    )


def probe_object_storage(settings: Settings) -> ComponentHealth:
    backend_name = (
        "本地制品目录" if settings.artifact_storage_backend == "local" else "S3 兼容对象存储"
    )
    return run_probe(
        name="object_storage",
        display_name="对象存储",
        ok_message=f"{backend_name}可用。",
        failure_status=HealthStatus.DEGRADED,
        failure_prefix=f"{backend_name}不可用",
        operation=lambda: build_object_storage(settings).healthcheck(),
    )


def run_probe(
    *,
    name: str,
    display_name: str,
    ok_message: str,
    failure_status: HealthStatus,
    failure_prefix: str,
    operation: Callable[[], None],
) -> ComponentHealth:
    try:
        operation()
    except Exception as exc:
        message = safe_probe_error(exc)
        return ComponentHealth(
            name=name,
            display_name=display_name,
            status=failure_status,
            status_text=STATUS_TEXT[failure_status],
            message=f"{failure_prefix}：{message}",
        )
    return ComponentHealth(
        name=name,
        display_name=display_name,
        status=HealthStatus.OK,
        status_text=STATUS_TEXT[HealthStatus.OK],
        message=ok_message,
    )


@lru_cache(maxsize=1)
def _migration_heads(versions_modified_at_ns: int) -> frozenset[str]:
    # 新增迁移文件时，即使开发 API 尚未重载，检查也会看到新版本。
    return frozenset(ScriptDirectory(str(_MIGRATIONS)).get_heads())


def _ping_database() -> None:
    expected = _migration_heads(_VERSIONS.stat().st_mtime_ns)
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        installed = frozenset(MigrationContext.configure(connection).get_current_heads())
    if installed != expected:
        raise DatabaseSchemaNotReady()


def _ping_cache(redis_url: str) -> None:
    client = Redis.from_url(
        redis_url,
        socket_connect_timeout=1,
        socket_timeout=1,
    )
    try:
        if not client.ping():
            raise RuntimeError("PING 未返回成功。")
    finally:
        client.close()


def safe_probe_error(error: Exception) -> str:
    if isinstance(error, DatabaseSchemaNotReady):
        return "数据库迁移版本与当前应用不一致，请执行迁移后重试。"
    if isinstance(error, ObjectStorageError):
        return str(error)[:240]
    return error.__class__.__name__
