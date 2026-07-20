from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.time import now_china
from app.models import (
    Account,
    BrokerAccountBinding,
    BrokerConnection,
    BrokerSafetySwitch,
    Order,
    Portfolio,
    Position,
    ReconciliationIssue,
    ReconciliationRun,
    Trade,
)
from app.schemas.broker import (
    BrokerExecutionSnapshot,
    BrokerOrderSnapshot,
    BrokerPositionSnapshot,
    ReconciliationCreate,
    ReconciliationIssueResolve,
)
from app.services.auth import write_audit

ACTIVE_ORDER_STATUSES = {"submitted", "partially_filled", "cancel_pending"}
BLOCKING_SEVERITIES = {"critical", "major"}


class ReconciliationError(ValueError):
    """券商快照无法与当前用户账本安全对账。"""


def run_broker_reconciliation(
    db: Session,
    *,
    user_id: str,
    payload: ReconciliationCreate,
    binding_id: str | None = None,
) -> ReconciliationRun:
    portfolio = db.scalar(
        select(Portfolio).where(
            Portfolio.id == payload.portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    account = db.get(Account, payload.account_id)
    if portfolio is None or account is None or account.portfolio_id != portfolio.id:
        raise ReconciliationError("未找到可对账的组合账户。")
    if payload.currency != account.currency:
        raise ReconciliationError("券商快照币种与账户币种不一致。")

    started_at = now_china()
    positions = list(
        db.scalars(
            select(Position)
            .where(Position.account_id == account.id)
            .order_by(Position.instrument_id.asc(), Position.symbol.asc())
        )
    )
    orders = list(
        db.scalars(
            select(Order)
            .where(
                Order.account_id == account.id,
                Order.broker_type == payload.broker_type,
                Order.environment == payload.environment,
            )
            .order_by(Order.created_at.asc(), Order.id.asc())
        )
    )
    trades: list[Trade] = []
    if payload.execution_window_start is not None:
        trades = list(
            db.scalars(
                select(Trade)
                .options(selectinload(Trade.order))
                .join(Order, Order.id == Trade.order_id)
                .where(
                    Trade.account_id == account.id,
                    Trade.broker_type == payload.broker_type,
                    Trade.traded_at >= payload.execution_window_start,
                    Trade.traded_at <= payload.as_of,
                    Order.environment == payload.environment,
                )
                .order_by(Trade.traded_at.asc(), Trade.id.asc())
            )
        )
    expected_snapshot = {
        "cash_balance": str(account.cash_balance),
        "available_cash": str(account.available_cash),
        "currency": account.currency,
        "positions": [_expected_position(position) for position in positions],
        "orders": [_expected_order(order) for order in orders],
        "execution_window_start": (
            payload.execution_window_start.isoformat()
            if payload.execution_window_start is not None
            else None
        ),
        "executions": [_expected_execution(trade) for trade in trades],
        "coverage": payload.coverage.model_dump(),
    }
    broker_snapshot = {
        "cash_balance": str(payload.cash_balance),
        "available_cash": str(payload.available_cash),
        "currency": payload.currency,
        "positions": [
            {
                "instrument_id": position.instrument_id,
                "market": position.market,
                "symbol": position.symbol,
                "quantity": str(position.quantity),
                "available_quantity": str(position.available_quantity),
            }
            for position in payload.positions
        ],
        "orders": [
            {
                "broker_order_id": order.broker_order_id,
                "status": order.status,
                "filled_quantity": str(order.filled_quantity),
                "remaining_quantity": str(order.remaining_quantity),
            }
            for order in payload.orders
        ],
        "execution_window_start": (
            payload.execution_window_start.isoformat()
            if payload.execution_window_start is not None
            else None
        ),
        "executions": [_actual_execution(execution) for execution in payload.executions],
        "coverage": payload.coverage.model_dump(),
        "raw_payload": payload.raw_payload,
    }
    run = ReconciliationRun(
        user_id=user_id,
        portfolio_id=portfolio.id,
        account_id=account.id,
        binding_id=binding_id,
        broker_type=payload.broker_type,
        environment=payload.environment,
        as_of=payload.as_of,
        status="running",
        expected_snapshot=expected_snapshot,
        broker_snapshot=broker_snapshot,
        summary={},
        started_at=started_at,
    )
    db.add(run)
    db.flush()

    issues: list[ReconciliationIssue] = []
    if payload.coverage.cash:
        _compare_decimal(
            issues,
            run=run,
            issue_type="cash_balance_mismatch",
            severity="critical",
            message="内部现金余额与券商快照不一致。",
            expected=account.cash_balance,
            actual=payload.cash_balance,
        )
        _compare_decimal(
            issues,
            run=run,
            issue_type="available_cash_mismatch",
            severity="major",
            message="内部可用现金与券商快照不一致。",
            expected=account.available_cash,
            actual=payload.available_cash,
        )
    if payload.coverage.positions:
        _compare_positions(issues, run=run, expected=positions, payload=payload)
    if payload.coverage.orders:
        _compare_orders(issues, run=run, expected=orders, payload=payload)
    if payload.coverage.executions and payload.execution_window_start is not None:
        _compare_executions(
            issues,
            run=run,
            expected=trades,
            payload=payload,
        )
    for domain in payload.coverage.uncovered_domains:
        issues.append(
            _issue(
                run,
                issue_type="snapshot_domain_not_covered",
                severity="info",
                message=f"本次券商快照未声明 {domain} 领域完整覆盖。",
                expected={"domain": domain, "complete": True},
                actual={"domain": domain, "complete": False},
            )
        )
    db.add_all(issues)

    blocking_count = sum(issue.blocks_submission for issue in issues)
    run.status = "failed" if blocking_count else "passed"
    run.summary = {
        "issue_count": len(issues),
        "blocking_issue_count": blocking_count,
        "critical_count": sum(issue.severity == "critical" for issue in issues),
        "major_count": sum(issue.severity == "major" for issue in issues),
        "submission_blocked": bool(blocking_count),
        "coverage_complete": payload.coverage.complete,
        "uncovered_domains": payload.coverage.uncovered_domains,
    }
    run.completed_at = now_china()
    _sync_reconciliation_switch(
        db,
        portfolio=portfolio,
        broker_type=payload.broker_type,
        environment=payload.environment,
        blocking_count=blocking_count,
        run_id=run.id,
        binding_id=binding_id,
    )
    write_audit(
        db,
        action="broker.reconciliation_completed",
        entity_type="reconciliation_run",
        entity_id=run.id,
        user_id=user_id,
        message=("券商对账发现差异，已阻断后续提交。" if blocking_count else "券商对账通过。"),
        details={
            "portfolio_id": portfolio.id,
            "account_id": account.id,
            "broker_type": payload.broker_type,
            "environment": payload.environment,
            **run.summary,
        },
    )
    db.flush()
    return get_reconciliation_run(db, user_id=user_id, run_id=run.id)


def list_reconciliation_runs(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[ReconciliationRun]:
    statement = (
        select(ReconciliationRun)
        .options(selectinload(ReconciliationRun.issues))
        .where(ReconciliationRun.user_id == user_id)
    )
    if portfolio_id is not None:
        statement = statement.where(ReconciliationRun.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            statement.order_by(
                ReconciliationRun.as_of.desc(),
                ReconciliationRun.created_at.desc(),
            ).limit(limit)
        )
    )


def resolve_reconciliation_issue(
    db: Session,
    *,
    user_id: str,
    issue_id: str,
    payload: ReconciliationIssueResolve,
) -> ReconciliationIssue:
    issue = db.scalar(
        select(ReconciliationIssue).where(
            ReconciliationIssue.id == issue_id,
            ReconciliationIssue.user_id == user_id,
        )
    )
    if issue is None:
        raise ReconciliationError("未找到券商对账差异。")
    if issue.status != "open":
        raise ReconciliationError("该券商对账差异已经完成处置。")
    issue.status = payload.status
    issue.resolution_note = payload.resolution_note.strip()
    issue.resolved_at = now_china()
    write_audit(
        db,
        action="broker.reconciliation_issue_resolved",
        entity_type="reconciliation_issue",
        entity_id=issue.id,
        user_id=user_id,
        message="券商对账差异处置说明已保存；安全开关仍需完整对账通过后解除。",
        details={
            "run_id": issue.run_id,
            "portfolio_id": issue.portfolio_id,
            "account_id": issue.account_id,
            "issue_type": issue.issue_type,
            "status": issue.status,
            "resolution_note": issue.resolution_note,
            "safety_switch_unchanged": True,
        },
    )
    db.flush()
    db.refresh(issue)
    return issue


def get_reconciliation_run(
    db: Session,
    *,
    user_id: str,
    run_id: str,
) -> ReconciliationRun:
    run = db.scalar(
        select(ReconciliationRun)
        .options(selectinload(ReconciliationRun.issues))
        .where(
            ReconciliationRun.id == run_id,
            ReconciliationRun.user_id == user_id,
        )
    )
    if run is None:
        raise ReconciliationError("未找到券商对账记录。")
    return run


def run_broker_snapshot_gap(
    db: Session,
    *,
    binding: BrokerAccountBinding,
    checked_at: datetime,
    issue_type: str,
    message: str,
) -> ReconciliationRun:
    timestamp = checked_at
    account = binding.account
    run = ReconciliationRun(
        user_id=binding.user_id,
        portfolio_id=binding.portfolio_id,
        account_id=binding.account_id,
        binding_id=binding.id,
        broker_type=binding.connection.broker_type,
        environment=binding.connection.environment,
        as_of=timestamp,
        status="failed",
        expected_snapshot={
            "cash_balance": str(account.cash_balance),
            "available_cash": str(account.available_cash),
            "currency": account.currency,
        },
        broker_snapshot={},
        summary={
            "issue_count": 1,
            "blocking_issue_count": 1,
            "critical_count": 1,
            "major_count": 0,
            "submission_blocked": True,
        },
        started_at=timestamp,
        completed_at=timestamp,
    )
    issue = _issue(
        run,
        issue_type=issue_type,
        severity="critical",
        message=message,
        expected={
            "binding_id": binding.id,
            "snapshot_max_age_minutes": binding.snapshot_max_age_minutes,
        },
        actual={
            "snapshot_as_of": (
                binding.snapshot_as_of.isoformat() if binding.snapshot_as_of is not None else None
            ),
            "snapshot_received_at": (
                binding.snapshot_received_at.isoformat()
                if binding.snapshot_received_at is not None
                else None
            ),
        },
    )
    db.add_all([run, issue])
    db.flush()
    _sync_reconciliation_switch(
        db,
        portfolio=binding.portfolio,
        broker_type=binding.connection.broker_type,
        environment=binding.connection.environment,
        blocking_count=1,
        run_id=run.id,
        binding_id=binding.id,
    )
    write_audit(
        db,
        action="broker.reconciliation_snapshot_blocked",
        entity_type="reconciliation_run",
        entity_id=run.id,
        user_id=binding.user_id,
        message=message,
        details={
            "binding_id": binding.id,
            "portfolio_id": binding.portfolio_id,
            "account_id": binding.account_id,
            "issue_type": issue_type,
        },
    )
    db.flush()
    return get_reconciliation_run(db, user_id=binding.user_id, run_id=run.id)


def _compare_positions(
    issues: list[ReconciliationIssue],
    *,
    run: ReconciliationRun,
    expected: list[Position],
    payload: ReconciliationCreate,
) -> None:
    expected_by_key = {_position_key(position): position for position in expected}
    actual_by_key = {
        _snapshot_position_key(position.instrument_id, position.market, position.symbol): position
        for position in payload.positions
    }
    for key in sorted(expected_by_key.keys() | actual_by_key.keys()):
        internal = expected_by_key.get(key)
        external = actual_by_key.get(key)
        if internal is None:
            issues.append(
                _issue(
                    run,
                    issue_type="unexpected_broker_position",
                    severity="critical",
                    message="券商存在内部账本没有的持仓。",
                    expected={},
                    actual=_actual_position(external),
                )
            )
            continue
        if external is None:
            issues.append(
                _issue(
                    run,
                    issue_type="missing_broker_position",
                    severity="critical",
                    message="内部持仓未出现在券商快照中。",
                    expected=_expected_position(internal),
                    actual={},
                )
            )
            continue
        _compare_decimal(
            issues,
            run=run,
            issue_type="position_quantity_mismatch",
            severity="critical",
            message=f"{internal.market} {internal.symbol} 持仓数量不一致。",
            expected=internal.quantity,
            actual=external.quantity,
            context_expected=_expected_position(internal),
            context_actual=_actual_position(external),
        )
        _compare_decimal(
            issues,
            run=run,
            issue_type="available_quantity_mismatch",
            severity="major",
            message=f"{internal.market} {internal.symbol} 可卖数量不一致。",
            expected=internal.available_quantity,
            actual=external.available_quantity,
            context_expected=_expected_position(internal),
            context_actual=_actual_position(external),
        )


def _compare_orders(
    issues: list[ReconciliationIssue],
    *,
    run: ReconciliationRun,
    expected: list[Order],
    payload: ReconciliationCreate,
) -> None:
    internal_active = {
        order.broker_order_id: order
        for order in expected
        if order.status in ACTIVE_ORDER_STATUSES and order.broker_order_id
    }
    external_active = {
        order.broker_order_id: order
        for order in payload.orders
        if order.status in ACTIVE_ORDER_STATUSES
    }
    for broker_order_id in sorted(internal_active.keys() | external_active.keys()):
        internal = internal_active.get(broker_order_id)
        external = external_active.get(broker_order_id)
        if internal is None:
            issues.append(
                _issue(
                    run,
                    issue_type="unexpected_broker_order",
                    severity="critical",
                    message="券商存在内部账本没有的活动订单。",
                    expected={},
                    actual=_actual_order(external),
                )
            )
            continue
        if external is None:
            issues.append(
                _issue(
                    run,
                    issue_type="missing_broker_order",
                    severity="critical",
                    message="内部活动订单未出现在券商快照中。",
                    expected=_expected_order(internal),
                    actual={},
                    order_id=internal.id,
                )
            )
            continue
        if internal.status != external.status:
            issues.append(
                _issue(
                    run,
                    issue_type="order_status_mismatch",
                    severity="major",
                    message="内部订单状态与券商状态不一致。",
                    expected=_expected_order(internal),
                    actual=_actual_order(external),
                    order_id=internal.id,
                )
            )
        for field_name, internal_value, external_value in (
            (
                "filled_quantity",
                internal.filled_quantity,
                external.filled_quantity,
            ),
            (
                "remaining_quantity",
                internal.remaining_quantity,
                external.remaining_quantity,
            ),
        ):
            if internal_value != external_value:
                issues.append(
                    _issue(
                        run,
                        issue_type=f"order_{field_name}_mismatch",
                        severity="critical",
                        message=f"内部订单 {field_name} 与券商快照不一致。",
                        expected=_expected_order(internal),
                        actual=_actual_order(external),
                        order_id=internal.id,
                    )
                )


def _compare_executions(
    issues: list[ReconciliationIssue],
    *,
    run: ReconciliationRun,
    expected: list[Trade],
    payload: ReconciliationCreate,
) -> None:
    internal_by_id = {trade.execution_id: trade for trade in expected}
    external_by_id = {execution.execution_id: execution for execution in payload.executions}
    for execution_id in sorted(internal_by_id.keys() | external_by_id.keys()):
        internal = internal_by_id.get(execution_id)
        external = external_by_id.get(execution_id)
        if internal is None:
            issues.append(
                _issue(
                    run,
                    issue_type="unexpected_broker_execution",
                    severity="critical",
                    message="券商账单存在内部账本没有的成交。",
                    expected={},
                    actual=_actual_execution(external),
                )
            )
            continue
        if external is None:
            issues.append(
                _issue(
                    run,
                    issue_type="missing_broker_execution",
                    severity="critical",
                    message="内部成交未出现在券商账单时间窗口中。",
                    expected=_expected_execution(internal),
                    actual={},
                    order_id=internal.order_id,
                )
            )
            continue
        expected_evidence = _expected_execution(internal)
        actual_evidence = _actual_execution(external)
        if internal.order.broker_order_id != external.broker_order_id:
            issues.append(
                _issue(
                    run,
                    issue_type="execution_order_mismatch",
                    severity="critical",
                    message="券商成交关联的外部订单号与内部账本不一致。",
                    expected=expected_evidence,
                    actual=actual_evidence,
                    order_id=internal.order_id,
                )
            )
        for field_name, internal_value, external_value, severity in (
            ("quantity", internal.quantity, external.quantity, "critical"),
            ("price", internal.price, external.price, "major"),
            (
                "commission",
                internal.commission,
                external.commission,
                "major",
            ),
            ("tax", internal.tax, external.tax, "major"),
        ):
            if internal_value != external_value:
                issues.append(
                    _issue(
                        run,
                        issue_type=f"execution_{field_name}_mismatch",
                        severity=severity,
                        message=f"券商成交 {field_name} 与内部账本不一致。",
                        expected=expected_evidence,
                        actual=actual_evidence,
                        order_id=internal.order_id,
                    )
                )
        if internal.currency != external.currency:
            issues.append(
                _issue(
                    run,
                    issue_type="execution_currency_mismatch",
                    severity="major",
                    message="券商成交币种与内部账本不一致。",
                    expected=expected_evidence,
                    actual=actual_evidence,
                    order_id=internal.order_id,
                )
            )


def _compare_decimal(
    issues: list[ReconciliationIssue],
    *,
    run: ReconciliationRun,
    issue_type: str,
    severity: str,
    message: str,
    expected: Decimal,
    actual: Decimal,
    context_expected: dict[str, object] | None = None,
    context_actual: dict[str, object] | None = None,
) -> None:
    if expected == actual:
        return
    issues.append(
        _issue(
            run,
            issue_type=issue_type,
            severity=severity,
            message=message,
            expected=context_expected or {"value": str(expected)},
            actual=context_actual or {"value": str(actual)},
        )
    )


def _expected_execution(trade: Trade) -> dict[str, object]:
    return {
        "execution_id": trade.execution_id,
        "broker_order_id": trade.order.broker_order_id,
        "quantity": _decimal_4_text(trade.quantity),
        "price": _decimal_4_text(trade.price),
        "commission": _decimal_4_text(trade.commission),
        "tax": _decimal_4_text(trade.tax),
        "currency": trade.currency,
        "traded_at": trade.traded_at.isoformat(),
    }


def _actual_execution(
    execution: BrokerExecutionSnapshot | None,
) -> dict[str, object]:
    if execution is None:
        return {}
    return {
        "execution_id": execution.execution_id,
        "broker_order_id": execution.broker_order_id,
        "quantity": _decimal_4_text(execution.quantity),
        "price": _decimal_4_text(execution.price),
        "commission": _decimal_4_text(execution.commission),
        "tax": _decimal_4_text(execution.tax),
        "currency": execution.currency,
        "traded_at": execution.traded_at.isoformat(),
    }


def _decimal_4_text(value: Decimal) -> str:
    return f"{value:.4f}"


def _issue(
    run: ReconciliationRun,
    *,
    issue_type: str,
    severity: str,
    message: str,
    expected: dict[str, object],
    actual: dict[str, object],
    order_id: str | None = None,
) -> ReconciliationIssue:
    return ReconciliationIssue(
        run=run,
        user_id=run.user_id,
        portfolio_id=run.portfolio_id,
        account_id=run.account_id,
        order_id=order_id,
        issue_type=issue_type,
        severity=severity,
        status="open",
        message=message,
        expected=expected,
        actual=actual,
        blocks_submission=severity in BLOCKING_SEVERITIES,
    )


def _sync_reconciliation_switch(
    db: Session,
    *,
    portfolio: Portfolio,
    broker_type: str,
    environment: str,
    blocking_count: int,
    run_id: str,
    binding_id: str | None,
) -> None:
    unresolved_binding_exists = blocking_count == 0 and _scope_has_unresolved_binding(
        db,
        portfolio_id=portfolio.id,
        broker_type=broker_type,
        environment=environment,
        excluded_binding_id=binding_id,
    )
    effective_blocking_count = max(
        blocking_count,
        int(unresolved_binding_exists),
    )
    reason = (
        f"对账 {run_id} 存在 {blocking_count} 项阻断差异。"
        if blocking_count
        else (
            "当前账户对账已通过，但同一执行范围仍有其它账户未通过自动对账。"
            if unresolved_binding_exists
            else f"对账 {run_id} 已通过。"
        )
    )
    switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == "portfolio",
            BrokerSafetySwitch.scope_id == portfolio.id,
            BrokerSafetySwitch.broker_type == broker_type,
            BrokerSafetySwitch.environment == environment,
            BrokerSafetySwitch.switch_code == "reconciliation_block",
        )
    )
    now = now_china()
    if switch is None:
        switch = BrokerSafetySwitch(
            portfolio=portfolio,
            scope_type="portfolio",
            scope_id=portfolio.id,
            broker_type=broker_type,
            environment=environment,
            switch_code="reconciliation_block",
            is_active=bool(effective_blocking_count),
            reason=reason,
            activated_at=now if effective_blocking_count else None,
            deactivated_at=None if effective_blocking_count else now,
        )
        db.add(switch)
    else:
        switch.is_active = bool(effective_blocking_count)
        switch.reason = reason
        if effective_blocking_count:
            switch.activated_at = now
            switch.deactivated_at = None
        else:
            switch.deactivated_at = now
    if not effective_blocking_count:
        _deactivate_broker_event_block_after_reconciliation(
            db,
            portfolio_id=portfolio.id,
            broker_type=broker_type,
            environment=environment,
            run_id=run_id,
            deactivated_at=now,
        )


def _deactivate_broker_event_block_after_reconciliation(
    db: Session,
    *,
    portfolio_id: str,
    broker_type: str,
    environment: str,
    run_id: str,
    deactivated_at: datetime,
) -> None:
    switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == "portfolio",
            BrokerSafetySwitch.scope_id == portfolio_id,
            BrokerSafetySwitch.broker_type == broker_type,
            BrokerSafetySwitch.environment == environment,
            BrokerSafetySwitch.switch_code == "broker_event_block",
            BrokerSafetySwitch.is_active.is_(True),
        )
    )
    if switch is None:
        return
    switch.is_active = False
    switch.reason = f"完整账户对账 {run_id} 已通过，券商回报异常阻断已解除。"
    switch.deactivated_at = deactivated_at


def _scope_has_unresolved_binding(
    db: Session,
    *,
    portfolio_id: str,
    broker_type: str,
    environment: str,
    excluded_binding_id: str | None,
) -> bool:
    statement = (
        select(BrokerAccountBinding.id)
        .join(
            BrokerConnection,
            BrokerConnection.id == BrokerAccountBinding.connection_id,
        )
        .where(
            BrokerAccountBinding.portfolio_id == portfolio_id,
            BrokerAccountBinding.status == "active",
            BrokerConnection.broker_type == broker_type,
            BrokerConnection.environment == environment,
            or_(
                BrokerAccountBinding.last_reconciliation_run_id.is_(None),
                BrokerAccountBinding.last_error.is_not(None),
            ),
        )
    )
    if excluded_binding_id is not None:
        statement = statement.where(BrokerAccountBinding.id != excluded_binding_id)
    return db.scalar(statement.limit(1)) is not None


def _position_key(position: Position) -> str:
    return _snapshot_position_key(
        position.instrument_id,
        position.market,
        position.symbol,
    )


def _snapshot_position_key(
    instrument_id: str | None,
    market: str,
    symbol: str,
) -> str:
    return instrument_id or f"{market}:{symbol}"


def _expected_position(position: Position) -> dict[str, object]:
    return {
        "instrument_id": position.instrument_id,
        "market": position.market,
        "symbol": position.symbol,
        "quantity": str(position.quantity),
        "available_quantity": str(position.available_quantity),
    }


def _actual_position(
    position: BrokerPositionSnapshot | None,
) -> dict[str, object]:
    if position is None:
        return {}
    return {
        "instrument_id": position.instrument_id,
        "market": position.market,
        "symbol": position.symbol,
        "quantity": str(position.quantity),
        "available_quantity": str(position.available_quantity),
    }


def _expected_order(order: Order) -> dict[str, object]:
    return {
        "order_id": order.id,
        "broker_order_id": order.broker_order_id,
        "status": order.status,
        "filled_quantity": str(order.filled_quantity),
        "remaining_quantity": str(order.remaining_quantity),
    }


def _actual_order(order: BrokerOrderSnapshot | None) -> dict[str, object]:
    if order is None:
        return {}
    return {
        "broker_order_id": order.broker_order_id,
        "status": order.status,
        "filled_quantity": str(order.filled_quantity),
        "remaining_quantity": str(order.remaining_quantity),
    }
