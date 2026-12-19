"""红利和趋势共用的合并报表、分红与日行情读取，保留原缓存键和证据顺序。"""

import json
from collections import defaultdict
from datetime import date
from hashlib import sha256

from pydantic import TypeAdapter
from wealth_quant.strategy.series.api import fundamentals

from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.managed_data import require_registered_endpoint
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.series.market import ACTIVE, CloseFeed, recent_input, stamp

FIELDS = {
    "fund_div": "ts_code,ann_date,record_date,ex_date,pay_date,div_cash",
    "daily_basic": "ts_code,trade_date,total_share,total_mv,close",
    "fund_daily": "ts_code,trade_date,open,close,vol,pre_close",
    "dividend": (
        "ts_code,end_date,imp_ann_date,record_date,ex_date,div_proc,"
        "cash_div_tax,stk_div,pay_date,div_listdate"
    ),
    "income_vip": "ts_code,end_date,ann_date,f_ann_date,report_type,update_flag,n_income_attr_p",
    "cashflow_vip": "ts_code,end_date,ann_date,f_ann_date,report_type,update_flag,n_cashflow_act",
}


def digest(x: object) -> str:
    return sha256(
        json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def read(feed: CloseFeed, key: str, **params: str) -> list[Row]:
    require_registered_endpoint("tushare", key)
    fields = FIELDS[key]

    def fetch() -> list[Row]:
        result = []
        for offset in range(0, 30000, 3000):
            data = feed.provider.fetch_native(
                key, fields=fields, limit=3000, offset=offset, **params
            )
            part = [r for batch in data.batches for r in batch.to_pylist()]
            for r in part:
                if not set(fields.split(",")) <= r.keys() or any(
                    r["end_date" if k == "period" else k] != v for k, v in params.items()
                ):
                    raise FeedError(f"红利 {key} 字段或日期不匹配")
            result.extend(part)
            if len(part) < 3000:
                if (
                    not result
                    and key not in ("dividend", "income_vip", "cashflow_vip")
                    and not (key == "fund_div" and params == {"ts_code": "518880.SH"})
                ):
                    raise FeedError(f"红利 {key} 当日数据缺失")
                if key == "daily_basic" and (
                    len(result) < 3500 or len({r["ts_code"] for r in result}) != len(result)
                ):
                    raise FeedError("红利总股本或市值行情缺失、重复")
                return result
        raise FeedError(f"红利 {key} 分页未完整结束")

    recent = recent_input(params)
    data = cached_projection(
        "dividend-close-v2" if recent else "dividend-input-v1",
        [feed.source.key, key, fields, params],
        TypeAdapter(list[Row]),
        fetch,
        ttl=120 if recent else 3600 if key.endswith("vip") or key == "fund_div" else 86400 * 14,
    )
    feed.proof.update(digest([key, params, data]).encode())
    return data


def financials(seed: Row, feed: CloseFeed, day: date) -> int:
    """按披露后的交易日更新合并口径人民币金额，使用 WealthQuant 的版本选择和 TTM。"""
    from wealth_quant.data.processing.statement_calculation import (
        Records,
    )
    from wealth_quant.data.processing.statement_selection import normalize_statement_row

    sessions = tuple(d for d in feed.days if d <= day)
    facts: defaultdict[str, dict[str, Records]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    periods = [
        date(y, m, t)
        for y in range(day.year - 4, day.year + 1)
        for m, t in ((3, 31), (6, 30), (9, 30), (12, 31))
        if date(y, m, t) < day and (m == 12 or y >= day.year - 3)
    ]
    for key, field in (("income_vip", "n_income_attr_p"), ("cashflow_vip", "n_cashflow_act")):
        for end in periods:
            rows = read(feed, key, period=stamp(end))
            version = "sha256:" + digest(rows)
            if (day - end).days > 130 and len(rows) < 3000:
                raise FeedError(f"{end} 财报覆盖不足")
            for row in rows:
                if not ACTIVE.fullmatch(row["ts_code"]) or str(row["report_type"]) != "1":
                    continue
                values = normalize_statement_row(
                    row,
                    statement=key[:-4],
                    fields={field: "CNY"},
                    version=version,
                    rank=0,
                    observed_on=day,
                    sessions=sessions,
                    evidence={},
                )
                for item in values:
                    if (
                        item["available"]
                        and item["available"] <= day
                        and item["published"] > end
                        and item["scope"] == "consolidated"
                    ):
                        facts[item["symbol"]][key][(end, item["basis"])].append(item)
    count = fundamentals.update(seed, facts, day)
    if count < 3500:
        raise FeedError("有效财报覆盖不足，暂停发布红利目标")
    return count
