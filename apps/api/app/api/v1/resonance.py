"""仅记录研究观察，真实交易由用户在券商完成。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.api.v1.portfolios import CurrentUser, DbSession, opening_errors
from app.application.resonance_start import LiveOpening, open_live_account
from app.core.signal_schedule import auction_verified, signal_schedule
from app.core.time import ensure_china_timezone, now_china
from app.domain import dividend_manual as dividend_rules
from app.domain.dividend_manual import (
    CREDIT_REQUIRED,
    G4_MIN_CAPITAL,
    fixed_financing_pct,
    margin_ratio,
    plan_version,
    requires_credit,
    uses_margin,
)
from app.domain.resonance_controls import (
    Intervention,
    LiveRules,
    adjust,
    dividend_budget,
    effective,
)
from app.domain.strategy_core import (
    STRATEGIES,
    Family,
    account_family,
    directory,
    published,
    published_codes,
)
from app.domain.strategy_kernel import (
    FeedError,
    Row,
    dividend_credit,
    dividend_fees,
    financing_room,
    initial,
)
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.series.dividend import etf as dividend_etf
from app.infrastructure.wealth_quant.series.resonance.history import FIRST, LAST
from app.models.resonance import ResonanceRun
from app.services.signal_journal import history as schedule_history
from app.services.signal_status import signal_status, started_at
from app.services.strategy_runtime import research
from app.services.strategy_runtime.dividend import publication as weeks
from app.services.strategy_runtime.production import account_basis
from app.services.strategy_runtime.resonance.publication import current_history
from app.services.strategy_runtime.tracking import accounts, advance, book

router = APIRouter(prefix="/resonance", tags=["resonance"])


Capital = Annotated[float, Field(ge=0.01, le=100000000, multiple_of=0.01, allow_inf_nan=False)]


def require_published(code: str) -> None:
    from app.domain.strategy_kernel import IDENTITIES

    if code in IDENTITIES and code not in dividend_rules.RETIRED and not published(code):
        raise HTTPException(410, "该策略已下架，仅保留历史运行记录")


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["live"]
    strategy: str
    phase: Literal[1, 2, 3] = 1
    fee_account: Literal["credit", "ordinary"] = "credit"
    account_id: str | None = None
    opening: LiveOpening | None = None


def edit(user: CurrentUser) -> None:
    if not any(role.code in ("admin", "trader") for role in user.roles):
        raise HTTPException(403, "当前角色只能查看策略")


def signal_timing(r: ResonanceRun) -> Row:
    last = r.state["days"][-1] if r.state.get("days") else {}
    if (
        last.get("strategy", r.strategy) != r.strategy
        or last.get("account_id", r.account_id) != r.account_id
    ):
        last = {}
    auction = last.get("auction_recorded")
    timing = dict(
        updated_at=auction or last.get("recorded"),
        updated_kind="auction" if auction else "close",
        next_at=None,
        next_kind=None,
    )
    if r.active_key and r.account_id and not r.state.get("paused") and published(r.strategy):
        now = ensure_china_timezone(now_china())
        needs_auction = STRATEGIES[r.strategy].requires_preopen
        verified = bool(last) and auction_verified(r.state, str(now.date()))
        events = signal_schedule(
            now,
            needs_auction,
            verified=verified,
            due=r.state.get("due"),
            warning_review=bool(verified and last.get("early_warning_check")),
            recover=bool(
                r.state.get("error") and r.state.get("due") and not r.state.get("review_changes")
            ),
        )
        scheduled, kind = next(event for event in events if event[1] != "cutoff")
        timing.update(
            next_at=scheduled.isoformat(),
            next_kind="auction" if kind in ("auction", "warning") else "close",
            schedule=[dict(at=at.isoformat(), kind=event) for at, event in events],
        )
    return timing


def summary(r: ResonanceRun) -> Row:
    return dict(
        signal_timing=signal_timing(r) if r.mode == "live" else None,
        id=r.id,
        admission=r.admission,
        version=r.version,
        paused=bool(r.state.get("paused")),
        mode=r.mode,
        phase=r.state.get("phase"),
        fee_account=r.state.get("fee_account", "credit"),
        financing_pct=r.state.get("financing_pct", 0),
        strategy=r.strategy,
        created=r.created_at,
        active=bool(r.active_key) and published(r.strategy),
        delisted=not published(r.strategy),
        bound=bool(r.active_key),
        account_id=r.account_id,
        stopped=r.stopped_at,
    )


def snapshot(db: DbSession, user: CurrentUser, item: ResonanceRun) -> Row:
    now = now_china()
    selected = {**item.state, **summary(item)}
    if not published(item.strategy):
        return dict(
            selected, signals=[], original=[], due=None, error="该策略已下架，仅保留历史运行记录"
        )
    family = STRATEGIES[item.strategy]
    if item.account_id and item.active_key:
        try:
            actual = book(
                db,
                user.id,
                item.account_id,
                dividend=family is Family.DIVIDEND,
                ddr=family.is_ddr,
            )
            selected["actual"] = actual
            if actual.get("pending_report"):
                selected["error"] = "存在待确认的券商回填，确认或撤销后重新同步"
            if family.is_ddr:
                source = enabled_tushare_source()
                if not source:
                    selected["error"] = "受管行情已停用，暂停出单"
                elif item.state.get("ddr_source") not in (None, source.key):
                    selected["error"] = "受管行情版本已变化，请同步盘后数据"
                elif (
                    item.state.get("due") == str(now.date())
                    and "09:15" <= now.strftime("%H:%M") < "09:25"
                    and item.state["signals"]
                    and item.state["days"][-1].get("auction_day") != str(now.date())
                ):
                    selected["error"] = "竞价版尚未通过今日盘前核验，请同步盘后数据后复核"
            if family is Family.DIVIDEND and item.state.get("target_version"):
                target = weeks.current(
                    item.strategy,
                    item.state["phase"],
                    date.fromisoformat(item.state["target_day"])
                    if item.state.get("target_day")
                    else None,
                )
                if item.state.get("div_source") != getattr(enabled_tushare_source(), "key", None):
                    selected["error"] = "受管行情版本已变化，请重新核算红利计划"
                if (
                    item.state.get("due") == str(now.date())
                    and "09:15" <= now.strftime("%H:%M") < "09:25"
                    and item.state["signals"]
                    and item.state["days"][-1].get("auction_day") != str(now.date())
                ):
                    selected["error"] = "尚未通过当日竞价核验，请重新同步后再执行"
                if target["version"] != item.state["target_version"]:
                    selected["error"] = "红利周目标已更新，等待重新计算"
            waiting = item.state.get("awaiting_close")
            if waiting and waiting["posting"] == actual.get("posting"):
                selected["expired"] = True
            elif account_basis(actual) != item.state.get("basis"):
                selected.pop("awaiting_close", None)
                selected["error"] = item.state.get("error") or "账本已变动，等待按最新账户重算"
            elif (
                (uses_margin(item.strategy) or item.state.get("financing_pct"))
                and (actual.get("broker") or {}).get("current")
                and item.state["days"]
                and not selected.get("error")
                and not selected.get("rebuild")
            ):
                actual["financing_room"] = financing_room(
                    item.state["equity"],
                    actual["debt"],
                    actual["credit"],
                    actual["financing_limit"],
                    item.state.get("financing_pct", 0) / 100
                    if family is Family.DIVIDEND
                    else margin_ratio(item.strategy),
                )
        except FeedError as ex:
            selected["error"] = str(ex)
    if selected.get("due") and (
        selected["due"] < str(now.date())
        or (selected["due"] == str(now.date()) and now.time().isoformat() >= "09:25")
    ):
        selected["expired"] = True
    if (
        item.mode == "live"
        and family is Family.DIVIDEND
        and item.state.get("days")
        and not selected.get("expired")
        and (
            item.state["days"][-1].get("fee_version") != dividend_fees.VERSION
            or item.state["days"][-1].get("fee_account", "credit")
            != item.state.get("fee_account", "credit")
            or item.state["days"][-1].get("plan_version") != plan_version(item.strategy)
        )
        and not selected.get("error")
    ):
        selected["error"] = "红利计划计算规则已更新，请同步盘后数据后重新核验"
    if item.mode == "live":
        selected.update(original=item.state["signals"], signals=effective(item.state))
        if item.state.get("review_changes"):
            selected["error"] = "账本已变动，临时调整已挂起，请核对流水后重新计算"
        if (
            family is Family.DIVIDEND
            and item.active_key
            and selected["signals"]
            and not selected.get("error")
            and not selected.get("expired")
        ):
            try:
                budget = dividend_budget(item.state, selected["signals"])
                if budget["checked"] and any(
                    s["symbol"] == dividend_rules.BOND for s in selected["signals"]
                ):
                    proof = item.state["days"][-1].get("bond_market") or {}
                    if proof.get("trade_date") != selected["due"] or not dividend_etf.current(
                        proof
                    ):
                        raise FeedError("国债 ETF 行情核验缺失或来源已变更，请重新同步")
                selected["auction_budget"] = budget
            except (FeedError, KeyError, TypeError, ValueError) as exc:
                selected["error"] = (
                    str(exc) if isinstance(exc, FeedError) else "竞价资金记录不完整，请重新计算"
                )
        if (
            item.active_key
            and requires_credit(item.strategy, selected["financing_pct"])
            and selected["fee_account"] != "credit"
        ):
            selected["error"] = CREDIT_REQUIRED
        if selected.get("error"):
            # 账本回填、重算或行情阻断时，可对照已截止的本期计划，但不能恢复执行入口。
            if selected["active"] and selected.get("expired") and selected.get("due"):
                selected["reference_signals"] = [
                    order
                    for order in selected["signals"]
                    if order.get("due", selected["due"]) == selected["due"]
                ]
            selected["signals"] = []
    if item.mode == "live":
        started = (
            started_at(item.id, item.version)
            if selected["active"] and not selected["paused"]
            else None
        )
        selected["signal_status"] = signal_status(selected, started)
    return selected


def live_overview(view: Row) -> Row:
    """从详情快照投影列表所需字段，不随列表下发整份账本或原始草案。"""
    actual = view.get("actual")
    due = view.get("due")
    plan = [] if view.get("paused") or view.get("error") else view["signals"]
    reference = (
        view.get("reference_signals", [])
        if due and view.get("expired") and not view.get("paused") and not plan
        else []
    )
    orders = [
        {
            key: order[key]
            for key in ("symbol", "name", "market", "side", "qty", "limit", "funding", "parts")
            if key in order
        }
        for order in plan or reference
    ]
    return dict(
        opening_flow=view.get("opening_flow"),
        closes=[
            (day["day"], day.get("equity"), (day.get("basis") or {}).get("net_flow"))
            for day in view.get("days", [])
        ],
        cash=actual.get("cash") if actual else None,
        debt=actual.get("debt") if actual else None,
        positions=[
            {key: pos[key] for key in ("market", "symbol", "name", "qty") if key in pos}
            for pos in actual["positions"]
        ]
        if actual
        else None,
        checked=(view.get("auction_budget") or {}).get("checked"),
        signals=orders if plan else [],
        reference_signals=orders if reference else [],
        trades=[
            {
                key: trade[key]
                for key in ("symbol", "side", "qty", "financing_amount")
                if key in trade
            }
            for trade in actual.get("trades_by_day", {}).get(due, [])
        ]
        if actual and due and orders
        else [],
    )


@router.get("/schedule", summary="按北京时间查看本人实盘节点和执行记录")
def schedule(db: DbSession, user: CurrentUser, identity: str, day: date) -> Row:
    run = db.scalar(select(ResonanceRun).filter_by(id=identity, owner=user.id, mode="live"))
    if run is None:
        raise HTTPException(404, "运行不存在")
    if day > now_china().date() or day < ensure_china_timezone(run.created_at).date():
        return {"events": []}
    return schedule_history(db, run, day)


@router.get("", summary="读取本人策略基准、运行和已确认账户")
def workspace(
    db: DbSession,
    user: CurrentUser,
    mode: Literal["live"] = "live",
    identity: str | None = None,
    include_dividend: bool = False,
    include_ddr: bool = False,
) -> Row:
    runs = list(
        db.scalars(
            select(ResonanceRun)
            .filter_by(owner=user.id, mode=mode)
            .order_by(ResonanceRun.created_at.desc(), ResonanceRun.strategy)
        )
    )
    item = (
        next((r for r in runs if r.id == identity), None)
        if identity
        else next((r for r in runs if r.active_key and published(r.strategy)), None)
    )
    if identity and not item:
        raise HTTPException(404, "运行不存在")
    current = {r.id: snapshot(db, user, r) for r in runs if r.active_key and published(r.strategy)}
    selected = (
        (current[item.id] if item.id in current else snapshot(db, user, item)) if item else None
    )
    return dict(
        coverage=dict(start=FIRST, end=LAST, today=str(now_china().date())),
        benchmarks=directory(
            (r.strategy for r in runs),
            dividend=include_dividend,
            ddr=include_ddr,
            published_only=True,
        ),
        accounts=[
            dict(id=a.id, name=a.name, portfolio=a.portfolio_id, cash=a.available_cash)
            for a in accounts(db, user.id)
        ]
        if mode == "live"
        else [],
        runs=[
            dict(
                **summary(r),
                **(
                    dict(
                        capital=r.state["capital"],
                        error=current[r.id].get("error"),
                        signal_status=current[r.id].get("signal_status"),
                        expired=current[r.id].get("expired", False),
                        holdings=len(current[r.id].get("actual", r.state)["positions"]),
                        buys=sum(s["side"] == "买入" for s in current[r.id]["signals"]),
                        sells=sum(s["side"] == "卖出" for s in current[r.id]["signals"]),
                        checked=r.state.get("checked"),
                        count=len(current[r.id]["signals"]),
                        skipped=sum(v is None for v in r.state.get("changes", {}).values()),
                        due=r.state.get("due"),
                        series=[],
                        overview=live_overview(current[r.id]),
                    )
                    if r.id in current
                    else {}
                ),
            )
            for r in runs
        ],
        run=selected,
    )


@router.post("", summary="启动券商账户跟踪")
def start(payload: Start, db: DbSession, user: CurrentUser, background: BackgroundTasks) -> Row:
    return _start(payload, db, user, background, switching=False)


def _start(
    payload: Start,
    db: DbSession,
    user: CurrentUser,
    background: BackgroundTasks,
    *,
    switching: bool,
) -> Row:
    edit(user)
    require_published(payload.strategy)
    if payload.strategy not in STRATEGIES:
        raise HTTPException(422, "未知基准")
    fixed_pct = fixed_financing_pct(payload.strategy)
    family = STRATEGIES[payload.strategy]
    auction = family.is_ddr
    # 空仓开户只确认起始资金，受管行情和策略信号在首次同步时校验。
    if requires_credit(payload.strategy) and payload.fee_account != "credit":
        raise HTTPException(422, CREDIT_REQUIRED)
    if payload.opening is not None:
        if payload.account_id is not None:
            raise HTTPException(422, "仅新实盘可填写初始资料，请勿同时绑定已有账户。")
        if (family is Family.DIVIDEND or auction) and payload.opening.stocks:
            from app.services.strategy_runtime.instruments import register

            try:
                register(
                    db,
                    {
                        p.symbol + (".SH" if p.symbol.startswith(("5", "6")) else ".SZ")
                        for p in payload.opening.stocks
                    },
                    **({"ddr": True} if auction else {}),
                )
            except FeedError as ex:
                raise HTTPException(422, str(ex)) from ex
        with opening_errors():
            payload.account_id = open_live_account(
                db,
                user.id,
                frozenset(r.code for r in user.roles),
                payload.strategy,
                payload.opening,
                financing_pct=fixed_pct,
            )
    try:
        actual = book(
            db,
            user.id,
            payload.account_id or "",
            dividend=family is Family.DIVIDEND,
            ddr=auction,
        )
    except FeedError as ex:
        raise HTTPException(422, str(ex)) from ex
    capital = (
        actual["balance"] - actual["debt"] + sum(r["qty"] * r["close"] for r in actual["positions"])
    )
    if actual.get("pending_report"):
        raise HTTPException(409, "请先完成待确认的券商回填")
    if payload.strategy in dividend_rules.G4_VARIANTS and (
        capital <= 0 or (capital < G4_MIN_CAPITAL and not switching)
    ):
        raise HTTPException(422, "增强与进取起始权益最低为 3 万元")
    item = ResonanceRun(
        owner=user.id,
        created_at=now_china(),
        active_key=f"{user.id}:live:{payload.strategy}",
        account_id=payload.account_id,
        mode="live",
        strategy=payload.strategy,
        state=initial(capital),
    )
    # 资金起点可早于实际启动时间，信号追溯以运行开始为界。
    item.state.update(
        basis=account_basis(actual),
        opening_flow=actual.get("net_flow", 0),
        start_on=str((payload.opening and payload.opening.start_on) or item.created_at.date()),
    )
    if auction:
        if (
            actual.get("debt")
            or capital <= 0
            or actual["cash"] < 0
            or actual["cash"] > actual["balance"]
        ):
            raise HTTPException(422, "请绑定已确认、有正权益且无融资负债的独立现金账户")
        item.state["auction_version"] = family.value
    if family is Family.DIVIDEND:
        if fixed_pct and not (actual.get("broker") or {}).get("current"):
            raise HTTPException(422, "请先核对券商负债和剩余授信")
        if (actual.get("debt") and not fixed_pct) or capital <= 0:
            raise HTTPException(422, "请选择资金充足、无融资负债的独立账户")
        item.state.update(
            phase=payload.phase, financing_pct=fixed_pct, fee_account=payload.fee_account
        )
    db.add(item)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            409, "该策略已运行或账户已绑定，本次未新增运行，请刷新后重试"
        ) from error
    background.add_task(advance, item.id)
    return summary(item)


@router.get(
    "/ddr-history", include_in_schema=False, summary="按历史候选重新运行深跌反弹与趋势统一账户"
)
def ddr_replay(
    db: DbSession,
    user: CurrentUser,
    strategy: Annotated[str, Query(json_schema_extra={"enum": list(research.AUCTION_CODES)})],
    start: date | None = None,
    end: date | None = None,
    capital: Annotated[Decimal, Query(gt=0, le=10**12, decimal_places=2)] = Decimal("500000"),
    phase: Annotated[int, Query(ge=0, le=4)] = 0,
    limit: Literal["0", "3", "5"] = "0",
    missed: date | None = None,
    execution: Literal["E0", "E1", "E2"] = "E0",
) -> Row:
    require_published(research.AUCTION_CODES.get(strategy, strategy))
    if strategy not in research.AUCTION_CODES:
        raise HTTPException(422, "未知竞价回放策略")
    try:
        return research.auction(
            strategy,
            float(capital),
            int(limit),
            str(start) if start else None,
            str(end) if end else None,
            phase,
            str(missed) if missed else None,
            execution,
            db=db,
        )
    except FeedError as ex:
        raise HTTPException(503, str(ex)) from ex
    except ValueError as ex:
        raise HTTPException(422, str(ex)) from ex


@router.get("/dividend-history", summary="从指定日期空仓重放红利策略")
def dividend_history(
    db: DbSession,
    request: Request,
    user: CurrentUser,
    strategy: str,
    phase: Literal["1", "2", "3"] = "1",
    start: date | None = None,
    end: date | None = None,
    capital: Capital | None = None,
    compact: bool = False,
    amount: Literal["10", "20", "50"] | None = None,
    fee_account: Literal["credit", "ordinary"] = "credit",
) -> Row:
    if "financing_pct" in request.query_params:
        raise HTTPException(422, "融资规则由所选策略确定")
    require_published(strategy)
    if STRATEGIES.get(strategy) is not Family.DIVIDEND:
        raise HTTPException(422, "未知红利版本")
    try:
        if amount and capital is not None:
            raise ValueError("请仅指定一个本金参数")
        result = research.dividend(
            strategy,
            int(phase),
            capital if capital is not None else int(amount or 20) * 10000,
            start,
            end,
            compact,
            db=db,
            fee_account=fee_account,
        )
        return dividend_credit.execution_rows(result)
    except FeedError as ex:
        raise HTTPException(503, str(ex)) from ex
    except ValueError as ex:
        raise HTTPException(422, str(ex)) from ex


@router.get("/history", include_in_schema=False, summary="从指定日期空仓重放共振策略")
def history(
    user: CurrentUser,
    db: DbSession,
    start: date,
    end: date | None = None,
    strategy: str = "N4",
    capital: Capital = 100000,
) -> Row:
    require_published(strategy)
    if STRATEGIES.get(strategy) is not Family.RESONANCE:
        raise HTTPException(422, "未知基准")
    try:
        data = current_history(db)
        return research.overview(data, str(start), str(end or data["dates"][-1]), capital, strategy)
    except FeedError as ex:
        raise HTTPException(422, str(ex)) from ex


@router.post("/{identity}/intervene", summary="调整本人实盘跟踪，不操作券商或账本")
def intervene(
    identity: str, cmd: Intervention, db: DbSession, user: CurrentUser, background: BackgroundTasks
) -> Row:
    edit(user)
    run = db.scalar(select(ResonanceRun).filter_by(id=identity, owner=user.id, mode="live"))
    if not run or bool(run.active_key) == (cmd.action == "restart"):
        raise HTTPException(404, "找不到对应状态的实盘记录")
    require_published(run.strategy)
    if cmd.strategy:
        require_published(cmd.strategy)
    if run.version != cmd.version:
        raise HTTPException(409, "运行已更新，请重新核对后再提交")
    if run.strategy in dividend_rules.RETIRED:
        raise HTTPException(422, "该版本已停止运行，仅保留历史记录")
    family = STRATEGIES.get(run.strategy)
    if family is None:
        raise HTTPException(422, "未知运行策略")
    if cmd.action == "switch":
        if (
            family is not Family.DIVIDEND
            or not cmd.strategy
            or STRATEGIES.get(cmd.strategy) is not Family.DIVIDEND
            or cmd.strategy == run.strategy
            or not run.account_id
        ):
            raise HTTPException(422, "请选择不同的冻结红利基准")
        if requires_credit(cmd.strategy) and run.state.get("fee_account", "credit") != "credit":
            raise HTTPException(422, CREDIT_REQUIRED)
        if not run.state.get("paused"):
            raise HTTPException(409, "请先暂停原运行并核对券商委托")
        now = now_china()
        try:
            ledger = book(db, user.id, run.account_id, dividend=True)
            if ledger.get("pending_report"):
                raise FeedError("请先完成待确认的券商回填")
            from app.services.strategy_runtime import tracking

            target = tracking.switch_target(cmd.strategy, run.state["phase"], now.date())
            if any(
                p["symbol"] != dividend_rules.BOND and p["symbol"] not in target["sectors"]
                for p in ledger["positions"]
            ):
                raise FeedError("新基准缺少持仓行业信息，保留原运行")
        except FeedError as exc:
            raise HTTPException(409, str(exc)) from exc
        due = run.state.get("due")
        if (
            due
            and run.state["signals"]
            and due + "T09:15" <= now.isoformat()[:16]
            and due not in ledger.get("report_days", [])
        ):
            raise HTTPException(409, "切换前请先确认原计划的成交或未成交记录")
        summary_fields = dict(account_id=run.account_id, rules=LiveRules().model_dump(), changes={})
        run.state = {
            **run.state,
            "archived_trades": ledger["trades_by_day"],
            "switched_to": cmd.strategy,
            "interventions": [
                *run.state.get("interventions", []),
                dict(
                    action="switch",
                    actor=user.id,
                    reason=cmd.reason,
                    at=now.isoformat(),
                    version=run.version,
                    original=run.state["signals"],
                    due=due,
                    before=dict(**summary_fields, strategy=run.strategy, paused=True),
                    after=dict(**summary_fields, strategy=cmd.strategy, paused=False),
                ),
            ],
        }
        run.active_key = None
        run.stopped_at = now
        try:
            db.flush()
            return _start(
                Start(
                    mode="live",
                    strategy=cmd.strategy,
                    phase=run.state["phase"],
                    fee_account=run.state.get("fee_account", "credit"),
                    account_id=run.account_id,
                ),
                db,
                user,
                background,
                switching=True,
            )
        except StaleDataError as exc:
            db.rollback()
            raise HTTPException(409, "原运行已更新，请重新核对") from exc
        except HTTPException:
            db.rollback()
            raise
    if family is not Family.RESONANCE and cmd.action not in {
        "skip",
        "restore",
        "adjust",
        "pause",
        "resume",
        "rebuild",
    }:
        if family.is_ddr:
            raise HTTPException(422, "竞价版仅允许缩减、跳过、恢复及按实际账本重算")
        raise HTTPException(422, "红利股债配置固定账户和周位，变更请归档后重新启动")
    state = dict(run.state)
    paused = bool(state.get("paused"))
    before = dict(
        fee_account=state.get("fee_account", "credit"),
        financing_pct=state.get("financing_pct", 0),
        strategy=run.strategy,
        account_id=run.account_id,
        rules=state.get("rules", LiveRules().model_dump()),
        paused=paused,
        changes=state.get("changes", {}),
    )
    event = dict(
        at=now_china().isoformat(),
        actor=user.id,
        version=run.version,
        reason=cmd.reason,
        action=cmd.action,
        due=state.get("due"),
        symbol=cmd.symbol,
        before=before,
        original=state["signals"],
    )
    refresh = False
    if cmd.action in ("pause", "resume"):
        if paused == (cmd.action == "pause"):
            raise HTTPException(409, "运行状态已变化")
        state["paused"] = not paused
        refresh = paused
        if refresh:
            state["error"] = "恢复中，请等待盘后核对"
    elif cmd.action in ("configure", "rebuild", "restart"):
        if cmd.action in ("configure", "restart"):
            if (
                not cmd.rules
                or not cmd.strategy
                or STRATEGIES.get(cmd.strategy) is not Family.RESONANCE
                or not cmd.account_id
            ):
                raise HTTPException(422, "请选择有效的基准和账户")
            if cmd.account_id != run.account_id or cmd.action == "restart":
                try:
                    actual = book(db, user.id, cmd.account_id)
                except FeedError as ex:
                    raise HTTPException(422, str(ex)) from ex
                if cmd.action == "restart":
                    # 旧记录留档，新实例从当前真实账本接续，不带入过期计划。
                    event["previous_id"] = run.id
                    state = initial(
                        actual["balance"]
                        - actual["debt"]
                        + sum(p["qty"] * p["close"] for p in actual["positions"])
                    )
                    state.update(
                        opening_flow=actual.get("net_flow", 0), start_on=str(now_china().date())
                    )
                    run = ResonanceRun(owner=user.id, mode="live")
                    db.add(run)
                    paused = False
                else:
                    # 换账前后的权益不属于同一资金序列。
                    state.pop("opening_flow", None)
                run.account_id = cmd.account_id
                state.update(positions=[], cash=actual["cash"], equity=0)
            run.strategy = cmd.strategy
            run.active_key = f"{user.id}:live:{run.strategy}"
            state["rules"] = cmd.rules.model_dump()
        state.update(
            rebuild=True,
            signals=[],
            changes={},
            review_changes=False,
            error="等待按当前账本重新计算",
        )
        refresh = not paused
    else:
        current = snapshot(db, user, run)
        if (
            paused
            or current.get("error")
            or current.get("expired")
            or state.get("rebuild")
            or not state["days"]
        ):
            raise HTTPException(409, "计划已过期、暂停或等待核对，无法修改")
        changes = dict(state.get("changes", {}))
        if cmd.action == "restore":
            if cmd.symbol not in changes or cmd.due != state.get("due"):
                raise HTTPException(409, "该计划没有可撤销的调整")
            changes.pop(cmd.symbol)
        else:
            try:
                changes[cmd.symbol] = adjust(state, cmd)
            except ValueError as ex:
                raise HTTPException(422, str(ex)) from ex
        state["changes"] = changes
        active_orders = effective(state)
        if family is Family.DIVIDEND:
            try:
                dividend_budget(state, active_orders)
            except (ValueError, FeedError) as exc:
                raise HTTPException(422, str(exc)) from exc
        # 保留当次实际执行计划，跨日补录不再退回调整前的数量。
        state["days"] = [*state["days"][:-1], {**state["days"][-1], "execution": active_orders}]
    event["after"] = dict(
        fee_account=state.get("fee_account", "credit"),
        financing_pct=state.get("financing_pct", 0),
        strategy=run.strategy,
        account_id=run.account_id,
        rules=state.get("rules", before["rules"]),
        paused=bool(state.get("paused")),
        changes=state.get("changes", {}),
    )
    run.state = {**state, "interventions": [*state.get("interventions", []), event]}
    try:
        db.commit()
    except (IntegrityError, StaleDataError) as ex:
        db.rollback()
        raise HTTPException(409, "策略或账户已被占用，或记录已更新，请刷新后重试") from ex
    if refresh:
        background.add_task(advance, run.id)
    return summary(run)


@router.post("/refresh-active", summary="依次核对本人当前模式下未暂停的活动策略")
def refresh_active(
    mode: Literal["live"], db: DbSession, user: CurrentUser, background: BackgroundTasks
) -> list[str]:
    edit(user)
    active = db.scalars(
        select(ResonanceRun)
        .filter_by(owner=user.id, mode=mode)
        .where(ResonanceRun.active_key.is_not(None), ResonanceRun.strategy.in_(published_codes()))
        .order_by(ResonanceRun.strategy)
    )
    ids = [r.id for r in active if not r.state.get("paused")]
    for identity in ids:
        background.add_task(advance, identity)
    return ids


@router.post("/{identity}/{action}", summary="刷新或归档本人运行")
def action(
    identity: str,
    action: Literal["refresh", "stop"],
    db: DbSession,
    user: CurrentUser,
    background: BackgroundTasks,
    version: int | None = None,
    from_day: date | None = None,
) -> Row:
    edit(user)
    r = db.scalar(select(ResonanceRun).filter_by(id=identity, owner=user.id, mode="live"))
    if not r or not r.active_key:
        raise HTTPException(404, "未找到活动运行")
    if action == "refresh" and not published(r.strategy):
        raise HTTPException(410, "该策略已下架，不能刷新或重算")
    if action == "refresh" and r.state.get("paused"):
        raise HTTPException(409, "已暂停，请先恢复跟踪")
    if from_day is not None:
        if action != "refresh" or version != r.version:
            raise HTTPException(409, "运行已更新，请刷新后再重算")
        if not any(
            d["day"] == str(from_day)
            and d.get("account_id", r.account_id) == r.account_id
            and d.get("strategy", r.strategy) == r.strategy
            for d in r.state["days"]
        ):
            raise HTTPException(422, "请选择当前策略与账户的收盘日")
        background.add_task(advance, r.id, from_day)
        return summary(r)
    if action == "stop":
        if r.mode == "live" and version != r.version:
            raise HTTPException(409, "归档前请刷新并核对当前实盘状态")
        # 归档只保留当时已确认的成交，不再读取后续流水或开放记账入口。
        if r.account_id:
            try:
                family = account_family(r.strategy)
                ledger = book(
                    db,
                    user.id,
                    r.account_id,
                    dividend=family is Family.DIVIDEND,
                    ddr=family.is_ddr,
                )
                r.state = {**r.state, "archived_trades": ledger["trades_by_day"]}
            except FeedError as exc:
                r.state = {**r.state, "archive_error": str(exc)}
        r.active_key = None
        r.stopped_at = now_china()
        try:
            db.commit()
        except StaleDataError as error:
            db.rollback()
            raise HTTPException(409, "运行刚刚更新，请刷新后再操作") from error
    else:
        background.add_task(advance, r.id)
    return summary(r)
