"""离线账单复核和已确认账本记录的契约。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.domain.portfolio_opening import Memo, OpeningFields

FactStatus = Literal["review", "blocked", "confirmed", "reversed"]
Reason = Memo
PAGE_SIZE = 20
MAX_STATEMENT_ROWS = 250


class StatementUpload(OpeningFields):
    portfolio_id: str
    account_id: str
    source_file_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
    ]
    csv_content: Annotated[str, Field(min_length=1, max_length=200_000)]


class FactReviewVersion(OpeningFields):
    expected_version: Annotated[int, Field(ge=0)]


class FactDecision(FactReviewVersion):
    reason: Reason
    acknowledge_differences: bool = False


class FactFinding(OpeningFields):
    code: str
    severity: Literal["blocking", "warning"]
    row_number: int | None = None
    message: str


class FactRow(OpeningFields):
    row_number: int
    record_type: str
    record_date: date
    source_row_hash: str
    normalized_data: dict[str, object]


class LedgerPosition(OpeningFields):
    instrument_id: str
    market: str
    symbol: str
    quantity: Decimal
    available_quantity: Decimal
    average_cost: Decimal
    last_price: Decimal
    market_value: Decimal
    industry: str | None = None


class LedgerLot(OpeningFields):
    id: str
    instrument_id: str
    opened_at: datetime
    created_at: datetime
    original_quantity: Decimal
    original_cost_basis: Decimal
    remaining_quantity: Decimal
    remaining_cost_basis: Decimal


class LedgerImage(OpeningFields):
    cash_balance: Decimal
    available_cash: Decimal
    positions: list[LedgerPosition]
    lots: list[LedgerLot]


class FactPostingRead(OpeningFields):
    id: str
    action: Literal["confirm", "reverse"]
    recorded_at: datetime
    reason: Reason
    reverses_id: str | None
    currency: str
    cash_delta: Decimal
    available_cash_delta: Decimal
    allocations: list[dict[str, object]]


class FactImportRead(OpeningFields):
    id: str
    portfolio_id: str
    account_id: str
    currency: str
    source_file_name: str
    source_sha256: str
    status: FactStatus
    review_version: int
    period_start: date | None
    period_end: date | None
    created_at: datetime
    row_count: int
    blocking_count: int
    warning_count: int


class FactImportDetail(FactImportRead):
    baseline_id: str | None
    baseline_kind: Literal["opening", "external"] | None
    findings: list[FactFinding]
    rows: list[FactRow]
    postings: list[FactPostingRead]


class FactImportPage(OpeningFields):
    items: list[FactImportRead]
    next_cursor: str | None
