"""盘前委托核验。保留原始计划、人工调整及受管行情核验凭据。"""

from datetime import date

from app.domain import dividend_manual as rules
from app.domain.ddr_auction import reserve
from app.domain.resonance_controls import dividend_budget, effective
from app.domain.strategy_kernel import FeedError, Row, execution
from app.domain.strategy_kernel import ddr as ddr_account
from app.infrastructure.wealth_quant.series.auction import read_stocks
from app.infrastructure.wealth_quant.series.dividend import etf as dividend_etf
from app.infrastructure.wealth_quant.series.market import CloseFeed


def auction_check(feed: CloseFeed, day: date, state: Row) -> bool:
    """盘前只缩小可执行范围，原始计划和人工跳过记录保留在账本中。"""

    if state.get("due") != str(day) or not state["days"]:
        return False
    log = state["days"][-1]
    proposed = log.get("proposed", state["signals"])
    if not proposed:
        return False
    ddr = state.get("auction_version") in ("DDR-A1", "DDR-R1")
    funds = set(ddr_account.FUNDS) if ddr else {rules.BOND}
    stocks = {s["symbol"] for s in proposed} - funds
    checks = read_stocks(feed, day, stocks, proposed, state.get("positions", []), log, ddr=ddr)
    filtered = []
    blocked = {}
    changes = dict(state.get("changes", {}))
    if not ddr:
        for symbol, adjustment in log.pop("warning_adjustments", {}).items():
            changes.setdefault(symbol, adjustment)
        log.pop("bond_pending", None)
        held_change = log.pop("bond_adjustment", None)
        if held_change and rules.BOND not in changes:
            changes[rules.BOND] = held_change
    for signal in proposed:
        sym = signal["symbol"]
        if not ddr and sym == rules.BOND:
            try:
                row = dividend_etf.verify(feed, day, signal["close"], log)
            except FeedError as exc:
                blocked[sym] = str(exc)
                log["bond_pending"] = True
                # 隔离被拦截的缩单，重试成功时仍按用户缩减后的数量执行。
                if changes.get(sym):
                    log["bond_adjustment"] = changes.pop(sym)
                continue
        elif sym in funds:
            filtered.append(signal)
            continue
        else:
            row = checks.limits.get(sym, {})
        buy = signal["side"] == "买入"
        if sym in checks.ex_rights:
            blocked[sym] = "持仓除权除息，核对到账后重算"
            continue
        if sym in checks.stopped or (buy and sym in checks.warned):
            blocked[sym] = "停牌" if sym in checks.stopped else "风险警示"
            continue
        adjusted = changes.get(sym)
        try:
            floor, ceiling, bound = execution.quote_bounds(signal, adjusted, row)
        except FeedError as exc:
            blocked[sym] = str(exc)
            continue
        if buy and sym in checks.pending:
            blocked[sym] = "等待当日风险警示核验"
            log["warning_pending"] = True
            if changes.get(sym):
                log.setdefault("warning_adjustments", {})[sym] = changes.pop(sym)
            continue
        note = f" · 当日报价范围 {floor:.2f}–{ceiling:.2f} 元"
        if buy and sym in log.get("early_warning_check", {}).get("names", {}):
            note += " · 当日沪深两融标的已核验，待 ST 名单复核"
        if sym == rules.BOND:
            note = (
                f" · 国债 ETF 已自动核验 · {row['observed_at'][11:19]} 未停牌"
                f" · 跌停 {floor:.3f} 元 · 涨停 {ceiling:.3f} 元"
            )
            if row["last"] is not None:
                note += f" · 快照价 {row['last']:.3f} 元"
        checked = {
            **signal,
            "limit": bound,
            "auction_floor": floor,
            "reason": signal["reason"] + note,
        }
        filtered.append(checked)
        if adjusted:
            changes[sym] = {
                **adjusted,
                "limit": min(adjusted["limit"], bound) if buy else bound,
                "auction_floor": floor,
                "reason": checked["reason"],
            }
    # 被挡住的人工调整也不能通过 effective 重新加入。
    for sym in blocked:
        if changes.get(sym):
            changes[sym] = None
    reason = log.get("proposal_reason", state["reason"])
    reason = reason.replace(" · 盘前草案，等待委托日核验", "")
    candidate = {**state, "signals": filtered, "changes": changes}
    active = effective(candidate)
    if ddr:
        for order in [*filtered, *(v for v in changes.values() if v)]:
            if order["side"] == "买入":
                order["reserved"] = float(reserve(order["qty"], order["limit"]))
        cash = sum(reserve(o["qty"], o["limit"]) for o in active if o["side"] == "买入")
        if float(cash) > min(log["opening_cash"], state["cash"]):
            raise FeedError("盘前买入预留超过可用现金，暂停出单")
        message = f" · 当日核验后 {len(active)} 笔，ETF 报价和交易状态请在券商核对"
    else:
        cash_needed = dividend_budget(candidate, active, preopen=True)["cash"]
        log["auction_reserved"] = cash_needed
        message = f" · 盘前核验后 {len(active)} 笔，预留 {cash_needed:,.2f} 元"
    if log.get("warning_conflict"):
        message += " · 风险警示名单与早盘核验冲突，请立即核对券商已报委托"
    if blocked:
        message += " · 暂停 " + "、".join(f"{s}（{why}）" for s, why in blocked.items())
    state.update(signals=filtered, changes=changes, reason=reason + message)
    log.update(
        proposed=proposed,
        proposal_reason=reason,
        signals=filtered,
        reason=state["reason"],
        execution=active,
        auction_day=str(day),
        auction_proof=feed.proof.hexdigest(),
        blocked=blocked,
    )
    return True
