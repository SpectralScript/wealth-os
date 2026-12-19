"""实盘日结适配。只读已确认的账户事实，调用各策略既有决策入口，不模拟成交。"""

from collections.abc import Callable, Mapping
from copy import deepcopy
from datetime import date
from math import isfinite

from app.domain.dividend_manual import CREDIT_REQUIRED, requires_credit
from app.domain.resonance import close_day as close_day
from app.domain.strategy_core import Family, account_family, bind_families
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.series.market import CloseFeed
from app.services.strategy_runtime.context import ProductionDay
from app.services.strategy_runtime.ddr.production import _original, _weekly
from app.services.strategy_runtime.dividend.production import _dividend
from app.services.strategy_runtime.resonance.production import _resonance


def _check_orders(state: Row, day: str, due: str, actual: Row) -> None:
    """统一检查发布边界，拒绝跨期委托、重复下单和超过实账可卖量的退出。"""
    holdings = {p["symbol"]: p for p in actual["positions"]}
    seen = set()
    if state["due"] != due or state["days"][-1]["day"] != day:
        raise FeedError("策略日结日期与交易日历不一致")
    for order in state["signals"]:
        symbol, qty = order["symbol"], order["qty"]
        if order["day"] != day or order["due"] != due or symbol in seen:
            raise FeedError(f"{symbol} 的计划日期异常或存在重复委托")
        seen.add(symbol)
        if not isfinite(qty) or qty <= 0 or qty != int(qty):
            raise FeedError(f"{symbol} 的委托数量无效")
        if order["side"] == "卖出":
            pos = holdings.get(symbol)
            if not pos or qty > min(pos["qty"], pos.get("available", pos["qty"])):
                raise FeedError(f"{symbol} 的委托超过实际可卖数量")
        elif order["side"] == "买入":
            price = order.get("limit") or 0
            if not isfinite(price) or price <= 0:
                raise FeedError(f"{symbol} 的买入限价无效")
            parts = order.get("parts", [])
            if order.get("funding") == "分笔买入" or parts:
                if (
                    len(parts) != 2
                    or {p["funding"] for p in parts} != {"现金买入", "融资买入"}
                    or any(p["qty"] <= 0 or p["qty"] != int(p["qty"]) for p in parts)
                    or sum(p["qty"] for p in parts) != qty
                ):
                    raise FeedError(f"{symbol} 的现金与融资分笔不匹配")
        else:
            raise FeedError(f"{symbol} 的交易方向无效")


def account_basis(actual: Row) -> Row:
    return dict(
        batch=actual.get("batch"),
        posting=actual.get("posting"),
        contracts=(actual.get("broker") or {}).get("contracts"),
        unpaid_interest=(actual.get("broker") or {}).get("unpaid_interest", 0),
        reconciled=bool((actual.get("broker") or {}).get("current")),
        cash=actual["cash"],
        balance=actual.get("balance", actual["cash"]),
        debt=actual.get("debt", 0),
        credit=actual.get("credit", 0),
        financing_limit=actual.get("financing_limit"),
        net_flow=actual.get("net_flow", 0),
        holdings=sorted(
            [
                [
                    r["symbol"],
                    r["qty"],
                    r.get("next_available", r.get("available")),
                    r["cost"],
                    r["bought"],
                ]
                for r in actual["positions"]
            ]
        ),
    )


PENDING_REPORT_ERROR = "存在待确认的券商回填，确认或撤销后重新同步"
PATH_FIELDS = ("pending_exits", "rebalance", "reduced")


def _restore_path(state: Row) -> None:
    """只继承重算起点之前的退出意图与调仓决策，避免沿用后续持仓推导的状态。"""
    previous = state["days"][-1] if state["days"] else {}
    state["signals"] = previous.get("signals", [])
    for key in PATH_FIELDS:
        if key in previous:
            state[key] = deepcopy(previous[key])


def transition_day(
    strategy: str,
    account_id: str | None,
    feed: CloseFeed,
    d: date,
    actual: Row,
    *,
    history: list[Row],
    settings: Row,
    rebuild: bool = False,
) -> Row:
    """用当日已确认账本和此前的收盘记录生成下一交易日计划，不撮合旧委托。"""
    financing = requires_credit(strategy, settings.get("financing_pct", 0))
    if financing and settings.get("fee_account", "credit") != "credit":
        raise FeedError(CREDIT_REQUIRED)
    day = str(d)
    if d not in feed.days or d >= feed.days[-1]:
        raise FeedError("缺少当日行情日历或下一交易日")
    if actual.get("pending_report"):
        raise FeedError(PENDING_REPORT_ERROR)
    if history and history[-1]["day"] >= day:
        raise FeedError("单日计算只接受此前的收盘记录")
    if any(t > day for t in actual.get("trades_by_day", {})) or any(
        p["bought"] > day for p in actual["positions"]
    ):
        raise FeedError("账本含收盘日之后的成交或持仓")
    due = str(feed.days[feed.days.index(d) + 1])
    # 不从运行末日继承旧信号、库存、权益、风控或融资计算结果。
    state: Row = {
        key: deepcopy(settings[key])
        for key in ("capital", "phase", "rules", "financing_pct", "fee_account", "auction_version")
        if key in settings
    }
    # 保留原记录供审计，但切换前的策略路径不能参与新账户的决策。
    boundary = next(
        (
            index + 1
            for index in range(len(history) - 1, -1, -1)
            if history[index].get("account_id", account_id) != account_id
            or history[index].get("strategy", strategy) != strategy
        ),
        0,
    )
    archived, history = history[:boundary], history[boundary:]
    state["days"] = history
    if history:
        state["first_day"] = history[-1].get("first_day", history[0]["day"])
    _restore_path(state)
    basis = account_basis(actual)
    family = account_family(strategy)
    state.update(
        cash=basis["cash"],
        balance=basis["balance"],
        contracts=basis["contracts"],
        unpaid_interest=basis["unpaid_interest"],
        debt=basis["debt"],
        credit=basis["credit"] if financing else 0,
        financing_limit=basis["financing_limit"],
        positions=deepcopy(actual["positions"]),
        basis=basis,
    )
    if rebuild:
        state["signals"] = []
        state.pop("pending_exits", None)
    for p in state["positions"]:
        # 收盘后生成的是下一交易日的委托，仅释放自动计算的 T+1 限制。
        if "next_available" in p:
            p["available"] = p["next_available"]
        p["age"] = sum(p["bought"] <= str(v) <= day for v in feed.days)
    ADAPTERS[family](state, ProductionDay.from_book(strategy, feed, d, due, actual))
    _check_orders(state, day, due, {**actual, "positions": state["positions"]})
    state["days"][-1].update(
        signal_due=due,
        financing_pct=state.get("financing_pct", 0),
        fee_account=state.get("fee_account", "credit"),
        basis=state["basis"],
        strategy=strategy,
        account_id=account_id,
        rules=state.get("rules", {}),
    )
    for key in PATH_FIELDS:
        if key in state:
            state["days"][-1][key] = deepcopy(state[key])
    if "first_day" in state:
        state["days"][-1]["first_day"] = state["first_day"]
    if archived:
        state["days"] = archived + state["days"]
    return state


ADAPTERS: Mapping[Family, Callable[[Row, ProductionDay], None]] = bind_families(
    {
        Family.RESONANCE: _resonance,
        Family.DIVIDEND: _dividend,
        Family.ORIGINAL: _original,
        Family.WEEKLY: _weekly,
    }
)
