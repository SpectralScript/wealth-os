"""从经验证的原生回测制品投影有界宿主明细。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.domain.fixed_backtest import Digest

DetailSection = Literal["sessions", "fills", "ledger"]
MAX_DETAIL_PAGE = 128
MAX_DETAIL_ROWS = 10


class BacktestPosition(BaseModel):
    asset_id: str
    quantity: int
    closing_price: Decimal


class BacktestSessionRow(BaseModel):
    kind: Literal["session"]
    trade_date: date
    opening_cash: Decimal
    cash_delta: Decimal
    closing_cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    positions: tuple[BacktestPosition, ...]
    reconciliation_hash: Digest
    ledger_entry_hash: Digest


class BacktestFeeLine(BaseModel):
    fee_code: str
    category: str
    amount: Decimal
    fee_hash: Digest


class BacktestExecutionEvidence(BaseModel):
    event_hash: Digest
    sequence: int
    eligible_quantity: int
    cash_before: Decimal
    cash_after: Decimal
    position_before: int
    position_after: int
    gross_amount: Decimal | None
    rule_hash: Digest | None = None
    rule_book_hash: Digest | None = None
    resolved_policy_hash: Digest | None = None
    execution_scenario_hash: Digest | None = None
    intended_execute_on: date | None = None
    volume_cap_quantity: int | None = None
    minimum_order_quantity: int | None = None
    order_quantity_step: int | None = None
    cash_affordable_quantity: int | None = None
    sellable_quantity: int | None = None
    cancelled_remainder_quantity: int | None = None
    slippage_bps: Decimal | None = None
    fee_lines: tuple[BacktestFeeLine, ...] | None = None


class BacktestFillRow(BaseModel):
    kind: Literal["fill"]
    order_id: str
    trade_date: date
    asset_id: str
    side: Literal["buy", "sell"]
    status: Literal["filled", "partial", "blocked"]
    reason: str | None
    requested_quantity: int
    filled_quantity: int
    price: Decimal | None
    commission: Decimal
    tax: Decimal
    signal_id: str | None
    market_row_identity: Digest | None
    evidence: BacktestExecutionEvidence | None


class BacktestLedgerRow(BaseModel):
    kind: Literal["ledger"]
    sequence: int
    trade_date: date
    event_type: str
    asset_id: str | None
    cash_delta: Decimal
    quantity_delta: int
    reference_id: str
    event_hash: Digest | None


class FixedBacktestDetailsRead(BaseModel):
    run_id: str
    artifact_hash: Digest
    result_hash: Digest
    ledger_report_hash: Digest
    currency: Literal["CNY"]
    section: DetailSection
    page: int
    page_size: int
    total: int
    items: tuple[
        Annotated[
            BacktestSessionRow | BacktestFillRow | BacktestLedgerRow, Field(discriminator="kind")
        ],
        ...,
    ]


def session_row(value: dict[str, Any]) -> BacktestSessionRow:
    return BacktestSessionRow.model_validate(
        {
            **value,
            "kind": "session",
            "positions": [
                {
                    "asset_id": asset,
                    "quantity": shares,
                    "closing_price": value["closing_prices"][asset],
                }
                for asset, shares in sorted(value["closing_positions"].items())
            ],
        }
    )


def order_evidence(event: dict[str, Any]) -> BacktestExecutionEvidence:
    details = event["details"]
    return BacktestExecutionEvidence.model_validate(
        {
            **{
                name: details[name]
                for name in (
                    "rule_hash",
                    "rule_book_hash",
                    "resolved_policy_hash",
                    "execution_scenario_hash",
                    "intended_execute_on",
                    "volume_cap_quantity",
                    "minimum_order_quantity",
                    "order_quantity_step",
                    "cash_affordable_quantity",
                    "sellable_quantity",
                    "cancelled_remainder_quantity",
                    "slippage_bps",
                    "fee_lines",
                )
                if name in details
            },
            **{
                name: event[name]
                for name in (
                    "event_hash",
                    "sequence",
                    "eligible_quantity",
                    "cash_before",
                    "cash_after",
                    "position_before",
                    "position_after",
                    "gross_amount",
                )
            },
        }
    )


def backtest_details_view(
    value: dict[str, Any],
    *,
    run_id: str,
    artifact_hash: str,
    section: DetailSection,
    page: int,
    page_size: int,
) -> FixedBacktestDetailsRead:
    report = value["ledger_report"]
    rows = {"sessions": report["daily"], "fills": value["fills"], "ledger": value["ledger"]}[
        section
    ]
    start = (page - 1) * page_size
    selected = rows[start : start + page_size]

    if section == "sessions":
        items: tuple[BacktestSessionRow | BacktestFillRow | BacktestLedgerRow, ...] = tuple(
            session_row(item) for item in selected
        )
    else:
        # 原生顺序和事件关联来自同一制品；宿主只切页、选择字段。
        events = {
            item["reference_id"]: item
            for item in value["event_trace"]
            if item["event_type"] in {"order_fill", "order_blocked"}
        }
        if section == "fills":
            items = tuple(
                BacktestFillRow.model_validate(
                    {
                        **item,
                        "kind": "fill",
                        "evidence": order_evidence(event)
                        if (event := events.get(item["order_id"]))
                        else None,
                    }
                )
                for item in selected
            )
        else:
            items = tuple(
                BacktestLedgerRow.model_validate(
                    {
                        **item,
                        "kind": "ledger",
                        "event_hash": event["event_hash"]
                        if (event := events.get(item["reference_id"]))
                        else None,
                    }
                )
                for item in selected
            )
    return FixedBacktestDetailsRead.model_validate(
        {
            "run_id": run_id,
            "artifact_hash": artifact_hash,
            "result_hash": value["result_hash"],
            "ledger_report_hash": report["report_hash"],
            "currency": value["spec"]["base_currency"],
            "section": section,
            "page": page,
            "page_size": page_size,
            "total": len(rows),
            "items": items,
        }
    )
