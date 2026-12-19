"""长青红利日结。以确认持仓和行情生成计划。"""

from copy import deepcopy
from datetime import date

from app.domain import dividend_manual as dividend_rules
from app.domain.dividend_manual import needs_shadow, plan
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.series.dividend import manual as div
from app.services.strategy_runtime.context import ProductionDay
from app.services.strategy_runtime.dividend import publication as weeks


def _dividend(state: Row, context: ProductionDay) -> None:
    strategy, feed, d = context.strategy, context.feed, context.session
    day, due, actual = str(d), context.due, context.facts
    symbols = {p["symbol"] for p in state["positions"]}
    as_of = context.as_of
    target = dict(weeks.current(strategy, state["phase"], weeks.last_week(feed, d)))
    if strategy in dividend_rules.G4_VARIANTS:
        from app.services.strategy_runtime.dividend import reference as g4

        prior = state["days"][-1] if state["days"] else {}
        small = needs_shadow(state["capital"])
        reference = prior.get("shadow_book")
        if prior and small and not reference:
            raise FeedError("小本金运行缺少同起点影子记录")
        if (
            prior
            and prior["day"] < day
            and feed.days[feed.days.index(d) - 1] != date.fromisoformat(prior["day"])
        ):
            if as_of < day:
                raise FeedError("五基准缺少中间收盘账本，请核对最新交易日资金、持仓与成交后同步")
            # 跳过的交易日只接续独立参考组合，真实账户不补生成历史委托。
            if reference:
                for dt in feed.days:
                    if prior["day"] < str(dt) < day:
                        interim = weeks.current(strategy, state["phase"], weeks.last_week(feed, dt))
                        required = {
                            p["symbol"] for p in reference["positions"] + reference["signals"]
                        }
                        quotes, _ = div.market(feed, dt, interim, required)
                        quotes[dividend_rules.BOND]["open"] = div.reference_open(feed, dt)
                        reference = g4.shadow(
                            feed,
                            dt,
                            strategy,
                            interim,
                            reference,
                            quotes,
                            [str(v) for v in feed.days if v <= dt],
                            str(feed.days[feed.days.index(dt) + 1]),
                            financing_pct=state.get("financing_pct", 0),
                            fee_account=state.get("fee_account", "credit"),
                        )
        if reference:
            symbols.update(p["symbol"] for p in reference["positions"])
            # 换榜日仍需结算前日委托，首次买入的标的可能已离榜。
            symbols.update(o["symbol"] for o in reference["signals"])
    state["target_day"] = target["day"]
    state["target_version"] = target["version"]
    feed.proof.update(target["version"].encode())
    prices, names = div.market(feed, d, target, symbols)
    # 只对已确认停牌且账本连续的实际持仓沿用昨收，普通缺行情仍暂停。
    missing = {
        p["symbol"]
        for p in state["positions"]
        if p["symbol"] not in prices or prices[p["symbol"]].get("open") == 0
    }
    if missing and state["days"]:
        last_log = state["days"][-1]
        if last_log["day"] == str(feed.days[feed.days.index(d) - 1]):
            stopped = feed.suspended(d)
            for held in last_log["positions"]:
                symbol = held["symbol"]
                if symbol in missing and symbol in stopped and held.get("close"):
                    prices[symbol] = dict(close=held["close"], suspended=True)
    state.setdefault("first_day", day)
    state.update(stock_target=target["equity"], bond_posted=actual.get("bond_posted", 0))
    div.g4_entitlements(feed, state, d, actual)
    try:
        if strategy in dividend_rules.G4_VARIANTS:
            selection, costs = g4.decision(strategy, state, target, prices, actual, day)
            if small:
                if reference:
                    quote = div.reference_open(feed, d)
                    prices[dividend_rules.BOND]["open"] = quote
                reference = g4.shadow(
                    feed,
                    d,
                    strategy,
                    target,
                    reference,
                    deepcopy(prices),
                    [str(dt) for dt in feed.days if dt <= d],
                    due,
                    financing_pct=state.get("financing_pct", 0),
                    fee_account=state.get("fee_account", "credit"),
                )
                target.update(shadow_ready=True, mirror=reference["mirror"])
            target.update(selection)
        plan(
            state,
            target,
            prices,
            names,
            day,
            due,
            feed.proof.hexdigest(),
            bond=dividend_rules.BOND,
            sessions=[str(dt) for dt in feed.days],
            weekly=day == target["day"],
        )
    except ValueError as ex:
        raise FeedError(str(ex)) from ex

    state["days"][-1].update(
        rights=state["rights"],
        extra_bond_cash=state["extra_bond_cash"],
        target_day=state["target_day"],
        target_version=state["target_version"],
    )
    if strategy in dividend_rules.G4_VARIANTS:
        state["days"][-1].update(
            selection=selection,
            stock_costs=costs,
            trade_basis=g4.trade_basis(actual, day),
            shadow_book=reference,
        )
