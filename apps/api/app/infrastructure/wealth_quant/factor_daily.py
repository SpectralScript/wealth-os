"""按当前授权的标准版本刷新全目录，读取列表只批量取摘要。"""

import logging
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from typing import cast

from billiard.exceptions import SoftTimeLimitExceeded
from pydantic import TypeAdapter
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.application.input_configuration import InputConfigurations
from app.application.quant_gateway import QuantFactorCatalog
from app.application.source_control_contracts import CatalogPermissionDeniedError, CatalogPrincipal
from app.core.canonical import stable_hash
from app.core.config import get_settings
from app.core.time import CHINA_TZ, now_china
from app.db.session import SessionLocal
from app.domain.factor_daily import CATALOG_HORIZON, FactorDailySummary, summarize_factor
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.market_cache import _cache, read_cache_batch, refresh_lock
from app.models.auth import User

_LOG = logging.getLogger(__name__)
_SCHEMA = TypeAdapter(FactorDailySummary)
_MAX_IN_FLIGHT = 6
DAILY_TASK_EXPIRY = 1200


def _cycle(at: datetime) -> date:
    """每轮评估从北京时间 17 点开始，午夜后继续未完成项。"""
    return (at.astimezone(CHINA_TZ) - timedelta(hours=17)).date()


def _key(scope: str, identity: str, field: str) -> str:
    digest = stable_hash((scope, identity, field, CATALOG_HORIZON)).value
    return f"wealth-os:factor-daily:v1:{digest}"


def _eligible(catalog: QuantFactorCatalog, gaps: Mapping[str, list[str]]) -> list[str]:
    return list(dict.fromkeys(
        entry.definition.name for entry in catalog.entries
        if entry.definition and not entry.definition.availability_reason
        and not gaps.get(entry.definition.name)
    ))


def daily_summaries(
    scope: str | None, catalog: QuantFactorCatalog, gaps: Mapping[str, list[str]],
) -> dict[str, FactorDailySummary]:
    if not scope:
        return {}
    keys = {_key(scope, catalog.source_identity, name): name for name in _eligible(catalog, gaps)}
    return {keys[key]: row for key, row in read_cache_batch(list(keys), _SCHEMA).items()}


def _principal(user: User) -> CatalogPrincipal:
    return CatalogPrincipal(f"user:{user.id}", frozenset(role.code for role in user.roles))


def schedule_daily_factors(dispatch: Callable[[str, str, str, str], None]) -> None:
    gateway = get_quant_gateway()
    service = InputConfigurations(SessionLocal, gateway)
    catalog = gateway.list_factors()
    with SessionLocal() as db:
        users = db.scalars(select(User).where(User.is_active.is_(True)).options(
            selectinload(User.roles),
        ))
        principals = [_principal(user) for user in users if user.roles]
    for principal in principals:
        try:
            scope = service.factor_scope(principal)
            if not scope:
                continue
            gaps = service.factor_input_readiness(principal)
            previous = daily_summaries(scope, catalog, gaps)
            names = _eligible(catalog, gaps)
            now = now_china()
            # 未处理的定义优先，失败项退到队尾，避免前几项占满每一轮。
            names.sort(key=lambda name: (
                previous[name].checked_at.timestamp() if name in previous else 0
            ))
            cache = _cache()
            markers = {
                name: _key(scope, catalog.source_identity, name) + ":queued" for name in names
            }
            if not markers:
                continue
            # 最多另放行一批首轮任务，避免耗时的全量扩充长期占满所有名额。
            expanding = [
                markers[name] for name, row in previous.items()
                if name in markers and row.expansion == "running"
            ]
            occupied = cast(int, cache.exists(*markers.values()))
            extra = min(_MAX_IN_FLIGHT, cast(int, cache.exists(*expanding))) if expanding else 0
            slots = min(_MAX_IN_FLIGHT, _MAX_IN_FLIGHT + extra - occupied)
            if slots <= 0:
                continue
            for name in names:
                last = previous.get(name)
                if last and _cycle(last.checked_at) == _cycle(now):
                    if last.state not in {"pending", "failed"} and last.expansion not in {
                        "retry", "running",
                    }:
                        continue
                    if (now - last.checked_at).total_seconds() < 1800:
                        continue
                if cache.set(markers[name], "1", nx=True, ex=DAILY_TASK_EXPIRY + 600):
                    dispatch(principal.subject, scope, catalog.source_identity, name)
                    slots -= 1
                    if slots == 0:
                        break
        except CatalogPermissionDeniedError:
            continue
        except (RedisError, RuntimeError, ValueError):
            _LOG.warning("因子目录调度暂不可用，下一轮重试。", exc_info=True)


def refresh_daily_factor(
    subject: str, scope: str, identity: str, field: str, *, expand: bool = False,
) -> bool:
    """优先发布样本。返回 True 时，在释放当前锁后低优先级投递全量任务。"""
    key = _key(scope, identity, field)
    with refresh_lock(key, wait=0, allow_uncached=False, renewable=True) as acquired:
        if not acquired:
            return False
        cache = _cache()
        with SessionLocal() as db:
            user = db.get(User, subject.removeprefix("user:"))
            if not user or not user.is_active or not user.roles:
                cache.delete(key + ":queued")
                return False
            principal = _principal(user)
        interim = read_cache_batch([key], _SCHEMA).get(key) if expand else None
        if expand and (not interim or interim.expansion != "running"):
            return False
        try:
            service = InputConfigurations(SessionLocal, get_quant_gateway())
            report = service.preview_factor(
                principal, field, expanded=True, horizon=CATALOG_HORIZON,
                quick_market=not expand, expected_scope=scope, expected_identity=identity,
            )
            summary = summarize_factor(report)
            sampled = report.get("sample_profile") == "sampled"
            # 小样本没有有效 IC 时，扩大股票池仍可能得到有效截面。
            if not expand and (sampled or summary.state == "pending"):
                summary.expansion = "running"
                cache.set(key, summary.model_dump_json(), ex=7 * 86400)
                cache.expire(
                    key + ":queued",
                    DAILY_TASK_EXPIRY + get_settings().celery_task_time_limit_seconds,
                )
                return True
            if interim and (
                summary.state in {"pending", "failed"}
                or (interim.state == "sampled" and summary.state not in {"available", "sampled"})
            ):
                summary = interim
                summary.expansion = "retry"
            elif sampled:
                summary.expansion = "limited"
        except CatalogPermissionDeniedError:
            cache.delete(key + ":queued")
            return False
        except (ValueError, LookupError, RuntimeError, SoftTimeLimitExceeded):
            _LOG.warning("因子日评估未完成：%s", field, exc_info=True)
            if interim:
                summary = interim
                summary.expansion = "retry"
            else:
                summary = FactorDailySummary(state="failed", checked_at=now_china())
        cache.set(key, summary.model_dump_json(), ex=7 * 86400)
        cache.delete(key + ":queued")
        return False
