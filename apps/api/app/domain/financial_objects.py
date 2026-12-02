"""按金融对象的实际用途声明能力，保留登记系统中的原始类型。"""

from collections.abc import Iterable
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, computed_field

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
FinancialObjectRole = Literal[
    "security", "collection", "index", "observation", "entity", "portfolio", "unclassified"
]
ResearchProduct = Literal["stock", "sector_etf", "broad_market_etf"]
BEIJING_EXCHANGES = frozenset({"BSE", "BJ", "XBEI"})
BEIJING_STOCK_MESSAGE = "暂不支持北交所股票"


def is_beijing_stock(symbol: str, exchange: str | None = None) -> bool:
    """在已知对象是股票的入口，根据代码或登记交易所判断北交所归属。"""
    code = symbol.strip().upper()
    return (
        code.endswith(".BJ")
        or code.startswith("BJ.")
        or (exchange or "").strip().upper() in BEIJING_EXCHANGES
    )


def is_beijing_exchange_index(symbol: str) -> bool:
    """识别北交所发布的 899 系列指数代码。"""
    code = symbol.strip().upper()
    return (code.startswith("899") and code.endswith(".BJ")) or code.startswith("BJ.899")


def has_only_beijing_stocks(symbols: Iterable[str]) -> bool:
    members = tuple(symbols)
    return bool(members) and all(is_beijing_stock(symbol) for symbol in members)


def is_sh_sz_a_stock(symbol: str) -> bool:
    """判断已登记的股票是否属于沪深 A 股。"""
    return symbol.endswith((".SH", ".SZ")) and not symbol.startswith(("900", "200"))


OBJECT_ROLES: dict[ObjectKind, FinancialObjectRole] = {
    "company": "entity",
    "stock": "security",
    "etf": "security",
    "fund": "security",
    "index": "index",
    "industry": "collection",
    "theme": "collection",
    "universe": "collection",
    "portfolio": "portfolio",
    "time_series": "observation",
    "bond": "security",
    "depositary_receipt": "security",
    "other": "unclassified",
}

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

    @computed_field
    @property
    def role(self) -> FinancialObjectRole:
        return OBJECT_ROLES[self.kind]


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
