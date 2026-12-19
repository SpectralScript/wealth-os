"""盘后受管读模型。固定字段、来源修订、日期、成交量单位与财务可知日。"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable
from datetime import date, timedelta

from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership
from wealth_quant.features.market_volume import (
    measure_volume_price_range,
    volume_price_range_start,
)
from wealth_quant.strategy.series.api import resonance_selection as selection

from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.managed_data import require_registered_endpoint
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.market_monitor import (
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_level_two,
    read_shenwan_memberships,
    shenwan_catalog,
)

FIELDS = {
    "namechange": "ts_code,name,start_date,end_date,ann_date",
    "etf_share_size": "ts_code,trade_date,total_share,total_size",
    "index_member_all": "ts_code,l1_code,l2_code,l3_code,in_date,out_date",
    "fund_daily": "ts_code,trade_date,close,vol,amount",
    "daily": "ts_code,trade_date,open,close,pre_close,vol,amount",
    "suspend_d": "ts_code,trade_date,suspend_type,suspend_timing",
    "margin_secs": "trade_date,ts_code,name,exchange",
    "stock_st": "ts_code,trade_date",
    "daily_basic": "ts_code,trade_date,circ_mv",
    "stk_limit": "ts_code,trade_date,up_limit,down_limit",
    "adj_factor": "ts_code,trade_date,adj_factor",
    "index_daily": "ts_code,trade_date,close",
    "income": "ts_code,ann_date,f_ann_date,end_date,report_type,n_income_attr_p",
    "cashflow": "ts_code,ann_date,f_ann_date,end_date,report_type,n_cashflow_act",
    "balancesheet": "ts_code,ann_date,f_ann_date,end_date,report_type,total_assets,total_liab",
}
ACTIVE = selection.ACTIVE


def stamp(day: date) -> str:
    return day.strftime("%Y%m%d")


def recent_input(params: dict[str, str]) -> bool:
    """近期可能补齐的交易日数据只做短缓存，防止盘后不完整结果跨日复用。"""
    from app.core.time import now_china

    key = params.get("trade_date") or params.get("ex_date")
    return bool(key and key >= stamp(now_china().date() - timedelta(days=7)))


class PendingWarningList(FeedError):
    """当日名单尚未发布，不能把空响应当作没有风险警示。"""


class CloseFeed:
    def __init__(self, start: date, end: date):
        source = enabled_tushare_source()
        if not source:
            raise FeedError("行情来源未启用或未授权，请检查数据源")
        self.source = source
        self.provider = source.provider()
        self.days = sorted(
            set(read_market_calendar(source, start - timedelta(days=230), end + timedelta(days=24)))
        )
        if not self.days or self.days[-1] <= end:
            raise FeedError("缺少下一交易日日历，请补充行情数据")
        self.proof = hashlib.sha256(("resonance-20261212.1" + source.key + str(self.days)).encode())
        self.panels: dict[date, dict[str, Row]] = {}
        self.market_amounts: dict[date, float] = {}

    def rows(self, key: str, **params: str) -> list[Row]:
        fields = FIELDS[key]
        require_registered_endpoint("tushare", key)

        def read() -> list[Row]:
            raw = self.provider.fetch_native(key, fields=fields, **params)
            data = [r for batch in raw.batches for r in batch.to_pylist()]
            if key == "daily" and "trade_date" in params and "ts_code" not in params:
                if len(data) < 3500 or len({r.get("ts_code") for r in data}) != len(data):
                    raise FeedError("全市场日线覆盖不足，暂停生成计划")
            if key == "stock_st" and not data:
                raise PendingWarningList("当日风险警示名单尚未发布")
            if key == "stock_st" and (
                len(data) >= 1000 or len({r.get("ts_code") for r in data}) != len(data)
            ):
                raise FeedError("风险警示名单重复或疑似截断")
            if (not data and key not in {"suspend_d", "index_member_all"}) or len(data) >= 6000:
                raise FeedError(f"{key} 数据为空或疑似截断，请检查授权与覆盖")
            for r in data:
                if (
                    not set(fields.split(",")) <= r.keys()
                    or ("trade_date" in params and r["trade_date"] != params["trade_date"])
                    or ("ts_code" in params and r["ts_code"] != params["ts_code"])
                ):
                    raise FeedError("行情数据范围或字段不符")
            return data

        from app.core.time import now_china

        live = key in {"margin_secs", "stk_limit", "suspend_d", "stock_st"} and params.get(
            "trade_date"
        ) == stamp(now_china().date())
        recent = recent_input(params)
        rows = cached_projection(
            "resonance-auction-v1" if live else "resonance-close-v2" if recent else "resonance-v1",
            [self.source.key, key, fields, params, stamp(now_china().date())]
            if key in {"namechange", "index_member_all"}
            else [self.source.key, key, fields, params],
            TypeAdapter(list[Row]),
            read,
            ttl=90 if live else 120 if recent else 7 * 86400,
        )
        self.proof.update(json.dumps([key, params, rows], sort_keys=True, allow_nan=False).encode())
        return rows

    def panel(self, day: date) -> dict[str, Row]:
        if day not in self.panels:
            data = self.rows("daily", trade_date=stamp(day))
            panel = {r["ts_code"]: r for r in data}
            if len(panel) != len(data) or len(panel) < 3500:
                raise FeedError("全市场日线覆盖不足，暂停生成计划")
            for r in panel.values():
                if not all(
                    math.isfinite(r[k]) and r[k] > 0
                    for k in ["open", "close", "pre_close", "vol", "amount"]
                ):
                    raise FeedError("日线价格或成交数据异常")
                r["gain"] = r["close"] / r["pre_close"] - 1
            self.panels[day] = panel
        return self.panels[day]

    def dividend_events(self, day: date) -> list[Row]:
        from app.infrastructure.wealth_quant.series.statements import read

        reader: Callable[..., list[Row]] = read
        return reader(self, "dividend", ex_date=stamp(day))

    def suspended(self, day: date) -> set[str]:
        return {
            r["ts_code"]
            for r in self.rows("suspend_d", trade_date=stamp(day))
            if r["suspend_type"] == "S"
            and (not r["suspend_timing"] or str(r["suspend_timing"]).startswith("09:30"))
        }

    def bars(self, day: date, symbols: set[str]) -> dict[str, Row]:
        if not symbols:
            return {}
        panel = self.panel(day)
        limits = {r["ts_code"]: r for r in self.rows("stk_limit", trade_date=stamp(day))}
        stopped = self.suspended(day)
        bars = {}
        for sym in symbols:
            if sym not in panel and sym in stopped:
                continue
            if sym not in panel:
                raise FeedError(f"{sym} 缺少日线或停牌，待核实后再推进")
            r = panel[sym]
            limit = limits.get(sym, {})
            bars[sym] = dict(
                open=0 if sym in stopped else r["open"],
                close=r["close"],
                upper=limit.get("up_limit"),
                lower=limit.get("down_limit"),
                previous=r["pre_close"],
            )
        return bars

    def financial(self, sym: str, day: date) -> tuple[float, bool]:
        facts: dict[str, dict[int, Row]] = defaultdict(dict)
        for key in ("income", "cashflow", "balancesheet"):
            rows = self.rows(
                key, ts_code=sym, start_date=f"{day.year - 3}0101", end_date=stamp(day)
            )
            for r in rows:
                pub = r["f_ann_date"] or r["ann_date"]
                if (
                    not pub
                    or pub >= stamp(day)
                    or not r["end_date"].endswith("1231")
                    or str(r["report_type"]) != "1"
                ):
                    continue
                year = int(r["end_date"][:4])
                if pub > facts[key].get(year, {}).get("pub", ""):
                    facts[key][year] = dict(r, pub=pub)
        return selection.quality(facts, day)

    def price_position(self, sym: str, day: date) -> float | None:
        args = dict(
            ts_code=sym, start_date=stamp(volume_price_range_start(day)), end_date=stamp(day)
        )
        prices = {r["trade_date"]: r["close"] for r in self.rows("daily", **args)}
        factors = {r["trade_date"]: r["adj_factor"] for r in self.rows("adj_factor", **args)}
        if stamp(day) not in prices or not prices.keys() <= factors.keys():
            raise FeedError("复权行情不完整，无法判断十年位置")
        series = [
            prices[k] * factors[k]
            for k in sorted(prices)
            if args["start_date"] <= k <= args["end_date"]
        ]
        result = measure_volume_price_range(series[-1], series[:-1])
        return result.position if result else None

    def select(self, code: str, day: date) -> tuple[list[Row], str]:
        dates = [d for d in self.days if d <= day][-125:]
        if len(dates) < 125:
            raise FeedError("不足 125 个交易日，等待数据补齐")
        # 较早的截面只保留全市场成交额，限制盘后任务的内存占用。
        amounts = []
        for d in dates:
            if d not in self.market_amounts:
                self.market_amounts[d] = sum(r["amount"] for r in self.panel(d).values()) * 1000
            amounts.append(self.market_amounts[d])
            if d < dates[-61]:
                self.panels.pop(d, None)
        return selection.select(code, dates, amounts, self)

    def industries(self) -> tuple[dict[str, str], list[IndustryMembership]]:
        names = {r.code: r.name for r in read_shenwan_level_two(self.source)}
        history = [
            IndustryMembership(r.symbol, r.level_two, r.effective_from, r.effective_to)
            for p in shenwan_catalog(self.source)
            for r in read_shenwan_memberships(self.source, p)
            if r.level_two in names
        ]
        if not history:
            raise FeedError("申万二级行业成分暂缺")
        self.proof.update(str(history).encode())
        return names, history

    def market_snapshot(
        self, day: date, base: date
    ) -> tuple[set[str], set[str], dict[str, str], float, float]:
        st = {r["ts_code"] for r in self.rows("stock_st", trade_date=stamp(day))}
        floating = {
            r["ts_code"]
            for r in self.rows("daily_basic", trade_date=stamp(day))
            if (r["circ_mv"] or 0) > 0
        }
        ix = {
            r["trade_date"]: r["close"]
            for r in self.rows(
                "index_daily",
                ts_code="000001.SH",
                start_date=stamp(base),
                end_date=stamp(day),
            )
        }
        listed = {r.symbol: r.name or r.symbol for r in read_market_listings(self.source)}
        return st, floating, listed, ix[stamp(day)], ix[stamp(base)]
