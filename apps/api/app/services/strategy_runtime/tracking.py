"""用受管收盘数据维护人工交易跟踪。真实账户只读已确认账本。"""

import logging
from contextlib import ExitStack
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.application.external_facts import confirmed_batches
from app.core.signal_schedule import AUCTION_START, auction_verified
from app.core.time import ensure_china_timezone, now_china
from app.db.session import SessionLocal
from app.domain import dividend_manual as dividend_rules
from app.domain.dividend_manual import fixed_financing_pct, plan_version
from app.domain.resonance_controls import effective
from app.domain.strategy_core import STRATEGIES, Family, account_family, dynamic_risk, published
from app.domain.strategy_kernel import FeedError, Row, dividend_fees
from app.domain.strategy_kernel import ddr as ddr_account
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.market import ACTIVE, CloseFeed
from app.models import Account, Portfolio, Position, PositionLot, User
from app.models.external_fact import ExternalFactImport, ExternalLedgerPosting
from app.models.market import Instrument
from app.models.portfolio import EXTERNAL_FACT_ACCOUNT_TYPE
from app.models.resonance import ResonanceRun
from app.services.signal_status import calculating
from app.services.strategy_runtime import preopen
from app.services.strategy_runtime.dividend import publication as weeks
from app.services.strategy_runtime.production import (
    PATH_FIELDS,
    PENDING_REPORT_ERROR,
    account_basis,
    transition_day,
)

logger = logging.getLogger(__name__)


def accounts(db: Session, owner: str) -> list[Account]:
    return list(
        db.scalars(
            select(Account)
            .join(Account.portfolio)
            .where(
                Portfolio.user_id == owner,
                Portfolio.status == "active",
                Account.account_type == EXTERNAL_FACT_ACCOUNT_TYPE,
                Account.currency == "CNY",
            )
            .order_by(Account.name)
        )
    )


def latest_posting(db: Session, account: str) -> ExternalLedgerPosting | None:
    return db.scalar(
        select(ExternalLedgerPosting)
        .join(ExternalFactImport, ExternalFactImport.id == ExternalLedgerPosting.import_id)
        .where(ExternalFactImport.account_id == account)
        .order_by(ExternalLedgerPosting.recorded_at.desc(), ExternalLedgerPosting.id.desc())
        .limit(1)
    )


def book(
    db: Session, owner: str, account: str, *, dividend: bool = False, ddr: bool = False
) -> Row:
    acc = next((a for a in accounts(db, owner) if a.id == account), None)
    if not acc:
        raise FeedError("找不到本人的人民币券商账户")
    positions = []
    for p in db.scalars(
        select(Position).filter_by(account_id=account).where(Position.quantity > 0)
    ):
        sym = p.symbol.upper().replace(".SS", ".SH")
        if sym.isdigit() and len(sym) == 6:
            sym += ".SH" if sym.startswith(("5", "6")) else ".SZ"
        if (
            (
                not ACTIVE.fullmatch(sym)
                and not (dividend and sym == dividend_rules.BOND)
                and not (ddr and sym in ddr_account.FUNDS)
            )
            or not p.instrument_id
            or p.average_cost <= 0
            or int(p.quantity) != p.quantity
        ):
            raise FeedError("请核对沪深持仓、成本批次及策略允许的 ETF")
        lots = list(
            db.scalars(
                select(PositionLot)
                .filter_by(account_id=account, instrument_id=p.instrument_id)
                .where(PositionLot.remaining_quantity > 0, PositionLot.status == "open")
            )
        )
        if not lots or sum(lot.remaining_quantity for lot in lots) != p.quantity:
            raise FeedError("持仓缺少成本批次，请先核对券商流水")
        opened = min(ensure_china_timezone(lot.opened_at).date() for lot in lots)
        instrument = db.get(Instrument, p.instrument_id)
        positions.append(
            dict(
                symbol=sym,
                ledger_symbol=p.symbol,
                market=p.market,
                name=instrument.name if instrument else sym,
                industry=p.industry or "未分类",
                qty=int(p.quantity),
                available=int(p.available_quantity),
                cost=float(p.average_cost),
                bought=str(opened),
                close=float(p.last_price),
                age=0,
            )
        )
    posting = latest_posting(db, account)
    latest = None
    broker: Row | None = None
    financing_limit = None
    limits: list[Row] = []
    bond_posted = Decimal(0)
    net_flow = Decimal(0)
    flows: list[Row] = []
    needs_check = False
    trades_by_day: dict[str, list[Row]] = {}
    trade_day = None
    pending_id = db.scalar(
        select(ExternalFactImport.id)
        .filter_by(account_id=account, status="review")
        .order_by(ExternalFactImport.created_at.desc())
        .limit(1)
    )
    report_days: set[str] = set()
    flow_day = non_flow_day = ""
    # 按成交日归集跨批次补录，账本日期仅用于确定当前余额和复核版本。
    query = confirmed_batches(account).with_only_columns(
        ExternalFactImport.id,
        ExternalFactImport.period_end,
        ExternalFactImport.source_kind,
        ExternalFactImport.rows,
        maintain_column_froms=True,
    )
    # 从最近一次该证券的交易或显式对账判断可卖量来源，券商快照优先。
    automatic: dict[str, date | None] = {}
    replaced = set()
    statement_seen = False
    for batch in db.execute(query):
        statement_seen |= batch.source_kind != "manual"
        types = {r["record_type"] for r in batch.rows}
        # 资金管理附带的余额核对不等于确认竞价未成交。
        transfer = "cash_flow" in types and types <= {"cash_flow", "broker_check"}
        if not transfer:
            non_flow_day = max(non_flow_day, str(batch.period_end))
        if latest is None:
            latest = batch
        if not statement_seen:
            for row in batch.rows:
                if row["record_type"] == "broker_check":
                    for symbol in row["normalized_data"].get("sellable", {}):
                        automatic.setdefault(symbol, None)
        for row in batch.rows:
            data = row["normalized_data"]
            if not isinstance(data, dict):
                raise FeedError("券商账单格式异常，请核对已确认记录")
            ref = f"{batch.id}:{row['row_number']}"
            if data.get("replaces_trade"):
                replaced.add(data["replaces_trade"])
            if ref in replaced:
                continue
            if dividend and data.get("symbol") in (dividend_rules.BOND, "511010", "511010.SS"):
                if row["record_type"] == "trade" and data["side"] == "buy":
                    bond_posted += Decimal(str(data["net_cash_effect"]))
                elif row["record_type"] == "corporate_action":
                    bond_posted += Decimal(str(data["actual_net_cash"]))
            if row["record_type"] in ("trade", "broker_check", "balance") and not transfer:
                report_days.add(str(row["record_date"]))
            if row["record_type"] == "cash_flow":
                amount = Decimal(str(data["amount"]))
                net_flow += amount
                flow_day = max(flow_day, str(row["record_date"]))
                if len(flows) < 10:
                    flows.append(
                        dict(day=str(row["record_date"]), amount=float(amount), batch=batch.id)
                    )
            if (
                row["record_type"] == "broker_check"
                and len(limits) < 10
                and data.get("financing_limit") is not None
            ):
                limit = float(data["financing_limit"])
                limits.append(dict(day=str(row["record_date"]), limit=limit, batch=batch.id))
                if financing_limit is None:
                    financing_limit = limit
            if row["record_type"] == "broker_check" and broker is None:
                broker = dict(
                    contracts=data.get("contracts"),
                    unpaid_interest=float(data.get("unpaid_interest", 0)),
                    interest_offset=float(data.get("interest_offset", 0)),
                    debt=float(data["debt"]),
                    credit=float(data["credit"]),
                    date=str(batch.period_end),
                    current=not needs_check,
                )
            if row["record_type"] == "trade":
                if not statement_seen:
                    automatic.setdefault(
                        str(data["symbol"]), batch.period_end if data.get("auto_sellable") else None
                    )
                traded = str(row["record_date"])
                if not trade_day or traded > trade_day:
                    trade_day = traded
                trades_by_day.setdefault(traded, []).append(
                    dict(
                        trade_ref=ref
                        if not statement_seen and batch.source_kind == "manual"
                        else None,
                        traded_at=ensure_china_timezone(
                            datetime.fromisoformat(str(data["traded_at"]))
                        ).isoformat(),
                        external_id=data.get("external_id"),
                        market=data.get("market"),
                        commission=data.get("commission"),
                        tax=data.get("tax"),
                        transfer_fee=data.get("transfer_fee"),
                        other_fee=data.get("other_fee"),
                        corrected=bool(data.get("replaces_trade")),
                        symbol=data["symbol"],
                        side="买入" if data["side"] == "buy" else "卖出",
                        qty=float(data["quantity"]),
                        price=float(data["price"]),
                        fee=float(data["fee"]),
                        financing_amount=data.get("financing_amount"),
                    )
                )
        # 单纯出入金不改变融资合同。其他未核对变动仍须先确认负债。
        if broker is None and any(row["record_type"] != "cash_flow" for row in batch.rows):
            needs_check = True
    for position in positions:
        recorded = automatic.get(str(position["ledger_symbol"]))
        if recorded:
            position["next_available"] = position["qty"]
            if recorded < now_china().date():
                position["available"] = position["qty"]
    for trades in trades_by_day.values():
        trades.sort(key=lambda t: t.get("traded_at") or "")
    credit = broker["credit"] if broker and broker["current"] else 0
    debt = broker["debt"] if broker else 0
    if financing_limit is not None:
        credit = min(credit, max(0, round(financing_limit - debt, 4)))
    return dict(
        bond_posted=float(bond_posted),
        net_flow=float(net_flow),
        flows=flows,
        flow_day=flow_day,
        non_flow_day=non_flow_day,
        limits=limits,
        financing_limit=financing_limit,
        batch=latest.id if latest else None,
        as_of=str(latest.period_end) if latest else None,
        posting=posting.id if posting else None,
        confirmed_at=ensure_china_timezone(posting.recorded_at).isoformat() if posting else None,
        trade_day=trade_day,
        pending_report=pending_id is not None,
        pending_id=pending_id,
        report_days=sorted(report_days),
        trades_by_day=trades_by_day,
        trades=trades_by_day.get(trade_day or "", []),
        broker=broker,
        debt=debt,
        credit=credit,
        positions=positions,
        cash=float(acc.available_cash),
        balance=float(acc.cash_balance),
        account=acc.name,
        portfolio=acc.portfolio_id,
    )


def process(
    run: ResonanceRun,
    feed: CloseFeed,
    cut: date,
    actual: Row,
    *,
    reconstruct: bool = False,
    published: bool = False,
) -> Row:
    state = dict(run.state) if reconstruct else deepcopy(run.state)
    start = ensure_china_timezone(run.created_at).date()
    if state.get("paused"):
        return state
    rebuild = state.get("rebuild", False)
    last = date.fromisoformat(state["days"][-1]["day"]) if state["days"] else None
    dates = [d for d in feed.days if d <= cut and d >= start and (not last or d > last)]
    prior_plan = None
    # 新账户不补做已结束的竞价，也不能因此提前消耗五日建仓窗口。
    if not last:
        available = [d for d in feed.days if d <= cut]
        if not available or available[-1] == feed.days[-1]:
            raise FeedError("缺少可用收盘或下一交易日日历，暂停首次建仓")
        latest = available[-1]
        due_day = feed.days[feed.days.index(latest) + 1]
        now = now_china()
        if not reconstruct and (
            due_day < start
            or (run.mode == "live" and due_day < now.date())
            or (due_day == now.date() and now.strftime("%H:%M") >= "09:25")
        ):
            state.update(
                basis=account_basis(actual),
                reason="本次开盘竞价已结束，等待最新收盘数据后生成首次建仓计划",
                error=None,
                signals=[],
            )
            return state
        dates = [latest]
    basis = account_basis(actual)
    family = account_family(run.strategy)
    active_dividend = STRATEGIES.get(run.strategy) is Family.DIVIDEND
    if active_dividend:
        if state.get("financing_locked_until") and str(cut) < state["financing_locked_until"]:
            return state
        state.pop("financing_locked_until", None)
        if (
            fixed_financing_pct(run.strategy)
            or state.get("financing_pct")
            or state.get("deleveraging")
            and basis["debt"]
        ) and not (actual.get("broker") or {}).get("current"):
            raise FeedError("请核对券商融资负债和可用额度后重算")
        if not basis["debt"]:
            state.pop("deleveraging", None)
    if (not last or run.state.get("basis") != basis) and actual.get("confirmed_at"):
        state["sync_basis"] = dict(
            confirmed_at=actual["confirmed_at"],
            trade_day=actual.get("trade_day"),
            posting=actual.get("posting"),
            account_id=run.account_id,
        )
    close_date = str(dates[-1] if dates else last or cut)
    last_trade = max(actual.get("trades_by_day", {}), default="")
    auction = family.is_ddr
    changed_source = auction and state.get("ddr_source") != feed.source.key
    if family is Family.DIVIDEND:
        source_key = getattr(feed.source, "key", None)
        changed_source = state.get("div_source") != source_key
        state["div_source"] = source_key
    if auction:
        state["ddr_source"] = feed.source.key
    if auction and actual.get("debt"):
        raise FeedError("DDR 仅支持无负债的独立现金账户")
    # 休市期间确认的现金可以用于下一次竞价，持仓和成交仍以交易日为界。
    as_of = actual.get("as_of") or ""
    next_day = next((str(d) for d in feed.days if str(d) > close_date), None)
    # 补录时沿切换记录回溯到该次竞价截止前的账户类型，保留项目当前设置。
    profile = state.get("fee_account", "credit")
    if family is Family.DIVIDEND and next_day:
        for event in reversed(state.get("interventions", [])):
            if event["action"] == "fee_account" and event["at"][:16] >= next_day + "T09:25":
                profile = event["before"]["fee_account"]
    # 周末或节假日的期初对账可早于委托日，委托日只允许纯资金变动。
    non_flow_day = actual.get("non_flow_day")
    preopen = bool(
        next_day
        and close_date < as_of <= next_day
        and actual.get("flow_day") == as_of
        and isinstance(non_flow_day, str)
        and non_flow_day < next_day
        and as_of <= str(now_china().date())
        and now_china().isoformat()[:16] < next_day + "T09:25"
    )
    if family is Family.DIVIDEND and as_of > close_date and not preopen:
        # 周一或节后开户时，确认的期初余额可能记在休市日。不得跨越任何交易日。
        next_session = next((d for d in feed.days if str(d) > close_date), None)
        if not next_session or as_of >= str(next_session) or as_of > str(now_china().date()):
            raise FeedError("账本晚于可用收盘行情，请待收盘后重新核对")
    if family is Family.ORIGINAL and as_of > str(cut) and not preopen:
        raise FeedError("账本晚于可用收盘行情，请待收盘后重新核对")
    # 已发布的收盘日按冲销或更正后的实账重建。首次收盘仍须核验实际发出的竞价计划。
    previous = state["days"][-1] if state["days"] else {}
    submitted = previous.get("execution", previous.get("issued", state["signals"]))
    dynamic = dynamic_risk(run.strategy)
    if (
        dynamic
        and not published
        and state.get("due")
        and state["due"] <= close_date
        and submitted
        and state["due"] not in actual.get("report_days", [])
    ):
        raise FeedError("趋势风控等待竞价回报，请确认成交或当日未成交账单")
    if actual.get("pending_report"):
        raise FeedError(PENDING_REPORT_ERROR)
    if (
        (
            run.strategy in dividend_rules.G4_VARIANTS
            or (active_dividend and "report_days" in actual)
        )
        and not published
        and state.get("due")
        and state["due"] <= close_date
    ):
        if submitted and state["due"] not in actual.get("report_days", [as_of]):
            raise FeedError(
                f"{state['due']} 竞价回报尚未确认，请回填成交或核对当日未成交账单后重算"
            )
    if last_trade > close_date or any(p["bought"] > close_date for p in actual["positions"]):
        raise FeedError("今日成交已入账，等待当日收盘后再核算")
    if not dates and last and last <= cut:
        previous = state["days"][-1]
        old_buy_plan = any(s["side"] == "买入" and "funding" not in s for s in state["signals"])
        same_target = (
            family is not Family.DIVIDEND
            or weeks.current(run.strategy, state["phase"], weeks.last_week(feed, last))["version"]
            == state.get("target_version")
            and previous.get("fee_version") == dividend_fees.VERSION
            and previous.get("fee_account", "credit") == profile
            and previous.get("plan_version") == plan_version(run.strategy)
        )
        if (
            same_target
            and not changed_source
            and not rebuild
            and not old_buy_plan
            and previous.get("plan_basis", previous.get("basis")) == basis
        ):
            state["error"] = None
            return deepcopy(run.state) | {"error": None}
        dates = [last]
        # 过期委托只保留在历史对照中，不写回新计划。
        if (
            previous.get("account_id") == run.account_id
            and state.get("due")
            and now_china().isoformat()[:16] >= state["due"] + "T09:25"
        ):
            prior_plan = submitted
        state.setdefault("revisions", []).append(state["days"].pop())
    if dates:
        d = dates[-1]
        day = str(d)
        result = transition_day(
            run.strategy,
            run.account_id,
            feed,
            d,
            actual,
            history=state["days"],
            settings={**state, "fee_account": profile} if family is Family.DIVIDEND else state,
            rebuild=rebuild,
        )
        due = result["due"]
        if state.get("changes") and due == state.get("due") and not rebuild:
            state["review_changes"] = True
        else:
            state.pop("review_changes", None)
            state.pop("changes", None)
        for key in PATH_FIELDS:
            if key not in result:
                state.pop(key, None)
        result.pop("fee_account", None)
        state.update(result)
        if (preopen or reconstruct) and actual.get("closing_basis"):
            # 盘前委托使用新余额，收盘权益和累计净入金仍归属实际发生日。
            closing = actual["closing_basis"]
            row = state["days"][-1]
            delta = basis["balance"] - closing["balance"] - basis["debt"] + closing["debt"]
            row.update(
                plan_basis=basis,
                basis=closing,
                cash=closing["cash"],
                debt=closing["debt"],
                equity=round(row["equity"] - delta, 4),
            )
        if run.strategy in dividend_rules.G4_VARIANTS:
            state.pop("reference_capital", None)
        if prior_plan is not None:
            original = state["revisions"][-1]
            state["days"][-1].update(
                issued=prior_plan,
                recalculated=True,
                issued_at=original.get("issued_at", original.get("recorded")),
                backfilled=original.get("backfilled", False),
            )
        checked = now_china()
        if (
            state.get("sync_basis", {}).get("posting") == state["basis"].get("posting")
            and state.get("sync_basis")
            and not state["sync_basis"].get("calculated_at")
        ):
            state["sync_basis"].update(calculated_at=checked.isoformat(), close_day=day, due=due)
            state["days"][-1]["sync_basis"] = dict(state["sync_basis"])
        state["days"][-1]["recorded"] = checked.isoformat()
        state["days"][-1]["replayed"] = checked.isoformat()[:16] >= due + "T09:15"
    state.pop("rebuild", None)
    state["error"] = None
    return state


def _replay_opening_cash(closing: Row, previous: Row) -> Row:
    """沿用当时已核验的盘前资金变化，不将当天盘中成交和出入金提前到开盘。"""
    opening = previous["plan_basis"]
    old = previous["basis"]
    # 只叠加盘前差额，保留本次补录对前一日收盘的修订。
    balance = round(closing["balance"] + opening["balance"] - old["balance"], 4)
    available = round(closing["cash"] + opening["cash"] - old["cash"], 4)
    if balance < 0 or not 0 <= available <= balance:
        raise FeedError("补录后盘前余额或可用资金异常，请核对资金流水")
    result = {
        **closing,
        "closing_basis": account_basis(closing),
        "balance": balance,
        "cash": available,
        "net_flow": round(closing["net_flow"] + opening["net_flow"] - old["net_flow"], 4),
        "batch": opening["batch"],
        "posting": opening["posting"],
    }
    # 节假日建账时，首份信用账户对账可能在上个交易日收盘之后。
    if not closing.get("broker") and opening.get("reconciled"):
        result.update(
            broker=dict(
                current=True,
                contracts=opening["contracts"],
                unpaid_interest=opening["unpaid_interest"],
            ),
            debt=opening["debt"],
            credit=opening["credit"],
            financing_limit=opening["financing_limit"],
        )
    return result


def reconcile_days(
    db: Session,
    run: ResonanceRun,
    feed: CloseFeed,
    cut: date,
    actual: Row,
    changed: date | None = None,
    *,
    force: bool = False,
    intraday: bool = False,
) -> Row:
    """只发布完整的新时间线。过期计划留作追溯，补算不产生委托或成交。"""
    from app.services.strategy_runtime.journal import daily_books

    logs = run.state["days"]
    start = ensure_china_timezone(run.created_at).date()
    if logs:
        start = min(start, date.fromisoformat(logs[0]["day"]))
    sessions = [d for d in feed.days if start <= d <= cut]
    # 休市期间开户的首次委托也须分开保存上次收盘和竞价前的资金。
    closed = next((d for d in reversed(feed.days) if d <= cut), None)
    if (
        closed
        and not run.state.get("paused")
        and not actual.get("pending_report")
        and not intraday
        and run.account_id
        and actual.get("flow_day", "") > str(closed)
        and actual.get("non_flow_day", "") < actual["flow_day"]
    ):
        snapshot = daily_books(db, run.account_id, actual, [closed])[closed]
        actual = {**actual, "closing_basis": account_basis(snapshot)}
    if not sessions or run.state.get("paused") or actual.get("pending_report"):
        return process(run, feed, cut, actual)
    old = {date.fromisoformat(row["day"]): row for row in logs}
    if old and (max(old) > cut or not old.keys() <= set(feed.days)):
        raise FeedError("当前交易日历未覆盖已有收盘记录，请核对行情后重试")
    boundary = max(
        (
            d
            for d, row in old.items()
            if row.get("account_id", run.account_id) != run.account_id
            or row.get("strategy", run.strategy) != run.strategy
        ),
        default=None,
    )
    if boundary:
        sessions = [d for d in sessions if d > boundary]
    missing = [d for d in sessions if d not in old]
    replay = [d for d in sessions if (changed and d >= changed) or (missing and d >= missing[0])]
    books: dict[date, Row] = {}
    if intraday:
        # 同一轮结转产生整段历史和最后收盘快照，盘中成交只在本日首次收盘时计入。
        if not sessions or not run.account_id:
            raise FeedError("缺少跟踪账户或可用收盘日")
        closed = sessions[-1]
        books = daily_books(db, run.account_id, actual, replay or [closed])
        actual = {**books[closed], "posting": actual.get("posting")}
    # 已发布的单日也走同一重建流程，避免旧调整覆盖新信号。
    if not replay or (len(replay) == 1 and replay[0] not in old and not force):
        return process(run, feed, cut, actual)
    if max(actual.get("trades_by_day", {}), default="") > str(sessions[-1]):
        raise FeedError("今日成交已入账，等待收盘后按成交日期重算")
    if not run.account_id:
        raise FeedError("缺少跟踪账户")
    if not intraday and len(replay) > 1:
        books = daily_books(db, run.account_id, actual, replay)
    books[replay[-1]] = actual
    state = deepcopy(run.state)
    state["days"] = [d for d in state["days"] if d["day"] < str(replay[0])]
    prior = state["days"][-1] if state["days"] else {}
    state.update(
        signals=prior.get("signals", []),
        due=str(replay[0]) if prior else None,
        basis=prior.get("basis", {}),
        changes={},
        review_changes=False,
    )
    for key in ("sync_basis", "first_day", "financing_locked_until", "rebuild"):
        state.pop(key, None)
    if state["days"]:
        state["first_day"] = state["days"][0]["day"]
    working = ResonanceRun(
        mode="live",
        account_id=run.account_id,
        strategy=run.strategy,
        created_at=run.created_at,
        state=state,
    )
    now = now_china()
    # 冲销的资金批次不得重新进入盘前预算。
    opening_batches = {
        old[d]["plan_basis"]["batch"]
        for d in replay
        if old.get(d, {}).get("plan_basis", {}).get("batch")
    }
    confirmed = (
        set(
            db.scalars(
                select(ExternalFactImport.id).where(
                    ExternalFactImport.account_id == run.account_id,
                    ExternalFactImport.status == "confirmed",
                    ExternalFactImport.id.in_(opening_batches),
                )
            )
        )
        if opening_batches
        else set()
    )
    for d in replay:
        previous = old.get(d)
        last = d == replay[-1]
        settings = run.state if last else previous or prior
        working.state["rules"] = settings.get("rules", run.state.get("rules", {}))
        if "financing_pct" in settings:
            working.state["financing_pct"] = settings["financing_pct"]
        try:
            facts = books[d]
            if (
                previous
                and previous.get("plan_basis", {}).get("batch") in confirmed
                and (not last or intraday)
            ):
                facts = _replay_opening_cash(facts, previous)
            state = process(
                working, feed, d, facts, reconstruct=True, published=previous is not None
            )
        except FeedError as exc:
            raise FeedError(f"{d} 重算中断，{exc}") from exc
        if not state["days"] or state["days"][-1]["day"] != str(d):
            raise FeedError(f"{d} 信号尚不能计算，请核对当日账本及行情")
        row = state["days"][-1]
        expired = now.isoformat()[:16] >= state["due"] + "T09:25"
        if previous:
            state.setdefault("revisions", []).append(previous)
            row["recalculated"] = True
            row["backfilled"] = previous.get("backfilled", False)
            if not expired and last:
                row["before_replay"] = previous.get("execution", previous["signals"])
            if expired or not last:
                issued = previous.get("execution", previous.get("issued", previous["signals"]))
                row.update(
                    issued=issued,
                    issued_at=previous.get("issued_at", previous.get("recorded")),
                )
        elif expired or not last:
            row.update(issued=[], backfilled=True)
        prior = row
        working.state = state
    if any(d in old for d in replay):
        state["signal_replay"] = dict(
            start=str(replay[0]), end=str(replay[-1]), count=len(replay), recorded=now.isoformat()
        )
    return state


def sync_confirmed(
    db: Session,
    run: ResonanceRun,
    cut: date,
    actual: Row,
    from_day: date | None = None,
) -> tuple[Row, CloseFeed | None]:
    """成交按发生日归属。已生成的收盘记录才需修订，盘中成交留给首次收盘计算。"""
    from app.services.strategy_runtime.journal import affected_day

    account = run.account_id
    if not account:
        raise FeedError("缺少跟踪账户")
    if actual.get("pending_report"):
        raise FeedError(PENDING_REPORT_ERROR)
    state = run.state
    logs = state["days"]
    last = date.fromisoformat(logs[-1]["day"]) if logs else None
    waiting = state.get("awaiting_close") or {}
    cursor = waiting.get("posting") or state.get("basis", {}).get("posting")
    changed = from_day
    if cursor != actual.get("posting"):
        affected = affected_day(db, account, cursor)
        if affected:
            changed = min(affected, changed or affected)
    trade = max(actual.get("trade_day") or "", waiting.get("day") or "")
    # 开盘后的出入金与盘中成交一样，保留已下发计划，在本日收盘时纳入账本。
    now = now_china()
    if (
        actual.get("flow_day") == str(now.date())
        and state.get("due") == str(now.date())
        and (now.hour, now.minute) >= (9, 25)
    ):
        trade = max(trade, str(now.date()))
    pending = trade > str(cut)
    historical = bool(last and changed and changed <= last)
    notice = dict(day=trade, posting=actual.get("posting"))
    if pending and not historical and (not changed or changed > cut):
        # 不改动原计划、信号更新时间和收盘账本，页面直接读取最新实际持仓。
        if state.get("error") == PENDING_REPORT_ERROR:
            state = {**state, "error": None}
        return {**state, "awaiting_close": notice}, None

    start = ensure_china_timezone(run.created_at).date()
    first = date.fromisoformat(logs[0]["day"]) if logs else start
    family = account_family(run.strategy)
    begin = min(first, start, cut)
    feed = CloseFeed(min(ddr_live.START, begin) if family.is_ddr else begin, cut)
    if family is Family.ORIGINAL and not logs:
        ddr_original.require_launch()
    result = reconcile_days(
        db, run, feed, cut, actual, changed, force=from_day is not None, intraday=pending
    )
    if pending:
        result["awaiting_close"] = notice
    else:
        result.pop("awaiting_close", None)
    return result, feed


def advance(
    identity: str,
    from_day: date | None = None,
    *,
    scheduled_auction: bool = False,
    recovery_version: int | None = None,
) -> tuple[str, str]:
    # 并发确认和定时同步相遇时，按新版本重读账本，避免旧任务先提交后吞掉补录。
    for _ in range(3):
        try:
            return _advance(
                identity,
                from_day,
                scheduled_auction=scheduled_auction,
                recovery_version=recovery_version,
            )
        except StaleDataError:
            continue
    logger.warning("实盘同步版本连续变化，等待下一次同步 %s", identity)
    return "failed", "账户版本连续变化，未能提交计算结果"


def _advance(
    identity: str,
    from_day: date | None = None,
    *,
    scheduled_auction: bool = False,
    recovery_version: int | None = None,
) -> tuple[str, str]:
    with SessionLocal() as db, ExitStack() as progress:
        run = db.get(ResonanceRun, identity)
        if run and run.state.get("paused"):
            return "skipped", "实盘已暂停"
        if run and recovery_version is not None and run.version != recovery_version:
            return "skipped", "补查前账户版本已更新，无需重复计算"
        if (
            not run
            or not published(run.strategy)
            or run.mode != "live"
            or not run.account_id
            or not run.active_key
        ):
            return "skipped", "实盘已停止、策略已下架或未绑定账户"
        user = db.get(User, run.owner)
        if (
            not user
            or not user.is_active
            or not any(r.code in ("admin", "trader") for r in user.roles)
        ):
            return "skipped", "账户已停用或没有实盘权限"
        progress.enter_context(calculating(identity, run.version))
        before = run.state
        failure = ""
        try:
            family = account_family(run.strategy)
            cut = market_data_cutoff()
            actual = book(
                db,
                run.owner,
                run.account_id,
                dividend=family is Family.DIVIDEND,
                ddr=family.is_ddr,
            )
            if recovery_version is not None and actual.get("pending_report"):
                return "skipped", "券商回填尚未确认"
            clock = now_china()
            warning_review = (9, 20) <= (clock.hour, clock.minute) < (9, 25) and (
                run.state.get("days") or [{}]
            )[-1].get("early_warning_check")
            # 成功后仅跳过定时重试。手动同步、账本变动和历史更正仍走完整核验。
            if (
                scheduled_auction
                and from_day is None
                and not warning_review
                and auction_verified(run.state, str(clock.date()))
                and not actual.get("pending_report")
                and account_basis(actual) == run.state.get("basis")
            ):
                return "skipped", "盘前核验已通过，账本未变，无需重试"
            result, feed = sync_confirmed(db, run, cut, actual, from_day)
            if feed is None:
                run.state = {**result, "checked": now_china().isoformat()}
                db.commit()
                return "waiting", "已保留当日计划，等待收盘行情"
            now = now_china()
            if family.requires_preopen and AUCTION_START <= (now.hour, now.minute) < (9, 25):
                if preopen.auction_check(feed, now.date(), result):
                    completed = now_china()
                    if completed.date() != now.date() or (completed.hour, completed.minute) >= (
                        9,
                        25,
                    ):
                        raise FeedError("核验完成时已过集合竞价截止时间，计划仅供核对")
                    result["days"][-1]["auction_recorded"] = completed.isoformat()
            if family.requires_preopen and result["signals"]:
                from app.services.strategy_runtime.instruments import register

                with db.begin_nested():
                    symbols = {s["symbol"] for s in result["signals"] if s["side"] == "买入"}
                    if family.is_ddr:
                        register(db, symbols, ddr=True)
                    else:
                        register(db, symbols)
            run.state = result
        except FeedError as error:
            run.state = {**run.state, "error": str(error)}
        except Exception as error:
            failure = f"信号计算异常（{type(error).__name__}），未生成新计划"
            logger.warning("实盘信号刷新失败 %s %s", identity, type(error).__name__)
            run.state = {**run.state, "error": "行情、财报或交易日历暂不可用，请检查数据授权后重试"}
        if failure or run.state.get("error"):
            reason = failure or str(run.state["error"])
            outcome = ("waiting" if "等待" in reason else "failed", reason)
        else:
            last = (run.state.get("days") or [{}])[-1]
            if last.get("warning_pending") or last.get("bond_pending"):
                missing = [
                    label
                    for key, label in (
                        ("warning_pending", "风险警示名单"),
                        ("bond_pending", "国债 ETF 行情"),
                    )
                    if last.get(key)
                ]
                outcome = ("waiting", "等待" + "、".join(missing) + "，部分委托尚未核验")
            elif run.state.get("review_changes"):
                outcome = ("waiting", "账本已变动，临时调整待核对")
            elif run.state == before:
                outcome = ("success", "检查完成，计划无变化")
            else:
                orders = effective(run.state) if run.state.get("signals") else []
                buys = sum(order.get("side") == "买入" for order in orders)
                outcome = (
                    "success",
                    f"计划日 {run.state.get('due') or '待定'}"
                    f" · 买入信号 {buys} 条 · 卖出信号 {len(orders) - buys} 条",
                )
        # 重试仍缺相同数据时，不改版本号，避免打断用户正在填写的回报。
        if recovery_version is not None and run.state == before:
            return outcome
        run.state = {**run.state, "checked": now_china().isoformat()}
        db.commit()
        return outcome


def switch_target(code: str, phase: int, today: date) -> Row:
    cut = market_data_cutoff()
    calendar = CloseFeed(cut, cut)
    if any(cut < d < today for d in calendar.days):
        raise FeedError("最近交易日行情缺失，请先更新")
    return weeks.current(code, phase, weeks.last_week(calendar, cut))
