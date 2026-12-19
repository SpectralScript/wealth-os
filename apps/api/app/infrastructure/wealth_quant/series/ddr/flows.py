"""原版资金流的受管滚动输入。ETF 净资产、份额与成交额统一滞后两个交易日。"""

import json
from datetime import date
from hashlib import sha256
from math import isfinite
from typing import Any

from pydantic import TypeAdapter

from app.domain.strategy_kernel import FeedError, ddr
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp

SCHEMA = TypeAdapter(dict[str, Any])
INDEX = """
000001.SH 000300.SH 000016.SH 000905.SH 000852.SH 000688.SH 000681.SH 000680.SH
399006.SZ 399673.SZ 000510.SH 000698.SH 000922.CSI 932000.CSI 399001.SZ
""".split()
ETF = """
510050.SH 510300.SH 510310.SH 510330.SH 510500.SH 510510.SH 510580.SH 510210.SH
510880.SH 159919.SZ 159922.SZ 512100.SH 159845.SZ 159338.SZ 560610.SH 159915.SZ
159949.SZ 159952.SZ 588000.SH 588080.SH 588090.SH 588050.SH 588120.SH 588220.SH
588800.SH 588380.SH 512760.SH 512480.SH 515000.SH 515030.SH 515790.SH 159928.SZ
512690.SH 512010.SH 512170.SH 512800.SH 512880.SH 512660.SH 512400.SH 515880.SH
516160.SH 159819.SZ 159995.SZ 159825.SZ 512980.SH 515050.SH 512070.SH 159806.SZ
512200.SH 512000.SH 159996.SZ 515700.SH 159869.SZ 512580.SH 159531.SZ 159532.SZ
515080.SH 515180.SH 159903.SZ 510760.SH 510910.SH 510980.SH 589000.SH 589800.SH
589990.SH 589600.SH
""".split()


def snapshot(feed: CloseFeed, day: date) -> ddr.Row:
    calendar = [stamp(d) for d in feed.days if d <= day][-332:]
    if len(calendar) != 332 or calendar[-1] != stamp(day):
        raise FeedError("资金流滚动日历不足")

    def build() -> ddr.Row:
        panels = {}
        for key, symbols, fields in (
            ("index_daily", INDEX, ("close",)),
            ("fund_daily", ETF, ("close", "amount")),
            ("etf_share_size", ETF, ("total_share", "total_size")),
        ):
            dates = calendar if key == "index_daily" else calendar[:-2]
            valid = set(dates)
            for symbol in symbols:
                rows = feed.rows(key, ts_code=symbol, start_date=dates[0], end_date=dates[-1])
                series = {}
                for r in rows:
                    t = r["trade_date"]
                    if r["ts_code"] != symbol or t in series or t not in valid:
                        raise FeedError(f"{symbol} 资金流日期或代码不符")
                    values = [r[f] for f in fields]
                    if any(v is not None and (not isfinite(v) or v < 0) for v in values):
                        raise FeedError(f"{symbol} 资金流数值异常")
                    series[t] = values
                if dates[-1] not in series or not all(series[dates[-1]]):
                    raise FeedError(f"{symbol} 缺少截止日资金流")
                panels[key + "/" + symbol] = series
        digest = sha256(json.dumps(panels, sort_keys=True, allow_nan=False).encode()).hexdigest()
        return dict(
            day=str(day), cut=calendar[-3], source=feed.source.key, panels=panels, digest=digest
        )

    return cached_projection(
        "ddr-r1-flow-v1",
        [feed.source.key, calendar, INDEX, ETF],
        SCHEMA,
        build,
        ttl=86400 * 30,
        renewable=True,
    )


SEED = "32572d9111cc65c180702db04574501799c27d99b9c6aa94176039214280ed0f"


def continuation(feed: CloseFeed, day: date) -> ddr.Row:
    import gzip

    from app.infrastructure.wealth_quant.series.ddr import INPUTS

    if day < date(2026, 12, 11):
        raise FeedError("资金流接续仅适用于冻结周之后的完整交易周")
    snapshot_row = snapshot(feed, day)
    if snapshot_row["day"] != str(day) or snapshot_row["source"] != feed.source.key:
        raise FeedError("资金流来源或日期不符")
    raw = (INPUTS / "ddr23_flow.json.gz").read_bytes()
    if sha256(raw).hexdigest() != SEED:
        raise FeedError("资金流预热版本不一致")
    seed = json.loads(gzip.decompress(raw))
    if snapshot_row["panels"].keys() != seed.keys():
        raise FeedError("资金流标的缺失")
    panels = {}
    revisions = 0
    for key, series in snapshot_row["panels"].items():
        _, history = seed[key]
        cut = max(history)
        start = min(series)
        revisions += sum(t <= cut and history.get(t) != row for t, row in series.items())
        panels[key] = {
            **{t: v for t, v in history.items() if t >= start},
            **{t: v for t, v in series.items() if t > cut},
        }
    digest = sha256(json.dumps(panels, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return dict(
        snapshot_row,
        panels=panels,
        seed=SEED,
        revisions=revisions,
        digest=digest,
        raw=snapshot_row["digest"],
    )
