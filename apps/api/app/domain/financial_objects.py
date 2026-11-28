"""按金融对象的实际用途声明能力，保留登记系统中的原始类型。"""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel

ObjectKind = Literal[
    "company",
    "stock",
    "etf",
    "fund",
    "index",
    "industry",
    "theme",
    "universe",
    "portfolio",
    "time_series",
    "bond",
    "depositary_receipt",
    "other",
]
Capability = Literal[
    "tradable",
    "market_series",
    "constituents",
    "classifiable",
    "fundamentals",
    "exposure",
]
TradingAccess = Literal["direct", "through_constituents", "none", "unverified"]
ResearchProduct = Literal["stock", "sector_etf", "broad_market_etf"]

OBJECT_CAPABILITIES: dict[ObjectKind, tuple[Capability, ...]] = {
    "company": ("classifiable", "fundamentals"),
    "stock": ("tradable", "market_series", "classifiable", "exposure"),
    "etf": ("tradable", "market_series", "constituents", "classifiable", "exposure"),
    "fund": ("constituents", "classifiable", "exposure"),
    "index": ("market_series", "constituents"),
    "industry": ("constituents",),
    "theme": ("constituents",),
    "universe": ("constituents",),
    "portfolio": ("constituents", "exposure"),
    "time_series": (),
    "bond": ("tradable", "market_series", "classifiable", "exposure"),
    "depositary_receipt": ("tradable", "market_series", "classifiable", "exposure"),
    "other": (),
}

INSTRUMENT_KINDS: dict[str, ObjectKind] = {
    "stock": "stock",
    "etf": "etf",
    "exchange_traded_fund": "etf",
    "fund": "fund",
    "index": "index",
    "bond": "bond",
    "convertible_bond": "bond",
    "depositary_receipt": "depositary_receipt",
}


def instrument_kind(raw: str) -> ObjectKind:
    return INSTRUMENT_KINDS.get(raw.strip().lower(), "other")


def study_product_matches(raw: str, product: ResearchProduct) -> bool:
    kind = instrument_kind(raw)
    return kind == "stock" if product == "stock" else kind == "etf"


class FinancialObjectRead(BaseModel):
    kind: ObjectKind
    namespace: str
    code: str | None
    name: str
    trading_access: TradingAccess
    capabilities: tuple[Capability, ...]


class FinancialMembershipRead(BaseModel):
    object: FinancialObjectRead
    level: int
    scheme_version: str | None
    valid_from: date
    valid_to: date | None
    known_at: AwareDatetime
    ingested_at: AwareDatetime
    provider: str
    evidence_id: UUID
    source_hash: str


class InstrumentResearchIdentity(BaseModel):
    instrument_id: UUID
    object: FinancialObjectRead
    as_of: date
    known_at: AwareDatetime
    memberships: tuple[FinancialMembershipRead, ...]


def financial_object(
    kind: ObjectKind, namespace: str, code: str | None, name: str
) -> FinancialObjectRead:
    capabilities = OBJECT_CAPABILITIES[kind]
    access: TradingAccess = "none"
    if "tradable" in capabilities:
        access = "direct"
    elif kind == "portfolio":
        access = "through_constituents"
    elif kind in {"fund", "other"}:
        access = "unverified"
    return FinancialObjectRead(
        kind=kind,
        namespace=namespace,
        code=code,
        name=name,
        trading_access=access,
        capabilities=capabilities,
    )
