from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.time import CHINA_TZ, now_china
from app.models import (
    Account,
    BrokerSafetySwitch,
    BrokerStatementEntry,
    BrokerStatementImport,
    CorporateAction,
    CorporateActionBrokerSettlement,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    CorporateActionLotAllocation,
    DataQualityIssue,
    Instrument,
    Market,
    PortfolioLedgerSnapshot,
    Position,
    PositionLedgerSnapshot,
    PositionLot,
    PositionLotLedgerSnapshot,
)
from app.models.portfolio import CashMovement
from app.schemas.corporate_action import CorporateActionTerminalSettlementCreate
from app.services.auth import write_audit
from app.services.market import get_instrument_by_market_symbol
from app.services.portfolio import get_portfolio

ENTITLEMENT_POLICY_VERSION = "raw-corporate-action-ledger-v1"
OFFICIAL_TERMINAL_PROVIDER = "official_document_import"
TERMINAL_ACTION_TYPE = "terminal_cash_settlement"
MONEY_QUANT = Decimal("0.0001")
QUANTITY_QUANT = Decimal("0.0001")
UNIT_COST_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")


class CorporateActionProcessingError(ValueError):
    """公司行动无法在不破坏账本守恒的前提下处理。"""


def register_terminal_cash_settlement(
    db: Session,
    *,
    user_id: str,
    payload: CorporateActionTerminalSettlementCreate,
) -> CorporateAction:
    """登记带权威来源的现金并购、强制赎回或退市现金终止条款。"""

    now = now_china()
    if payload.source_published_at > now:
        raise CorporateActionProcessingError("权威来源发布时间不能晚于当前时间。")
    instrument = get_instrument_by_market_symbol(
        db,
        payload.market,
        payload.symbol,
        as_of=payload.record_date,
        known_at_lte=now,
    )
    if instrument is None:
        instrument = db.scalar(
            select(Instrument)
            .join(Market)
            .where(
                Market.code.in_(
                    {
                        payload.market,
                        {"CN": "CN_A", "CN_A": "CN"}.get(
                            payload.market,
                            payload.market,
                        ),
                    }
                ),
                Instrument.symbol == payload.symbol,
            )
            .limit(1)
        )
    if instrument is None:
        raise CorporateActionProcessingError(
            "未找到登记日有效的永久证券标识，请先同步证券主数据。"
        )
    market = db.get(Market, instrument.market_id)
    if market is None:
        raise CorporateActionProcessingError("证券缺少市场主数据。")
    if market.currency != payload.currency:
        raise CorporateActionProcessingError(
            f"终止结算币种必须与证券市场币种 {market.currency} 一致；"
            "跨币种结算需先以券商原始账单对账。"
        )

    source_identity = {
        "source_authority": payload.source_authority,
        "source_document_id": payload.source_document_id,
    }
    source_event_id = (
        "terminal:"
        + hashlib.sha256(
            json.dumps(
                source_identity,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:48]
    )
    foreign_action = db.scalar(
        select(CorporateAction).where(
            CorporateAction.provider_code == OFFICIAL_TERMINAL_PROVIDER,
            CorporateAction.source_event_id == source_event_id,
            CorporateAction.instrument_id != instrument.id,
        )
    )
    if foreign_action is not None:
        raise CorporateActionProcessingError(
            "该权威文件编号已绑定其他证券，不能复用为新的终止结算。"
        )
    terms: dict[str, object] = {
        "terminal_cash_before_tax_per_share": str(
            payload.gross_cash_per_share
        ),
        "terminal_cash_after_tax_per_share": str(payload.net_cash_per_share),
        "terminal_settlement_date": payload.settlement_date.isoformat(),
        "currency": payload.currency,
        "action_reason": payload.action_reason,
        "source_authority": payload.source_authority,
        "source_document_id": payload.source_document_id,
        "source_reference": payload.source_reference,
        "source_published_at": payload.source_published_at.isoformat(),
        "terms_confirmation": "explicit_authoritative_document",
    }
    source_payload = {
        "instrument_id": instrument.id,
        "action_type": TERMINAL_ACTION_TYPE,
        "record_date": payload.record_date.isoformat(),
        "effective_date": payload.effective_date.isoformat(),
        "settlement_date": payload.settlement_date.isoformat(),
        "terms": terms,
    }
    source_hash = _stable_hash(source_payload)
    existing = db.scalar(
        select(CorporateAction).where(
            CorporateAction.instrument_id == instrument.id,
            CorporateAction.provider_code == OFFICIAL_TERMINAL_PROVIDER,
            CorporateAction.source_event_id == source_event_id,
            CorporateAction.source_hash == source_hash,
        )
    )
    if existing is not None:
        return existing

    action = CorporateAction(
        instrument_id=instrument.id,
        action_type=TERMINAL_ACTION_TYPE,
        provider_code=OFFICIAL_TERMINAL_PROVIDER,
        source_event_id=source_event_id,
        source_hash=source_hash,
        ex_date=payload.effective_date,
        record_date=payload.record_date,
        payable_date=payload.settlement_date,
        effective_at=datetime.combine(
            payload.effective_date,
            time.min,
            tzinfo=CHINA_TZ,
        ),
        known_at=now,
        ingested_at=now,
        status="implemented",
        terms=terms,
    )
    db.add(action)
    db.flush()
    write_audit(
        db,
        action="corporate_action.terminal_cash_settlement_registered",
        entity_type="corporate_action",
        entity_id=action.id,
        user_id=user_id,
        message="已登记带权威来源的证券终止现金结算条款。",
        details={
            "instrument_id": instrument.id,
            "market": market.code,
            "symbol": instrument.symbol,
            "source_authority": payload.source_authority,
            "source_document_id": payload.source_document_id,
            "source_reference": payload.source_reference,
            "source_hash": source_hash,
        },
    )
    return action


def apply_broker_statement_corporate_action(
    db: Session,
    *,
    statement_import: BrokerStatementImport,
    entry: BrokerStatementEntry,
) -> CorporateActionBrokerSettlement:
    """把已审查券商账单事实绑定到唯一权益，不改写券商账户当前余额。"""

    existing = db.scalar(
        select(CorporateActionBrokerSettlement).where(
            CorporateActionBrokerSettlement.statement_entry_id == entry.id
        )
    )
    if existing is not None:
        entry.materialized_corporate_action_settlement_id = existing.id
        return existing
    data = entry.normalized_data
    entitlement_id = str(data.get("matched_entitlement_id") or "")
    entitlement = db.scalar(
        select(CorporateActionEntitlement)
        .options(selectinload(CorporateActionEntitlement.events))
        .where(
            CorporateActionEntitlement.id == entitlement_id,
            CorporateActionEntitlement.user_id == statement_import.user_id,
            CorporateActionEntitlement.portfolio_id == statement_import.portfolio_id,
            CorporateActionEntitlement.account_id == statement_import.account_id,
            CorporateActionEntitlement.execution_mode == "broker_expected",
        )
        .with_for_update()
    )
    if entitlement is None:
        raise CorporateActionProcessingError("公司行动账单行引用的权益已失效。")
    if db.scalar(
        select(CorporateActionBrokerSettlement.id).where(
            CorporateActionBrokerSettlement.entitlement_id == entitlement.id
        )
    ):
        raise CorporateActionProcessingError("该公司行动权益已有券商实际结算记录。")

    actual_gross = Decimal(str(data["actual_gross_cash"]))
    actual_tax = Decimal(str(data["actual_tax"]))
    actual_cash_in_lieu = Decimal(str(data["actual_cash_in_lieu"]))
    actual_net = Decimal(str(data["actual_net_cash"]))
    actual_share = Decimal(str(data["actual_share_quantity"]))
    differences = _broker_settlement_differences(
        entitlement,
        actual_gross=actual_gross,
        actual_tax=actual_tax,
        actual_cash_in_lieu=actual_cash_in_lieu,
        actual_net=actual_net,
        actual_share=actual_share,
    )
    settlement = CorporateActionBrokerSettlement(
        entitlement=entitlement,
        statement_import_id=statement_import.id,
        statement_entry_id=entry.id,
        account_id=statement_import.account_id,
        broker_type=statement_import.broker_type,
        external_event_id=str(data["external_id"]),
        settlement_date=entry.record_date,
        currency=statement_import.currency,
        actual_gross_cash=actual_gross,
        actual_tax=actual_tax,
        actual_cash_in_lieu=actual_cash_in_lieu,
        actual_net_cash=actual_net,
        actual_share_quantity=actual_share,
        match_status="matched" if not differences else "difference",
        review_status="not_required" if not differences else "open",
        review_version=0,
        differences=differences,
        evidence={
            "statement_import_id": statement_import.id,
            "statement_entry_id": entry.id,
            "source_sha256": statement_import.source_sha256,
            "source_row_hash": entry.source_row_hash,
            "match_basis": data.get("match_basis"),
            "account_mutation": False,
            "source_semantics": "broker_actual",
        },
    )
    db.add(settlement)
    db.flush()
    movement = None
    if actual_net > ZERO:
        movement = CashMovement(
            account_id=entitlement.account_id,
            movement_date=entry.record_date,
            occurred_at=datetime.combine(
                entry.record_date,
                time.max,
                tzinfo=CHINA_TZ,
            ),
            amount=actual_net,
            currency=entitlement.currency,
            movement_type=(
                "terminal_cash_settlement"
                if entitlement.action_type == TERMINAL_ACTION_TYPE
                else "dividend"
            ),
            reference_type="broker_corporate_action_settlement",
            reference_id=settlement.id,
            note=(
                "券商账单证券终止现金结算，不视为外部入金。"
                if entitlement.action_type == TERMINAL_ACTION_TYPE
                else "券商账单公司行动实际现金结算，包含现金替代且不视为外部入金。"
            ),
        )
        db.add(movement)
        db.flush()
        settlement.materialized_cash_movement_id = movement.id
        _ensure_event(
            db,
            entitlement=entitlement,
            event_type="broker_cash_settlement",
            effective_date=entry.record_date,
            quantity_delta=ZERO,
            cash_delta=actual_net,
            evidence={
                "broker_settlement_id": settlement.id,
                "cash_movement_id": movement.id,
                "actual_gross_cash": str(actual_gross),
                "actual_tax": str(actual_tax),
                "actual_cash_in_lieu": str(actual_cash_in_lieu),
            },
            applied_at=now_china(),
        )
    if actual_share != ZERO:
        _ensure_event(
            db,
            entitlement=entitlement,
            event_type="broker_share_settlement",
            effective_date=entry.record_date,
            quantity_delta=actual_share,
            cash_delta=ZERO,
            evidence={
                "broker_settlement_id": settlement.id,
                "account_mutation": False,
                "position_source": "broker_statement_snapshot",
            },
            applied_at=now_china(),
        )
    entry.materialized_corporate_action_settlement_id = settlement.id
    entry.materialized_cash_movement_id = movement.id if movement is not None else None
    entitlement.status = "settled" if not differences else "reconciliation_required"
    entitlement.settled_at = now_china() if not differences else None
    if differences:
        _activate_corporate_action_reconciliation_block(
            db,
            entitlement=entitlement,
            broker_type=statement_import.broker_type,
            settlement_id=settlement.id,
        )
    write_audit(
        db,
        action="corporate_action.broker_settlement_applied",
        entity_type="corporate_action_broker_settlement",
        entity_id=settlement.id,
        user_id=statement_import.user_id,
        message=(
            "券商公司行动实际结果已匹配并结算。"
            if not differences
            else "券商公司行动实际结果已保存，但与预期存在差异。"
        ),
        details={
            "entitlement_id": entitlement.id,
            "statement_import_id": statement_import.id,
            "external_event_id": settlement.external_event_id,
            "match_status": settlement.match_status,
            "differences": differences,
        },
    )
    db.flush()
    return settlement


def resolve_broker_corporate_action_settlement(
    db: Session,
    *,
    user_id: str,
    settlement_id: str,
    expected_review_version: int,
    resolution: str,
    reason: str,
) -> CorporateActionBrokerSettlement:
    settlement = db.scalar(
        select(CorporateActionBrokerSettlement)
        .options(selectinload(CorporateActionBrokerSettlement.entitlement))
        .join(CorporateActionEntitlement)
        .where(
            CorporateActionBrokerSettlement.id == settlement_id,
            CorporateActionEntitlement.user_id == user_id,
        )
        .with_for_update()
    )
    if settlement is None:
        raise CorporateActionProcessingError("未找到券商公司行动结算记录。")
    if settlement.match_status != "difference":
        raise CorporateActionProcessingError("无差异结算不需要人工处置。")
    if settlement.review_version != expected_review_version:
        raise CorporateActionProcessingError("核对版本已变化，请刷新后重试。")
    normalized_reason = reason.strip()
    if len(normalized_reason) < 10:
        raise CorporateActionProcessingError("处置理由至少需要 10 个字。")
    if resolution not in {"accepted_actual", "broker_correction_pending"}:
        raise CorporateActionProcessingError("不支持的公司行动差异处置结论。")
    settlement.review_status = (
        "resolved" if resolution == "accepted_actual" else "open"
    )
    settlement.review_version += 1
    settlement.resolution_note = normalized_reason
    settlement.resolved_by_user_id = user_id
    settlement.resolved_at = (
        now_china() if resolution == "accepted_actual" else None
    )
    settlement.evidence = {
        **settlement.evidence,
        "manual_resolution": resolution,
        "manual_resolution_reason": normalized_reason,
    }
    entitlement = settlement.entitlement
    if resolution == "accepted_actual":
        entitlement.status = "settled"
        entitlement.settled_at = now_china()
    else:
        entitlement.status = "reconciliation_required"
        entitlement.settled_at = None
    write_audit(
        db,
        action="corporate_action.broker_settlement_resolved",
        entity_type="corporate_action_broker_settlement",
        entity_id=settlement.id,
        user_id=user_id,
        message=(
            "已接受券商实际公司行动结果；安全阻断仍需完整账户对账后解除。"
            if resolution == "accepted_actual"
            else "已记录券商更正待办，公司行动差异继续阻断。"
        ),
        details={
            "entitlement_id": entitlement.id,
            "resolution": resolution,
            "reason": normalized_reason,
        },
    )
    db.flush()
    return settlement


def _broker_settlement_differences(
    entitlement: CorporateActionEntitlement,
    *,
    actual_gross: Decimal,
    actual_tax: Decimal,
    actual_cash_in_lieu: Decimal,
    actual_net: Decimal,
    actual_share: Decimal,
) -> list[dict[str, object]]:
    differences: list[dict[str, object]] = []
    money_tolerance = Decimal("0.01")
    quantity_tolerance = QUANTITY_QUANT

    def add_difference(
        field: str,
        *,
        expected: Decimal,
        actual: Decimal,
        tolerance: Decimal,
    ) -> None:
        differences.append(
            {
                "field": field,
                "expected": str(expected),
                "actual": str(actual),
                "difference": str(actual - expected),
                "tolerance": str(tolerance),
            }
        )

    if abs(actual_gross - entitlement.gross_cash_amount) > money_tolerance:
        add_difference(
            "gross_cash",
            expected=entitlement.gross_cash_amount,
            actual=actual_gross,
            tolerance=money_tolerance,
        )
    if abs(actual_tax - entitlement.estimated_tax_amount) > money_tolerance:
        add_difference(
            "withholding_tax",
            expected=entitlement.estimated_tax_amount,
            actual=actual_tax,
            tolerance=money_tolerance,
        )
    actual_dividend_net = actual_gross - actual_tax
    if abs(actual_dividend_net - entitlement.net_cash_amount) > money_tolerance:
        add_difference(
            "dividend_net_cash",
            expected=entitlement.net_cash_amount,
            actual=actual_dividend_net,
            tolerance=money_tolerance,
        )
    if (
        entitlement.action_type == TERMINAL_ACTION_TYPE
        and abs(actual_net - entitlement.net_cash_amount) > money_tolerance
    ):
        add_difference(
            "terminal_net_cash",
            expected=entitlement.net_cash_amount,
            actual=actual_net,
            tolerance=money_tolerance,
        )
    share_difference = abs(actual_share - entitlement.share_quantity)
    fractional_cash_in_lieu = (
        entitlement.action_type != TERMINAL_ACTION_TYPE
        and
        actual_cash_in_lieu > ZERO
        and actual_share == actual_share.to_integral_value()
        and ZERO < share_difference < Decimal("1")
    )
    if share_difference > quantity_tolerance and not fractional_cash_in_lieu:
        add_difference(
            "share_quantity",
            expected=entitlement.share_quantity,
            actual=actual_share,
            tolerance=quantity_tolerance,
        )
    if actual_cash_in_lieu > ZERO and not fractional_cash_in_lieu:
        differences.append(
            {
                "field": "cash_in_lieu",
                "expected": "0",
                "actual": str(actual_cash_in_lieu),
                "difference": str(actual_cash_in_lieu),
                "tolerance": str(money_tolerance),
                "reason": "未识别到小于一股的股份差额，现金替代需要人工核对。",
            }
        )
    return differences


def _activate_corporate_action_reconciliation_block(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    broker_type: str,
    settlement_id: str,
) -> None:
    switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == "portfolio",
            BrokerSafetySwitch.scope_id == entitlement.portfolio_id,
            BrokerSafetySwitch.broker_type == broker_type,
            BrokerSafetySwitch.environment == "*",
            BrokerSafetySwitch.switch_code == "reconciliation_block",
        )
    )
    now = now_china()
    reason = (
        f"券商公司行动结算 {settlement_id} 与登记日权益存在差异；"
        "人工接受实际结果后仍需完整账户对账才能解除。"
    )
    if switch is None:
        switch = BrokerSafetySwitch(
            portfolio_id=entitlement.portfolio_id,
            scope_type="portfolio",
            scope_id=entitlement.portfolio_id,
            broker_type=broker_type,
            environment="*",
            switch_code="reconciliation_block",
            is_active=True,
            reason=reason,
            activated_at=now,
        )
        db.add(switch)
    else:
        switch.is_active = True
        switch.reason = reason
        switch.activated_at = now
        switch.deactivated_at = None


def list_corporate_action_entitlements(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    account_id: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[CorporateActionEntitlement]:
    statement = (
        select(CorporateActionEntitlement)
        .options(
            selectinload(CorporateActionEntitlement.events).selectinload(
                CorporateActionLedgerEvent.lot_allocations
            ),
            selectinload(CorporateActionEntitlement.account),
            selectinload(CorporateActionEntitlement.corporate_action),
            selectinload(CorporateActionEntitlement.broker_settlements),
        )
        .where(CorporateActionEntitlement.user_id == user_id)
    )
    if portfolio_id is not None:
        statement = statement.where(
            CorporateActionEntitlement.portfolio_id == portfolio_id
        )
    if account_id is not None:
        statement = statement.where(CorporateActionEntitlement.account_id == account_id)
    if status is not None:
        statement = statement.where(CorporateActionEntitlement.status == status)
    return list(
        db.scalars(
            statement.order_by(
                CorporateActionEntitlement.ex_date.desc(),
                CorporateActionEntitlement.created_at.desc(),
            ).limit(limit)
        )
    )


def process_portfolio_corporate_actions(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    as_of: date,
) -> list[CorporateActionEntitlement]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise CorporateActionProcessingError("未找到组合。")
    if as_of > now_china().date():
        raise CorporateActionProcessingError("不能提前处理未来公司行动。")

    actions = _latest_implemented_actions(db, as_of=as_of)
    for action in actions:
        _process_action(
            db,
            user_id=user_id,
            portfolio_id=portfolio.id,
            action=action,
            as_of=as_of,
        )
    db.flush()
    return list_corporate_action_entitlements(
        db,
        user_id=user_id,
        portfolio_id=portfolio.id,
    )


def _latest_implemented_actions(
    db: Session,
    *,
    as_of: date,
) -> list[CorporateAction]:
    knowledge_cutoff = datetime.combine(as_of, time.max, tzinfo=CHINA_TZ)
    rows = list(
        db.scalars(
            select(CorporateAction)
            .where(
                CorporateAction.ex_date <= as_of,
                CorporateAction.known_at <= knowledge_cutoff,
                CorporateAction.status == "implemented",
            )
            .order_by(
                CorporateAction.known_at,
                CorporateAction.ingested_at,
                CorporateAction.created_at,
            )
        )
    )
    latest: dict[tuple[str, str], CorporateAction] = {}
    for action in rows:
        latest[(action.provider_code, action.source_event_id)] = action
    return sorted(
        latest.values(),
        key=lambda item: (item.ex_date, item.provider_code, item.source_event_id),
    )


def _process_action(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    action: CorporateAction,
    as_of: date,
) -> None:
    instrument = db.get(Instrument, action.instrument_id)
    if instrument is None:
        return
    market = db.get(Market, instrument.market_id)
    if market is None:
        return
    if action.record_date is None:
        _record_processing_issue(
            db,
            portfolio_id=portfolio_id,
            action=action,
            market=market.code,
            symbol=instrument.symbol,
            issue_type="CORPORATE_ACTION_RECORD_DATE_MISSING",
            description="公司行动缺少股权登记日，系统不会根据当前持仓倒推历史权益。",
        )
        return
    snapshot = db.scalar(
        select(PortfolioLedgerSnapshot)
        .where(
            PortfolioLedgerSnapshot.portfolio_id == portfolio_id,
            PortfolioLedgerSnapshot.snapshot_date == action.record_date,
            PortfolioLedgerSnapshot.status == "ready",
        )
        .order_by(PortfolioLedgerSnapshot.generation.desc())
        .limit(1)
    )
    if snapshot is None:
        _record_processing_issue(
            db,
            portfolio_id=portfolio_id,
            action=action,
            market=market.code,
            symbol=instrument.symbol,
            issue_type="CORPORATE_ACTION_LEDGER_SNAPSHOT_MISSING",
            description=(
                f"缺少 {action.record_date.isoformat()} 登记日账本快照，"
                "无法安全计算公司行动权益。"
            ),
        )
        return
    positions = list(
        db.scalars(
            select(PositionLedgerSnapshot)
            .where(
                PositionLedgerSnapshot.ledger_snapshot_id == snapshot.id,
                PositionLedgerSnapshot.instrument_id == action.instrument_id,
                PositionLedgerSnapshot.quantity > ZERO,
            )
            .order_by(PositionLedgerSnapshot.source_account_id)
        )
    )
    for position_snapshot in positions:
        account = db.scalar(
            select(Account)
            .where(
                Account.id == position_snapshot.source_account_id,
                Account.portfolio_id == portfolio_id,
            )
            .with_for_update()
        )
        if account is None:
            continue
        try:
            entitlement = _get_or_create_entitlement(
                db,
                user_id=user_id,
                portfolio_id=portfolio_id,
                account=account,
                action=action,
                market_currency=market.currency,
                position_snapshot=position_snapshot,
                ledger_snapshot=snapshot,
            )
        except CorporateActionProcessingError as exc:
            _record_processing_issue(
                db,
                portfolio_id=portfolio_id,
                action=action,
                market=market.code,
                symbol=instrument.symbol,
                issue_type="CORPORATE_ACTION_TERMS_INVALID",
                description=str(exc),
            )
            continue
        if entitlement is None or entitlement.status in {
            "reconciliation_required",
            "superseded",
        }:
            continue
        _accrue_entitlement(db, entitlement=entitlement, as_of=as_of)
        if entitlement.execution_mode == "simulated":
            _settle_simulated_entitlement(
                db,
                entitlement=entitlement,
                ledger_snapshot=snapshot,
                as_of=as_of,
            )
        else:
            entitlement.status = "awaiting_broker"


def _get_or_create_entitlement(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    account: Account,
    action: CorporateAction,
    market_currency: str,
    position_snapshot: PositionLedgerSnapshot,
    ledger_snapshot: PortfolioLedgerSnapshot,
) -> CorporateActionEntitlement | None:
    existing = db.scalar(
        select(CorporateActionEntitlement).where(
            CorporateActionEntitlement.corporate_action_id == action.id,
            CorporateActionEntitlement.account_id == account.id,
        )
    )
    if existing is not None:
        return existing
    prior_versions = list(
        db.scalars(
            select(CorporateActionEntitlement).where(
                CorporateActionEntitlement.account_id == account.id,
                CorporateActionEntitlement.provider_code == action.provider_code,
                CorporateActionEntitlement.source_event_id == action.source_event_id,
                CorporateActionEntitlement.source_hash != action.source_hash,
            )
        )
    )
    for prior in prior_versions:
        if prior.status == "settled":
            _record_processing_issue(
                db,
                portfolio_id=portfolio_id,
                action=action,
                market=position_snapshot.market,
                symbol=position_snapshot.symbol,
                issue_type="CORPORATE_ACTION_REVISION_AFTER_SETTLEMENT",
                description="公司行动在内部结算后发生修订，必须人工对账，系统不会重复入账。",
            )
            prior.status = "reconciliation_required"
            return None
        prior.status = "superseded"

    quantity_basis = position_snapshot.quantity.quantize(QUANTITY_QUANT)
    is_terminal = action.action_type == TERMINAL_ACTION_TYPE
    if is_terminal:
        _validate_terminal_action_terms(
            action,
            market_currency=market_currency,
        )
        gross_rate = _term_decimal(
            action.terms,
            "terminal_cash_before_tax_per_share",
        )
        net_rate = _term_decimal(
            action.terms,
            "terminal_cash_after_tax_per_share",
        )
        if gross_rate <= ZERO:
            raise CorporateActionProcessingError("终止结算每股现金必须大于 0。")
    else:
        gross_rate = _term_decimal(
            action.terms,
            "cash_dividend_before_tax_per_share",
        )
        net_rate = _term_decimal(
            action.terms,
            "cash_dividend_after_tax_per_share",
            fallback=gross_rate,
        )
    if net_rate > gross_rate:
        _record_processing_issue(
            db,
            portfolio_id=portfolio_id,
            action=action,
            market=position_snapshot.market,
            symbol=position_snapshot.symbol,
            issue_type="CORPORATE_ACTION_TAX_TERMS_INVALID",
            description="公司行动税后每股现金高于税前金额，系统已停止计算。",
        )
        return None
    share_rate = Decimal("-1") if is_terminal else _share_rate(action)
    gross_cash = (quantity_basis * gross_rate).quantize(
        MONEY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    net_cash = (quantity_basis * net_rate).quantize(
        MONEY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    share_quantity = (quantity_basis * share_rate).quantize(
        QUANTITY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    if (
        not is_terminal
        and
        position_snapshot.market in {"CN", "CN_A", "HK"}
        and account.account_type == "simulated"
        and share_quantity
        != share_quantity.to_integral_value(rounding=ROUND_HALF_UP)
    ):
        _record_processing_issue(
            db,
            portfolio_id=portfolio_id,
            action=action,
            market=position_snapshot.market,
            symbol=position_snapshot.symbol,
            issue_type="CORPORATE_ACTION_FRACTIONAL_CASH_IN_LIEU_REQUIRED",
            description=(
                "公司行动产生非整股权益，必须等待现金替代或券商实际结果，"
                "系统不会自动改动持仓。"
            ),
        )
        return None
    share_delivery_date = (
        action.payable_date
        if is_terminal
        else _term_date(action.terms, "listing_date") or action.ex_date
    )
    payload = {
        "account_id": account.id,
        "corporate_action_id": action.id,
        "instrument_id": action.instrument_id,
        "source_hash": action.source_hash,
        "ledger_snapshot_id": ledger_snapshot.id,
        "position_ledger_snapshot_id": position_snapshot.id,
        "quantity_basis": str(quantity_basis),
        "gross_cash_amount": str(gross_cash),
        "net_cash_amount": str(net_cash),
        "share_quantity": str(share_quantity),
        "policy": ENTITLEMENT_POLICY_VERSION,
    }
    entitlement = CorporateActionEntitlement(
        user_id=user_id,
        portfolio_id=portfolio_id,
        account_id=account.id,
        corporate_action_id=action.id,
        instrument_id=action.instrument_id,
        provider_code=action.provider_code,
        source_event_id=action.source_event_id,
        source_hash=action.source_hash,
        action_type=action.action_type,
        record_date=action.record_date,
        ex_date=action.ex_date,
        payable_date=action.payable_date,
        share_delivery_date=share_delivery_date,
        currency=market_currency,
        execution_mode=("simulated" if account.account_type == "simulated" else "broker_expected"),
        status="awaiting_accrual",
        quantity_basis=quantity_basis,
        gross_cash_amount=gross_cash,
        estimated_tax_amount=(gross_cash - net_cash).quantize(MONEY_QUANT),
        net_cash_amount=net_cash,
        share_quantity=share_quantity,
        price_adjustment_policy=ENTITLEMENT_POLICY_VERSION,
        input_hash=_stable_hash(payload),
        terms=dict(action.terms),
        evidence={
            **payload,
            "account_type": account.account_type,
            "pricing_semantics": {
                "execution_prices": "raw",
                "research_prices": "explicit_qfq_or_hfq",
                "cash_and_quantity": "corporate_action_events",
            },
        },
    )
    db.add(entitlement)
    db.flush()
    write_audit(
        db,
        action="corporate_action.entitlement_created",
        entity_type="corporate_action_entitlement",
        message="已按登记日冻结公司行动账户权益。",
        user_id=user_id,
        entity_id=entitlement.id,
        details={
            "portfolio_id": portfolio_id,
            "account_id": account.id,
            "corporate_action_id": action.id,
            "execution_mode": entitlement.execution_mode,
            "input_hash": entitlement.input_hash,
        },
    )
    return entitlement


def _accrue_entitlement(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    as_of: date,
) -> None:
    if as_of < entitlement.ex_date:
        return
    now = now_china()
    if entitlement.action_type == TERMINAL_ACTION_TYPE:
        _ensure_event(
            db,
            entitlement=entitlement,
            event_type="terminal_settlement_accrual",
            effective_date=entitlement.ex_date,
            quantity_delta=entitlement.share_quantity,
            cash_delta=entitlement.net_cash_amount,
            evidence={
                "accounting": "authoritative_terminal_settlement_receivable",
                "source_reference": entitlement.terms.get("source_reference"),
                "source_document_id": entitlement.terms.get(
                    "source_document_id"
                ),
            },
            applied_at=now,
        )
        entitlement.accrued_at = entitlement.accrued_at or now
        entitlement.status = "accrued"
        return
    if entitlement.net_cash_amount > ZERO:
        _ensure_event(
            db,
            entitlement=entitlement,
            event_type="cash_accrual",
            effective_date=entitlement.ex_date,
            quantity_delta=ZERO,
            cash_delta=entitlement.net_cash_amount,
            evidence={"accounting": "dividend_receivable"},
            applied_at=now,
        )
    if entitlement.share_quantity != ZERO:
        _ensure_event(
            db,
            entitlement=entitlement,
            event_type="share_accrual",
            effective_date=entitlement.ex_date,
            quantity_delta=entitlement.share_quantity,
            cash_delta=ZERO,
            evidence={"accounting": "share_receivable"},
            applied_at=now,
        )
    entitlement.accrued_at = entitlement.accrued_at or now
    entitlement.status = "accrued"


def _settle_simulated_entitlement(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    ledger_snapshot: PortfolioLedgerSnapshot,
    as_of: date,
) -> None:
    if entitlement.action_type == TERMINAL_ACTION_TYPE:
        if entitlement.payable_date is None:
            entitlement.status = "reconciliation_required"
            entitlement.evidence = {
                **entitlement.evidence,
                "reconciliation_error": "终止结算缺少明确的现金结算日。",
            }
            return
        if entitlement.payable_date > as_of:
            entitlement.status = "accrued"
            return
        try:
            _apply_simulated_terminal_cash_settlement(
                db,
                entitlement=entitlement,
                ledger_snapshot=ledger_snapshot,
                settlement_date=as_of,
            )
        except CorporateActionProcessingError as exc:
            entitlement.status = "reconciliation_required"
            entitlement.evidence = {
                **entitlement.evidence,
                "reconciliation_error": str(exc),
            }
            return
        entitlement.status = "settled"
        entitlement.settled_at = entitlement.settled_at or now_china()
        return
    if entitlement.net_cash_amount > ZERO:
        if entitlement.payable_date is None:
            entitlement.status = "reconciliation_required"
            return
        if entitlement.payable_date <= as_of:
            _apply_simulated_cash_payment(
                db,
                entitlement=entitlement,
                settlement_date=as_of,
            )
    if (
        entitlement.share_quantity != ZERO
        and entitlement.share_delivery_date is not None
        and entitlement.share_delivery_date <= as_of
    ):
        try:
            _apply_simulated_share_delivery(
                db,
                entitlement=entitlement,
                ledger_snapshot=ledger_snapshot,
                settlement_date=as_of,
            )
        except CorporateActionProcessingError as exc:
            entitlement.status = "reconciliation_required"
            entitlement.evidence = {
                **entitlement.evidence,
                "reconciliation_error": str(exc),
            }
            return
    event_types = {event.event_type for event in entitlement.events}
    cash_done = (
        entitlement.net_cash_amount == ZERO or "cash_payment" in event_types
    )
    shares_done = (
        entitlement.share_quantity == ZERO or "share_delivery" in event_types
    )
    if cash_done and shares_done:
        entitlement.status = "settled"
        entitlement.settled_at = entitlement.settled_at or now_china()
    else:
        entitlement.status = "accrued"


def _apply_simulated_cash_payment(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    settlement_date: date,
) -> None:
    if _event_by_type(entitlement, "cash_payment") is not None:
        return
    account = db.scalar(
        select(Account)
        .where(Account.id == entitlement.account_id)
        .with_for_update()
    )
    if account is None:
        raise CorporateActionProcessingError("公司行动引用的账户已不存在。")
    movement = db.scalar(
        select(CashMovement).where(
            CashMovement.account_id == account.id,
            CashMovement.reference_type == "corporate_action_entitlement",
            CashMovement.reference_id == entitlement.id,
            CashMovement.movement_type == "dividend",
        )
    )
    if movement is None:
        account.cash_balance += entitlement.net_cash_amount
        account.available_cash += entitlement.net_cash_amount
        movement = CashMovement(
            account_id=account.id,
            movement_date=settlement_date,
            occurred_at=now_china(),
            amount=entitlement.net_cash_amount,
            currency=entitlement.currency,
            movement_type="dividend",
            reference_type="corporate_action_entitlement",
            reference_id=entitlement.id,
            note="模拟账户公司行动派息入账；税额为来源字段估算，不作为税务申报依据。",
        )
        db.add(movement)
        db.flush()
    _ensure_event(
        db,
        entitlement=entitlement,
        event_type="cash_payment",
        effective_date=settlement_date,
        quantity_delta=ZERO,
        cash_delta=entitlement.net_cash_amount,
        evidence={
            "cash_movement_id": movement.id,
            "scheduled_payable_date": (
                entitlement.payable_date.isoformat()
                if entitlement.payable_date is not None
                else None
            ),
        },
        applied_at=now_china(),
    )


def _apply_simulated_share_delivery(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    ledger_snapshot: PortfolioLedgerSnapshot,
    settlement_date: date,
) -> None:
    if _event_by_type(entitlement, "share_delivery") is not None:
        return
    snapshot_lots = list(
        db.scalars(
            select(PositionLotLedgerSnapshot)
            .where(
                PositionLotLedgerSnapshot.ledger_snapshot_id == ledger_snapshot.id,
                PositionLotLedgerSnapshot.source_account_id == entitlement.account_id,
                PositionLotLedgerSnapshot.instrument_id == entitlement.instrument_id,
                PositionLotLedgerSnapshot.status == "open",
                PositionLotLedgerSnapshot.remaining_quantity > ZERO,
            )
            .order_by(
                PositionLotLedgerSnapshot.opened_at,
                PositionLotLedgerSnapshot.source_position_lot_id,
            )
        )
    )
    snapshot_quantity = sum(
        (lot.remaining_quantity for lot in snapshot_lots),
        ZERO,
    )
    if snapshot_quantity != entitlement.quantity_basis:
        raise CorporateActionProcessingError(
            "登记日持仓批次与汇总持仓不一致，不能分配送转数量。"
        )
    current_lots = list(
        db.scalars(
            select(PositionLot)
            .where(
                PositionLot.id.in_(
                    [lot.source_position_lot_id for lot in snapshot_lots]
                )
            )
            .order_by(PositionLot.opened_at, PositionLot.id)
            .with_for_update()
        )
    )
    current_by_id = {lot.id: lot for lot in current_lots}
    if any(
        current_by_id.get(snapshot_lot.source_position_lot_id) is None
        or current_by_id[snapshot_lot.source_position_lot_id].remaining_quantity
        != snapshot_lot.remaining_quantity
        for snapshot_lot in snapshot_lots
    ):
        raise CorporateActionProcessingError(
            "登记日至股份到账日期间持仓批次发生变化，需人工核对券商实际到账。"
        )
    position = db.scalar(
        select(Position)
        .where(
            Position.account_id == entitlement.account_id,
            Position.instrument_id == entitlement.instrument_id,
        )
        .with_for_update()
    )
    if position is None:
        raise CorporateActionProcessingError("当前持仓不存在，不能自动追加送转股份。")
    if position.quantity != entitlement.quantity_basis:
        raise CorporateActionProcessingError(
            "登记日至股份到账日期间汇总持仓发生变化，需人工核对后再处理送转股份。"
        )
    event = _ensure_event(
        db,
        entitlement=entitlement,
        event_type="share_delivery",
        effective_date=settlement_date,
        quantity_delta=entitlement.share_quantity,
        cash_delta=ZERO,
        evidence={
            "allocation_method": "record_date_lot_pro_rata",
            "scheduled_share_delivery_date": (
                entitlement.share_delivery_date.isoformat()
                if entitlement.share_delivery_date is not None
                else None
            ),
        },
        applied_at=now_china(),
    )
    remaining_delta = entitlement.share_quantity
    for index, snapshot_lot in enumerate(snapshot_lots):
        current_lot = current_by_id[snapshot_lot.source_position_lot_id]
        is_last = index == len(snapshot_lots) - 1
        quantity_delta = (
            remaining_delta
            if is_last
            else (
                entitlement.share_quantity
                * snapshot_lot.remaining_quantity
                / entitlement.quantity_basis
            ).quantize(QUANTITY_QUANT, rounding=ROUND_HALF_UP)
        )
        if quantity_delta == ZERO:
            continue
        before_original = current_lot.original_quantity
        before_remaining = current_lot.remaining_quantity
        before_unit_cost = current_lot.unit_cost
        current_lot.original_quantity += quantity_delta
        current_lot.remaining_quantity += quantity_delta
        current_lot.unit_cost = (
            current_lot.remaining_cost_basis / current_lot.remaining_quantity
        ).quantize(UNIT_COST_QUANT)
        db.add(
            CorporateActionLotAllocation(
                event_id=event.id,
                position_lot_id=current_lot.id,
                quantity_delta=quantity_delta,
                before_original_quantity=before_original,
                after_original_quantity=current_lot.original_quantity,
                before_remaining_quantity=before_remaining,
                after_remaining_quantity=current_lot.remaining_quantity,
                before_unit_cost=before_unit_cost,
                after_unit_cost=current_lot.unit_cost,
                evidence={
                    "position_lot_ledger_snapshot_id": snapshot_lot.id,
                    "record_date_quantity": str(snapshot_lot.remaining_quantity),
                },
            )
        )
        remaining_delta -= quantity_delta
    if remaining_delta != ZERO:
        raise CorporateActionProcessingError("送转股份在持仓批次间分配后未能守恒。")
    position.quantity += entitlement.share_quantity
    position.available_quantity += entitlement.share_quantity
    total_cost_basis = sum(
        (
            lot.remaining_cost_basis
            for lot in current_lots
            if lot.status == "open"
        ),
        ZERO,
    )
    position.average_cost = (
        total_cost_basis / position.quantity
    ).quantize(MONEY_QUANT)
    position.market_value = (position.last_price * position.quantity).quantize(
        MONEY_QUANT
    )
    db.flush()


def _apply_simulated_terminal_cash_settlement(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    ledger_snapshot: PortfolioLedgerSnapshot,
    settlement_date: date,
) -> None:
    if _event_by_type(entitlement, "terminal_cash_settlement") is not None:
        return
    if entitlement.share_quantity != -entitlement.quantity_basis:
        raise CorporateActionProcessingError(
            "终止结算必须注销登记日全部股份，条款数量不守恒。"
        )
    snapshot_lots = list(
        db.scalars(
            select(PositionLotLedgerSnapshot)
            .where(
                PositionLotLedgerSnapshot.ledger_snapshot_id
                == ledger_snapshot.id,
                PositionLotLedgerSnapshot.source_account_id
                == entitlement.account_id,
                PositionLotLedgerSnapshot.instrument_id
                == entitlement.instrument_id,
                PositionLotLedgerSnapshot.status == "open",
                PositionLotLedgerSnapshot.remaining_quantity > ZERO,
            )
            .order_by(
                PositionLotLedgerSnapshot.opened_at,
                PositionLotLedgerSnapshot.source_position_lot_id,
            )
        )
    )
    snapshot_quantity = sum(
        (lot.remaining_quantity for lot in snapshot_lots),
        ZERO,
    )
    if not snapshot_lots or snapshot_quantity != entitlement.quantity_basis:
        raise CorporateActionProcessingError(
            "登记日持仓批次与终止结算数量不一致，不能自动注销证券。"
        )
    current_lots = list(
        db.scalars(
            select(PositionLot)
            .where(
                PositionLot.id.in_(
                    [lot.source_position_lot_id for lot in snapshot_lots]
                )
            )
            .order_by(PositionLot.opened_at, PositionLot.id)
            .with_for_update()
        )
    )
    current_by_id = {lot.id: lot for lot in current_lots}
    if any(
        current_by_id.get(snapshot_lot.source_position_lot_id) is None
        or current_by_id[
            snapshot_lot.source_position_lot_id
        ].remaining_quantity
        != snapshot_lot.remaining_quantity
        or current_by_id[
            snapshot_lot.source_position_lot_id
        ].remaining_cost_basis
        != snapshot_lot.remaining_cost_basis
        for snapshot_lot in snapshot_lots
    ):
        raise CorporateActionProcessingError(
            "登记日至终止结算日期间持仓批次发生变化，必须人工核对实际结果。"
        )
    position = db.scalar(
        select(Position)
        .where(
            Position.account_id == entitlement.account_id,
            Position.instrument_id == entitlement.instrument_id,
        )
        .with_for_update()
    )
    if position is None:
        raise CorporateActionProcessingError("当前持仓不存在，不能自动执行终止结算。")
    if (
        position.quantity != entitlement.quantity_basis
        or position.available_quantity != entitlement.quantity_basis
    ):
        raise CorporateActionProcessingError(
            "当前汇总持仓与登记日权益不同，或仍有冻结/预留数量，不能自动终止结算。"
        )
    account = db.scalar(
        select(Account)
        .where(Account.id == entitlement.account_id)
        .with_for_update()
    )
    if account is None:
        raise CorporateActionProcessingError("公司行动引用的账户已不存在。")
    if account.currency != entitlement.currency:
        raise CorporateActionProcessingError(
            "账户币种与终止结算币种不一致，不能自动入账。"
        )
    movement = db.scalar(
        select(CashMovement).where(
            CashMovement.account_id == account.id,
            CashMovement.reference_type == "corporate_action_entitlement",
            CashMovement.reference_id == entitlement.id,
            CashMovement.movement_type == "terminal_cash_settlement",
        )
    )
    if movement is not None:
        raise CorporateActionProcessingError(
            "终止结算现金已存在但证券注销事件缺失，必须先完成账本核对。"
        )

    event = _ensure_event(
        db,
        entitlement=entitlement,
        event_type="terminal_cash_settlement",
        effective_date=settlement_date,
        quantity_delta=-entitlement.quantity_basis,
        cash_delta=entitlement.net_cash_amount,
        evidence={
            "allocation_method": "record_date_lot_pro_rata",
            "scheduled_settlement_date": (
                entitlement.payable_date.isoformat()
                if entitlement.payable_date is not None
                else None
            ),
            "source_reference": entitlement.terms.get("source_reference"),
            "source_document_id": entitlement.terms.get(
                "source_document_id"
            ),
            "security_disposition": "full_mandatory_retirement",
        },
        applied_at=now_china(),
    )
    remaining_proceeds = entitlement.net_cash_amount
    released_cost_total = ZERO
    realized_total = ZERO
    for index, snapshot_lot in enumerate(snapshot_lots):
        current_lot = current_by_id[snapshot_lot.source_position_lot_id]
        is_last = index == len(snapshot_lots) - 1
        proceeds = (
            remaining_proceeds
            if is_last
            else (
                entitlement.net_cash_amount
                * snapshot_lot.remaining_quantity
                / entitlement.quantity_basis
            ).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        )
        before_original = current_lot.original_quantity
        before_remaining = current_lot.remaining_quantity
        before_unit_cost = current_lot.unit_cost
        released_cost = current_lot.remaining_cost_basis
        realized = (proceeds - released_cost).quantize(
            MONEY_QUANT,
            rounding=ROUND_HALF_UP,
        )
        current_lot.remaining_quantity = ZERO
        current_lot.remaining_cost_basis = ZERO
        current_lot.status = "closed"
        db.add(
            CorporateActionLotAllocation(
                event_id=event.id,
                position_lot_id=current_lot.id,
                quantity_delta=-before_remaining,
                before_original_quantity=before_original,
                after_original_quantity=current_lot.original_quantity,
                before_remaining_quantity=before_remaining,
                after_remaining_quantity=ZERO,
                before_unit_cost=before_unit_cost,
                after_unit_cost=current_lot.unit_cost,
                cost_basis_released=released_cost,
                cash_proceeds=proceeds,
                realized_pnl=realized,
                evidence={
                    "position_lot_ledger_snapshot_id": snapshot_lot.id,
                    "record_date_quantity": str(
                        snapshot_lot.remaining_quantity
                    ),
                    "source_reference": entitlement.terms.get(
                        "source_reference"
                    ),
                },
            )
        )
        remaining_proceeds -= proceeds
        released_cost_total += released_cost
        realized_total += realized
    if remaining_proceeds != ZERO:
        raise CorporateActionProcessingError(
            "终止结算现金在持仓批次间分配后未能守恒。"
        )

    account.cash_balance += entitlement.net_cash_amount
    account.available_cash += entitlement.net_cash_amount
    movement = CashMovement(
        account_id=account.id,
        movement_date=settlement_date,
        occurred_at=now_china(),
        amount=entitlement.net_cash_amount,
        currency=entitlement.currency,
        movement_type="terminal_cash_settlement",
        reference_type="corporate_action_entitlement",
        reference_id=entitlement.id,
        note="模拟账户按权威文件完成证券全量注销与现金终止结算，不视为外部入金。",
    )
    db.add(movement)
    db.flush()
    event.evidence = {
        **event.evidence,
        "cash_movement_id": movement.id,
        "cost_basis_released": str(released_cost_total),
        "tax_lot_realized_pnl": str(realized_total),
    }
    position.quantity = ZERO
    position.available_quantity = ZERO
    position.average_cost = ZERO
    position.market_value = ZERO
    db.flush()


def _ensure_event(
    db: Session,
    *,
    entitlement: CorporateActionEntitlement,
    event_type: str,
    effective_date: date,
    quantity_delta: Decimal,
    cash_delta: Decimal,
    evidence: dict[str, object],
    applied_at: datetime | None,
) -> CorporateActionLedgerEvent:
    existing = _event_by_type(entitlement, event_type)
    if existing is not None:
        return existing
    payload = {
        "entitlement_id": entitlement.id,
        "event_type": event_type,
        "effective_date": effective_date.isoformat(),
        "quantity_delta": str(quantity_delta),
        "cash_delta": str(cash_delta),
        "entitlement_input_hash": entitlement.input_hash,
    }
    event = CorporateActionLedgerEvent(
        entitlement=entitlement,
        event_type=event_type,
        effective_date=effective_date,
        quantity_delta=quantity_delta,
        cash_delta=cash_delta,
        input_hash=_stable_hash(payload),
        evidence={**evidence, **payload},
        applied_at=applied_at,
    )
    db.add(event)
    db.flush()
    return event


def _event_by_type(
    entitlement: CorporateActionEntitlement,
    event_type: str,
) -> CorporateActionLedgerEvent | None:
    return next(
        (event for event in entitlement.events if event.event_type == event_type),
        None,
    )


def _share_rate(action: CorporateAction) -> Decimal:
    split_ratio_value = action.terms.get("split_ratio")
    if split_ratio_value not in (None, ""):
        split_ratio = _term_decimal(action.terms, "split_ratio")
        if split_ratio <= ZERO:
            raise CorporateActionProcessingError("拆并股比例必须大于 0。")
        return split_ratio - Decimal("1")
    total = _term_decimal(action.terms, "stock_dividend_per_share")
    if total > ZERO:
        return total
    return _term_decimal(action.terms, "bonus_share_per_share") + _term_decimal(
        action.terms,
        "capitalization_share_per_share",
    )


def _validate_terminal_action_terms(
    action: CorporateAction,
    *,
    market_currency: str,
) -> None:
    required_text = (
        "source_authority",
        "source_document_id",
        "source_reference",
        "source_published_at",
    )
    if any(not str(action.terms.get(key) or "").strip() for key in required_text):
        raise CorporateActionProcessingError(
            "终止结算缺少权威机构、文件编号、来源地址或发布时间。"
        )
    if (
        action.terms.get("terms_confirmation")
        != "explicit_authoritative_document"
    ):
        raise CorporateActionProcessingError(
            "终止结算条款未完成权威文件显式确认。"
        )
    source_reference = str(action.terms["source_reference"]).strip()
    parsed = urlsplit(source_reference)
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise CorporateActionProcessingError(
            "终止结算权威来源必须是无凭证信息的 HTTPS 地址。"
        )
    try:
        source_published_at = datetime.fromisoformat(
            str(action.terms["source_published_at"])
        )
    except ValueError as exc:
        raise CorporateActionProcessingError(
            "终止结算权威来源发布时间格式无效。"
        ) from exc
    if (
        source_published_at.tzinfo is None
        or source_published_at.utcoffset() is None
    ):
        raise CorporateActionProcessingError(
            "终止结算权威来源发布时间必须包含时区。"
        )
    action_known_at = action.known_at
    if action_known_at.tzinfo is None or action_known_at.utcoffset() is None:
        action_known_at = action_known_at.replace(tzinfo=CHINA_TZ)
    if source_published_at > action_known_at:
        raise CorporateActionProcessingError(
            "终止结算的已知时间早于权威来源发布时间。"
        )
    if action.payable_date is None:
        raise CorporateActionProcessingError("终止结算缺少明确的现金结算日。")
    if action.payable_date < action.ex_date:
        raise CorporateActionProcessingError(
            "终止结算日不能早于证券权益终止生效日。"
        )
    if str(action.terms.get("currency") or "").upper() != market_currency:
        raise CorporateActionProcessingError(
            "终止结算条款币种与证券市场币种不一致。"
        )


def _term_decimal(
    terms: dict[str, object],
    key: str,
    *,
    fallback: Decimal = ZERO,
) -> Decimal:
    value = terms.get(key)
    if value in (None, ""):
        return fallback
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise CorporateActionProcessingError(f"公司行动条款 {key} 不是有效数值。") from exc
    if result < ZERO:
        raise CorporateActionProcessingError(f"公司行动条款 {key} 不能为负数。")
    return result


def _term_date(terms: dict[str, object], key: str) -> date | None:
    value = terms.get(key)
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise CorporateActionProcessingError(f"公司行动条款 {key} 不是有效日期。") from exc


def _stable_hash(payload: Mapping[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def _record_processing_issue(
    db: Session,
    *,
    portfolio_id: str,
    action: CorporateAction,
    market: str,
    symbol: str,
    issue_type: str,
    description: str,
) -> None:
    matches = list(
        db.scalars(
            select(DataQualityIssue).where(
                DataQualityIssue.dataset == "cn_a_corporate_actions",
                DataQualityIssue.provider_code == action.provider_code,
                DataQualityIssue.market == market,
                DataQualityIssue.symbol == symbol,
                DataQualityIssue.issue_type == issue_type,
                DataQualityIssue.issue_date == action.ex_date,
                DataQualityIssue.status == "OPEN",
            )
        )
    )
    if any(
        issue.evidence.get("portfolio_id") == portfolio_id
        and issue.evidence.get("source_hash") == action.source_hash
        for issue in matches
    ):
        return
    db.add(
        DataQualityIssue(
            dataset="cn_a_corporate_actions",
            provider_code=action.provider_code,
            market=market,
            symbol=symbol,
            issue_type=issue_type,
            severity="error",
            issue_date=action.ex_date,
            description=description,
            evidence={
                "portfolio_id": portfolio_id,
                "corporate_action_id": action.id,
                "source_event_id": action.source_event_id,
                "source_hash": action.source_hash,
                "record_date": (
                    action.record_date.isoformat()
                    if action.record_date is not None
                    else None
                ),
            },
            status="OPEN",
        )
    )
