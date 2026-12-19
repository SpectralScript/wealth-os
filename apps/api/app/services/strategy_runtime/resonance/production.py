"""低位放量共振日结。以确认持仓和行情生成计划。"""

from app.domain.resonance import close_day, source_code, targets, uses_margin
from app.domain.strategy_kernel import Row
from app.services.strategy_runtime.context import ProductionDay


def _resonance(state: Row, context: ProductionDay) -> None:
    strategy, feed, d = context.strategy, context.feed, context.session
    day, due = str(d), context.due
    held = {p["symbol"]: p for p in state["positions"]}
    bars = feed.bars(d, set(held))
    # 仅延续同批次、同成本持仓的退出。补录或分批卖出改变成本后重新判断，不沿用过期买单。
    pending = state["pending_exits"] if "pending_exits" in state else state["signals"]
    state["signals"] = [
        order
        for order in pending
        if order["side"] == "卖出"
        and (pos := held.get(order["symbol"]))
        and pos["bought"] == order["bought"]
        and pos["cost"] == order["cost"]
    ]
    pending_check = (uses_margin(strategy) or state["debt"]) and not state["basis"]["reconciled"]
    skip_entry = pending_check or (state.get("rules", {}).get("budget") == 0)
    rows, reason = (
        ([], "请先核对融资负债和剩余额度" if pending_check else "")
        if state["positions"] or skip_entry
        else feed.select(source_code(strategy), d)
    )
    close_day(
        state,
        day,
        due,
        bars,
        targets(strategy, day, rows),
        reason,
        True,
        feed.proof.hexdigest(),
        leverage=uses_margin(strategy),
    )
