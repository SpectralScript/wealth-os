"""校验实盘周包和受管行情，按实账核对盘前委托与权益。"""

import gzip
import json
from datetime import date
from hashlib import sha256
from math import isfinite

from app.domain import dividend_manual as rules
from app.domain.strategy_kernel import FeedError, Row, dividend_g4_core, dividend_roll
from app.infrastructure.managed_tushare import enabled_tushare_source as enabled_tushare_source
from app.infrastructure.wealth_quant.market_monitor import read_market_listings
from app.infrastructure.wealth_quant.series.dividend import ARCHIVE_VERSION, INPUTS
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp


def market(
    feed: CloseFeed, d: date, target: Row, held: set[str]
) -> tuple[dict[str, Row], dict[str, str]]:
    nxt = feed.days[feed.days.index(d) + 1]
    weekly = dividend_roll.completed_weeks(feed.days, d)
    if not weekly or target["day"] != str(weekly[-1]) or nxt <= d:
        raise FeedError(f"红利目标已核验至 {target['day']}，等待最新周度选股及防御数据，暂停出单")
    bars = feed.bars(d, (held | set(target["weights"])) - {rules.BOND})
    fund = feed.rows("fund_daily", ts_code=rules.BOND, trade_date=stamp(d))
    if len(fund) != 1 or not all(
        isfinite(float(fund[0][k] or 0)) and float(fund[0][k] or 0) > 0 for k in ("close", "vol")
    ):
        raise FeedError("国债 ETF 收盘或成交量缺失，暂停出单")
    bars[rules.BOND] = {"close": float(fund[0]["close"]), "volume": float(fund[0]["vol"])}
    names = {r.symbol: r.name or r.symbol for r in read_market_listings(feed.source)}
    names[rules.BOND] = "国债 ETF"
    feed.proof.update(ARCHIVE_VERSION.encode())
    return bars, names


def weekly_target(code: str, phase: int) -> Row:
    """周包只从本项目受控发布目录读取，独立于历史账本推进。"""
    import re

    if not enabled_tushare_source():
        raise FeedError("行情来源未启用或未授权，暂停读取红利周目标")
    code = rules.target_code(code)
    if code in rules.G4_VARIANTS:
        try:
            raw = (INPUTS / "dividend_g4.json").read_bytes()
            digest = sha256(raw).hexdigest()
            if digest != "be0e019eb8f7b6d95f6f1022da2487013bf4541c428792a866e0f190c8b0d08f":
                raise ValueError
            doc = json.loads(raw)
            if doc["rules"] != rules.G4_VERSION or set(doc["targets"]) != {
                f"{k}/{n}" for k in rules.G4_NAMES for n in (1, 2, 3)
            }:
                raise ValueError
            return {
                **doc["targets"][f"{code}/{phase}"],
                "rules": rules.G4_VERSION,
                "version": digest,
            }
        except (OSError, KeyError, ValueError) as exc:
            raise FeedError("五基准规则或周包校验失败，暂停出单") from exc
    try:
        index = json.loads((INPUTS / "dividend_week.json").read_bytes())
        digest = index["digest"]
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError
        blob = (INPUTS / f"dividend_week_{digest}.json.gz").read_bytes()
        if sha256(blob).hexdigest() != digest:
            raise ValueError
        release = json.loads(gzip.decompress(blob))
        day = date.fromisoformat(index["day"])
        if (
            release["archive"] != ARCHIVE_VERSION
            or release["day"] != str(day)
            or set(release["targets"]) != {f"{name}/{n}" for name in rules.NAMES for n in (1, 2, 3)}
            or any(not re.fullmatch("[a-f0-9]{64}", release[k]) for k in ("publisher", "inputs"))
        ):
            raise ValueError
        target = release["targets"][f"{code}/{phase}"]
        dividend_roll.validate_target(target, day, frozen=True)
        return {**target, "version": digest}
    except (KeyError, TypeError, ValueError, OSError, EOFError) as ex:
        raise FeedError("周目标缺失或校验失败，请检查红利发布记录") from ex


def g4_entitlements(feed: CloseFeed, state: Row, day: date, actual: Row) -> None:
    """权益按登记日已确认持仓计入估值，到款和上市前禁止用于竞价。"""
    from app.infrastructure.wealth_quant.series import statements

    state["ex_cash"] = {}
    logs = {r["day"]: r for r in state["days"]}
    prior = state["days"][-1] if logs else {}
    rights = [r for r in prior.get("rights", []) if r["end"] > str(day)]
    extra = prior.get("extra_bond_cash", 0.0)
    if prior:
        previous = date.fromisoformat(prior["day"])
        sells = [
            t
            for t in actual.get("trades_by_day", {}).get(str(day), [])
            if t["side"] == "卖出" and t["symbol"] in (rules.BOND, "511010", "511010.SS")
        ]
        qty = sum(t["qty"] for t in sells)
        regular = prior["allocation"]["sell"]
        if qty > regular:
            extra += sum(t["price"] * t["qty"] - t["fee"] for t in sells) * (qty - regular) / qty
        if any(p["symbol"] != rules.BOND for p in prior["positions"]):
            for dt in feed.days:
                if previous < dt <= day:
                    for ev in feed.dividend_events(dt):
                        if ev.get("div_proc") != "实施":
                            continue
                        sym = ev["ts_code"]
                        if not any(p["symbol"] == sym for p in prior["positions"]):
                            continue
                        rec = ev.get("record_date")
                        if (
                            not rec
                            or not ev.get("imp_ann_date")
                            or not ev["imp_ann_date"] <= rec < stamp(dt)
                            or ev.get("ex_date") != stamp(dt)
                        ):
                            raise FeedError("分红登记时点异常，请先核对权益")
                        for field, end in (
                            ("cash_div_tax", "pay_date"),
                            ("stk_div", "div_listdate"),
                        ):
                            rate = float(ev.get(field) or 0)
                            if not rate:
                                continue
                            if not ev.get(end) or not isfinite(rate) or rate < 0:
                                raise FeedError("权益到账日期或数量缺失，暂停出单")
                            if field == "cash_div_tax" and str(date.fromisoformat(rec)) in logs:
                                state["ex_cash"][sym] = round(
                                    _right(logs, rec, sym, field, ev[end], rate)["value"], 2
                                )
                            if ev[end] > stamp(day):
                                rights.append(_right(logs, rec, sym, field, ev[end], rate))
        if any(p["symbol"] == rules.BOND for p in prior["positions"]):
            for ev in statements.read(feed, "fund_div", ts_code=rules.BOND):
                if not ev["ex_date"] or not stamp(previous) < ev["ex_date"] <= stamp(day):
                    continue
                if (
                    not all(ev.get(k) for k in ("ann_date", "record_date", "pay_date", "div_cash"))
                    or not ev["ann_date"] <= ev["record_date"] < ev["ex_date"] <= ev["pay_date"]
                ):
                    raise FeedError("国债分红时点异常，请核对受管权益")
                if ev["pay_date"] > stamp(day):
                    rights.append(
                        _right(
                            logs,
                            ev["record_date"],
                            rules.BOND,
                            "fund",
                            ev["pay_date"],
                            float(ev["div_cash"]),
                        )
                    )
    if len({(r["symbol"], r["kind"], r["record"]) for r in rights}) != len(rights):
        raise FeedError("权益记录重复，请核实后重算")
    state.update(
        rights=rights,
        extra_bond_cash=extra,
        bond_posted=actual.get("bond_posted", 0) + extra,
        bond_due=sum(r["value"] for r in rights if r["kind"] == "fund"),
        stock_due=sum(r["value"] for r in rights if r["kind"] == "cash_div_tax"),
        bonus_due={r["symbol"]: r["value"] for r in rights if r["kind"] == "stk_div"},
    )


def _right(logs: Row, record: str, symbol: str, kind: str, end: str, rate: float) -> Row:
    log = logs.get(str(date.fromisoformat(record)))
    if not log or not isfinite(rate) or rate <= 0:
        raise FeedError("缺少登记日持仓或分红数据异常，请核对权益")
    qty = sum(p["qty"] for p in log["positions"] if p["symbol"] == symbol)
    return dict(
        symbol=symbol,
        record=record,
        kind=kind,
        end=str(date.fromisoformat(end)),
        value=dividend_g4_core.entitlement_value(qty, rate, kind, pending_broker=True),
    )


def reference_open(feed: CloseFeed, d: date) -> float:
    from app.infrastructure.wealth_quant.series import statements

    rows = statements.read(feed, "fund_daily", ts_code=rules.BOND, trade_date=stamp(d))
    if len(rows) != 1 or not rows[0]["open"] or not float(rows[0]["open"]) > 0:
        raise FeedError("影子国债开盘行情缺失")
    return float(rows[0]["open"])
