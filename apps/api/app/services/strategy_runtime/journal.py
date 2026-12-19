"""为实盘重算提供按发生日截断的已确认账本。只读，不写入成交或持仓。"""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.external_fact_ledger import (
    apply_confirmed_shares,
    plan_bookkeeping,
    sellable_on,
)
from app.application.external_facts import confirmed_batches
from app.application.financing_revision import principal, project_check
from app.application.manual_fact_source import activity_cash_delta
from app.core.time import ensure_china_timezone
from app.domain import dividend_manual as dividend_rules
from app.domain.external_facts import FactRow, LedgerImage
from app.domain.strategy_kernel import FeedError, Row
from app.models.external_fact import ExternalFactImport, ExternalLedgerPosting
from app.models.market import Instrument
from app.services.position_lots import PositionLotError


def affected_day(db: Session, account: str, previous: str | None) -> date | None:
    """包括冲销批次和被替换的原成交日期，不能只看最新一次对账日。"""
    query = (
        select(ExternalLedgerPosting.id, ExternalFactImport.rows)
        .join(ExternalFactImport, ExternalFactImport.id == ExternalLedgerPosting.import_id)
        .where(ExternalFactImport.account_id == account)
        .order_by(ExternalLedgerPosting.recorded_at.desc(), ExternalLedgerPosting.id.desc())
    )
    dates = []
    for posting, rows in db.execute(query):
        if posting == previous:
            break
        for row in rows:
            dates.append(date.fromisoformat(row["record_date"]))
            ref = row["normalized_data"].get("replaces_trade")
            if ref:
                identity, number = ref.split(":")
                original = db.get(ExternalFactImport, identity)
                if not original or original.account_id != account:
                    raise FeedError("找不到更正前的本账户成交，请核对流水")
                dates.extend(
                    date.fromisoformat(str(r["record_date"]))
                    for r in original.rows
                    if str(r["row_number"]) == number
                )
    return min(dates, default=None)


def daily_books(db: Session, account: str, actual: Row, dates: list[date]) -> dict[date, Row]:
    """按日复用记账引擎。补录时填写的余额及可卖数量属于对账时点。"""
    if not dates:
        return {}
    batches = list(db.execute(confirmed_batches(account).add_columns(ExternalLedgerPosting)))
    if not batches:
        return {day: actual for day in dates}
    batches.reverse()
    image = LedgerImage.model_validate(batches[0][1].before)
    replaced = {
        row["normalized_data"].get("replaces_trade") for batch, _ in batches for row in batch.rows
    }
    events: dict[date, list[FactRow]] = defaultdict(list)
    origins = {}
    checks: dict[date, list[Row]] = defaultdict(list)
    snapshots = {}
    # 补录融资成交的本金在成交日生效，对账日已经包含该本金，届时抵掉临时调整。
    adjustments: dict[date, Decimal] = defaultdict(Decimal)
    revisions = []
    revision_cash: dict[date, Decimal] = defaultdict(Decimal)
    reported: set[date] = set()
    for batch, posting in batches:
        if not batch.period_end:
            raise FeedError("已确认流水缺少账本日期")
        snapshots[batch.period_end] = posting
        for raw in batch.rows:
            row = FactRow.model_validate(raw)
            data = row.normalized_data
            if row.record_type == "trade" and row.record_date < batch.period_end:
                reported.add(row.record_date)
                # 原补录借还仍计入原对账日。更正另按差额回溯，不重复计入新本金。
                if not data.get("replaces_trade") and not data.get("projected_loan"):
                    adjustments[row.record_date] += principal(data)
                    adjustments[batch.period_end] -= principal(data)
            if f"{batch.id}:{raw['row_number']}" in replaced:
                continue
            if row.record_type == "broker_check":
                checks[batch.period_end].append(data)
                change = data.get("loan_revision")
                if isinstance(change, dict):
                    revisions.append((batch.period_end, change))
                    for field, key, sign in (("start", "old", -1), ("end", "new", 1)):
                        when = date.fromisoformat(change[field])
                        delta = sign * Decimal(change[key])
                        reported.add(when)
                        revision_cash[when] += delta
                        revision_cash[batch.period_end] -= delta
            elif row.record_type in ("trade", "cash_flow", "corporate_action"):
                events[row.record_date].append(row)
                origins[id(row)] = batch.id
    known: list[Row] = []
    base_check = None
    before_first_check = Decimal(0)
    result = {}
    frozen = image.cash_balance - image.available_cash
    debt = credit = net = bond = outstanding = Decimal(0)
    limit = None
    broker = None
    names: dict[str, str] = {}
    last = None
    after = image
    automatic: set[str] = set()
    requested = set(dates)
    for day in sorted(
        requested | events.keys() | snapshots.keys() | revision_cash.keys() | adjustments.keys()
    ):
        if day > dates[-1]:
            break
        rows = events.get(day, [])
        trades = [r for r in rows if r.record_type == "trade"]
        outstanding += adjustments[day]
        cash = (
            image.cash_balance + activity_cash_delta(rows) + adjustments[day] + revision_cash[day]
        )
        locked = {p.instrument_id: p.quantity - p.available_quantity for p in image.positions}
        for row in rows:
            data = row.normalized_data
            if row.record_type == "cash_flow":
                net += Decimal(str(data["amount"]))
            if data.get("symbol") in (dividend_rules.BOND, "511010", "511010.SS"):
                if data.get("side") == "buy" or row.record_type == "corporate_action":
                    bond += activity_cash_delta([row])
            if row.record_type == "trade":
                # 当日实际可卖数由对应的日终快照恢复，补录的当前值不可回填至过去。
                data["available_quantity"] = "0"
                if data.get("auto_sellable"):
                    automatic.add(str(data["symbol"]))
                else:
                    automatic.discard(str(data["symbol"]))

        if day in snapshots:
            last = snapshots[day]
            after = LedgerImage.model_validate(last.after)
            frozen = after.cash_balance - after.available_cash
        if trades and broker and day not in reported:
            broker = {**broker, "current": False}
            credit = Decimal(0)
        for check in checks[day]:
            base_check = check
            known.extend(check.get("contracts") or [])
            automatic.difference_update(check.get("sellable", {}))
            debt = Decimal(str(check["debt"]))
            credit = Decimal(str(check["credit"]))
            cash += (
                Decimal(str(check.get("borrowed", 0)))
                - Decimal(str(check.get("repaid", 0)))
                - Decimal(str(check.get("loan_revision", {}).get("old", 0)))
                - Decimal(str(check.get("interest_paid", 0)))
                + Decimal(str(check.get("cash_adjustment", 0)))
            )
            if check.get("financing_limit") is not None:
                limit = float(check["financing_limit"])
            broker = dict(
                current=True,
                date=str(day),
                contracts=check.get("contracts"),
                unpaid_interest=float(check.get("unpaid_interest", 0)),
            )
        try:
            apply_confirmed_shares(db, image, rows)
            image = plan_bookkeeping(
                image,
                identity="signal-review",
                cash_balance=cash,
                available_cash=max(Decimal(0), cash - frozen),
                trades=trades,
                origins=origins,
            ).after
        except PositionLotError as ex:
            raise FeedError(f"{day} 持仓无法复核，{ex}") from ex
        available = sellable_on(image, day)
        for pos in image.positions:
            if pos.symbol in automatic:
                pos.available_quantity = available[pos.instrument_id]
                continue
            # 补录改变持仓时沿用已知冻结数量，实际日终快照优先。
            pos.available_quantity = max(
                Decimal(0), pos.quantity - locked.get(pos.instrument_id, Decimal(0))
            )
            if day in snapshots:
                saved = next(
                    (p for p in after.positions if p.instrument_id == pos.instrument_id), None
                )
                if saved:
                    pos.available_quantity = max(
                        Decimal(0), pos.quantity - (saved.quantity - saved.available_quantity)
                    )
        try:
            revised = project_check(base_check, day, revisions, known) if base_check else None
        except PositionLotError as ex:
            raise FeedError(str(ex)) from ex
        if revised is not base_check and revised and broker:
            debt = Decimal(str(revised["debt"]))
            credit = Decimal(str(revised["credit"]))
            broker = {
                **broker,
                "contracts": revised.get("contracts"),
                "unpaid_interest": float(revised["unpaid_interest"]),
            }
        if base_check is None:
            # 成交日可能改到首份融资对账之前。仅恢复实际借还本金，授信仍待核验。
            before_first_check += revision_cash[day]
            debt = before_first_check
        if debt + outstanding < 0:
            raise FeedError(f"{day} 补录后还款超过已确认负债，请核对融资流水")
        if cash < 0:
            raise FeedError(f"{day} 补录后现金不足，请核对出入金与融资流水")
        if day not in requested:
            continue
        positions = []
        for p in image.positions:
            if p.instrument_id not in names:
                instrument = db.get(Instrument, p.instrument_id)
                names[p.instrument_id] = instrument.name if instrument else p.symbol
            symbol = p.symbol.upper().replace(".SS", ".SH")
            if symbol.isdigit():
                symbol += ".SH" if symbol.startswith(("5", "6")) else ".SZ"
            bought = min(
                ensure_china_timezone(lot.opened_at).date()
                for lot in image.lots
                if lot.instrument_id == p.instrument_id
            )
            positions.append(
                dict(
                    symbol=symbol,
                    ledger_symbol=p.symbol,
                    market=p.market,
                    name=names[p.instrument_id],
                    industry=p.industry or "未分类",
                    qty=int(p.quantity),
                    available=int(p.available_quantity),
                    **({"next_available": int(p.quantity)} if p.symbol in automatic else {}),
                    cost=float(p.average_cost),
                    bought=str(bought),
                    close=float(p.last_price),
                )
            )
        # 早期借还变化无法证明旧授信或合约仍有效，不把后来的合约状态提前用于出单。
        verified = broker
        room = float(credit)
        if outstanding or (base_check is None and before_first_check):
            verified = {**(broker or {}), "current": False, "contracts": None}
            room = 0
        result[day] = dict(
            cash=float(image.available_cash),
            balance=float(cash),
            positions=positions,
            debt=float(debt + outstanding),
            credit=min(room, max(0, round(limit - float(debt + outstanding), 4)))
            if limit is not None
            else room,
            broker=verified,
            financing_limit=limit,
            net_flow=float(net),
            bond_posted=float(bond),
            as_of=str(day),
            posting=last.id if last else None,
            batch=last.import_id if last else None,
            trades_by_day={d: ts for d, ts in actual["trades_by_day"].items() if d <= str(day)},
            report_days=[d for d in actual["report_days"] if d <= str(day)],
        )
    if max(snapshots) <= dates[-1]:
        # 与券商最终确认的账本独立核对，避免末日直接使用实账掩盖中途漏算或重复计算。
        expected = {p.instrument_id: (p.quantity, p.average_cost) for p in after.positions}
        rebuilt = {p.instrument_id: (p.quantity, p.average_cost) for p in image.positions}
        if image.cash_balance != after.cash_balance or expected != rebuilt:
            raise FeedError("逐日重算的期末现金、持仓或成本与已确认账本不符，请核对流水")
    return result
