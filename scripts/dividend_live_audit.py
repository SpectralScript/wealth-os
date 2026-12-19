"""长青红利逐日比对。实盘侧独立撮合，只向实盘服务提供自身账本及已冻结的时点输入。"""

import csv
import gzip
import sys
from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.domain import dividend_manual as dividend_rules
from app.domain.dividend_manual import BOND, G4_VERSION
from app.domain.strategy_kernel import dividend_g4, initial
from app.infrastructure.wealth_quant.series import statements
from app.infrastructure.wealth_quant.series.dividend import historical
from app.infrastructure.wealth_quant.series.dividend import manual as div
from app.services.strategy_runtime import research
from app.services.strategy_runtime import tracking as live

out = Path("output/dividend-1217")
m = historical.replay_inputs(
    historical.FILE.with_name("dividend_replay.json.gz").read_bytes()
)
g = historical.g4_inputs(
    historical.FILE.with_name("dividend_g4_replay.json.gz").read_bytes()
)
days = [r[0] for r in m["rows"]]
dates = list(map(date.fromisoformat, days))
ix = {s: i for i, s in enumerate(m["lots"])}
assert days == [r[0] for r in g["rows"]]


def stamp(s):
    return s.replace("-", "")


def actions(isg):
    result = defaultdict(list)
    if isg:
        for ex, items in g["events"].items():
            for rec, e in items:
                result[ex].append((rec, e))
    else:
        for i, (d, _, _, _, fund, events, _) in enumerate(m["rows"]):
            for e in events:
                result[e["ex_date"]].append((d, e))
            if fund:
                x, t, v = fund
                result[days[i + x]].append(
                    (d, dict(symbol=BOND, cash_per_share=v, payment_date=days[i + t]))
                )
    return result


events = {b: actions(b) for b in [False, True]}


class Feed:
    proof = sha256()
    source = SimpleNamespace(key="历史核验")

    def __init__(self, code, phase):
        self.g4 = code in dividend_rules.G4_VARIANTS
        self.ev = events[self.g4]
        self.calendar = {}
        table = g["frames"][str(phase)] if self.g4 else m["targets"][f"{code}/{phase}"]
        for d in days:
            if d in table:
                t = d
                if self.g4:
                    frame = table[t]
                    raw, weak = frame["raw"], []
                else:
                    raw, weak = table[t]
                    frame = {}
            if d in m["weekly"]:
                w = d
                levels, sectors = m["weekly"][d]
                sectors = {s: sectors.get(s, s) for s in ix}
                eq = levels[phase - 1]
                if self.g4:
                    eq = dividend_g4.defense_level(eq)
                    sectors = g["sectors"][d]
                self.calendar[w] = dict(
                    day=w,
                    version=w,
                    weights=raw,
                    weak=weak,
                    rebalance=t,
                    frame=frame,
                    equity=eq,
                    sectors=sectors,
                    rules=G4_VERSION if self.g4 else "M18",
                )

    def current(self, code, n, w):
        return self.calendar[str(w)].copy()

    def bars(self, d, syms):
        assert d == dates[self.i]
        result = {}
        for s in syms:
            q = self.quotes.get(s) if self.g4 else self.quotes[ix[s]]
            if q and q[0]:
                result[s] = dict(open=q[0], close=q[1])
                if self.g4:
                    result[s].update(lower=q[2], upper=q[3], suspension_blocked=q[4])
        return result

    def suspended(self, d):
        assert d == dates[self.i]
        return {s for s in self.prices if s != BOND and s not in self.bars(d, {s})}

    def rows(self, key, **kw):
        assert key == "fund_daily"
        return [dict(open=self.fo, close=self.fc, vol=self.cap)]

    def dividend_events(self, d):
        return [
            dict(
                ts_code=e["symbol"],
                record_date=stamp(rec),
                ex_date=stamp(str(d)),
                imp_ann_date=stamp(rec),
                div_proc="实施",
                cash_div_tax=e.get("cash_per_share"),
                stk_div=e.get("shares_per_share"),
                pay_date=stamp(e.get("payment_date") or str(d)),
                div_listdate=stamp(e.get("listing_date") or str(d)),
            )
            for rec, e in self.ev.get(str(d), [])
            if e["symbol"] != BOND
        ]

    def funds(self, feed, key, **kw):
        if key == "fund_daily":
            return self.rows(key, **kw)
        assert key == "fund_div"
        return [
            dict(
                ts_code=BOND,
                record_date=stamp(rec),
                ex_date=stamp(self.day),
                ann_date=stamp(rec),
                pay_date=stamp(e["payment_date"]),
                div_cash=e["cash_per_share"],
            )
            for rec, e in self.ev.get(self.day, [])
            if e["symbol"] == BOND
        ]

    def load(self, i):
        self.i = i
        self.days = dates[max(0, i - 14) : i + 2]
        self.day, self.fo, self.fc, self.cap, *_, self.quotes = (g if self.g4 else m)[
            "rows"
        ][i]


def broker_fee(amount, sell, account):
    """独立按交割单分项计算，不调用策略下单或结算函数。"""
    gross = Decimal(str(amount))
    rate = Decimal("0.0001154" if account == "ordinary" else "0.0002854")

    def cents(value):
        return value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)

    total = max(Decimal(5), cents(gross * rate)) + cents(gross / 100000)
    if sell:
        total += cents(gross / 2000)
    return float(total)


def execute(feed, run, begin, end, amount):
    account = run.state.get("fee_account", "credit")
    feed.prices = {}
    from calendar import monthrange

    def maturity(day):
        year, month = divmod(day.year * 12 + day.month - 1 + 6, 12)
        return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))

    hf = run.strategy in dividend_rules.HF_VERSIONS
    contracts = []
    pct = 100 if hf else run.state.get("financing_pct", 0)
    debt = interest = unpaid = 0.0
    cash = amount
    posted = 0
    costs = 0
    inventory = {}
    lots = defaultdict(list)
    records = {}
    credits = []
    for i in range(begin, end):
        feed.load(i)
        d = feed.day
        opening = cash
        if i > begin and pct:
            fee_day = (
                max(0, debt - unpaid) * 0.04 * (dates[i] - dates[i - 1]).days / 365
            )
            if hf:
                fee_day = float(
                    Decimal(str(fee_day)).quantize(
                        Decimal(".01"), rounding=ROUND_HALF_UP
                    )
                )
            debt += fee_day
            unpaid += fee_day
            interest += fee_day
        feed.loans = {}
        feed.paid = 0
        sales = 0.0
        blocked = set()
        for rec, e in feed.ev.get(d, []):
            s = e["symbol"]
            n = records.get(rec, {}).get(s, 0)
            if not n:
                continue
            blocked.add(s)
            rate = e.get("cash_per_share") or 0
            if rate:
                credits.append(
                    (
                        e.get("payment_date") or d,
                        s,
                        round(n * rate, 2) if s != BOND or feed.g4 or pct else n * rate,
                        0,
                    )
                )
                for lot in lots[s]:
                    lot[2] += rate
            if e.get("shares_per_share"):
                credits.append(
                    (e.get("listing_date") or d, s, 0, int(e["shares_per_share"] * n))
                )
        for t, s, v, q in credits:
            if t != d:
                continue
            cash += v
            if s == BOND:
                posted += v
            if q:
                inventory[s]["qty"] += q
                lots[s].append([dates[i], q, 0])
        credits = [item for item in credits if item[0] > d]
        trades = []
        fills = {}
        for o in run.state["signals"]:
            s = o["symbol"]
            assert o["due"] == d
            buy = o["side"] == "买入"
            q = o["qty"]
            if s == BOND:
                px = feed.fo
            else:
                row = feed.quotes.get(s) if feed.g4 else feed.quotes[ix[s]]
                if not row or not row[0] or s in blocked:
                    continue
                px = row[0]
                if feed.g4:
                    if (
                        row[4]
                        or not row[2] <= px <= row[3]
                        or px == row[3 if buy else 2]
                    ):
                        continue
                elif row[2 if buy else 3]:
                    continue
            if o["limit"] and (px - o["limit"]) * (1 if buy else -1) > 1e-7:
                continue
            amt = px * q if s == BOND and not feed.g4 and not pct else round(px * q, 2)
            fee = 0.0 if s == BOND else broker_fee(amt, not buy, account)
            if buy:
                if pct and s != BOND:
                    pieces = o.get("parts", [o])
                    gross = [round(t["qty"] * px, 2) for t in pieces]
                    fee = sum(broker_fee(a, False, account) for a in gross)
                    loan = sum(
                        v
                        for t, v in zip(pieces, gross, strict=True)
                        if t["funding"] == "融资买入"
                    )
                    if hf and loan:
                        contracts.append(
                            dict(
                                contract_id=f"{d}/{s}",
                                symbol=s,
                                principal=loan,
                                opened=d,
                                maturity=str(maturity(dates[i])),
                                status="active",
                            )
                        )
                        feed.loans[s] = loan
                    debt += loan
                    opening += loan
                    cash += loan
                opening -= amt + fee
                assert opening >= -0.005, (d, opening)
                cash -= amt + fee
                if s == BOND:
                    posted -= amt + fee
                else:
                    lots[s].append([dates[i], q, 0])
                inventory.setdefault(s, dict(symbol=s, qty=0, bought=d, cost=px))[
                    "qty"
                ] += q
            else:
                if s != BOND:
                    left = q
                    tax = 0
                    while left:
                        lot = lots[s][0]
                        age = (dates[i] - lot[0]).days
                        take = min(lot[1], left)
                        tax += (
                            take
                            * lot[2]
                            * (0.2 if age <= 30 else 0.1 if age <= 365 else 0)
                        )
                        left -= take
                        lot[1] -= take
                        if not lot[1]:
                            lots[s].pop(0)
                    fee += round(tax, 2)
                inventory[s]["qty"] -= q
                if not inventory[s]["qty"]:
                    del inventory[s]
                sales += amt - fee
                cash += amt - fee
            costs += fee
            trades.append(dict(symbol=s, side=o["side"], qty=q, price=px, fee=fee))
            fills[s] = (q if buy else -q, px, round(fee, 5))
        if pct:
            paid = min(
                cash, debt, max(sales, run.state.get("financing", {}).get("excess", 0))
            )
            if hf:
                paid = float(
                    Decimal(str(round(paid, 8))).quantize(
                        Decimal(".01"), rounding=ROUND_HALF_UP
                    )
                )
                feed.paid = paid
                left = max(0, paid - unpaid)
                while contracts and left > 1e-7:
                    item = contracts[0]
                    used = min(left, item["principal"])
                    item["principal"] -= used
                    left -= used
                    if item["principal"] < 1e-7:
                        contracts.pop(0)
                assert left < 0.005
            debt -= paid
            unpaid = max(0, unpaid - paid)
            cash -= paid
        if hf:
            cash, unpaid, debt = round(cash, 2), round(unpaid, 2), round(debt, 2)
            for contract in contracts:
                contract["principal"] = round(contract["principal"], 2)
            assert round(sum(c["principal"] for c in contracts) + unpaid, 2) == debt
        if getattr(feed, "precision", None):
            digits = feed.precision
            cash = round(cash, digits)
            unpaid = round(unpaid, digits)
            for item in contracts:
                item["principal"] = round(item["principal"], digits)
            contracts = [v for v in contracts if v["principal"] > 0]
            debt = round(sum(item["principal"] for item in contracts) + unpaid, digits)
        feed.debt = debt
        feed.interest = interest
        records[d] = {k: p["qty"] for k, p in inventory.items()}
        quantities = records[d].copy()
        for _, s, _, q in credits:
            if q:
                quantities[s] = quantities.get(s, 0) + q
        feed.prices[BOND] = feed.fc
        for s in inventory.keys() - {BOND}:
            row = feed.quotes.get(s) if feed.g4 else feed.quotes[ix[s]]
            if row and row[0]:
                feed.prices[s] = row[1]
        due = sum(v for _, _, v, _ in credits)
        feed.receivable = due
        feed.unpaid = unpaid
        feed.contracts = contracts
        nav = cash + sum(q * feed.prices[s] for s, q in quantities.items()) + due - debt
        if i + 1 < end:
            actual = dict(
                cash=cash,
                balance=cash,
                debt=debt,
                credit=max(0, nav - debt) if hf else 1e15,
                broker=dict(
                    current=True,
                    contracts=[v.copy() for v in contracts],
                    unpaid_interest=unpaid,
                )
                if hf
                else dict(current=True),
                bond_posted=posted,
                positions=[
                    dict(p, available=p["qty"], close=feed.prices[s])
                    for s, p in inventory.items()
                ],
                trades_by_day={d: trades},
                report_days=[d],
            )
            run.state = live.process(run, feed, dates[i], actual)
            log = run.state["days"][-1]
            if pct:
                assert (
                    log["financing"]["planned"] <= max(0, nav * pct / 100 - debt) + 1e-6
                )
                assert all(
                    o.get("funding") == "现金买入"
                    for o in run.state["signals"]
                    if o["symbol"] == BOND and o["side"] == "买入"
                )
            assert log["reserved_cash"] <= cash + 1e-6
            needed = loans = 0.0
            for order in run.state["signals"]:
                if order["side"] != "买入":
                    continue
                for part in order.get("parts") or [order]:
                    gross = round(part["qty"] * order["limit"], 2)
                    if order["symbol"] != BOND:
                        needed += broker_fee(gross, False, account)
                    if part.get("funding") == "融资买入":
                        loans += gross
                    else:
                        needed += gross
            assert abs(needed - log["reserved_cash"]) < 0.005, (
                d,
                needed,
                log["reserved_cash"],
            )
            if pct:
                assert abs(loans - log["financing"]["planned"]) < 0.005
            run.state["days"] = [log]

        yield (
            d,
            nav,
            cash,
            costs,
            quantities,
            fills,
            run.state["signals"] if i + 1 < end else [],
        )


@lru_cache(maxsize=1)
def cached_feed(code, n):
    return Feed(code, n)


def check(
    code,
    n,
    amount=100000,
    begin=0,
    end=None,
    logs=None,
    financing_pct=0,
    fee_account="credit",
):
    if end is None:
        end = len(days)
    feed = cached_feed(code, n)
    run = SimpleNamespace(
        strategy=code,
        mode="live",
        created_at=datetime.combine(dates[begin], datetime.min.time()),
        account_id="test",
        state=dict(
            initial(amount),
            phase=n,
            financing_pct=financing_pct,
            fee_account=fee_account,
        ),
    )
    with (
        patch.object(div, "enabled_tushare_source", lambda: True),
        patch.object(historical, "enabled_tushare_source", lambda: True),
        patch.object(div, "read_market_listings", lambda _: []),
        patch.object(statements, "read", feed.funds),
        patch.object(live.weeks, "current", feed.current),
        patch.object(
            live,
            "now_china",
            lambda: datetime.combine(dates[feed.i], datetime.max.time()),
        ),
    ):
        ref = research.dividend(
            code,
            n,
            amount,
            dates[begin],
            dates[end - 1],
            financing_pct=financing_pct,
            fee_account=fee_account,
        )
        assert len(ref["daily"]) == len(ref["positions"]) == end - begin
        orders = defaultdict(dict)
        fills = defaultdict(dict)
        funding = defaultdict(dict)
        for t, d, s, q, px, fee, _, req, limit, *rest in ref["orders"]:
            if len(rest) >= 4:
                funding[t][s] = rest[2:4]
            orders[t][s] = (req, limit)
            if q:
                fills[d][s] = (q, px, round(fee, 5))
        previous = {}
        mistakes = 0
        first = ""
        peak = 0
        for j, (d, nav, cash, costs, qty, executed, plan) in enumerate(
            execute(feed, run, begin, end, amount)
        ):
            row = ref["daily"][j]
            assert d == row[0]
            assert run.state["fee_account"] == fee_account
            target = {p[0]: p[1] for p in ref["positions"][j]}
            actual = {
                o["symbol"]: (o["qty"] * (1 if o["side"] == "买入" else -1), o["limit"])
                for o in plan
            }
            if code in dividend_rules.HF_VERSIONS or financing_pct:
                assert funding[d] == {
                    o["symbol"]: [o.get("funding"), o.get("parts")] for o in plan
                }, (d, funding[d], plan)
            gap = max(
                abs(feed.debt - row[8]),
                abs(feed.interest - row[9]),
                abs(nav - row[1]),
                abs(cash - row[4] - row[5]),
                abs(costs - row[6]),
            )
            if j + 1 < end - begin:
                gap = max(gap, abs(run.state["equity"] - row[1]))
            peak = max(peak, gap)
            if (
                gap > 0.005
                or qty != target
                or executed != fills[d]
                or actual != orders[d]
            ):
                mistakes += 1
                if not first:
                    first = d
                    if logs or begin % 250 == 0:
                        print(
                            code,
                            n,
                            days[begin],
                            d,
                            gap,
                            qty == target,
                            executed == fills[d],
                            set(actual.items()) ^ set(orders[d].items()),
                            flush=True,
                        )
            if logs:
                log, detail = logs
                log.writerow(
                    [
                        code,
                        n,
                        d,
                        row[1],
                        nav,
                        row[4] + row[5],
                        cash,
                        row[6],
                        costs,
                        qty == target,
                        actual == orders[d],
                        executed == fills[d],
                        len(plan),
                        len(executed),
                    ]
                )
                for s in sorted(
                    fills[d].keys()
                    | executed.keys()
                    | previous.keys()
                    | orders.get(days[begin + j - 1], {}).keys()
                ):
                    detail.writerow(
                        [
                            code,
                            n,
                            days[begin + j - 1],
                            d,
                            s,
                            orders.get(days[begin + j - 1], {}).get(s),
                            previous.get(s),
                            fills[d].get(s),
                            executed.get(s),
                        ]
                    )
            previous = actual
        return [
            code,
            n,
            amount,
            days[begin],
            days[end - 1],
            end - begin,
            len(ref["orders"]),
            sum(len(x) for x in fills.values()),
            mistakes,
            first,
            peak,
            ref["daily"][-1][1],
            ref["annual"],
            ref["drawdown"],
        ]


def batch(code, mode):
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"{mode}-{code}.csv").open("w") as f:
        summary = csv.writer(f)
        summary.writerow(
            "代码 周位 本金 起点 截止 日数 委托 成交 差异日 首差 "
            "最大金额误差 净值 年化 回撤".split()
        )
        for n in (1, 2, 3):
            if mode == "全期":
                with (
                    gzip.open(out / f"逐日-{code}-{n}.csv.gz", "wt") as a,
                    gzip.open(out / f"逐笔-{code}-{n}.csv.gz", "wt") as b,
                ):
                    logs = (csv.writer(a), csv.writer(b))
                    logs[0].writerow(
                        "代码 周位 日期 回测净值 实盘净值 回测现金 实盘现金 回测费用 实盘费用 "
                        "持仓一致 委托一致 成交一致 委托 成交".split()
                    )
                    logs[1].writerow(
                        "代码 周位 计划日 执行日 证券 回测委托 实盘委托 回测成交 实盘成交".split()
                    )
                    row = check(code, n, logs=logs)
                    summary.writerow(row)
                    print(row, flush=True)
            elif mode == "逐日启动":
                for i in range(len(days) - 1):
                    summary.writerow(check(code, n, begin=i, end=min(len(days), i + 6)))
                    if i % 500 == 0:
                        f.flush()
                        print(code, n, i, flush=True)
            elif mode == "跨期":
                for i in range(0, len(days) - 1, 126):
                    summary.writerow(
                        check(code, n, begin=i, end=min(len(days), i + 253))
                    )
                if code in dividend_rules.G4_VARIANTS:
                    summary.writerow(check(code, n, 30000))
            f.flush()


if __name__ == "__main__":
    batch(*sys.argv[1:])
