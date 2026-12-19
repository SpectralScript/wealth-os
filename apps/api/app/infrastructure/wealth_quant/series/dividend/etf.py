"""长青红利的单标的盘前观察。边界和停牌状态分别固定来源，不从空记录推断可交易。"""

import json
from datetime import date, datetime
from math import isfinite

from wealth_quant.providers.futu_openapi import FutuOpenAPIError
from wealth_quant.providers.tushare import TushareProviderError

from app.core.time import ensure_china_timezone, now_china
from app.domain.dividend_manual import BOND
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.managed_data import standard_data_admission
from app.infrastructure.managed_futu import bond_snapshot
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp


def current(proof: Row) -> bool:
    for code in ("etf_auction_limits", "futu_etf_auction"):
        bound = standard_data_admission(code)
        if not bound or proof.get(code) != bound.cache_key:
            return False
    return True


def _price(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or value <= 0
        or round(value, 3) != value
    ):
        raise FeedError("国债 ETF 价格缺失或精度异常")
    return float(value)


def observe(feed: CloseFeed, day: date) -> Row:
    bound = standard_data_admission("etf_auction_limits")
    if not bound or (bound.source_id, bound.source_revision) != (
        feed.source.source_id,
        feed.source.source_revision,
    ):
        raise FeedError("国债 ETF 涨跌停来源未授权或已变更")
    raw = feed.source.provider(candidate_endpoints=("etf_limit",)).fetch_native(
        "etf_limit",
        ts_code=BOND,
        trade_date=stamp(day),
        fields="ts_code,trade_date,pre_close,up_limit,down_limit",
    )
    rows = [r for batch in raw.batches for r in batch.to_pylist()]
    received = now_china()
    if len(rows) != 1 or rows[0].get("ts_code") != BOND or rows[0].get("trade_date") != stamp(day):
        raise FeedError("国债 ETF 当日涨跌停数据缺失、重复或日期不符")
    floor, ref, ceiling = (_price(rows[0].get(k)) for k in ("down_limit", "pre_close", "up_limit"))
    if not floor < ref < ceiling:
        raise FeedError("国债 ETF 涨跌停范围异常")
    quote, stopped, status, source = bond_snapshot()
    if quote.symbol != "SH.511010":
        raise FeedError("国债 ETF 代码不匹配")
    record = dict(
        symbol=BOND,
        trade_date=str(day),
        down_limit=floor,
        pre_close=ref,
        up_limit=ceiling,
        etf_auction_limits=bound.cache_key,
        limits_received=received.isoformat(),
        futu_etf_auction=source.cache_key,
        observed_at=ensure_china_timezone(quote.observed_at).isoformat(),
        quote_date=str(quote.trade_date),
        known_at=now_china().isoformat(),
        last=quote.last,
        suspension=stopped,
        sec_status=status,
    )
    if not current(record):
        raise FeedError("国债 ETF 行情授权已变化")
    feed.proof.update(json.dumps(record, sort_keys=True, allow_nan=False).encode())
    return record


def validate(record: Row, day: date, close: float) -> None:
    received = datetime.fromisoformat(record["known_at"])
    observed = datetime.fromisoformat(record["observed_at"])
    if (
        record["quote_date"] != str(day)
        or record["trade_date"] != str(day)
        or (received.hour, received.minute) >= (9, 25)
        or received.date() != day
        or observed.date() != day
        or not 0 <= (received - observed).total_seconds() <= 120
    ):
        raise FeedError("国债 ETF 当日快照尚未更新或已过期")
    if record["suspension"] is not False or record["sec_status"] == "SUSPENDED":
        raise FeedError("国债 ETF 停牌或停牌标志异常")
    if record["sec_status"] not in {"NORMAL", "TO_BE_OPEN"}:
        raise FeedError("国债 ETF 不在正常或待开盘状态")
    if record["pre_close"] != _price(close):
        raise FeedError("国债 ETF 参考前收与计划不符，请同步行情重算")
    if not record["down_limit"] <= _price(record["last"]) <= record["up_limit"]:
        raise FeedError("国债 ETF 最新价超出当日价格范围")


def verify(feed: CloseFeed, day: date, close: float, log: Row) -> Row:
    log.pop("bond_market", None)
    try:
        record = observe(feed, day)
        log["bond_market"] = record
        validate(record, day, close)
        return record
    except FeedError:
        raise
    except (
        FutuOpenAPIError,
        TushareProviderError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
    ) as exc:
        raise FeedError("国债 ETF 行情或交易状态不可用，请检查数据授权") from exc
