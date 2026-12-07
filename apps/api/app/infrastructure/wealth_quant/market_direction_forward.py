"""把已授权的收盘批次交给 Wealth Quant 的 M02 前瞻留档。"""

import logging
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.data_preparation import workspace_root
from app.infrastructure.wealth_quant.market_cache import refresh_lock
from app.models.auth import User
from app.models.factor_close_feed import FactorCloseFeed

_LOG = logging.getLogger(__name__)


def refresh_market_direction_forward_feeds() -> None:
    """日终可用时点达到后，在原盘后队列中为已启用的研究执行固定参数推理。"""
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.workspace.market_direction_forward import refresh_market_direction_forward

    # 标准日频的可用时点在交易日结束。沿用已有午夜盘后补齐时段。
    if now_china().hour != 0:
        return
    source = enabled_tushare_source()
    if source is None:
        return
    with SessionLocal() as session:
        feeds = session.scalars(
            select(FactorCloseFeed)
            .join(User, User.id == FactorCloseFeed.owner_id)
            .where(
                User.is_active.is_(True), FactorCloseFeed.market_wide.is_(True),
                FactorCloseFeed.source_id == source.source_id,
                FactorCloseFeed.source_revision == source.source_revision,
                FactorCloseFeed.ready_through.is_not(None),
            )
        ).all()
    authorization = f"{source.source_id}:{source.source_revision}"
    for feed in feeds:
        if not feed.workspace_key or not feed.ready_through or not feed.versions:
            continue
        root = workspace_root(
            Path(get_settings().wealth_quant_runtime_root), feed.workspace_key,
        )
        with refresh_lock(
            f"wealth-os:m02-forward:{feed.workspace_key}", timeout=840, wait=0,
            allow_uncached=False,
        ) as acquired:
            if not acquired:
                continue
            try:
                with open_workspace(
                    WorkspaceConfig(root=root), providers={"tushare": source.provider()},
                ) as workspace:
                    pending, settled = refresh_market_direction_forward(
                        workspace, authorization=authorization, session=feed.ready_through,
                        feed_versions=tuple(feed.versions),
                    )
                if pending or settled:
                    _LOG.info(
                        "M02 形成日 %s 新增留档 %s 条，成熟 %s 条。",
                        feed.ready_through, pending, settled,
                    )
            except (LookupError, ValueError, TushareProviderError) as error:
                _LOG.info("M02 标准数据尚未就绪，将在下次盘后补齐时重试。%s", error)
