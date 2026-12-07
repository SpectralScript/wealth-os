"""将受管 TuShare 的盘后标准批次原子登记给订阅账号。"""

import logging
import re
from datetime import date, timedelta

from sqlalchemy import select

from app.core.canonical import stable_hash
from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.infrastructure.managed_data import current_data_source
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.data_preparation import workspace_root
from app.infrastructure.wealth_quant.market_cache import refresh_lock
from app.models.auth import User
from app.models.factor_close_feed import FactorCloseFeed

_LOG = logging.getLogger(__name__)
_CLOSE_PIPELINE = 2


def configure_factor_close_feed(
    email: str | None,
    symbols: tuple[str, ...],
    lookback: int,
    *,
    market_wide: bool = False,
) -> None:
    pool = sorted(set(value.upper() for value in symbols))
    if not 3 <= len(pool) <= 32 or any(
        not re.fullmatch(r"\d{6}\.(SH|SZ)", value) for value in pool
    ):
        raise ValueError("盘后订阅需要 3 至 32 只不同的沪深股票。")
    if not 30 <= lookback <= 730:
        raise ValueError("盘后历史范围须为 30 至 730 个自然日。")
    with SessionLocal.begin() as session:
        query = select(User).where(User.is_active.is_(True))
        if email:
            query = query.where(User.email == email)
        elif get_settings().environment != "development":
            raise ValueError("请明确指定订阅账号。")
        users = session.scalars(query.limit(2)).all()
        if len(users) != 1:
            raise ValueError("请明确指定一个启用的订阅账号。")
        source = current_data_source(session, "tushare")
        if source is None:
            raise ValueError("TuShare 来源尚未启用或缺少准入。")
        owner = users[0].id
        feed = session.get(FactorCloseFeed, owner)
        if feed is None:
            session.add(
                FactorCloseFeed(
                    owner_id=owner,
                    source_id=source.id,
                    symbols=pool,
                    history_days=lookback,
                    market_wide=market_wide,
                    versions=[],
                )
            )
        else:
            if (feed.source_id, feed.symbols) != (source.id, pool) or (
                feed.market_wide and not market_wide
            ):
                feed.ready_through = None
                feed.versions = []
            feed.source_id, feed.symbols, feed.history_days = source.id, pool, lookback
            if market_wide and not feed.market_wide:
                feed.ready_through = None
            feed.market_wide = market_wide


def refresh_market_return_histories() -> list[tuple[date, int]]:
    """为 M01 补齐最新已确认收盘日的长历史。"""
    return _refresh_research_histories(stock_selection=False)


def refresh_stock_selection_histories() -> list[tuple[date, int]]:
    """为 S01 补齐最新已确认收盘日的全市场长历史。"""
    return _refresh_research_histories(stock_selection=True)


def _refresh_research_histories(*, stock_selection: bool) -> list[tuple[date, int]]:
    from pathlib import Path

    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.data.access.selection import select_standard_inputs
    from wealth_quant.workspace import (
        publish_market_return_history,
        publish_stock_selection_history,
    )
    from wealth_quant.workspace.stock_selection_history import stock_selection_history_start

    source = enabled_tushare_source()
    if source is None:
        raise ValueError("TuShare 来源尚未启用或缺少准入。")
    with SessionLocal() as session:
        feeds = session.scalars(
            select(FactorCloseFeed)
            .join(User, User.id == FactorCloseFeed.owner_id)
            .where(
                User.is_active.is_(True),
                FactorCloseFeed.source_id == source.source_id,
                FactorCloseFeed.market_wide.is_(True),
                FactorCloseFeed.ready_through.is_not(None),
            )
        ).all()
    updates = []
    for feed in feeds:
        if (
            not feed.workspace_key
            or not feed.ready_through
            or feed.source_revision != source.source_revision
        ):
            continue
        key = feed.workspace_key
        with refresh_lock(
            f"wealth-os:factor-close:{key}",
            wait=5,
            renewable=True,
            allow_uncached=False,
        ) as acquired:
            if not acquired:
                continue
            root = workspace_root(Path(get_settings().wealth_quant_runtime_root), key)
            with open_workspace(
                WorkspaceConfig(root=root, raw_maximum_age=None),
                providers={"tushare": source.provider()},
            ) as workspace:
                if stock_selection:
                    inputs = select_standard_inputs(
                        workspace.data.repository,
                        {"trading_calendar"},
                        start=stock_selection_history_start(feed.ready_through),
                        end=feed.ready_through + timedelta(days=1),
                        allowed=tuple(DataVersionId(value) for value in feed.versions),
                    )
                    calendar = inputs.get("trading_calendar")
                    if calendar is None:
                        raise LookupError("S01 长历史补录须先发布长期标准交易日历。")
                    published = publish_stock_selection_history(
                        workspace, feed.ready_through, calendar,
                    )
                else:
                    published = publish_market_return_history(workspace, feed.ready_through)
                replaced = {workspace.data.repository.get(value).data_name for value in published}
                versions = [
                    value
                    for value in feed.versions
                    if workspace.data.repository.get(DataVersionId(value)).data_name not in replaced
                ]
                versions.extend(map(str, published))
            with SessionLocal.begin() as session:
                current = session.get(FactorCloseFeed, feed.owner_id, with_for_update=True)
                bound = current_data_source(session, "tushare")
                if (
                    current is None
                    or bound is None
                    or (bound.id, bound.lock_version) != (source.source_id, source.source_revision)
                    or (current.workspace_key, current.ready_through, current.versions)
                    != (key, feed.ready_through, feed.versions)
                    or not current.market_wide
                ):
                    continue
                current.versions = versions
                updates.append((feed.ready_through, len(published)))
    return updates


def refresh_factor_close_feeds(
    through: date | None = None,
    *,
    force: bool = False,
) -> list[tuple[str, date, int]]:
    from pathlib import Path

    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.modeling.stock_selection_windows import STOCK_SELECTION_RESEARCH_YEARS
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.workspace import publish_factor_close_inputs, publish_stock_selection_history

    source = enabled_tushare_source()
    if source is None:
        return []
    now = now_china()
    day = through or now.date() - timedelta(days=now.hour < 17)
    updates = []
    with SessionLocal() as session:
        feeds = session.scalars(
            select(FactorCloseFeed)
            .join(User, User.id == FactorCloseFeed.owner_id)
            .where(User.is_active.is_(True), FactorCloseFeed.source_id == source.source_id)
        ).all()
    for feed in feeds:
        key = stable_hash(
            (_CLOSE_PIPELINE, feed.owner_id, source.key, feed.symbols, feed.history_days)
        ).value.removeprefix("sha256:")
        if (
            not force
            and feed.ready_through
            and feed.ready_through >= day
            and feed.source_revision == source.source_revision
            and feed.workspace_key == key
        ):
            continue
        with refresh_lock(
            f"wealth-os:factor-close:{key}", timeout=840, wait=0, allow_uncached=False
        ) as run:
            if not run:
                continue
            try:
                path = workspace_root(Path(get_settings().wealth_quant_runtime_root), key)
                config = WorkspaceConfig(root=path, raw_maximum_age=None)
                with open_workspace(config, providers={"tushare": source.provider()}) as workspace:
                    batch = publish_factor_close_inputs(
                        workspace,
                        tuple(feed.symbols),
                        start=day - timedelta(days=feed.history_days),
                        target=day,
                        supplemental=True,
                        market_wide=feed.market_wide,
                    )
                    versions = [str(value) for value in batch.versions]
                    published = {
                        workspace.data.repository.get(value).data_name for value in batch.versions
                    }
                    missing = {asset for asset, _ in batch.unavailable} - published
                    if (
                        feed.market_wide and feed.workspace_key == key
                        and feed.source_revision == source.source_revision
                    ):
                        repository = workspace.data.repository
                        previous = (repository.get(DataVersionId(value)) for value in feed.versions)
                        long_history = [
                            item.version_id for item in previous
                            if item.recipe.parameters.get("history") == "s01"
                            and item.recipe.parameters.get("research_years")
                            == STOCK_SELECTION_RESEARCH_YEARS
                        ]
                        calendar = next((
                            value for value in batch.versions
                            if repository.get(value).data_name == "trading_calendar"
                        ), None)
                        if long_history and calendar is not None:
                            try:
                                histories = publish_stock_selection_history(
                                    workspace, batch.session, calendar,
                                )
                            except (LookupError, ValueError, TushareProviderError) as error:
                                _LOG.info("S01 长历史尚未就绪，保留此前标准批次。%s", error)
                                histories = tuple(long_history)
                            versions.extend(map(str, histories))
                    if (
                        missing
                        and feed.workspace_key == key
                        and feed.source_revision == source.source_revision
                    ):
                        versions.extend(
                            value
                            for value in feed.versions
                            if workspace.data.repository.get(DataVersionId(value)).data_name
                            in missing
                        )
            except (LookupError, TushareProviderError) as error:
                _LOG.info("盘后标准输入尚未就绪，保留上一次有效批次。%s", error)
                continue
            for asset, reason in batch.unavailable:
                _LOG.info("盘后补充标准数据未就绪 %s · %s", asset, reason)
            with SessionLocal.begin() as session:
                current = session.get(FactorCloseFeed, feed.owner_id, with_for_update=True)
                bound = current_data_source(session, "tushare")
                if (
                    current is None
                    or bound is None
                    or (bound.id, bound.lock_version) != (source.source_id, source.source_revision)
                    or (
                        current.source_id,
                        current.symbols,
                        current.history_days,
                        current.market_wide,
                    )
                    != (feed.source_id, feed.symbols, feed.history_days, feed.market_wide)
                    or (current.ready_through is not None and current.ready_through > batch.session)
                ):
                    continue
                current.versions = versions
                current.ready_through = batch.session
                current.sample_start = batch.start
                current.workspace_key = key
                current.source_revision = source.source_revision
                updates.append((f"user:{current.owner_id}", batch.session, len(current.versions)))
    return updates
