"""只在当日 ST 名单尚未发布时，按沪深交易所当日两融标的正向核验。"""

from datetime import date
from typing import Any

from wealth_quant.providers.tushare import TushareProviderError

from app.core.time import now_china
from app.infrastructure.managed_data import standard_data_admission
from app.infrastructure.wealth_quant.series.market import (
    ACTIVE,
    CloseFeed,
    PendingWarningList,
    stamp,
)


def _early(feed: CloseFeed, day: date, buys: set[str]) -> dict[str, Any]:
    # 仅沪深实施风险警示当日调出两融范围，未列入绝不反推为 ST。
    if not feed.source or now_china().date() != day:
        return {}
    binding = standard_data_admission("cn_auction_margin_securities")
    if not binding or (binding.source_id, binding.source_revision) != (
        feed.source.source_id,
        feed.source.source_revision,
    ):
        return {}
    previous = max(d for d in feed.days if d < day)
    prior = feed.rows("stock_st", trade_date=stamp(previous))
    if not prior or any(r["trade_date"] != stamp(previous) for r in prior):
        return {}
    candidates = buys - {r["ts_code"] for r in prior}
    rows = feed.rows("margin_secs", trade_date=stamp(day))
    names: dict[str, str] = {}
    seen: set[str] = set()
    for row in rows:
        symbol = row["ts_code"]
        if symbol not in candidates or not ACTIVE.fullmatch(symbol):
            continue
        if symbol in seen:
            names.pop(symbol, None)
            continue
        seen.add(symbol)
        name = row["name"]
        if (
            row["trade_date"] == stamp(day)
            and row["exchange"] == ("SSE" if symbol.endswith(".SH") else "SZSE")
            and isinstance(name, str)
            and name.strip() not in ("", "--")
            and "ST" not in "".join(name.upper().split())
            and "退" not in name
        ):
            names[symbol] = name
    now = now_china()
    if not names or now.date() != day or standard_data_admission(binding.item_code) != binding:
        return {}
    return dict(
        trade_date=str(day),
        previous=str(previous),
        known_at=now.isoformat(),
        source_version=binding.cache_key,
        names=names,
    )


def check_buys(
    feed: CloseFeed, day: date, buys: set[str], log: dict[str, Any]
) -> tuple[set[str], set[str]]:
    early = log.pop("early_warning_check", {})
    if early:
        log["prior_warning_check"] = early
    log.pop("warning_pending", None)
    if not buys:
        return set(), set()
    try:
        try:
            rows = feed.rows("stock_st", trade_date=stamp(day))
        except PendingWarningList:
            rows = []
        if rows:
            log["warning_list_day"] = str(day)
            warned = {r["ts_code"] for r in rows}
            conflict = warned.intersection(log.get("prior_warning_check", {}).get("names", {}))
            if conflict:
                log["warning_conflict"] = sorted(conflict)
            return warned, set()
        # 当日正式名单一旦到达，后续缺失时不能降级放行已被拦截的买单。
        if log.get("warning_list_day") == str(day):
            return set(), buys
        proof = _early(feed, day, buys)
        if proof:
            log["early_warning_check"] = proof
        return set(), buys.difference(proof.get("names", {}))
    except (TushareProviderError, ValueError, TypeError, KeyError):
        # 授权异常、错日或截断都不能充当无风险证明，卖单和 ETF 独立核验。
        return set(), buys
