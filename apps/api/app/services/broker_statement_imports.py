from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from typing import Any, TypedDict, cast
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.connectors.futu_opend_cash_flow import (
    ADAPTER_VERSION as FUTU_OPEND_ADAPTER_VERSION,
)
from app.connectors.futu_opend_cash_flow import (
    FutuOpenDCashFlowParseError,
    convert_futu_opend_cash_dividend,
    parse_futu_opend_cash_flow_csv,
)
from app.connectors.ibkr_flex import (
    ADAPTER_VERSION as IBKR_FLEX_ADAPTER_VERSION,
)
from app.connectors.ibkr_flex import (
    IbkrFlexParseError,
    convert_ibkr_flex_corporate_actions,
)
from app.core.time import now_china
from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    record_standard_data_import,
    require_standard_data_admission,
)
from app.models import (
    Account,
    AccountLedgerSnapshot,
    BrokerStatementEntry,
    BrokerStatementImport,
    CashMovement,
    CorporateActionBrokerSettlement,
    CorporateActionEntitlement,
    FxRateLedgerSnapshot,
    Instrument,
    Market,
    Order,
    OrderPlan,
    Portfolio,
    PortfolioLedgerSnapshot,
    PositionLedgerSnapshot,
    Trade,
)
from app.models.portfolio import EXTERNAL_FACT_ACCOUNT_TYPE
from app.schemas.broker_statement import (
    BrokerStatementImportCreate,
    FutuOpenDCashDividendImportCreate,
    FutuOpenDCashFlowPreviewRead,
    FutuOpenDCashFlowPreviewRowRead,
    IbkrFlexCorporateActionImportCreate,
)
from app.services.auth import write_audit
from app.services.fx_rates import FxRateError, resolve_fx_rate_selection
from app.services.market import get_instrument_by_market_symbol

SOURCE_FORMAT = "wealthquant-broker-history-csv-v1"
IMPORT_MODEL_VERSION = "broker-statement-import-v2"
CHINA_TZ = ZoneInfo("Asia/Shanghai")
ZERO = Decimal("0")
ONE = Decimal("1")
MONEY_QUANT = Decimal("0.0001")
PRICE_QUANT = Decimal("0.0001")
QUANTITY_QUANT = Decimal("0.0001")
MAX_ROWS = 5_000
SUPPORTED_RECORD_TYPES = {
    "balance",
    "position",
    "trade",
    "cash_flow",
    "corporate_action",
}
SUPPORTED_CASH_FLOW_TYPES = {"deposit", "withdrawal"}
REQUIRED_COLUMNS = {"record_type", "record_date", "currency"}

TEMPLATE_COLUMNS = [
    "record_type",
    "record_date",
    "currency",
    "external_id",
    "traded_at",
    "cash_flow_type",
    "market",
    "symbol",
    "side",
    "quantity",
    "available_quantity",
    "price",
    "average_cost",
    "last_price",
    "market_value",
    "commission",
    "tax",
    "transfer_fee",
    "other_fee",
    "amount",
    "cash_balance",
    "available_cash",
    "corporate_action_type",
    "entitlement_id",
    "gross_cash_amount",
    "cash_in_lieu",
    "share_quantity_delta",
]


class ParsedEntry(TypedDict):
    row_number: int
    record_type: str
    record_date: date
    source_row_hash: str
    raw_data: dict[str, object]
    normalized_data: dict[str, object]
    findings: list[dict[str, object]]


class ParsedStatement(TypedDict):
    entries: list[ParsedEntry]
    findings: list[dict[str, object]]
    has_blocking: bool
    period_start: date
    period_end: date
    snapshot_count: int
    trade_count: int
    cash_flow_count: int
    corporate_action_count: int
    summary: dict[str, object]


class BrokerStatementImportError(ValueError):
    pass


def statement_template() -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=TEMPLATE_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerow(
        {
            "record_type": "balance",
            "record_date": "2026-01-02",
            "currency": "CNY",
            "cash_balance": "50000.00",
            "available_cash": "50000.00",
        }
    )
    writer.writerow(
        {
            "record_type": "position",
            "record_date": "2026-01-02",
            "currency": "CNY",
            "market": "CN",
            "symbol": "510300.SH",
            "quantity": "1000",
            "available_quantity": "1000",
            "average_cost": "3.8500",
            "last_price": "3.9200",
            "market_value": "3920.00",
        }
    )
    writer.writerow(
        {
            "record_type": "trade",
            "record_date": "2026-01-05",
            "currency": "CNY",
            "external_id": "execution-001",
            "traded_at": "2026-01-05T10:15:00+08:00",
            "market": "CN",
            "symbol": "510300.SH",
            "side": "buy",
            "quantity": "100",
            "price": "3.9000",
            "commission": "5.00",
            "tax": "0",
            "other_fee": "0",
        }
    )
    writer.writerow(
        {
            "record_type": "cash_flow",
            "record_date": "2026-01-05",
            "currency": "CNY",
            "external_id": "cash-001",
            "cash_flow_type": "deposit",
            "amount": "10000.00",
        }
    )
    writer.writerow(
        {
            "record_type": "corporate_action",
            "record_date": "2026-01-06",
            "currency": "CNY",
            "external_id": "corporate-action-001",
            "corporate_action_type": "cash_dividend",
            "market": "CN",
            "symbol": "510300.SH",
            "gross_cash_amount": "100.00",
            "tax": "20.00",
            "cash_in_lieu": "0",
            "share_quantity_delta": "0",
        }
    )
    return output.getvalue()


def create_broker_statement_import(
    db: Session,
    *,
    user_id: str,
    payload: BrokerStatementImportCreate,
    source_sha256_override: str | None = None,
    source_metadata: dict[str, object] | None = None,
    source_format_override: str | None = None,
) -> BrokerStatementImport:
    portfolio = db.scalar(
        select(Portfolio).where(
            Portfolio.id == payload.portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    if portfolio is None:
        raise BrokerStatementImportError("未找到投资组合。")
    account = db.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.portfolio_id == portfolio.id,
        )
    )
    if account is None:
        raise BrokerStatementImportError("未找到该组合下的账本账户。")

    try:
        admission = require_standard_data_admission("broker_statement_facts", db=db)
    except DataSourceNotAdmittedError as error:
        raise BrokerStatementImportError(str(error)) from error

    normalized_content = payload.csv_content.replace("\r\n", "\n").replace("\r", "\n")
    source_sha256 = (
        source_sha256_override or hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()
    )
    existing_by_key = db.scalar(
        select(BrokerStatementImport)
        .options(selectinload(BrokerStatementImport.entries))
        .where(
            BrokerStatementImport.user_id == user_id,
            BrokerStatementImport.idempotency_key == payload.idempotency_key,
        )
    )
    if existing_by_key is not None:
        if (
            existing_by_key.account_id != account.id
            or existing_by_key.source_sha256 != source_sha256
        ):
            raise BrokerStatementImportError("该幂等键已用于另一份历史账单。")
        return existing_by_key
    existing_by_source = db.scalar(
        select(BrokerStatementImport)
        .options(selectinload(BrokerStatementImport.entries))
        .where(
            BrokerStatementImport.user_id == user_id,
            BrokerStatementImport.account_id == account.id,
            BrokerStatementImport.source_sha256 == source_sha256,
        )
    )
    if existing_by_source is not None:
        return existing_by_source

    parsed = _parse_statement(
        db,
        account=account,
        portfolio=portfolio,
        csv_content=normalized_content,
    )
    statement_import = BrokerStatementImport(
        user_id=user_id,
        portfolio_id=portfolio.id,
        account_id=account.id,
        broker_type=payload.broker_type.strip().lower(),
        environment=payload.environment.strip().lower(),
        external_account_id=_optional_string(payload.external_account_id),
        source_format=source_format_override or payload.source_format,
        source_file_name=PurePath(payload.source_file_name).name,
        source_sha256=source_sha256,
        idempotency_key=payload.idempotency_key,
        status="review" if not parsed["has_blocking"] else "blocked",
        review_version=0,
        period_start=parsed["period_start"],
        period_end=parsed["period_end"],
        currency=account.currency,
        row_count=len(parsed["entries"]),
        snapshot_count=parsed["snapshot_count"],
        trade_count=parsed["trade_count"],
        cash_flow_count=parsed["cash_flow_count"],
        corporate_action_count=parsed["corporate_action_count"],
        summary={**parsed["summary"], **(source_metadata or {})},
        findings=parsed["findings"],
    )
    for item in parsed["entries"]:
        statement_import.entries.append(
            BrokerStatementEntry(
                row_number=int(item["row_number"]),
                record_type=str(item["record_type"]),
                record_date=item["record_date"],
                source_row_hash=str(item["source_row_hash"]),
                raw_data=item["raw_data"],
                normalized_data=item["normalized_data"],
                findings=item["findings"],
            )
        )
    db.add(statement_import)
    db.flush()
    write_audit(
        db,
        action="brokers.statement_import_created",
        entity_type="broker_statement_import",
        entity_id=statement_import.id,
        user_id=user_id,
        message="已解析券商账单并生成待审导入批次。",
        details={
            "portfolio_id": portfolio.id,
            "account_id": account.id,
            "source_sha256": source_sha256,
            "status": statement_import.status,
            "row_count": statement_import.row_count,
            "snapshot_count": statement_import.snapshot_count,
            "trade_count": statement_import.trade_count,
            "cash_flow_count": statement_import.cash_flow_count,
            "corporate_action_count": statement_import.corporate_action_count,
        },
    )
    record_standard_data_import(db, admission, source_sha256)
    db.flush()
    db.refresh(statement_import)
    return statement_import


def create_ibkr_flex_corporate_action_import(
    db: Session,
    *,
    user_id: str,
    payload: IbkrFlexCorporateActionImportCreate,
) -> BrokerStatementImport:
    try:
        conversion = convert_ibkr_flex_corporate_actions(
            content=payload.content,
            content_format=payload.content_format,
            market=payload.market,
            expected_external_account_id=payload.external_account_id,
            entitlement_id=payload.entitlement_id,
        )
    except IbkrFlexParseError as exc:
        raise BrokerStatementImportError(str(exc)) from exc
    return create_broker_statement_import(
        db,
        user_id=user_id,
        payload=BrokerStatementImportCreate(
            portfolio_id=payload.portfolio_id,
            account_id=payload.account_id,
            broker_type="ibkr",
            environment=payload.environment,
            external_account_id=conversion.external_account_id,
            source_file_name=payload.source_file_name,
            csv_content=conversion.csv_content,
            idempotency_key=payload.idempotency_key,
        ),
        source_sha256_override=conversion.source_sha256,
        source_format_override=IBKR_FLEX_ADAPTER_VERSION,
        source_metadata={
            "source_adapter": conversion.source_metadata,
            "normalized_contract": SOURCE_FORMAT,
        },
    )


def preview_futu_opend_cash_flow(
    *,
    content: str,
) -> FutuOpenDCashFlowPreviewRead:
    try:
        source = parse_futu_opend_cash_flow_csv(content)
    except FutuOpenDCashFlowParseError as exc:
        raise BrokerStatementImportError(str(exc)) from exc
    return FutuOpenDCashFlowPreviewRead(
        adapter_version=FUTU_OPEND_ADAPTER_VERSION,
        source_sha256=source.source_sha256,
        source_row_count=len(source.rows),
        rows=[
            FutuOpenDCashFlowPreviewRowRead(
                row_number=row.row_number,
                cashflow_id=row.cashflow_id,
                clearing_date=row.clearing_date,
                settlement_date=row.settlement_date,
                currency=row.currency,
                cashflow_type=row.cashflow_type,
                cashflow_direction=row.cashflow_direction,
                cashflow_amount=row.cashflow_amount,
                cashflow_remark=row.cashflow_remark,
            )
            for row in source.rows
        ],
    )


def create_futu_opend_cash_dividend_import(
    db: Session,
    *,
    user_id: str,
    payload: FutuOpenDCashDividendImportCreate,
) -> BrokerStatementImport:
    entitlement = db.scalar(
        select(CorporateActionEntitlement).where(
            CorporateActionEntitlement.id == payload.entitlement_id,
            CorporateActionEntitlement.user_id == user_id,
            CorporateActionEntitlement.portfolio_id == payload.portfolio_id,
            CorporateActionEntitlement.account_id == payload.account_id,
            CorporateActionEntitlement.execution_mode == "broker_expected",
        )
    )
    if entitlement is None:
        raise BrokerStatementImportError("未找到该账户下可由券商结算的公司行动权益。")
    if entitlement.status != "awaiting_broker":
        raise BrokerStatementImportError("只有等待券商实际结果的公司行动权益可以导入。")
    if entitlement.gross_cash_amount <= ZERO:
        raise BrokerStatementImportError("富途 OpenD 首版只处理具有现金股息的权益。")
    if entitlement.share_quantity != ZERO:
        raise BrokerStatementImportError(
            "富途 OpenD 资金流水不能证明送股或拆并股到账，请改用完整券商报表。"
        )
    instrument = db.get(Instrument, entitlement.instrument_id)
    if instrument is None:
        raise BrokerStatementImportError("公司行动权益引用的证券已不存在。")
    market = db.get(Market, instrument.market_id)
    if market is None:
        raise BrokerStatementImportError("公司行动权益引用的市场已不存在。")
    try:
        source = parse_futu_opend_cash_flow_csv(payload.content)
        conversion = convert_futu_opend_cash_dividend(
            source=source,
            gross_cashflow_ids=payload.gross_cashflow_ids,
            tax_cashflow_ids=payload.tax_cashflow_ids,
            external_account_id=payload.external_account_id,
            entitlement_id=entitlement.id,
            market=market.code,
            symbol=instrument.symbol,
            corporate_action_type=entitlement.action_type,
        )
    except FutuOpenDCashFlowParseError as exc:
        raise BrokerStatementImportError(str(exc)) from exc
    return create_broker_statement_import(
        db,
        user_id=user_id,
        payload=BrokerStatementImportCreate(
            portfolio_id=payload.portfolio_id,
            account_id=payload.account_id,
            broker_type="futu",
            environment=payload.environment,
            external_account_id=payload.external_account_id,
            source_file_name=payload.source_file_name,
            csv_content=conversion.csv_content,
            idempotency_key=payload.idempotency_key,
        ),
        source_sha256_override=conversion.source_sha256,
        source_format_override=FUTU_OPEND_ADAPTER_VERSION,
        source_metadata={
            "source_adapter": conversion.source_metadata,
            "normalized_contract": SOURCE_FORMAT,
        },
    )


def list_broker_statement_imports(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
) -> list[BrokerStatementImport]:
    statement = (
        select(BrokerStatementImport)
        .where(BrokerStatementImport.user_id == user_id)
        .order_by(BrokerStatementImport.created_at.desc())
    )
    if portfolio_id is not None:
        statement = statement.where(BrokerStatementImport.portfolio_id == portfolio_id)
    return list(db.scalars(statement))


def get_broker_statement_import(
    db: Session,
    *,
    user_id: str,
    statement_import_id: str,
    include_entries: bool = False,
) -> BrokerStatementImport:
    statement = select(BrokerStatementImport).where(
        BrokerStatementImport.id == statement_import_id,
        BrokerStatementImport.user_id == user_id,
    )
    if include_entries:
        statement = statement.options(selectinload(BrokerStatementImport.entries))
    statement_import = db.scalar(statement)
    if statement_import is None:
        raise BrokerStatementImportError("未找到历史账单导入批次。")
    return statement_import


def apply_broker_statement_import(
    db: Session,
    *,
    user_id: str,
    statement_import_id: str,
    expected_review_version: int,
    reason: str,
) -> BrokerStatementImport:
    statement_import = db.scalar(
        select(BrokerStatementImport)
        .options(selectinload(BrokerStatementImport.entries))
        .where(
            BrokerStatementImport.id == statement_import_id,
            BrokerStatementImport.user_id == user_id,
        )
        .with_for_update()
    )
    if statement_import is None:
        raise BrokerStatementImportError("未找到历史账单导入批次。")
    if statement_import.status == "applied":
        return statement_import
    if statement_import.status != "review":
        raise BrokerStatementImportError("只有校验通过的待审账单可以应用。")
    if statement_import.review_version != expected_review_version:
        raise BrokerStatementImportError("账单审查版本已变化，请刷新后重试。")
    normalized_reason = reason.strip()
    if len(normalized_reason) < 10:
        raise BrokerStatementImportError("应用理由至少需要 10 个字。")

    portfolio = db.scalar(
        select(Portfolio).where(
            Portfolio.id == statement_import.portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    account = db.scalar(
        select(Account).where(
            Account.id == statement_import.account_id,
            Account.portfolio_id == statement_import.portfolio_id,
        )
    )
    if portfolio is None or account is None:
        raise BrokerStatementImportError("账单对应的组合或账户已不存在。")
    if account.account_type == EXTERNAL_FACT_ACCOUNT_TYPE:
        raise BrokerStatementImportError("真实账本账户须从外部事实对账入口确认。")
    snapshot_dates = sorted(
        {entry.record_date for entry in statement_import.entries if entry.record_type == "balance"}
    )
    existing_dates = (
        set(
            db.scalars(
                select(PortfolioLedgerSnapshot.snapshot_date).where(
                    PortfolioLedgerSnapshot.portfolio_id == portfolio.id,
                    PortfolioLedgerSnapshot.snapshot_date.in_(snapshot_dates),
                )
            )
        )
        if snapshot_dates
        else set()
    )
    if existing_dates:
        formatted = "、".join(item.isoformat() for item in sorted(existing_dates))
        raise BrokerStatementImportError(
            f"以下日期已有正式账本快照，不能用历史导入覆盖：{formatted}。"
        )

    entries_by_date: dict[date, list[BrokerStatementEntry]] = defaultdict(list)
    for entry in statement_import.entries:
        entries_by_date[entry.record_date].append(entry)
    for entry in statement_import.entries:
        if entry.record_type == "trade":
            _materialize_trade(
                db,
                statement_import=statement_import,
                entry=entry,
                account=account,
            )
        elif entry.record_type == "cash_flow":
            _materialize_cash_flow(db, statement_import=statement_import, entry=entry)
        elif entry.record_type == "corporate_action":
            from app.services.corporate_actions import (
                CorporateActionProcessingError,
                apply_broker_statement_corporate_action,
            )

            try:
                apply_broker_statement_corporate_action(
                    db,
                    statement_import=statement_import,
                    entry=entry,
                )
            except CorporateActionProcessingError as exc:
                raise BrokerStatementImportError(str(exc)) from exc
    db.flush()

    snapshot_ids: list[str] = []
    for snapshot_date in snapshot_dates:
        snapshot = _materialize_snapshot(
            db,
            statement_import=statement_import,
            portfolio=portfolio,
            account=account,
            snapshot_date=snapshot_date,
            entries=entries_by_date[snapshot_date],
        )
        snapshot_ids.append(snapshot.id)

    statement_import.status = "applied"
    statement_import.review_version += 1
    statement_import.decision_reason = normalized_reason
    statement_import.decided_at = now_china()
    statement_import.applied_snapshot_ids = snapshot_ids
    write_audit(
        db,
        action="brokers.statement_import_applied",
        entity_type="broker_statement_import",
        entity_id=statement_import.id,
        user_id=user_id,
        message="已应用经审查的历史券商账单并生成不可变历史账本。",
        details={
            "portfolio_id": portfolio.id,
            "account_id": account.id,
            "source_sha256": statement_import.source_sha256,
            "snapshot_ids": snapshot_ids,
            "reason": normalized_reason,
        },
    )
    db.flush()
    db.refresh(statement_import)
    return statement_import


def reject_broker_statement_import(
    db: Session,
    *,
    user_id: str,
    statement_import_id: str,
    expected_review_version: int,
    reason: str,
) -> BrokerStatementImport:
    statement_import = db.scalar(
        select(BrokerStatementImport)
        .where(
            BrokerStatementImport.id == statement_import_id,
            BrokerStatementImport.user_id == user_id,
        )
        .with_for_update()
    )
    if statement_import is None:
        raise BrokerStatementImportError("未找到历史账单导入批次。")
    if statement_import.status == "rejected":
        return statement_import
    if statement_import.status == "applied":
        raise BrokerStatementImportError("已应用的历史账单不能驳回。")
    if statement_import.review_version != expected_review_version:
        raise BrokerStatementImportError("账单审查版本已变化，请刷新后重试。")
    normalized_reason = reason.strip()
    if len(normalized_reason) < 10:
        raise BrokerStatementImportError("驳回理由至少需要 10 个字。")
    statement_import.status = "rejected"
    statement_import.review_version += 1
    statement_import.decision_reason = normalized_reason
    statement_import.decided_at = now_china()
    write_audit(
        db,
        action="brokers.statement_import_rejected",
        entity_type="broker_statement_import",
        entity_id=statement_import.id,
        user_id=user_id,
        message="已驳回历史券商账单导入。",
        details={"reason": normalized_reason},
    )
    db.flush()
    db.refresh(statement_import)
    return statement_import


def parse_statement_for_reconciliation(
    db: Session, *, account: Account, portfolio: Portfolio, csv_content: str, max_rows: int
) -> ParsedStatement:
    """复用历史 CSV 的行校验、身份解析和逐日守恒检查。"""
    return _parse_statement(
        db, account=account, portfolio=portfolio, csv_content=csv_content, max_rows=max_rows
    )


def parse_manual_activity(
    db: Session, *, account: Account, csv_content: str, max_rows: int
) -> ParsedStatement:
    return _parse_statement(
        db,
        account=account,
        portfolio=account.portfolio,
        csv_content=csv_content,
        max_rows=max_rows,
        manual_activity=True,
    )


def _parse_statement(
    db: Session,
    *,
    account: Account,
    portfolio: Portfolio,
    csv_content: str,
    max_rows: int = MAX_ROWS,
    manual_activity: bool = False,
) -> ParsedStatement:
    try:
        reader = csv.DictReader(io.StringIO(csv_content))
    except csv.Error as exc:
        raise BrokerStatementImportError("CSV 无法解析。") from exc
    if reader.fieldnames is None:
        raise BrokerStatementImportError("CSV 缺少表头。")
    fieldnames = [str(item).strip() for item in reader.fieldnames]
    if len(fieldnames) != len(set(fieldnames)):
        raise BrokerStatementImportError("CSV 表头包含重复字段。")
    missing = REQUIRED_COLUMNS - set(fieldnames)
    if missing:
        raise BrokerStatementImportError(f"CSV 缺少必填字段：{'、'.join(sorted(missing))}。")

    entries: list[ParsedEntry] = []
    findings: list[dict[str, object]] = []
    content_hash_rows: dict[str, int] = {}
    external_ids: dict[tuple[str, str], int] = {}
    instrument_cache: dict[tuple[str, str, date], Any] = {}
    now = now_china()
    for row_number, raw in enumerate(reader, start=2):
        if row_number - 1 > max_rows:
            raise BrokerStatementImportError(f"单次最多导入 {max_rows} 条账单记录。")
        raw_data = {
            key.strip(): (value or "").strip() for key, value in raw.items() if key is not None
        }
        if not any(raw_data.values()):
            continue
        row_findings: list[dict[str, object]] = []
        record_type = raw_data.get("record_type", "").lower()
        if record_type not in SUPPORTED_RECORD_TYPES:
            _finding(
                row_findings,
                code="unsupported_record_type",
                severity="blocking",
                row_number=row_number,
                message=(
                    "record_type 仅支持 balance、position、trade、cash_flow、corporate_action。"
                ),
            )
        record_date = _parse_date(
            raw_data.get("record_date", ""),
            row_number=row_number,
            findings=row_findings,
        )
        currency = raw_data.get("currency", "").upper()
        if currency != account.currency:
            _finding(
                row_findings,
                code="currency_mismatch",
                severity="blocking",
                row_number=row_number,
                message=f"记录币种必须与账户币种 {account.currency} 一致。",
            )
        normalized: dict[str, object] = {
            "record_type": record_type,
            "record_date": record_date.isoformat(),
            "currency": currency,
        }
        instrument = None
        if record_type in {"position", "trade", "corporate_action"}:
            market = raw_data.get("market", "").upper()
            symbol = raw_data.get("symbol", "").upper()
            if not market or not symbol:
                _finding(
                    row_findings,
                    code="missing_instrument",
                    severity="blocking",
                    row_number=row_number,
                    message="持仓、成交和公司行动记录必须提供 market 与 symbol。",
                )
            else:
                key = (market, symbol, record_date)
                instrument = instrument_cache.get(key)
                if instrument is None:
                    instrument = get_instrument_by_market_symbol(
                        db,
                        market,
                        symbol,
                        as_of=record_date,
                    )
                    if instrument is not None:
                        instrument_cache[key] = instrument
                if instrument is None:
                    _finding(
                        row_findings,
                        code="instrument_not_found",
                        severity="blocking",
                        row_number=row_number,
                        message=f"无法按 {record_date} 解析证券 {market}:{symbol}。",
                    )
                elif instrument.market.currency != account.currency:
                    _finding(
                        row_findings,
                        code="instrument_currency_mismatch",
                        severity="blocking",
                        row_number=row_number,
                        message=(
                            f"{market}:{symbol} 的结算币种 "
                            f"{instrument.market.currency} 与账户不一致。"
                        ),
                    )
                else:
                    normalized.update(
                        {
                            "instrument_id": instrument.id,
                            "market": instrument.market.code,
                            "symbol": instrument.symbol,
                        }
                    )
        if record_type == "balance":
            cash_balance = _decimal(
                raw_data.get("cash_balance", ""),
                field="cash_balance",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            available_cash = _decimal(
                raw_data.get("available_cash", ""),
                field="available_cash",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            if available_cash > cash_balance:
                _finding(
                    row_findings,
                    code="available_cash_exceeds_cash_balance",
                    severity="blocking",
                    row_number=row_number,
                    message="available_cash 不能大于 cash_balance。",
                )
            normalized["cash_balance"] = str(cash_balance.quantize(MONEY_QUANT))
            normalized["available_cash"] = str(available_cash.quantize(MONEY_QUANT))
        elif record_type == "position":
            quantity = _decimal(
                raw_data.get("quantity", ""),
                field="quantity",
                row_number=row_number,
                findings=row_findings,
                positive=True,
            )
            available_quantity = _decimal(
                raw_data.get("available_quantity", ""),
                field="available_quantity",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            average_cost = _decimal(
                raw_data.get("average_cost", ""),
                field="average_cost",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            last_price = _decimal(
                raw_data.get("last_price", ""),
                field="last_price",
                row_number=row_number,
                findings=row_findings,
                positive=True,
            )
            market_value = _decimal(
                raw_data.get("market_value", ""),
                field="market_value",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            if available_quantity > quantity:
                _finding(
                    row_findings,
                    code="available_quantity_exceeds_quantity",
                    severity="blocking",
                    row_number=row_number,
                    message="available_quantity 不能大于 quantity。",
                )
            expected_market_value = (quantity * last_price).quantize(MONEY_QUANT)
            if market_value != expected_market_value:
                _finding(
                    row_findings,
                    code="market_value_mismatch",
                    severity="blocking",
                    row_number=row_number,
                    message=(
                        f"market_value 应等于 quantity × last_price，期望 {expected_market_value}。"
                    ),
                )
            normalized.update(
                {
                    "quantity": str(quantity.quantize(QUANTITY_QUANT)),
                    "available_quantity": str(available_quantity.quantize(QUANTITY_QUANT)),
                    "average_cost": str(average_cost.quantize(PRICE_QUANT)),
                    "last_price": str(last_price.quantize(PRICE_QUANT)),
                    "market_value": str(market_value.quantize(MONEY_QUANT)),
                }
            )
        elif record_type == "trade":
            external_id = raw_data.get("external_id", "")
            if not external_id:
                _finding(
                    row_findings,
                    code="missing_execution_id",
                    severity="blocking",
                    row_number=row_number,
                    message="成交记录必须提供券商 execution external_id。",
                )
            side = raw_data.get("side", "").lower()
            if side not in {"buy", "sell"}:
                _finding(
                    row_findings,
                    code="invalid_side",
                    severity="blocking",
                    row_number=row_number,
                    message="side 仅支持 buy 或 sell。",
                )
            traded_at = _parse_datetime(
                raw_data.get("traded_at", ""),
                row_number=row_number,
                findings=row_findings,
            )
            if traded_at.astimezone(CHINA_TZ).date() != record_date:
                _finding(
                    row_findings,
                    code="trade_date_mismatch",
                    severity="blocking",
                    row_number=row_number,
                    message="traded_at 的本地日期必须等于 record_date。",
                )
            quantity = _decimal(
                raw_data.get("quantity", ""),
                field="quantity",
                row_number=row_number,
                findings=row_findings,
                positive=True,
            )
            price = _decimal(
                raw_data.get("price", ""),
                field="price",
                row_number=row_number,
                findings=row_findings,
                positive=True,
            )
            commission = _decimal(
                raw_data.get("commission", "0") or "0",
                field="commission",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            tax = _decimal(
                raw_data.get("tax", "0") or "0",
                field="tax",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            transfer_fee = _decimal(
                raw_data.get("transfer_fee", "0") or "0",
                field="transfer_fee",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            other_fee = _decimal(
                raw_data.get("other_fee", "0") or "0",
                field="other_fee",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            gross_amount = (quantity * price).quantize(MONEY_QUANT)
            fee = (commission + tax + transfer_fee + other_fee).quantize(MONEY_QUANT)
            net_cash_effect = (
                -(gross_amount + fee) if side == "buy" else gross_amount - fee
            ).quantize(MONEY_QUANT)
            normalized.update(
                {
                    "external_id": external_id,
                    "traded_at": traded_at.isoformat(),
                    "side": side,
                    "quantity": str(quantity.quantize(QUANTITY_QUANT)),
                    "price": str(price.quantize(PRICE_QUANT)),
                    "gross_amount": str(gross_amount),
                    "commission": str(commission.quantize(MONEY_QUANT)),
                    "tax": str(tax.quantize(MONEY_QUANT)),
                    "transfer_fee": str(transfer_fee.quantize(MONEY_QUANT)),
                    "other_fee": str(other_fee.quantize(MONEY_QUANT)),
                    "fee": str(fee),
                    "net_cash_effect": str(net_cash_effect),
                }
            )
            _check_external_id(
                external_ids,
                record_type="trade",
                external_id=external_id,
                row_number=row_number,
                findings=row_findings,
            )
        elif record_type == "cash_flow":
            external_id = raw_data.get("external_id", "")
            cash_flow_type = raw_data.get("cash_flow_type", "").lower()
            occurred_at_raw = raw_data.get("traded_at", "")
            occurred_at = (
                _parse_datetime(
                    occurred_at_raw,
                    row_number=row_number,
                    findings=row_findings,
                )
                if occurred_at_raw
                else None
            )
            if occurred_at is not None and occurred_at.astimezone(CHINA_TZ).date() != record_date:
                _finding(
                    row_findings,
                    code="cash_flow_date_mismatch",
                    severity="blocking",
                    row_number=row_number,
                    message="资金流水时间的本地日期必须等于 record_date。",
                )
            if not external_id:
                _finding(
                    row_findings,
                    code="missing_cash_flow_id",
                    severity="blocking",
                    row_number=row_number,
                    message="资金流水必须提供 external_id。",
                )
            if cash_flow_type not in SUPPORTED_CASH_FLOW_TYPES:
                _finding(
                    row_findings,
                    code="unsupported_cash_flow_type",
                    severity="blocking",
                    row_number=row_number,
                    message="首版只支持 deposit 与 withdrawal 外部资金流。",
                )
            amount = _decimal(
                raw_data.get("amount", ""),
                field="amount",
                row_number=row_number,
                findings=row_findings,
            )
            if cash_flow_type == "deposit" and amount <= ZERO:
                _finding(
                    row_findings,
                    code="invalid_deposit_amount",
                    severity="blocking",
                    row_number=row_number,
                    message="deposit 金额必须大于 0。",
                )
            if cash_flow_type == "withdrawal" and amount >= ZERO:
                _finding(
                    row_findings,
                    code="invalid_withdrawal_amount",
                    severity="blocking",
                    row_number=row_number,
                    message="withdrawal 金额必须小于 0。",
                )
            normalized.update(
                {
                    "external_id": external_id,
                    "cash_flow_type": cash_flow_type,
                    "occurred_at": (occurred_at.isoformat() if occurred_at is not None else None),
                    "amount": str(amount.quantize(MONEY_QUANT)),
                }
            )
            _check_external_id(
                external_ids,
                record_type="cash_flow",
                external_id=external_id,
                row_number=row_number,
                findings=row_findings,
            )
        elif record_type == "corporate_action":
            external_id = raw_data.get("external_id", "")
            action_type = raw_data.get("corporate_action_type", "").lower()
            if not external_id:
                _finding(
                    row_findings,
                    code="missing_corporate_action_event_id",
                    severity="blocking",
                    row_number=row_number,
                    message="公司行动实际结算必须提供券商唯一 external_id。",
                )
            if not action_type or len(action_type) > 40:
                _finding(
                    row_findings,
                    code="invalid_corporate_action_type",
                    severity="blocking",
                    row_number=row_number,
                    message="corporate_action_type 必须是长度不超过 40 的稳定类型。",
                )
            gross_cash = _decimal(
                raw_data.get("gross_cash_amount", "0") or "0",
                field="gross_cash_amount",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            tax = _decimal(
                raw_data.get("tax", "0") or "0",
                field="tax",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            cash_in_lieu = _decimal(
                raw_data.get("cash_in_lieu", "0") or "0",
                field="cash_in_lieu",
                row_number=row_number,
                findings=row_findings,
                nonnegative=True,
            )
            share_quantity_delta = _decimal(
                raw_data.get("share_quantity_delta", "0") or "0",
                field="share_quantity_delta",
                row_number=row_number,
                findings=row_findings,
            )
            if tax > gross_cash:
                _finding(
                    row_findings,
                    code="corporate_action_tax_exceeds_gross",
                    severity="blocking",
                    row_number=row_number,
                    message="公司行动实际预扣税不能高于税前现金。",
                )
            actual_net_cash = (gross_cash - tax + cash_in_lieu).quantize(MONEY_QUANT)
            if actual_net_cash == ZERO and share_quantity_delta == ZERO:
                _finding(
                    row_findings,
                    code="empty_corporate_action_settlement",
                    severity="blocking",
                    row_number=row_number,
                    message="公司行动实际结算必须包含现金或股份变化。",
                )
            normalized.update(
                {
                    "external_id": external_id,
                    "corporate_action_type": action_type,
                    "actual_gross_cash": str(gross_cash.quantize(MONEY_QUANT)),
                    "actual_tax": str(tax.quantize(MONEY_QUANT)),
                    "actual_cash_in_lieu": str(cash_in_lieu.quantize(MONEY_QUANT)),
                    "actual_net_cash": str(actual_net_cash),
                    "actual_share_quantity": str(share_quantity_delta.quantize(QUANTITY_QUANT)),
                }
            )
            explicit_entitlement_id = raw_data.get("entitlement_id", "")
            if instrument is not None:
                entitlement, match_basis = _match_corporate_action_entitlement(
                    db,
                    account_id=account.id,
                    instrument_id=instrument.id,
                    settlement_date=record_date,
                    gross_cash=gross_cash,
                    tax=tax,
                    cash_in_lieu=cash_in_lieu,
                    share_quantity=share_quantity_delta,
                    explicit_entitlement_id=explicit_entitlement_id,
                )
                if entitlement is None:
                    manual_without_reference = manual_activity and not explicit_entitlement_id
                    _finding(
                        row_findings,
                        code="corporate_action_entitlement_not_matched",
                        severity="warning" if manual_without_reference else "blocking",
                        row_number=row_number,
                        message=match_basis,
                    )
                else:
                    normalized["matched_entitlement_id"] = entitlement.id
                    normalized["match_basis"] = match_basis
            _check_external_id(
                external_ids,
                record_type="corporate_action",
                external_id=external_id,
                row_number=row_number,
                findings=row_findings,
            )

        canonical_raw = json.dumps(
            raw_data,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        content_hash = hashlib.sha256(canonical_raw.encode("utf-8")).hexdigest()
        if content_hash in content_hash_rows:
            _finding(
                row_findings,
                code="duplicate_row",
                severity="blocking",
                row_number=row_number,
                message=f"与第 {content_hash_rows[content_hash]} 行完全重复。",
            )
        else:
            content_hash_rows[content_hash] = row_number
        source_row_hash = hashlib.sha256(f"{row_number}:{canonical_raw}".encode()).hexdigest()
        entries.append(
            {
                "row_number": row_number,
                "record_type": record_type,
                "record_date": record_date,
                "source_row_hash": source_row_hash,
                "raw_data": raw_data,
                "normalized_data": normalized,
                "findings": row_findings,
            }
        )
        findings.extend(row_findings)
    if not entries:
        raise BrokerStatementImportError("CSV 不包含任何账单记录。")

    dates = sorted({item["record_date"] for item in entries})
    snapshot_dates = sorted(
        {item["record_date"] for item in entries if item["record_type"] == "balance"}
    )
    corporate_action_only = all(item["record_type"] == "corporate_action" for item in entries)
    if not corporate_action_only and not manual_activity:
        _validate_daily_snapshots(entries, findings=findings)
    fx_by_date: dict[str, object] = {}
    for snapshot_date in snapshot_dates:
        try:
            selection = resolve_fx_rate_selection(
                db,
                currency=account.currency,
                base_currency=portfolio.base_currency,
                as_of=snapshot_date,
                known_at=now,
            )
        except FxRateError as exc:
            _finding(
                findings,
                code="fx_evidence_missing",
                severity="blocking",
                row_number=None,
                message=f"{snapshot_date}: {exc}",
            )
            continue
        fx_by_date[snapshot_date.isoformat()] = (
            {
                "current_rate": str(selection.current_rate),
                "previous_rate": str(selection.previous_rate),
                "current_record_id": selection.current_record.id,
                "previous_record_id": selection.previous_record.id,
                "current_rate_date": selection.current_rate_date.isoformat(),
                "previous_rate_date": selection.previous_rate_date.isoformat(),
                "conversion_method": selection.conversion_method,
            }
            if selection is not None
            else {
                "current_rate": "1",
                "previous_rate": "1",
                "current_record_id": None,
                "previous_record_id": None,
                "current_rate_date": snapshot_date.isoformat(),
                "previous_rate_date": snapshot_date.isoformat(),
                "conversion_method": "identity",
            }
        )
    return {
        "entries": entries,
        "findings": findings,
        "has_blocking": any(item["severity"] == "blocking" for item in findings),
        "period_start": dates[0],
        "period_end": dates[-1],
        "snapshot_count": len(snapshot_dates),
        "trade_count": sum(item["record_type"] == "trade" for item in entries),
        "cash_flow_count": sum(item["record_type"] == "cash_flow" for item in entries),
        "corporate_action_count": sum(
            item["record_type"] == "corporate_action" for item in entries
        ),
        "summary": {
            "contract": SOURCE_FORMAT,
            "model_version": IMPORT_MODEL_VERSION,
            "dates": [item.isoformat() for item in dates],
            "fx_by_date": fx_by_date,
            "strategy_attribution": "unassigned_import",
            "current_account_mutation": False,
            "corporate_action_only": corporate_action_only,
            "supported_cash_flow_types": sorted(SUPPORTED_CASH_FLOW_TYPES),
            "corporate_action_matching": (
                "explicit_entitlement_or_unique_instrument_date_amount_v1"
            ),
        },
    }


def _validate_daily_snapshots(
    entries: list[ParsedEntry],
    *,
    findings: list[dict[str, object]],
) -> None:
    by_date: dict[date, list[ParsedEntry]] = defaultdict(list)
    for item in entries:
        by_date[item["record_date"]].append(item)
    previous_balance: Decimal | None = None
    previous_positions: dict[str, Decimal] = {}
    for snapshot_date in sorted(by_date):
        day_entries = by_date[snapshot_date]
        balances = [item for item in day_entries if item["record_type"] == "balance"]
        if len(balances) != 1:
            _finding(
                findings,
                code="invalid_daily_balance_count",
                severity="blocking",
                row_number=None,
                message=f"{snapshot_date} 必须且只能包含一条 balance 记录。",
            )
            previous_balance = None
            previous_positions = {}
            continue
        balance = Decimal(str(balances[0]["normalized_data"]["cash_balance"]))
        positions: dict[str, Decimal] = {}
        for item in day_entries:
            if item["record_type"] != "position":
                continue
            instrument_id = str(item["normalized_data"].get("instrument_id") or "")
            if not instrument_id:
                continue
            if instrument_id in positions:
                _finding(
                    findings,
                    code="duplicate_daily_position",
                    severity="blocking",
                    row_number=int(item["row_number"]),
                    message=f"{snapshot_date} 同一证券只能有一条 position 记录。",
                )
            positions[instrument_id] = Decimal(str(item["normalized_data"]["quantity"]))
        if previous_balance is not None:
            trade_cash = sum(
                (
                    Decimal(str(item["normalized_data"]["net_cash_effect"]))
                    for item in day_entries
                    if item["record_type"] == "trade"
                ),
                ZERO,
            )
            external_cash = sum(
                (
                    Decimal(str(item["normalized_data"]["amount"]))
                    for item in day_entries
                    if item["record_type"] == "cash_flow"
                ),
                ZERO,
            )
            corporate_action_cash = sum(
                (
                    Decimal(str(item["normalized_data"]["actual_net_cash"]))
                    for item in day_entries
                    if item["record_type"] == "corporate_action"
                ),
                ZERO,
            )
            expected_balance = (
                previous_balance + trade_cash + external_cash + corporate_action_cash
            ).quantize(MONEY_QUANT)
            if balance.quantize(MONEY_QUANT) != expected_balance:
                _finding(
                    findings,
                    code="daily_cash_reconciliation_failed",
                    severity="blocking",
                    row_number=int(balances[0]["row_number"]),
                    message=(
                        f"{snapshot_date} 日终现金 {balance} 与前一快照加成交/资金流"
                        f"和公司行动 {expected_balance} 不一致。"
                    ),
                )
            trade_quantity: dict[str, Decimal] = defaultdict(lambda: ZERO)
            for item in day_entries:
                if item["record_type"] == "corporate_action":
                    instrument_id = str(item["normalized_data"].get("instrument_id") or "")
                    if instrument_id:
                        trade_quantity[instrument_id] += Decimal(
                            str(item["normalized_data"]["actual_share_quantity"])
                        )
                    continue
                if item["record_type"] != "trade":
                    continue
                instrument_id = str(item["normalized_data"].get("instrument_id") or "")
                if not instrument_id:
                    continue
                quantity = Decimal(str(item["normalized_data"]["quantity"]))
                if item["normalized_data"]["side"] == "buy":
                    trade_quantity[instrument_id] += quantity
                else:
                    trade_quantity[instrument_id] -= quantity
            for instrument_id in sorted(
                set(previous_positions) | set(positions) | set(trade_quantity)
            ):
                expected_quantity = previous_positions.get(
                    instrument_id, ZERO
                ) + trade_quantity.get(instrument_id, ZERO)
                actual_quantity = positions.get(instrument_id, ZERO)
                if actual_quantity != expected_quantity:
                    _finding(
                        findings,
                        code="daily_position_reconciliation_failed",
                        severity="blocking",
                        row_number=None,
                        message=(
                            f"{snapshot_date} 证券 {instrument_id} 日终数量 "
                            f"{actual_quantity} 与前一快照加成交 {expected_quantity} 不一致。"
                        ),
                    )
        previous_balance = balance
        previous_positions = positions


def _match_corporate_action_entitlement(
    db: Session,
    *,
    account_id: str,
    instrument_id: str,
    settlement_date: date,
    gross_cash: Decimal,
    tax: Decimal,
    cash_in_lieu: Decimal,
    share_quantity: Decimal,
    explicit_entitlement_id: str,
) -> tuple[CorporateActionEntitlement | None, str]:
    base_statement = (
        select(CorporateActionEntitlement)
        .outerjoin(
            CorporateActionBrokerSettlement,
            CorporateActionBrokerSettlement.entitlement_id == CorporateActionEntitlement.id,
        )
        .where(
            CorporateActionEntitlement.account_id == account_id,
            CorporateActionEntitlement.instrument_id == instrument_id,
            CorporateActionEntitlement.execution_mode == "broker_expected",
            CorporateActionEntitlement.status.in_(["awaiting_broker", "accrued"]),
            CorporateActionEntitlement.ex_date <= settlement_date,
            CorporateActionBrokerSettlement.id.is_(None),
        )
    )
    if explicit_entitlement_id:
        entitlement = db.scalar(
            base_statement.where(CorporateActionEntitlement.id == explicit_entitlement_id)
        )
        if entitlement is None:
            return (
                None,
                "指定 entitlement_id 不属于该账户/证券、已被结算或当前不可匹配。",
            )
        return entitlement, "explicit_entitlement_id"

    candidates = list(
        db.scalars(
            base_statement.order_by(
                CorporateActionEntitlement.ex_date,
                CorporateActionEntitlement.created_at,
            )
        )
    )
    if not candidates:
        return None, "未找到同账户、同证券且尚待券商结算的公司行动权益。"
    exact = [
        item
        for item in candidates
        if _corporate_action_values_match(
            item,
            gross_cash=gross_cash,
            tax=tax,
            cash_in_lieu=cash_in_lieu,
            share_quantity=share_quantity,
        )
    ]
    if len(exact) == 1:
        return exact[0], "unique_amount_and_quantity_match"
    if len(exact) > 1:
        candidates = exact
    scheduled = [
        item
        for item in candidates
        if settlement_date in {item.payable_date, item.share_delivery_date}
    ]
    if len(scheduled) == 1:
        return scheduled[0], "unique_scheduled_date_match"
    if len(candidates) == 1:
        return candidates[0], "unique_instrument_candidate_with_difference"
    return (
        None,
        "存在多笔候选权益且金额、股份和计划日期无法唯一匹配，请填写 entitlement_id。",
    )


def _corporate_action_values_match(
    entitlement: CorporateActionEntitlement,
    *,
    gross_cash: Decimal,
    tax: Decimal,
    cash_in_lieu: Decimal,
    share_quantity: Decimal,
) -> bool:
    money_tolerance = Decimal("0.01")
    cash_matches = (
        abs(entitlement.gross_cash_amount - gross_cash) <= money_tolerance
        and abs(entitlement.estimated_tax_amount - tax) <= money_tolerance
    )
    share_matches = entitlement.share_quantity == share_quantity
    if (
        not share_matches
        and cash_in_lieu > ZERO
        and entitlement.action_type != "terminal_cash_settlement"
    ):
        difference = abs(entitlement.share_quantity - share_quantity)
        share_matches = (
            share_quantity == share_quantity.to_integral_value()
            and ZERO < difference < Decimal("1")
        )
    return cash_matches and share_matches


def _materialize_trade(
    db: Session,
    *,
    statement_import: BrokerStatementImport,
    entry: BrokerStatementEntry,
    account: Account,
) -> None:
    if entry.materialized_trade_id is not None:
        return
    data = entry.normalized_data
    external_id = str(data["external_id"])
    existing = db.scalar(
        select(Trade).where(
            Trade.broker_type == statement_import.broker_type,
            Trade.execution_id == external_id,
        )
    )
    if existing is not None:
        raise BrokerStatementImportError(f"券商成交 {external_id} 已存在，不能重复导入。")
    quantity = Decimal(str(data["quantity"]))
    price = Decimal(str(data["price"]))
    gross_amount = Decimal(str(data["gross_amount"]))
    commission = Decimal(str(data["commission"]))
    tax = Decimal(str(data["tax"]))
    transfer_fee = Decimal(str(data.get("transfer_fee", "0")))
    other_fee = Decimal(str(data["other_fee"]))
    fee = Decimal(str(data["fee"]))
    net_cash_effect = Decimal(str(data["net_cash_effect"]))
    plan = OrderPlan(
        user_id=statement_import.user_id,
        portfolio_id=statement_import.portfolio_id,
        planned_account_id=account.id,
        source_type="historical_broker_import",
        source_id=entry.id,
        instrument_id=str(data["instrument_id"]),
        market=str(data["market"]),
        symbol=str(data["symbol"]),
        side=str(data["side"]),
        order_type="market",
        quantity=quantity,
        estimated_amount=gross_amount,
        cost_model_version="broker-statement-actual-v1",
        estimated_execution_price=price,
        estimated_gross_amount=gross_amount,
        estimated_commission=commission,
        estimated_tax=tax,
        estimated_fee=fee,
        estimated_fee_breakdown=[
            {"code": "commission", "amount": str(commission)},
            {"code": "tax", "amount": str(tax)},
            {"code": "transfer_fee", "amount": str(transfer_fee)},
            {"code": "other_fee", "amount": str(other_fee)},
        ],
        estimated_slippage=ZERO,
        estimated_net_cash_effect=net_cash_effect,
        status="filled",
        risk_status="historical_import",
        submitted_at=datetime.fromisoformat(str(data["traded_at"])),
        approved_at=datetime.fromisoformat(str(data["traded_at"])),
    )
    db.add(plan)
    db.flush()
    order = Order(
        user_id=statement_import.user_id,
        portfolio_id=statement_import.portfolio_id,
        account_id=account.id,
        order_plan_id=plan.id,
        broker_type=statement_import.broker_type,
        environment=statement_import.environment,
        client_order_id=f"history-{entry.id}",
        idempotency_key=f"history-{entry.id}",
        broker_order_id=f"history-{external_id}",
        broker_status="filled",
        instrument_id=str(data["instrument_id"]),
        market=str(data["market"]),
        symbol=str(data["symbol"]),
        side=str(data["side"]),
        order_type="market",
        quantity=quantity,
        filled_quantity=quantity,
        remaining_quantity=ZERO,
        average_fill_price=price,
        status="filled",
        reservation_status="released",
        submitted_at=datetime.fromisoformat(str(data["traded_at"])),
        filled_at=datetime.fromisoformat(str(data["traded_at"])),
        submission_market_snapshot={
            "source": "historical_broker_import",
            "statement_import_id": statement_import.id,
            "source_row_hash": entry.source_row_hash,
        },
        submission_checked_at=datetime.fromisoformat(str(data["traded_at"])),
    )
    db.add(order)
    db.flush()
    trade = Trade(
        user_id=statement_import.user_id,
        portfolio_id=statement_import.portfolio_id,
        account_id=account.id,
        order_id=order.id,
        broker_type=statement_import.broker_type,
        execution_id=external_id,
        instrument_id=str(data["instrument_id"]),
        market=str(data["market"]),
        symbol=str(data["symbol"]),
        side=str(data["side"]),
        quantity=quantity,
        reference_price=price,
        price=price,
        amount=gross_amount,
        gross_amount=gross_amount,
        commission=commission,
        tax=tax,
        fee=fee,
        slippage=ZERO,
        net_cash_effect=net_cash_effect,
        cost_model_version="broker-statement-actual-v1",
        fee_breakdown=[
            {"code": "commission", "amount": str(commission)},
            {"code": "tax", "amount": str(tax)},
            {"code": "transfer_fee", "amount": str(transfer_fee)},
            {"code": "other_fee", "amount": str(other_fee)},
        ],
        currency=account.currency,
        traded_at=datetime.fromisoformat(str(data["traded_at"])),
    )
    db.add(trade)
    db.flush()
    movement = CashMovement(
        account_id=account.id,
        movement_date=entry.record_date,
        occurred_at=trade.traded_at,
        amount=net_cash_effect,
        currency=account.currency,
        movement_type="trade",
        reference_type="broker_statement_import_trade",
        reference_id=trade.id,
        note=f"历史券商账单导入 {statement_import.id}",
    )
    db.add(movement)
    db.flush()
    entry.materialized_order_plan_id = plan.id
    entry.materialized_order_id = order.id
    entry.materialized_trade_id = trade.id
    entry.materialized_cash_movement_id = movement.id


def _materialize_cash_flow(
    db: Session,
    *,
    statement_import: BrokerStatementImport,
    entry: BrokerStatementEntry,
) -> None:
    if entry.materialized_cash_movement_id is not None:
        return
    data = entry.normalized_data
    movement = CashMovement(
        account_id=statement_import.account_id,
        movement_date=entry.record_date,
        occurred_at=(
            datetime.fromisoformat(str(data["occurred_at"]))
            if data.get("occurred_at") is not None
            else None
        ),
        amount=Decimal(str(data["amount"])),
        currency=statement_import.currency,
        movement_type=f"historical_{data['cash_flow_type']}",
        reference_type="broker_statement_import_cash_flow",
        reference_id=entry.id,
        note=f"历史券商账单导入 {statement_import.id}",
    )
    db.add(movement)
    db.flush()
    entry.materialized_cash_movement_id = movement.id


def _materialize_snapshot(
    db: Session,
    *,
    statement_import: BrokerStatementImport,
    portfolio: Portfolio,
    account: Account,
    snapshot_date: date,
    entries: list[BrokerStatementEntry],
) -> PortfolioLedgerSnapshot:
    balance_entry = next(item for item in entries if item.record_type == "balance")
    balance = balance_entry.normalized_data
    fx_by_date = cast(
        dict[str, dict[str, object]],
        statement_import.summary.get("fx_by_date", {}),
    )
    fx = dict(fx_by_date.get(snapshot_date.isoformat(), {}))
    if not fx:
        raise BrokerStatementImportError(f"{snapshot_date} 缺少冻结 FX 证据。")
    current_rate = Decimal(str(fx["current_rate"]))
    previous_rate = Decimal(str(fx["previous_rate"]))
    current_record_id = _optional_string(fx.get("current_record_id"))
    previous_record_id = _optional_string(fx.get("previous_record_id"))
    position_entries = [item for item in entries if item.record_type == "position"]
    input_payload = {
        "statement_import_id": statement_import.id,
        "source_sha256": statement_import.source_sha256,
        "snapshot_date": snapshot_date.isoformat(),
        "entry_hashes": sorted(item.source_row_hash for item in entries),
        "fx": fx,
    }
    input_hash = hashlib.sha256(
        json.dumps(
            input_payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    generation = (
        db.scalar(
            select(func.max(PortfolioLedgerSnapshot.generation)).where(
                PortfolioLedgerSnapshot.portfolio_id == portfolio.id,
                PortfolioLedgerSnapshot.snapshot_date == snapshot_date,
            )
        )
        or 0
    ) + 1
    snapshot = PortfolioLedgerSnapshot(
        portfolio_id=portfolio.id,
        snapshot_date=snapshot_date,
        status="ready",
        model_version=IMPORT_MODEL_VERSION,
        input_hash=input_hash,
        generation=generation,
        base_currency=portfolio.base_currency,
        account_count=1,
        position_count=len(position_entries),
        lot_count=0,
        fx_rate_count=1 if current_record_id is not None else 0,
        data_lineage={
            **input_payload,
            "account_id": account.id,
            "strategy_attribution": "unassigned_import",
            "current_account_mutation": False,
        },
    )
    db.add(snapshot)
    db.flush()
    captured_at = datetime.combine(snapshot_date, time.max, tzinfo=CHINA_TZ)
    cash_balance = Decimal(str(balance["cash_balance"]))
    available_cash = Decimal(str(balance["available_cash"]))
    account_snapshot = AccountLedgerSnapshot(
        ledger_snapshot_id=snapshot.id,
        source_account_id=account.id,
        name=account.name,
        account_type=account.account_type,
        currency=account.currency,
        cash_balance=cash_balance,
        available_cash=available_cash,
        fx_rate=current_rate,
        previous_fx_rate=previous_rate,
        fx_rate_record_id=current_record_id,
        previous_fx_rate_record_id=previous_record_id,
        cash_balance_base=(cash_balance * current_rate).quantize(MONEY_QUANT),
        available_cash_base=(available_cash * current_rate).quantize(MONEY_QUANT),
        source_updated_at=captured_at,
    )
    db.add(account_snapshot)
    db.flush()
    for entry in position_entries:
        data = entry.normalized_data
        market_value = Decimal(str(data["market_value"]))
        db.add(
            PositionLedgerSnapshot(
                ledger_snapshot_id=snapshot.id,
                account_snapshot_id=account_snapshot.id,
                source_position_id=entry.id,
                source_account_id=account.id,
                instrument_id=str(data["instrument_id"]),
                market=str(data["market"]),
                symbol=str(data["symbol"]),
                currency=account.currency,
                quantity=Decimal(str(data["quantity"])),
                available_quantity=Decimal(str(data["available_quantity"])),
                average_cost=Decimal(str(data["average_cost"])),
                last_price=Decimal(str(data["last_price"])),
                market_value=market_value,
                fx_rate=current_rate,
                previous_fx_rate=previous_rate,
                fx_rate_record_id=current_record_id,
                previous_fx_rate_record_id=previous_record_id,
                market_value_base=(market_value * current_rate).quantize(MONEY_QUANT),
                industry=None,
                source_updated_at=captured_at,
            )
        )
    if current_record_id is not None and previous_record_id is not None:
        db.add(
            FxRateLedgerSnapshot(
                ledger_snapshot_id=snapshot.id,
                currency=account.currency,
                base_currency=portfolio.base_currency,
                current_rate=current_rate,
                previous_rate=previous_rate,
                current_record_id=current_record_id,
                previous_record_id=previous_record_id,
                current_rate_date=date.fromisoformat(str(fx["current_rate_date"])),
                previous_rate_date=date.fromisoformat(str(fx["previous_rate_date"])),
                conversion_method=str(fx["conversion_method"]),
            )
        )
    db.flush()
    return snapshot


def _finding(
    target: list[dict[str, object]],
    *,
    code: str,
    severity: str,
    row_number: int | None,
    message: str,
) -> None:
    target.append(
        {
            "code": code,
            "severity": severity,
            "row_number": row_number,
            "message": message,
        }
    )


def _parse_date(
    value: str,
    *,
    row_number: int,
    findings: list[dict[str, object]],
) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        _finding(
            findings,
            code="invalid_record_date",
            severity="blocking",
            row_number=row_number,
            message="record_date 必须使用 YYYY-MM-DD。",
        )
        return date(1900, 1, 1)
    if parsed > now_china().date():
        _finding(
            findings,
            code="future_record_date",
            severity="blocking",
            row_number=row_number,
            message="历史账单日期不能晚于今天。",
        )
    return parsed


def _parse_datetime(
    value: str,
    *,
    row_number: int,
    findings: list[dict[str, object]],
) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        _finding(
            findings,
            code="invalid_traded_at",
            severity="blocking",
            row_number=row_number,
            message="traded_at 必须是包含时区的 ISO 8601 时间。",
        )
        return datetime(1900, 1, 1, tzinfo=CHINA_TZ)
    if parsed.tzinfo is None:
        _finding(
            findings,
            code="missing_trade_timezone",
            severity="blocking",
            row_number=row_number,
            message="traded_at 必须包含明确时区。",
        )
        return parsed.replace(tzinfo=CHINA_TZ)
    return parsed


def _decimal(
    value: str,
    *,
    field: str,
    row_number: int,
    findings: list[dict[str, object]],
    positive: bool = False,
    nonnegative: bool = False,
) -> Decimal:
    try:
        parsed = Decimal(value)
    except (InvalidOperation, ValueError):
        _finding(
            findings,
            code="invalid_decimal",
            severity="blocking",
            row_number=row_number,
            message=f"{field} 必须是有效数字。",
        )
        return ZERO
    if not parsed.is_finite():
        _finding(
            findings,
            code="non_finite_decimal",
            severity="blocking",
            row_number=row_number,
            message=f"{field} 不能是 NaN 或 Infinity。",
        )
        return ZERO
    if positive and parsed <= ZERO:
        _finding(
            findings,
            code="non_positive_value",
            severity="blocking",
            row_number=row_number,
            message=f"{field} 必须大于 0。",
        )
    if nonnegative and parsed < ZERO:
        _finding(
            findings,
            code="negative_value",
            severity="blocking",
            row_number=row_number,
            message=f"{field} 不能小于 0。",
        )
    return parsed


def _check_external_id(
    external_ids: dict[tuple[str, str], int],
    *,
    record_type: str,
    external_id: str,
    row_number: int,
    findings: list[dict[str, object]],
) -> None:
    if not external_id:
        return
    key = (record_type, external_id)
    previous = external_ids.get(key)
    if previous is not None:
        _finding(
            findings,
            code="duplicate_external_id",
            severity="blocking",
            row_number=row_number,
            message=f"external_id 与第 {previous} 行重复。",
        )
    else:
        external_ids[key] = row_number


def _optional_string(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None
