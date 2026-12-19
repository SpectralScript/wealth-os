"""实盘运行干预。保留原始盘后信号，临时计划只对本次开盘有效。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain import dividend_manual as rules
from app.domain.ddr_auction import reserve
from app.domain.strategy_kernel import FeedError, Row, ddr, dividend_fees, execution, resonance


class LiveRules(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    budget: float = Field(default=100, ge=0, le=100)
    loss: float = Field(default=5, gt=0, lt=100)
    take: float = Field(default=1.5, gt=0)
    days: int = Field(default=20, ge=1, le=120)


class Intervention(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, strict=True
    )
    version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=300)
    action: Literal[
        "pause",
        "resume",
        "configure",
        "rebuild",
        "adjust",
        "skip",
        "restore",
        "exit",
        "restart",
        "switch",
    ]
    strategy: str | None = None
    account_id: str | None = None
    rules: LiveRules | None = None
    symbol: str | None = None
    due: str | None = None
    qty: int | None = Field(default=None, gt=0)
    limit: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_action(self) -> "Intervention":
        fields = self.model_fields_set - {"version", "reason", "action"}
        required: set[str] = set()
        optional: set[str] = set()
        if self.action == "switch":
            required = {"strategy"}
        if self.action in {"configure", "restart"}:
            required = {"strategy", "account_id", "rules"}
        if self.action in {"adjust", "skip", "restore", "exit"}:
            required = {"symbol", "due"}
            if self.action in {"adjust", "exit"}:
                required.add("qty")
            if self.action == "adjust":
                optional.add("limit")
        if (
            fields - required - optional
            or not required <= fields
            or any(not getattr(self, k) for k in required)
        ):
            raise ValueError("操作参数不完整或与操作类型不符")
        return self


def effective(state: Row) -> list[Row]:
    if state.get("paused") or state.get("rebuild") or state.get("review_changes"):
        return []
    changes = state.get("changes", {})
    if state.get("days") and (state["days"][-1].get("allocation") or {}).get("ratio"):
        # 旧红利融资计划不再生成可执行委托。
        return []
    return [r for r in state["signals"] if r.get("symbol") not in changes] + [
        r for r in changes.values() if r is not None
    ]


def adjust(state: Row, cmd: Intervention) -> Row | None:
    sym = cmd.symbol
    if not sym or cmd.due != state.get("due"):
        raise ValueError("计划日期已变化，请刷新后重试")
    original = next((r for r in state["signals"] if r["symbol"] == sym), None)
    if cmd.action == "exit":
        holding = next((p for p in state["positions"] if p["symbol"] == sym), None)
        if not holding or original or holding.get("stale"):
            raise ValueError("请检查持仓、停牌状态和已有卖出计划")
        original = dict(
            **holding,
            side="卖出",
            day=state["days"][-1]["day"],
            due=cmd.due,
            limit=None,
            reason="人工退出",
        )
    if not original:
        raise ValueError("原计划不存在")
    if cmd.action == "skip":
        return None
    revised = execution.reduce_order(
        original,
        cmd.qty or 0,
        cmd.limit,
        digits=3 if sym in ddr.FUNDS else 2,
        preserve_sell_limit=bool(state.get("phase") or original.get("leg")),
        fee_fn=dividend_fees.trade_fee if state.get("phase") else resonance.fees,
    )
    revised["manual"] = True
    if "reserved" in original and revised["limit"] is not None:
        revised["reserved"] = float(reserve(revised["qty"], revised["limit"]))
    return revised


def dividend_budget(state: Row, orders: list[Row], *, preopen: bool = False) -> Row:
    """盘前按当前账户核验，展示和人工干预沿用已记录的费率账户。"""
    day = state["due"]
    log = state["days"][-1]
    if preopen:
        allowed = {s["symbol"] for s in state["signals"]}
        if any(s["symbol"] not in allowed for s in orders):
            raise FeedError("存在计划外调整，请按最新持仓重算")
    profile = state.get("fee_account", "credit")
    budget = rules.auction_budget(
        orders, rules.BOND, day, profile if preopen else log.get("fee_account", profile)
    )
    no_credit = budget.exceeds_credit(log.get("financing", {}).get("room", 0))
    no_cash = budget.exceeds_cash(log["opening_cash"], state["cash"], state["balance"])
    if preopen and no_credit:
        raise FeedError("融资委托超过券商或策略可用额度")
    if no_cash:
        raise FeedError(
            "盘前买入预留超过竞价前可用现金，暂停出单"
            if preopen
            else "调整后的委托超出开盘可用现金，请重新核对"
        )
    if no_credit:
        raise FeedError("调整后的融资买入超出可用额度，请重新核对")
    return dict(cash=budget.cash, loan=budget.loan, checked=log.get("auction_day") == day)
