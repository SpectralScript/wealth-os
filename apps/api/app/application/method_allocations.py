"""按已确认批次分解真实账户，保留未分配项与历史快照。"""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only

from app.application.external_fact_ledger import read_ledger
from app.application.portfolio_opening import OpeningConflict, OpeningLedger, OpeningNotFound
from app.core.time import ensure_china_timezone, now_china
from app.domain.execution_identity import content_hash
from app.domain.external_facts import FactRow
from app.domain.portfolio_opening import MONEY_STEP, Amount, Memo, OpeningFields
from app.models import Instrument, PositionLot
from app.models.external_fact import ExternalFactImport, ExternalLedgerPosting
from app.models.portfolio_opening import MethodAllocation
from app.services.auth import write_audit
from app.services.position_lots import PositionLotError

Method = Literal["manual", "quant", "unassigned"]


class AllocationCommand(OpeningFields):
    version: int
    basis: str
    manual: Amount
    quant: Amount
    assignments: dict[str, Method]
    reason: Memo


class AllocationItem(OpeningFields):
    id: str
    symbol: str
    date: str
    kind: Literal["lot", "dividend", "interest", "adjustment"]
    quantity: Decimal = Decimal(0)
    cost: Decimal = Decimal(0)
    realized: Decimal = Decimal(0)
    method: Method = "unassigned"


class AllocationTotal(OpeningFields):
    method: Method
    cash: Decimal
    cost: Decimal = Decimal(0)
    realized: Decimal = Decimal(0)


class AllocationView(OpeningFields):
    version: int
    basis: str
    currency: str
    balance: Decimal
    available: Decimal
    changed: bool
    recorded_at: datetime | None
    reason: str
    items: list[AllocationItem]
    totals: list[AllocationTotal]


def allocate_sales(
    items: dict[str, AllocationItem],
    posting: ExternalLedgerPosting,
    rows: list[FactRow],
    groups: dict[int, list[dict[str, object]]],
) -> None:
    for row in rows:
        data = row.normalized_data
        if row.record_type == "trade" and data["side"] == "sell":
            parts = groups.get(row.row_number, [])
            units = Decimal(str(data["quantity"]))
            if units <= 0 or sum(Decimal(str(p["quantity"])) for p in parts) != units:
                raise OpeningConflict("卖出数量与已确认的成本批次不一致。")
            net = Decimal(str(data["net_cash_effect"]))
            left = net
            for index, part in enumerate(parts):
                identity = str(part["lot_id"])
                if identity not in items or part["source_row_hash"] != row.source_row_hash:
                    raise OpeningConflict("卖出记录缺少对应的成本批次或成交凭据。")
                # 按数量分摊扣费后净额，最后一笔承接舍入尾差。
                share = (
                    left
                    if index == len(parts) - 1
                    else (net * Decimal(str(part["quantity"])) / units).quantize(MONEY_STEP)
                )
                left -= share
                items[identity].realized += share - Decimal(str(part["cost_basis"]))
        elif row.record_type in {"corporate_action", "broker_check"}:
            interest = row.record_type == "broker_check"
            if interest and data.get("cash_adjustment"):
                adjustment_id = f"{posting.id}:{row.row_number}:cash"
                items[adjustment_id] = AllocationItem(
                    id=adjustment_id,
                    symbol="账户",
                    date=str(row.record_date),
                    kind="adjustment",
                    realized=Decimal(str(data["cash_adjustment"])),
                )
            amount = (
                -Decimal(str(data.get("interest_paid", 0)))
                if interest
                else Decimal(str(data["actual_net_cash"]))
            )
            if amount:
                identity = f"{posting.id}:{row.row_number}"
                items[identity] = AllocationItem(
                    id=identity,
                    symbol=str(data.get("symbol") or "账户"),
                    date=str(row.record_date),
                    kind="interest" if interest else "dividend",
                    realized=amount,
                )


def allocation(
    opening: OpeningLedger,
    portfolio: str,
    account: str,
    command: AllocationCommand | None = None,
    key: str = "",
    version: int | None = None,
) -> AllocationView:
    db = opening.db
    if command:
        opening.require_editor()
    ledger = opening.require_account(portfolio, account, lock=True)
    query = select(MethodAllocation).where(MethodAllocation.account_id == account)
    if version is not None:
        saved = db.scalar(query.where(MethodAllocation.version == version))
        if not saved:
            raise OpeningNotFound("未找到该归属版本。")
        return AllocationView.model_validate(saved.snapshot)
    if command:
        replay = db.scalar(query.where(MethodAllocation.request_key == key))
        if replay:
            if AllocationCommand.model_validate(replay.command) != command:
                raise OpeningConflict("该请求编号已用于其他归属记录。")
            return AllocationView.model_validate(replay.snapshot)
    previous = db.scalar(query.order_by(MethodAllocation.version.desc()).limit(1))
    prior = AllocationCommand.model_validate(previous.command) if previous else None
    current = previous.version if previous else 0
    try:
        image = read_ledger(db, ledger)
    except PositionLotError as exc:
        raise OpeningConflict(str(exc)) from exc
    histories = db.execute(
        select(ExternalFactImport, ExternalLedgerPosting)
        .join(ExternalLedgerPosting, ExternalLedgerPosting.import_id == ExternalFactImport.id)
        .where(
            ExternalFactImport.account_id == account,
            ExternalFactImport.status == "confirmed",
            ExternalLedgerPosting.action == "confirm",
        )
        .options(
            load_only(ExternalFactImport.id, ExternalFactImport.rows),
            load_only(ExternalLedgerPosting.id, ExternalLedgerPosting.allocations),
        )
        .order_by(ExternalLedgerPosting.recorded_at, ExternalFactImport.id)
    ).all()
    lots = db.execute(
        select(PositionLot, Instrument.symbol)
        .join(Instrument, PositionLot.instrument_id == Instrument.id)
        .where(PositionLot.account_id == account, PositionLot.status.in_(["open", "closed"]))
    ).all()
    items = {
        lot.id: AllocationItem(
            id=lot.id,
            symbol=symbol,
            date=str(ensure_china_timezone(lot.opened_at).date()),
            kind="lot",
            quantity=lot.remaining_quantity,
            cost=lot.remaining_cost_basis,
        )
        for lot, symbol in lots
    }
    counts: dict[str, Decimal] = defaultdict(Decimal)
    for lot, _ in lots:
        if lot.status == "open":
            counts[lot.instrument_id] += lot.remaining_quantity
    if dict(counts) != {p.instrument_id: p.quantity for p in image.positions}:
        raise OpeningConflict("持仓与成本批次数量不一致，请先核对账本。")
    replaced = {r["normalized_data"].get("replaces_trade") for b, _ in histories for r in b.rows}
    sales: defaultdict[str, dict[int, list[dict[str, object]]]] = defaultdict(dict)
    for batch, posting in histories:
        revisions = defaultdict(list)
        for part in posting.allocations:
            if part["side"] == "sell":
                revisions[(part.get("applies_to", batch.id), int(part["row_number"]))].append(part)
        for (identity, number), parts in revisions.items():
            sales[identity][number] = parts
    for batch, posting in histories:
        rows = [
            FactRow.model_validate(r)
            for r in batch.rows
            if f"{batch.id}:{r['row_number']}" not in replaced
        ]
        allocate_sales(items, posting, rows, sales[batch.id])
    basis = content_hash([account, image.model_dump(mode="json"), [p.id for _, p in histories]])
    changed = bool(prior and prior.basis != basis)
    if command and (
        command.version != current
        or command.basis != basis
        or set(command.assignments) != set(items)
    ):
        raise OpeningConflict("账本或归属版本已变化，请重新读取后核对。")
    selected = command or prior
    cash = selected if command or not changed else None
    manual = cash.manual if cash else Decimal(0)
    quant = cash.quant if cash else Decimal(0)
    if manual + quant > image.available_cash:
        raise OpeningConflict("分配金额合计超过当前可用现金。")
    totals = {
        row.method: row
        for row in [
            AllocationTotal(method="manual", cash=manual),
            AllocationTotal(method="quant", cash=quant),
            AllocationTotal(method="unassigned", cash=image.available_cash - manual - quant),
        ]
    }
    for item in items.values():
        if selected:
            item.method = selected.assignments.get(item.id, "unassigned")
        totals[item.method].cost += item.cost
        totals[item.method].realized += item.realized
    now = now_china()
    view = AllocationView(
        version=current + int(command is not None),
        basis=basis,
        currency=ledger.currency,
        balance=image.cash_balance,
        available=image.available_cash,
        changed=changed and not command,
        recorded_at=now
        if command
        else ensure_china_timezone(previous.recorded_at)
        if previous
        else None,
        reason=selected.reason if selected else "",
        items=sorted(items.values(), key=lambda r: (r.date, r.symbol, r.id)),
        totals=list(totals.values()),
    )
    if command:
        record = MethodAllocation(
            id=str(uuid4()),
            account_id=account,
            version=view.version,
            request_key=key,
            recorded_by=opening.owner,
            recorded_at=now,
            command=command.model_dump(mode="json"),
            snapshot=view.model_dump(mode="json"),
        )
        db.add(record)
        write_audit(
            db,
            "allocation.confirmed",
            "MethodAllocation",
            "确认投资方法归属。",
            opening.owner,
            record.id,
            {"account": account, "version": view.version},
        )
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise OpeningConflict("已有并行归属记录，请刷新核对。") from exc
    return view
