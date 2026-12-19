"""用固定选股账本和用户年包重放 2021 至 2026 年沪深分钟行情。"""

import json
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

import backtest_volume_leader as engine
import import_cn_minute as src
import import_cn_minute_years as yearly
import polars as pl
import replay_cn_minute as replay
from volume_leader_inputs import BASE, END, digest, paths

# 调优与逐项剔除实验共用最初的固定账本，不随新版选股规则变化。
LATE, LC = paths("ratio", from_2024=True, frozen_v1=True)
EARLY, EC = LATE / "audit/early", BASE.parent / "audit-volume-2021-23"
OUT = LATE.parent / "volume-leader-minute-2021-2026"
START = date(2021, 1, 4)
CUT = date(2025, 12, 31)


def read(path):
    return json.loads(path.read_bytes())


def fixed():
    import prepare

    OUT.mkdir(exist_ok=True)
    days = [
        d
        for d in pl.read_parquet(BASE / "calendar.parquet")["date"]
        if START <= d <= END
    ]
    leaders = []
    ranks = []
    market = {}
    sources = {}
    for root, store in [(EARLY, EC), (LATE, LC)]:
        s = read(root / "sources.json")
        assert (
            digest(root / "leaders.csv") == s["leaders"]
            and digest(store / "market.parquet") == s["market"]
        )
        assert digest(BASE / "replay.py") == read(root / "quant.json")["replay"]
        for name, h in read(root / "fixed.json").items():
            assert digest(BASE / name) == h
        sources[root.name] = {k: s[k] for k in ("leaders", "market")}
        l = pl.read_csv(root / "leaders.csv", try_parse_dates=True)
        leaders.extend(l.to_dicts())
        ranks.append(
            pl.read_csv(root / "industry_ranks.csv").filter(
                pl.col("industry_rank") <= 3
            )
        )
        for q in pl.read_parquet(store / "market.parquet").to_dicts():
            market[q["date"], q["symbol"]] = q
    assert len(days) == 1440 and len(leaders) == len(
        {(x["date"], x["industry"]) for x in leaders}
    )
    # 前后两份市场切片证券范围不同，补足 2023 年末跨期持仓的下一段行情。
    bridge = OUT / "bridge.parquet"
    if not bridge.exists():
        syms = sorted(
            {
                r["symbol"]
                for r in leaders
                if date(2023, 9, 1) <= r["date"] < date(2024, 1, 1)
            }
        )
        lo, hi = date(2024, 1, 2), date(2024, 6, 30)
        q = (
            pl.scan_parquet(BASE / "quotes.parquet")
            .filter(pl.col("date").is_between(lo, hi) & pl.col("symbol").is_in(syms))
            .collect()
        )
        p = prepare.keys(
            prepare.standard(
                "daily_prices",
                ["symbol", "trade_date", "open", "high", "low", "close"],
                lo,
                hi,
            )
        )
        b = q.join(p, on=["symbol", "date"], validate="1:1")
        for k in ("open", "close"):
            assert (b[k] - b[k + "_right"]).abs().max() < 0.001
        b.drop("open_right", "close_right").write_parquet(bridge)
        src.write(
            OUT / "bridge.json",
            {"market": digest(bridge), "partitions": prepare.used_versions},
        )
    assert read(OUT / "bridge.json")["market"] == digest(bridge)
    for q in pl.read_parquet(bridge).to_dicts():
        market.setdefault((q["date"], q["symbol"]), q)
    div = {
        (r["ex_date"], r["symbol"]): r
        for r in pl.read_parquet(BASE / "dividends.parquet").to_dicts()
    }
    engine.supplement_dividends(OUT, div)
    picks = defaultdict(list)
    for r in leaders:
        picks[r["date"]].append(r)
    pl.DataFrame(leaders).write_csv(OUT / "leaders.csv")
    pl.concat(ranks).write_csv(OUT / "industry_ranks.csv")
    src.write(OUT / "sources.json", sources)
    return days, market, picks, div


def rawcode(s):
    return s[7:].lower() + s[:6]


def requests(days, picks, look=12):
    need = defaultdict(set)
    for i, d in enumerate(days):
        for r in picks.get(d, []):
            for forward in days[i + 1 : i + 1 + look]:
                need[forward.year, r["symbol"]].add(forward)
    return need


def minute_rows(frame):
    return frame.select(
        pl.col("minute_end_at")
        .dt.convert_time_zone("Asia/Shanghai")
        .dt.strftime("%H:%M"),
        "open",
        "high",
        "low",
        "close",
        "volume",
    ).rows()


class FrozenBars(dict):
    """按需核验每个分片，跨年持仓也走实际持仓日所属分区。"""

    def __init__(self, days, *, subset=False):
        super().__init__()
        self.parts = defaultdict(list)
        self.files = {}
        self.known = set()
        self.verified = set()
        meta = {}
        stats = []
        years = {d.year for d in days}
        for y in yearly.BINDINGS:
            if y not in years:
                continue
            raw, expected = yearly.archive(y, src.PURPOSE)
            snapshot = yearly.dataset(y) / "snapshot.json"
            m = read(snapshot)
            if (
                m["binding"] != yearly.BINDINGS[y]
                or m["raw"] != expected
                or m["contract"] != src.MINUTE_BARS
                or m["purpose"] != src.PURPOSE
                or m["adapter"] != digest(Path(yearly.__file__))
            ):
                raise ValueError(("年包版本变化", y))
            with zipfile.ZipFile(raw) as z:
                codes = {
                    Path(n).name[:8]
                    for n in z.namelist()
                    if n.endswith(".csv") and not n.startswith("__")
                }
                assert len(codes) == m["symbols"]
                self.known.update((y, c) for c in codes)
            meta[y] = digest(snapshot)
            stats.extend(m["days"])
            for p in m["parts"]:
                path = yearly.dataset(y) / p["file"]
                self.parts[path.parent.name[6:]].append(
                    (p["first"], p["last"], path, p["sha256"])
                )
        if 2026 in years:
            src.admitted(src.PURPOSE)
            snapshot = src.DEST / "snapshot.json"
            meta[2026] = digest(snapshot)
            if (
                meta[2026]
                != "ef5f1bdc0212de5fe3aa67f3eb43ed3d008bbffca9d4b1eab235991707e43c91"
            ):
                raise ValueError("2026 分钟版本变化")
            for p in read(snapshot)["days"]:
                d = date.fromisoformat(p["date"])
                self.files[d] = (
                    src.DEST / ("month=" + p["date"][:7]) / p["file"],
                    p["sha256"],
                )
                stats.append(
                    {
                        "trade_date": p["date"],
                        "rows": p["rows"],
                        "symbols": p["symbols"],
                        "bad": p["invalid_price"],
                        "unknown": p["invalid_volume"],
                        "short": 5 if p["date"] == "2026-09-09" else 0,
                    }
                )
        assert [x["trade_date"] for x in stats] == [str(d) for d in days]
        self.meta = meta
        if subset:
            pin = read(OUT / "minute-inputs.json")
            if any(pin[str(k)] != v for k, v in meta.items()):
                raise ValueError("分钟数据版本与固定清单不一致")
            return
        pl.DataFrame(stats).write_csv(OUT / "inventory.csv")
        pin = OUT / "minute-inputs.json"
        if pin.exists():
            assert read(pin) == {str(k): v for k, v in meta.items()}
        else:
            src.write(pin, meta)

    def __missing__(self, key):
        d, s = key
        if d.year == 2026:
            f, h = self.files[d]
        else:
            code = rawcode(s)
            matches = [
                (p, h) for a, b, p, h in self.parts[str(d)[:7]] if a <= code <= b
            ]
            if len(matches) != 1:
                raise ValueError(("未找到唯一分片", key))
            f, h = matches[0]
        if f not in self.verified:
            if digest(f) != h:
                raise ValueError(("分钟文件变化", f))
            self.verified.add(f)
        x = (
            pl.scan_parquet(f, hive_partitioning=False)
            .filter((pl.col("trade_date") == d) & (pl.col("symbol") == s))
            .collect()
        )
        if x.is_empty():
            raise ValueError(("分钟缺口", key))
        self[key] = minute_rows(x)
        return self[key]


def candidates(days, picks, bars):
    valid = defaultdict(list)
    gaps = []
    for i, d in enumerate(days[:-1]):
        buy = days[i + 1]
        for row in picks.get(d, []):
            if (
                buy.year != 2026
                and (buy.year, rawcode(row["symbol"])) not in bars.known
            ):
                gaps.append({**row, "day": buy, "reason": "年包缺少该证券"})
            else:
                valid[d].append(row)
    return valid, gaps


def check_bars(q, seq):
    # 无量收盘记录只校验收盘估值。严禁将日量差额当作可成交的收盘竞价量。
    zero_end = seq[-1][-1] == 0
    active = [r for r in seq if r[-1]]
    if not active:
        raise ValueError(("无有效成交", q["symbol"], q["date"]))
    raw_open = active[0][1]
    ref = {**q, "open": raw_open}
    raw_close = seq[-1][4]
    # 部分月包把 14:57 报价原样延续到收盘，不能将这些记录视作成交。
    stale_tail = (
        len(seq) == 241
        and seq[-4][0] == "14:57"
        and seq[-4][-1]
        and all(row[-1] == 0 and row[1:5] == seq[-4][1:5] for row in seq[-3:])
    )
    # 零成交的收盘标记也可能与日线完全一致，仅作估值，不用它撮合。
    closing_mark = (
        zero_end
        and raw_close == q["close"]
        and abs(sum(row[-1] for row in active) - q["volume"]) <= 50
        and all(row[-1] == 0 for row in seq[-3:])
    )
    if zero_end and (q["date"].year == 2025 or stale_tail or closing_mark):
        vol = sum(row[-1] for row in active)
        if not 0 < vol <= q["volume"] + 50:
            raise ValueError(("量差异常", q["symbol"], q["date"], vol, q["volume"]))
        # 该类文件的竞价过程包含超出已核验日内范围的指示价，不能据此触发。
        for i in (-3, -2):
            if seq[i][0] in ("14:58", "14:59"):
                seq[i] = (*seq[i][:5], 0)
        active = [row for row in seq if row[-1]]
        qc = replay.inspect(
            {**ref, "close": active[-1][4], "volume": sum(row[-1] for row in active)},
            seq,
        )
        qc["volume_diff"] = vol - q["volume"]
        # 只调整回放内存中的估值字段。无成交的尾盘报价不用于盘中交易或价格峰值。
        for i in range(len(seq) - 1, -1, -1):
            if seq[i][-1]:
                break
            price = q["close"] if i == len(seq) - 1 else active[-1][4]
            seq[i] = (*seq[i][:4], price, 0)
    else:
        qc = replay.inspect(ref, seq)
    return {
        **qc,
        "open_diff": engine.cents(raw_open) - engine.cents(q["open"]),
        "close_diff": engine.cents(raw_close) - engine.cents(q["close"]),
        "zero_close": int(zero_end),
    }


def finish_fill(seq, lot, fill):
    """同价跨分钟交易按累计成交量确认，无法核定成交价时中断。"""
    at, px = fill
    remaining = lot["shares"]
    for tm, op, high, low, _, qty in seq:
        if tm < at or not qty:
            continue
        if (tm != at or qty < remaining) and not (
            low == high == op and engine.cents(op) == px
        ):
            raise ValueError(("跨分钟价格不一致", lot["symbol"], at, tm))
        if tm == at and qty < remaining:
            lot["partial_time"] = at
            lot["partial_shares"] = int(qty)
        remaining -= qty
        if remaining <= 0:
            return tm, px
    raise ValueError(("卖单无法全部完成", lot["symbol"], at))


def run(days, market, picks, div, bars):
    valid, gaps = candidates(days, picks, bars)
    checks = {}
    data = []
    yearly_rows = []
    monthly = []
    all_daily = []
    ledger = []
    pl.DataFrame(gaps).write_csv(OUT / "unavailable.csv")
    print("分钟缺失", len(gaps), flush=True)
    for mode, bps, high, reuse in [
        ("分钟低高", 0, False, True),
        ("分钟高低", 0, True, True),
        ("单边10基点", 10, False, True),
        ("单边20基点", 20, False, True),
        ("不复用开盘卖款", 0, False, False),
    ]:

        def check(key):
            if key not in checks:
                checks[key] = check_bars(market[key], bars[key])

        def minute(q, lot, cost, stop_pct, high=high):
            key = q["date"], q["symbol"]
            check(key)
            if q["date"] == lot["buy_date"] and checks[key]["open_diff"]:
                raise ValueError(("买入开盘不一致", key))
            peak, hit, fill = replay.evaluate(
                bars[key], lot, cost, stop_pct, high, engine.cents(q["down_limit"])
            )

            if not hit and checks[key]["zero_close"]:
                peak, hit = engine.trigger(
                    cost,
                    peak,
                    [("15:00", engine.cents(q["close"]), False)],
                    track_peak=lot["tracking_start"] is not None,
                    stop_pct=stop_pct,
                )
            if fill:
                fill = finish_fill(bars[key], lot, fill)
            return peak, hit, fill

        daily, trades, held, skipped, _ = engine.simulate(
            days,
            market,
            valid,
            mode,
            {},
            div,
            minute_replay=minute,
            extra_bps=bps,
            reuse_open_cash=reuse,
        )
        for t in trades:
            assert t["date"] < t["buy_date"] < t["sell_date"]
            key = t["sell_date"], t["symbol"]
            check(key)
            if t["time"] == "开盘":
                assert engine.cents(t["sell_price"]) == engine.cents(
                    next(x for x in bars[key] if x[-1])[1]
                )
            else:
                assert t["trigger_time"] < t["time"]
        mdd = replay.mark_minutes(daily, trades, held, bars)
        skips = skipped + gaps
        lots = trades + held
        assert len(lots) + len(skips) == sum(len(picks[d]) for d in days[:-1])
        all_daily.extend({"mode": mode, **r} for r in daily)
        for t in sorted(lots + skips, key=lambda x: x["date"]):
            ledger.append({"mode": mode, **t})
        for end in [CUT, END]:
            period = [r for r in daily if r["date"] <= end]
            eq = period[-1]["equity"]
            closed = [t for t in trades if t["sell_date"] <= end]
            bought = [t for t in lots if t["buy_date"] <= end]
            row = {
                "mode": mode,
                "end": end,
                "days": len(period),
                "net": eq / 100000 - 1,
                "equity": eq,
                "dd": min(r["drawdown"] for r in period),
                "mdd": min(r["minute_min"] for r in period),
                "buys": len(bought),
                "closed": len(closed),
                "held": len(bought) - len(closed),
                "skipped": sum(t["day"] <= end for t in skips),
                "win": mean(t["pnl"] > 0 for t in closed),
                "fees": round(
                    sum(t["buy_fee"] for t in bought)
                    + sum(t["sell_fee"] for t in closed),
                    2,
                ),
                "stop": sum(t["reason"] == "成本止损" for t in closed),
                "trail": sum(t["reason"] == "浮盈回吐30%" for t in closed),
                "profit": sum(t["reason"] == "收盘止盈" for t in closed),
            }
            assert row["held"] == period[-1]["positions"]
            data.append(row)
            print(row, flush=True)
        assert data[-1]["mdd"] == mdd
        for length, target in [(4, yearly_rows), (7, monthly)]:
            prev = 100000
            for code in sorted({str(d)[:length] for d in days}):
                period = [r for r in daily if str(r["date"]).startswith(code)]
                peak = prev
                dd = 0
                for r in period:
                    peak = max(peak, r["equity"])
                    dd = min(dd, r["equity"] / peak - 1)
                closed = [t for t in trades if str(t["sell_date"]).startswith(code)]
                eq = period[-1]["equity"]
                target.append(
                    {
                        "mode": mode,
                        "period": code,
                        "start": prev,
                        "end": eq,
                        "days": len(period),
                        "net": eq / prev - 1,
                        "dd": dd,
                        "global_mdd": min(r["minute_min"] for r in period),
                        "signals": sum(
                            len(picks[d]) for d in days if str(d).startswith(code)
                        ),
                        "buys": sum(str(t["buy_date"]).startswith(code) for t in lots),
                        "closed": len(closed),
                        "win": mean(t["pnl"] > 0 for t in closed) if closed else None,
                    }
                )
                prev = eq
    for name, rows in [
        ("summary", data),
        ("annual", yearly_rows),
        ("monthly", monthly),
        ("daily", all_daily),
        ("ledger", ledger),
        ("quality", sorted(checks.values(), key=lambda x: (x["date"], x["symbol"]))),
    ]:
        pl.DataFrame(rows, infer_schema_length=None).write_csv(OUT / (name + ".csv"))
    print("股票交易日", len(checks), flush=True)


def evidence(days, market, picks):
    names = dict(
        pl.read_parquet(BASE / "stocks.parquet").select("ts_code", "name").iter_rows()
    )
    fwd = {}
    last = {}
    for i, d in enumerate(days):
        for t in picks.get(d, []):
            s = t["symbol"]
            changes = []
            for k in range(1, 6):
                q = market.get((days[i + k], s)) if i + k < len(days) else None
                changes.append(
                    q["close"] / q["previous_close"] - 1
                    if q and q["previous_close"]
                    else None
                )
            fwd[str(d) + s] = changes
            if (END, s) in market:
                last[s] = market[END, s]["close"]
    src.write(OUT / "references.json", [names, last, fwd])


if __name__ == "__main__":
    EARLY, EC = paths("ratio", early=True)
    LATE, LC = paths("ratio", from_2024=True)
    OUT = OUT.with_name(OUT.name + "-v3")
    args = fixed()
    evidence(*args[:3])
    run(*args, FrozenBars(args[0]))
