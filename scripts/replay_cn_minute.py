"""只读固定日线信号与已准入的本地分钟快照。按分钟确认，不回填日线成交。"""

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

import backtest_volume_leader as engine
import import_cn_minute as src
import polars as pl
from backtest_volume_leader import cents, trigger
from volume_leader_inputs import BASE, END, YEAR_START, digest, paths

parent, cache = paths("ratio", year_2026=True)
OUT = parent / "minute-2026"


def fixed():
    sources = json.loads((parent / "sources.json").read_text())
    assert (
        digest(cache / "market.parquet") == sources["market"]
        and digest(parent / "leaders.csv") == sources["leaders"]
    )
    for name, h in json.loads((parent / "fixed.json").read_text()).items():
        assert digest(BASE / name) == h
    assert (
        digest(BASE / "replay.py")
        == json.loads((parent / "quant.json").read_text())["replay"]
    )
    days = [
        d
        for d in pl.read_parquet(BASE / "calendar.parquet")["date"]
        if YEAR_START <= d <= END
    ]
    market = {
        (r["date"], r["symbol"]): r
        for r in pl.read_parquet(cache / "market.parquet").to_dicts()
    }
    picks = defaultdict(list)
    for r in pl.read_csv(parent / "leaders.csv", try_parse_dates=True).to_dicts():
        picks[r["date"]].append(r)
    div = {
        (r["ex_date"], r["symbol"]): r
        for r in pl.read_parquet(BASE / "dividends.parquet").to_dicts()
    }
    engine.supplement_dividends(OUT, div)
    return days, market, picks, div


def freeze(days, picks):
    raw = {r["archive"][15:22]: r["sha256"] for r in src.admitted(src.PURPOSE)}
    snapshot = src.DEST / "snapshot.json"
    if (
        digest(snapshot)
        != "ef5f1bdc0212de5fe3aa67f3eb43ed3d008bbffca9d4b1eab235991707e43c91"
    ):
        raise ValueError("分钟快照指纹不符")
    manifest = json.loads(snapshot.read_bytes())
    assert (
        manifest["binding"] == src.BINDING
        and manifest["adapter"] == digest(Path(src.__file__))
        and manifest["purpose"] == src.PURPOSE
    )
    assert [str(d) for d in days] == [r["date"] for r in manifest["days"]]
    files = {}
    for d, r in zip(days, manifest["days"], strict=True):
        f = src.DEST / ("month=" + str(d)[:7]) / f"cn-equity-1min-{d}.parquet"
        assert r["file"] == f.name and r["source"] == raw[str(d)[:7]]
        files[d] = f
    small = OUT / "execution-bars.parquet"
    pin = OUT / "frozen.json"
    stamps = {
        k: digest(v)
        for k, v in [
            ("snapshot", snapshot),
            ("signals", parent / "leaders.csv"),
            ("market", cache / "market.parquet"),
        ]
    }
    if pin.exists():
        pin_data = json.loads(pin.read_bytes())
        assert pin_data == {**stamps, "execution": digest(small)}
    else:
        frames = []
        for i, d in enumerate(days):
            f = files[d]
            if digest(f) != manifest["days"][i]["sha256"]:
                raise ValueError(str(d))
            symbols = {r["symbol"] for k in days[max(0, i - 12) : i] for r in picks[k]}
            if not symbols:
                continue
            x = (
                pl.scan_parquet(f, hive_partitioning=False)
                .filter(pl.col("symbol").is_in(sorted(symbols)))
                .collect()
            )
            assert x["trade_date"].to_list() == [d] * len(x)
            frames.append(x)
        pl.concat(frames).write_parquet(small)
        src.write(pin, {**stamps, "execution": digest(small)})

    class Bars(dict):
        def __missing__(self, key):
            d, symbol = key
            f = files[d]
            if digest(f) != manifest["days"][days.index(d)]["sha256"]:
                raise ValueError(str(d))
            more = (
                pl.scan_parquet(f, hive_partitioning=False)
                .filter(pl.col("symbol") == symbol)
                .select(
                    pl.col("minute_end_at")
                    .dt.convert_time_zone("Asia/Shanghai")
                    .dt.strftime("%H:%M"),
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume",
                )
                .collect()
            )
            if more.is_empty():
                raise ValueError(("缺少分钟", key))
            self[key] = more.rows()
            return self[key]

    bars = Bars()
    x = pl.read_parquet(small).with_columns(
        pl.col("minute_end_at")
        .dt.convert_time_zone("Asia/Shanghai")
        .dt.strftime("%H:%M")
        .alias("at")
    )
    for key, g in x.partition_by(["trade_date", "symbol"], as_dict=True).items():
        bars[key] = g.select("at", "open", "high", "low", "close", "volume").rows()
    return bars


def inspect(q, records):
    symbol, d = q["symbol"], q["date"]
    times = [r[0] for r in records]
    if (
        len(times) != 241
        or times != sorted(set(times))
        or times[0] != "09:30"
        or times[-1] != "15:00"
    ):
        raise ValueError((symbol, d, len(times)))
    if any(None in r[1:5] for r in records):
        raise ValueError(("缺失价格", symbol, d))
    active = [r for r in records if r[-1] and r[-1] > 0]
    actual = [
        active[0][1],
        max(r[2] for r in active),
        min(r[3] for r in active),
        active[-1][4],
    ]
    diffs = [
        cents(a) - cents(q[k])
        for a, k in zip(actual, ["open", "high", "low", "close"], strict=True)
    ]
    if (
        diffs[0]
        or diffs[-1]
        or diffs[1] > 0
        or diffs[2] < 0
        or any(r[-1] is None for r in records)
        or abs(sum(r[-1] for r in active) - q["volume"]) > 50
    ):
        raise ValueError(("行情核验未通过", symbol, d, diffs))
    return {
        "symbol": symbol,
        "date": d,
        "rows": len(records),
        "valid": len(active),
        "unknown": sum(r[-1] is None for r in records),
        "open_diff": diffs[0],
        "high_diff": diffs[1],
        "low_diff": diffs[2],
        "close_diff": diffs[3],
        "volume_diff": sum(r[-1] for r in active) - q["volume"],
    }


def evaluate(
    records, lot, cost, stop_pct, high_first, down, *, activation_pct=0, giveback_pct=30
):
    peak = lot["peak_gain_cents"]
    tracking = lot["tracking_start"] is not None
    for i, (at, o, h, l, c, v) in enumerate(records):
        if not v:
            continue
        points = [(at, cents(o), False)] + [
            (at, cents(px), True) for px in ((h, l, c) if high_first else (l, h, c))
        ]
        peak, hit = trigger(
            cost,
            peak,
            points,
            stop_pct=stop_pct,
            track_peak=tracking,
            activation_pct=activation_pct,
            giveback_pct=giveback_pct,
        )
        if hit:
            if tracking:
                for tm, op, _, _, _, qty in records[i + 1 :]:
                    if not qty or cents(op) <= down:
                        continue
                    if tm > "14:57" and tm != "15:00":
                        continue
                    if tm == "15:00" and at >= "14:57":
                        continue
                    return peak, hit, (tm, cents(op))
            return peak, hit, None
    return peak, None, None


def mark_minutes(daily, trades, held, bars):
    """从每日收盘现金逆推日内卖出前的现金，逐分钟与总账对账。"""
    peak = 100000
    worst = 0
    for t in trades + held:
        t["buy_bar_volume"] = bars[t["buy_date"], t["symbol"]][0][-1]
        if t.get("sell_date"):
            tm = "09:30" if t["time"] == "开盘" else t["time"]
            t["sell_bar_volume"] = next(
                x[-1] for x in bars[t["sell_date"], t["symbol"]] if x[0] == tm
            )
    for row in daily:
        d = row["date"]
        lots = [
            t for t in trades + held if t["buy_date"] <= d <= t.get("sell_date", END)
        ]
        if row["unquoted"]:
            raise ValueError(("持仓报价缺失", d))
        values = [row["cash"]] * 241
        for t in lots:
            seq = bars[d, t["symbol"]]
            sold = t.get("sell_date") == d
            if sold and t["time"] == "开盘":
                continue
            paid = (
                round(t["sell_price"] * t["shares"] - t["sell_fee"], 2) if sold else 0
            )
            remaining = t["shares"]
            proceeds = 0
            partial = t.get("partial_fills", {}) if sold else {}
            for i, (at, _, _, _, cl, _) in enumerate(seq):
                if sold and at >= t["time"]:
                    break
                if at in partial:
                    qty, price = partial[at]
                    proceeds += qty * price / 100
                    remaining -= qty
                values[i] += remaining * cl + proceeds - paid
        assert abs(values[-1] - row["equity"]) < 0.01
        daily_min = 0
        for value in values:
            peak = max(peak, value)
            daily_min = min(daily_min, value / peak - 1)
        row["minute_min"] = daily_min
        worst = min(worst, daily_min)
    return worst


def main():
    OUT.mkdir(exist_ok=True)
    days, market, picks, div = fixed()
    bars = freeze(days, picks)
    summary = []
    checks = {}
    for mode, bps, high, reuse in [
        ("分钟低高", 0, False, True),
        ("分钟高低", 0, True, True),
        ("单边10基点", 10, False, True),
        ("单边20基点", 20, False, True),
        ("不复用开盘卖款", 0, False, False),
    ]:

        def replay(q, lot, cost, stop_pct, high=high):
            key = q["date"], q["symbol"]
            if key not in checks:
                checks[key] = inspect(q, bars[key])
            return evaluate(
                bars[key], lot, cost, stop_pct, high, cents(q["down_limit"])
            )

        daily, trades, held, skipped, _ = engine.simulate(
            days,
            market,
            picks,
            mode,
            {},
            div,
            minute_replay=replay,
            extra_bps=bps,
            reuse_open_cash=reuse,
        )
        for t in trades:
            assert t["date"] < t["buy_date"] < t["sell_date"]
            key = t["sell_date"], t["symbol"]
            if key not in checks:
                checks[key] = inspect(market[key], bars[key])
            if t["time"] == "开盘":
                assert cents(t["sell_price"]) == cents(
                    next(x for x in bars[key] if x[-1])[1]
                )
            else:
                assert t["trigger_time"] < t["time"]
        mdd = mark_minutes(daily, trades, held, bars)
        target = OUT / mode
        target.mkdir(exist_ok=True)
        for key, data in [
            ("daily", daily),
            ("trades", trades),
            ("held", held),
            ("skipped", skipped),
        ]:
            if data:
                pl.DataFrame(data, infer_schema_length=None).write_csv(
                    target / f"{key}.csv"
                )
        row = {
            "mode": mode,
            "mdd": mdd,
            "net": daily[-1]["equity"] / 100000 - 1,
            "equity": daily[-1]["equity"],
            "dd": min(d["drawdown"] for d in daily),
            "buys": len(trades) + len(held),
            "closed": len(trades),
            "held": len(held),
            "skipped": len(skipped),
            "win": mean(t["pnl"] > 0 for t in trades),
            "fees": round(
                sum(t["buy_fee"] + t.get("sell_fee", 0) for t in trades + held), 2
            ),
            "stop": sum(t["reason"] == "成本止损" for t in trades),
            "trail": sum(t["reason"] == "浮盈回吐30%" for t in trades),
            "profit": sum(t["reason"] == "收盘止盈" for t in trades),
        }
        summary.append(row)
        print(row)
    qc = pl.DataFrame(list(checks.values())).sort("date", "symbol")
    qc.write_csv(OUT / "quality.csv")
    print(
        "核验",
        len(qc),
        qc.filter(
            pl.any_horizontal(
                [
                    pl.col(k) != 0
                    for k in [
                        "open_diff",
                        "high_diff",
                        "low_diff",
                        "close_diff",
                        "unknown",
                    ]
                ]
            )
        )
        .head(10)
        .rows(),
    )
    pl.DataFrame(summary).write_csv(OUT / "summary.csv")


if __name__ == "__main__":
    main()
