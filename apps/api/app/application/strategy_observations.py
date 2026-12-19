"""周线观察仅取同一扫描批次，缺数与不入选分开。"""

from datetime import date, datetime

from app.core.time import ensure_china_timezone, now_china
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.market_anomalies import read_market_anomalies


def weekly(owner: str, day: date | None = None) -> Row:
    items: list[Row] = []
    stamp = None
    seen = set()
    while True:
        batch = read_market_anomalies(
            day, "stock", "weekly_uptrend_pullback", None, len(items), 100, owner
        )
        marker = (
            batch.trade_date,
            batch.updated_at,
            batch.total,
            batch.status,
            batch.rule_version,
            batch.opportunities_available,
            batch.weekly_pullback_valuation_status,
            batch.stock_weekly_pullback_analyzed,
        )
        if stamp and stamp != marker:
            raise FeedError("周线扫描批次已变化，请重新读取")
        stamp = marker
        if batch.status not in ("ready", "partial") or not batch.trade_date:
            return dict(status=batch.status, items=[], rules=[])
        if day and day != batch.trade_date:
            raise FeedError("周线快照日期不符")
        # 全局扫描完成并不保证周线窗口和估值可用，未知结果不能计入未命中组。
        if (
            not batch.opportunities_available
            or not batch.stock_weekly_pullback_analyzed
            or batch.weekly_pullback_valuation_status not in (None, "ok")
        ):
            return dict(
                status="unavailable",
                trade_date=str(batch.trade_date),
                rule_version=batch.rule_version,
                weekly_pullback_valuation_status=batch.weekly_pullback_valuation_status,
                items=[],
                rules=[],
            )
        day = batch.trade_date
        for row in batch.items:
            if row.symbol in seen or row.code != "weekly_uptrend_pullback":
                raise FeedError("周线扫描批次不一致")
            seen.add(row.symbol)
            items.append(
                dict(
                    symbol=row.symbol,
                    name=row.name,
                    code=row.code,
                    weekly_touch_date=getattr(row, "weekly_touch_date", None),
                    weekly_pullback=getattr(row, "weekly_pullback", None),
                )
            )
        if len(items) == batch.total:
            break
        if not batch.items or len(items) > batch.total:
            raise FeedError("周线快照不完整")
    return dict(
        status=batch.status,
        items=items,
        total=batch.total,
        trade_date=str(day),
        updated_at=batch.updated_at,
        stock_weekly_pullback_analyzed=batch.stock_weekly_pullback_analyzed,
        weekly_pullback_valuation_status=batch.weekly_pullback_valuation_status,
        rule_version=batch.rule_version,
        rules=[
            dict(code=r.code, label="周线稳涨回踩", description=getattr(r, "description", ""))
            for r in batch.rules
            if r.code == "weekly_uptrend_pullback"
        ],
    )


def observation_time(original: Row) -> datetime | None:
    try:
        dt = datetime.fromisoformat(original["observed_at"])
    except (ValueError, KeyError, TypeError):
        return None
    return ensure_china_timezone(dt) if dt.tzinfo and dt <= now_china() else None


def link_evidence(decision: Row, ledger: Row) -> Row:
    symbol = decision.get("symbol")
    when = ensure_china_timezone(decision["at"])
    for code, state in ledger.get("forward", {}).get("accounts", {}).items():
        for row in state["days"]:
            if row.get("replayed") or not row.get("recorded"):
                continue
            recorded = ensure_china_timezone(datetime.fromisoformat(row["recorded"]))
            for signal in row["signals"]:
                if (
                    symbol
                    and signal["symbol"] == symbol
                    and recorded <= when
                    and when.isoformat()[:16] < signal["due"] + "T09:25"
                ):
                    return dict(
                        symbol=symbol,
                        code=code,
                        day=row["day"],
                        due=signal["due"],
                        account=decision["account"],
                        evidence=decision["hash"],
                        side=signal["side"],
                    )
    raise FeedError(
        "正式决定须有同证券的冻结机会和账户证据，且确认时间须在前向计划生成后、开盘截止前"
    )


def pilot(ledger: Row, reviews: list[Row]) -> Row:
    """冻结同一笔 N4 买入的观察标签，只统计原策略已平仓的样本。"""
    groups: Row = {}
    state = ledger["accounts"].get("N4")
    if not state:
        return {}
    choices = {
        (r["reference"]["symbol"], r["reference"]["due"]): r["action"]
        for r in reviews
        if r["action"] in ("accept", "decline", "defer") and r["reference"]["code"] == "N4"
    }
    pending = missed = avoided = 0
    samples = []
    fills = state["fills"]
    for row in state["days"]:
        if row["replayed"]:
            continue
        for signal in row["signals"]:
            if signal["side"] != "买入":
                continue
            symbol, due = signal["symbol"], signal["due"]
            choice = choices.get((symbol, due))
            evidence = row.get("observation", {}).get(symbol, {})
            related = [f for f in fills if f["symbol"] == symbol and f["status"] == "成交"]
            bought = any(f["day"] == due and f["side"] == "买入" for f in related)
            profit = (
                next((f["profit"] for f in related if f["day"] > due and f["side"] == "卖出"), None)
                if bought
                else None
            )
            if choice not in ("accept", "decline"):
                pending += 1
            if choice == "decline" and profit is not None:
                missed += int(profit > 0)
                avoided += int(profit < 0)
            samples.append(dict(symbol=symbol, due=due, choice=choice, profit=profit, **evidence))
            w = evidence.get("weekly")
            h = evidence.get("research")
            for label, match in (
                ("N4", True),
                ("周线回踩", w),
                ("SC-02 研究", h),
                ("人工采纳", choice == "accept" if choice in ("accept", "decline") else None),
                (
                    "周线与研究及人工",
                    w and h and choice == "accept"
                    if w is not None and h is not None and choice in ("accept", "decline")
                    else None,
                ),
            ):
                group = groups.setdefault(label, dict(known=0, selected=0, closed=0, profit=0.0))
                if match is not None:
                    group["known"] += 1
                if match:
                    group["selected"] += 1
                    if profit is not None:
                        group["closed"] += 1
                        group["profit"] = round(group["profit"] + profit, 2)
    return dict(groups=groups, missed=missed, avoided=avoided, pending=pending, samples=samples)
