"""真实账本的固定日终估值输入与展示契约。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from app.domain.portfolio_opening import OpeningFields

PRICE_ITEM = "cn_a_daily_bars"
MAX_ASSETS = 20
PAGE_SIZE = 20


class ValuationCreate(OpeningFields):
    portfolio_id: Annotated[str, Field(min_length=1, max_length=36)]
    account_id: Annotated[str, Field(min_length=1, max_length=36)]
    checkpoint_id: Annotated[str, Field(min_length=1, max_length=36)]
    price_reference_id: Annotated[str, Field(min_length=1, max_length=36)]


class ValuationCheckpoint(OpeningFields):
    id: str
    effective_on: date
    opening_id: str
    opening_version: int
    external_import_id: str | None = None
    statement_sha256: str | None = None
    recorded_at: datetime


class ValuationPrice(OpeningFields):
    instrument_id: str
    symbol: str
    exchange: str
    trade_date: date
    known_at: AwareDatetime
    currency: str
    close: Annotated[Decimal, Field(gt=0, le=10**12)]


class ValuationPriceEvidence(OpeningFields):
    reference_id: str
    version_id: str
    query_hash: str
    history_mode: str
    prices: list[ValuationPrice]


class ValuationFXEvidence(OpeningFields):
    policy: Literal["identity"] = "identity"
    currency: Literal["CNY"] = "CNY"
    rate: Literal["1"] = "1"
    as_of: datetime


class ValuationBusinessInput(OpeningFields):
    policy: Literal["cny_account_raw_close_v1"] = "cny_account_raw_close_v1"
    checkpoint: ValuationCheckpoint
    ledger_hash: str
    valued_at: datetime
    price: ValuationPriceEvidence
    fx: ValuationFXEvidence


class ValuationSummary(OpeningFields):
    id: str
    valued_at: datetime
    recorded_at: datetime
    checkpoint_id: str
    price_version_id: str
    valuation_hash: str
    total_equity: Decimal


class ValuationNative(OpeningFields):
    schema_version: Literal["wealth-quant.portfolio-valuation-snapshot/v2"]
    portfolio_id: str
    portfolio_state_hash: str
    valued_at: datetime
    price_data_version_id: str
    base_currency: str
    positions: dict[str, str]
    cash: str
    reference_prices: dict[str, str]
    market_values: dict[str, str]
    total_market_value: str
    total_equity: str
    weights: dict[str, str]
    valuation_hash: str


class ValuationDetails(ValuationSummary):
    portfolio_id: str
    account_id: str
    business_input: ValuationBusinessInput
    source_identity: str
    state: dict[str, object]
    valuation: ValuationNative


class ValuationHistory(OpeningFields):
    checkpoint: ValuationCheckpoint | None
    items: list[ValuationSummary]
    next_cursor: str | None
