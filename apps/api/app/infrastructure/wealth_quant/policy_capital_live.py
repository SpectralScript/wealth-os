"""消费 WealthQuant 来源适配器，按标准数据授权隔离政策资金读取缓存。"""

from datetime import datetime, time, timedelta
from typing import Literal

from pydantic import TypeAdapter
from sqlalchemy.orm import Session
from wealth_quant.providers.csrc_policy_notices import csrc_policy_notices
from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError
from wealth_quant.providers.tushare.policy_capital import (
    disclosed_stock_positions,
    etf_share_observations,
)

from app.application.policy_capital_types import (
    PolicyCapitalEtfFeed,
    PolicyCapitalFeedStatus,
    PolicyCapitalNoticesFeed,
    PolicyCapitalStockFeed,
)
from app.infrastructure.managed_data import DataReadAdmission, standard_data_admission
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_cache import cached_projection


def _tushare(
    db: Session, code: str
) -> (
    tuple[DataReadAdmission, ManagedTushareSource]
    | Literal["unconfigured", "permission", "unavailable"]
):
    admission = standard_data_admission(code, db=db)
    if admission is None:
        return "unconfigured"
    source = enabled_tushare_source()
    if source is None:
        return "permission"
    if (source.source_id, source.source_revision) != (
        admission.source_id,
        admission.source_revision,
    ):
        return "unavailable"
    return admission, source


def _status(error: ValueError | TushareProviderError) -> PolicyCapitalFeedStatus:
    if isinstance(error, TushareProviderError) and error.kind in {
        TushareErrorKind.AUTHENTICATION,
        TushareErrorKind.PERMISSION,
    }:
        return "permission"
    return "unavailable"


def read_policy_notices(db: Session, page: int, now: datetime) -> PolicyCapitalNoticesFeed:
    admission = standard_data_admission("cn_policy_csrc_notices", db=db)
    if admission is None:
        return PolicyCapitalNoticesFeed(status="unconfigured")

    def load() -> PolicyCapitalNoticesFeed:
        data = csrc_policy_notices(page=page, as_of=now)
        return PolicyCapitalNoticesFeed(
            status="ok" if data.items else "empty",
            checked_at=now,
            items=data.items,
            scanned_from=data.scanned_from,
            scanned_to=data.scanned_to,
            next_page=data.next_page,
        )

    try:
        return cached_projection(
            "policy-capital:official:v1",
            (admission.cache_key, now.date(), page),
            TypeAdapter(PolicyCapitalNoticesFeed),
            load,
            ttl=1800,
        )
    except (OSError, ValueError, KeyError, TypeError):
        return PolicyCapitalNoticesFeed(status="unavailable", checked_at=now)


def read_policy_stock(db: Session, symbol: str, now: datetime) -> PolicyCapitalStockFeed:
    managed = _tushare(db, "cn_policy_stock_holders")
    if isinstance(managed, str):
        return PolicyCapitalStockFeed(status=managed, symbol=symbol)
    admission, source = managed
    end = now.date()
    start = end - timedelta(days=760)

    def load() -> PolicyCapitalStockFeed:
        result = disclosed_stock_positions(
            source.provider(),
            symbol,
            start=start,
            end=end,
        )
        status: PolicyCapitalFeedStatus = (
            "partial" if result.excluded_rows else "ok" if result.records else "empty"
        )
        return PolicyCapitalStockFeed(
            status=status,
            checked_at=now,
            symbol=symbol,
            latest_report_on=result.latest_report_on,
            items=result.records,
            excluded_rows=result.excluded_rows,
        )

    try:
        return cached_projection(
            "policy-capital:stock:v1",
            (admission.cache_key, end, symbol),
            TypeAdapter(PolicyCapitalStockFeed),
            load,
            ttl=3600,
        )
    except (ValueError, TushareProviderError) as error:
        return PolicyCapitalStockFeed(status=_status(error), checked_at=now, symbol=symbol)


def read_policy_etf(db: Session, symbol: str, now: datetime, duration: int) -> PolicyCapitalEtfFeed:
    managed = _tushare(db, "cn_policy_etf_shares")
    if isinstance(managed, str):
        return PolicyCapitalEtfFeed(status=managed, symbol=symbol)
    admission, source = managed
    # 基金份额通常在随后交易日才齐备，展示已查日与最近一条观测的差异。
    end = now.date() if now.time() >= time(15) else now.date() - timedelta(days=1)
    start = end - timedelta(days=duration)

    def load() -> PolicyCapitalEtfFeed:
        values = etf_share_observations(source.provider(), symbol, start=start, end=end)
        latest = next((row.day for row in reversed(values) if row.shares is not None), None)
        expected = values[-1].day if values else None
        status: PolicyCapitalFeedStatus = (
            "empty"
            if latest is None
            else (
                "partial"
                if latest != expected or any(row.shares is None for row in values)
                else "ok"
            )
        )
        return PolicyCapitalEtfFeed(
            status=status,
            checked_at=now,
            symbol=symbol,
            expected_session=expected,
            latest_observation=latest,
            items=values if latest else (),
        )

    try:
        return cached_projection(
            "policy-capital:etf:v1",
            (admission.cache_key, end, symbol, duration),
            TypeAdapter(PolicyCapitalEtfFeed),
            load,
            ttl=900,
        )
    except (ValueError, TushareProviderError) as error:
        return PolicyCapitalEtfFeed(status=_status(error), checked_at=now, symbol=symbol)
