from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.application.trading_data import (
    SnapshotTradingDailyBar,
    TradingDailyBarLike,
    TradingInstrumentReference,
    load_trading_daily_bars_from_snapshot,
    resolve_trading_dataset_reference,
)
from app.core.config import get_settings
from app.domain.financial_objects import (
    BEIJING_EXCHANGES,
    BEIJING_STOCK_MESSAGE,
    INSTRUMENT_KINDS,
    OBJECT_ROLES,
    FinancialObjectRole,
    ObjectKind,
    is_beijing_exchange_index,
    is_beijing_stock,
)
from app.models import (
    CorporateAction,
    Exchange,
    Instrument,
    InstrumentIdentifier,
    Market,
    MarketCalendar,
    MarketRule,
    MarketSession,
)
from app.services.data_platform_quality import list_open_quality_issues

InstrumentSort = Literal["market", "-market", "symbol", "-symbol", "name", "-name"]
_STOCK_TYPES = tuple(raw for raw, kind in INSTRUMENT_KINDS.items() if kind == "stock")


class UnsupportedBeijingStockError(ValueError):
    pass


class UnsupportedBeijingIndexError(ValueError):
    pass


def check_instrument_detail_scope(instrument: Instrument) -> None:
    kind = INSTRUMENT_KINDS.get(instrument.instrument_type.strip().lower())
    if kind == "stock" and is_beijing_stock(instrument.symbol, instrument.exchange.code):
        raise UnsupportedBeijingStockError(BEIJING_STOCK_MESSAGE)
    if kind == "index" and (
        is_beijing_exchange_index(instrument.symbol)
        or (
            instrument.symbol.startswith("899")
            and instrument.exchange.code.upper() in BEIJING_EXCHANGES
        )
    ):
        raise UnsupportedBeijingIndexError("该板块或指数暂无可用行情。")


@dataclass(frozen=True)
class InstrumentDataFreshness:
    latest_trade_date: date | None
    latest_provider_code: str | None
    expected_latest_trade_date: date | None
    status: str
    open_quality_issue_count: int
    worst_quality_severity: str | None
    quality_issue_types: list[str]


def get_market_by_code(db: Session, market_code: str) -> Market | None:
    return db.scalar(
        select(Market).options(selectinload(Market.exchanges)).where(Market.code == market_code)
    )


def list_markets(db: Session) -> list[Market]:
    return list(
        db.scalars(select(Market).options(selectinload(Market.exchanges)).order_by(Market.code))
    )


def get_active_market_rule(
    db: Session,
    market_code: str,
    rule_code: str,
    trade_date: date,
    exchange_code: str | None = None,
) -> MarketRule | None:
    statement = (
        select(MarketRule)
        .join(MarketRule.market)
        .where(
            Market.code == market_code,
            MarketRule.rule_code == rule_code,
            MarketRule.effective_from <= trade_date,
            (MarketRule.effective_to.is_(None)) | (MarketRule.effective_to >= trade_date),
        )
        .order_by(MarketRule.effective_from.desc())
    )
    if exchange_code is not None:
        statement = statement.join(MarketRule.exchange).where(Exchange.code == exchange_code)

    return db.scalar(statement.limit(1))


def is_market_open(db: Session, market_code: str, trade_date: date) -> bool:
    calendar = db.scalar(
        select(MarketCalendar)
        .join(MarketCalendar.market)
        .where(Market.code == market_code, MarketCalendar.trade_date == trade_date)
    )
    return bool(calendar and calendar.is_open)


def list_market_calendar(
    db: Session,
    market_code: str,
    start: date | None = None,
    end: date | None = None,
) -> list[MarketCalendar]:
    statement = (
        select(MarketCalendar)
        .join(MarketCalendar.market)
        .where(Market.code == market_code)
        .order_by(MarketCalendar.trade_date)
    )
    if start is not None:
        statement = statement.where(MarketCalendar.trade_date >= start)
    if end is not None:
        statement = statement.where(MarketCalendar.trade_date <= end)
    return list(db.scalars(statement))


def list_market_sessions(db: Session, market_code: str) -> list[MarketSession]:
    return list(
        db.scalars(
            select(MarketSession)
            .join(MarketSession.market)
            .where(Market.code == market_code)
            .order_by(MarketSession.order)
        )
    )


def list_market_rules(
    db: Session,
    market_code: str,
    trade_date: date | None = None,
    rule_code: str | None = None,
    exchange_code: str | None = None,
) -> list[MarketRule]:
    statement = (
        select(MarketRule)
        .join(MarketRule.market)
        .options(selectinload(MarketRule.exchange))
        .where(Market.code == market_code)
    )
    if rule_code is not None:
        statement = statement.where(MarketRule.rule_code == rule_code)
    if exchange_code is not None:
        statement = statement.join(MarketRule.exchange).where(Exchange.code == exchange_code)
    if trade_date is not None:
        statement = statement.where(
            MarketRule.effective_from <= trade_date,
            (MarketRule.effective_to.is_(None)) | (MarketRule.effective_to >= trade_date),
        ).order_by(MarketRule.rule_code, MarketRule.exchange_id, MarketRule.effective_from.desc())
        active_rules: dict[tuple[str, str | None], MarketRule] = {}
        for rule in db.scalars(statement):
            active_rules.setdefault((rule.rule_code, rule.exchange_id), rule)
        return list(active_rules.values())

    return list(db.scalars(statement.order_by(MarketRule.rule_code, MarketRule.effective_from)))


def _instrument_filters[InstrumentQueryRow: tuple[object, ...]](
    statement: Select[InstrumentQueryRow],
    market_code: str | None,
    query: str | None,
    kind: ObjectKind | None,
    role: FinancialObjectRole | None,
) -> Select[InstrumentQueryRow]:
    column = func.lower(func.trim(Instrument.instrument_type))
    code = func.upper(func.trim(Instrument.symbol))
    statement = statement.where(
        ~and_(
            column.in_(_STOCK_TYPES),
            or_(
                code.like("%.BJ"),
                code.like("BJ.%"),
                Instrument.exchange.has(func.upper(Exchange.code).in_(BEIJING_EXCHANGES)),
            ),
        ),
        ~and_(
            column.in_(tuple(raw for raw, kind in INSTRUMENT_KINDS.items() if kind == "index")),
            or_(
                code.like("899%.BJ"),
                code.like("BJ.899%"),
                and_(
                    code.like("899%"),
                    Instrument.exchange.has(func.upper(Exchange.code).in_(BEIJING_EXCHANGES)),
                ),
            ),
        ),
    )
    if market_code is not None:
        statement = statement.where(Market.code == market_code)
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(
                Instrument.symbol.ilike(pattern),
                Instrument.name.ilike(pattern),
                Instrument.identifiers.any(InstrumentIdentifier.value.ilike(pattern)),
            )
        )
    if kind is not None or role is not None:
        if kind in (None, "other") and role in (None, "unclassified"):
            return statement.where(column.not_in(INSTRUMENT_KINDS))
        aliases = [
            raw
            for raw, mapped in INSTRUMENT_KINDS.items()
            if (kind is None or mapped == kind) and (role is None or OBJECT_ROLES[mapped] == role)
        ]
        statement = statement.where(column.in_(aliases))
    return statement


def list_registered_stock_names(
    db: Session, *, include_securities: bool = False
) -> list[tuple[str, str, str, str]]:
    statement = (
        select(Market.code, Exchange.code, Instrument.symbol, Instrument.name)
        .join_from(Instrument, Instrument.market)
        .join_from(Instrument, Instrument.exchange)
        .order_by(Market.code, Instrument.symbol)
    )
    filtered = _instrument_filters(
        statement, None, None,
        None if include_securities else "stock",
        "security" if include_securities else None,
    )
    return [tuple(row) for row in db.execute(filtered)]


def list_instruments(
    db: Session,
    market_code: str | None = None,
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
    sort: InstrumentSort = "market",
    kind: ObjectKind | None = None,
    role: FinancialObjectRole | None = None,
) -> list[Instrument]:
    statement = (
        select(Instrument)
        .join(Instrument.market)
        .options(selectinload(Instrument.market), selectinload(Instrument.exchange))
        .offset(offset)
        .limit(limit)
    )
    statement = _instrument_filters(statement, market_code, query, kind, role)
    match sort:
        case "market":
            statement = statement.order_by(Market.code, Instrument.symbol)
        case "-market":
            statement = statement.order_by(Market.code.desc(), Instrument.symbol)
        case "symbol":
            statement = statement.order_by(Instrument.symbol, Market.code)
        case "-symbol":
            statement = statement.order_by(Instrument.symbol.desc(), Market.code)
        case "name":
            statement = statement.order_by(Instrument.name, Instrument.symbol)
        case "-name":
            statement = statement.order_by(Instrument.name.desc(), Instrument.symbol)
    return list(db.scalars(statement))


def count_instruments(
    db: Session,
    market_code: str | None = None,
    query: str | None = None,
    kind: ObjectKind | None = None,
    role: FinancialObjectRole | None = None,
) -> int:
    statement = select(func.count()).select_from(Instrument).join(Instrument.market)
    statement = _instrument_filters(statement, market_code, query, kind, role)
    return db.scalar(statement) or 0


def get_instrument_by_market_symbol(
    db: Session,
    market_code: str,
    symbol: str,
    *,
    as_of: date | None = None,
    known_at_lte: datetime | None = None,
) -> Instrument | None:
    market_candidates = [market_code]
    market_alias = {"CN": "CN_A", "CN_A": "CN"}.get(market_code)
    if market_alias is not None:
        market_candidates.append(market_alias)
    lookup_date = as_of or date.today()
    for candidate in market_candidates:
        base_statement = (
            select(Instrument)
            .join(Instrument.market)
            .options(selectinload(Instrument.market), selectinload(Instrument.exchange))
            .where(Market.code == candidate)
        )
        if as_of is None:
            current = db.scalar(base_statement.where(Instrument.symbol == symbol))
            if current is not None:
                return current

        identifier_statement = (
            base_statement.join(Instrument.identifiers)
            .where(
                InstrumentIdentifier.identifier_type == "ticker",
                func.upper(InstrumentIdentifier.value) == symbol.upper(),
                InstrumentIdentifier.valid_from <= lookup_date,
                or_(
                    InstrumentIdentifier.valid_to.is_(None),
                    InstrumentIdentifier.valid_to >= lookup_date,
                ),
            )
            .order_by(
                InstrumentIdentifier.known_at.desc(),
                InstrumentIdentifier.ingested_at.desc(),
            )
        )
        if known_at_lte is not None:
            identifier_statement = identifier_statement.where(
                InstrumentIdentifier.known_at <= known_at_lte
            )
        historical = db.scalar(identifier_statement.limit(1))
        if historical is not None:
            return historical
    return None


def list_instrument_identifiers(
    db: Session,
    *,
    instrument_id: str,
) -> list[InstrumentIdentifier]:
    return list(
        db.scalars(
            select(InstrumentIdentifier)
            .where(InstrumentIdentifier.instrument_id == instrument_id)
            .order_by(
                InstrumentIdentifier.identifier_type,
                InstrumentIdentifier.valid_from,
                InstrumentIdentifier.known_at,
            )
        )
    )


def list_corporate_actions(
    db: Session,
    *,
    instrument_id: str,
    known_at_lte: datetime | None = None,
    ex_date_from: date | None = None,
    ex_date_to: date | None = None,
) -> list[CorporateAction]:
    statement = select(CorporateAction).where(CorporateAction.instrument_id == instrument_id)
    if known_at_lte is not None:
        statement = statement.where(CorporateAction.known_at <= known_at_lte)
    if ex_date_from is not None:
        statement = statement.where(CorporateAction.ex_date >= ex_date_from)
    if ex_date_to is not None:
        statement = statement.where(CorporateAction.ex_date <= ex_date_to)
    rows = list(
        db.scalars(
            statement.order_by(
                CorporateAction.known_at,
                CorporateAction.ingested_at,
                CorporateAction.created_at,
            )
        )
    )
    latest_versions: dict[tuple[str, str], CorporateAction] = {}
    for action in rows:
        latest_versions[(action.provider_code, action.source_event_id)] = action
    return sorted(
        latest_versions.values(),
        key=lambda action: (action.ex_date, action.action_type, action.provider_code),
    )


def get_instrument_profile(
    db: Session,
    market_code: str,
    symbol: str,
    daily_bar_limit: int = 30,
    *,
    as_of: date | None = None,
    known_at_lte: datetime | None = None,
) -> (
    tuple[
        Instrument,
        list[SnapshotTradingDailyBar],
        InstrumentDataFreshness,
        list[InstrumentIdentifier],
        list[CorporateAction],
    ]
    | None
):
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=market_code,
        symbol=symbol,
        as_of=as_of,
        known_at_lte=known_at_lte,
    )
    if instrument is None:
        return None
    check_instrument_detail_scope(instrument)

    identifiers = list_instrument_identifiers(db, instrument_id=instrument.id)
    ticker_symbols = {
        identifier.value for identifier in identifiers if identifier.identifier_type == "ticker"
    }
    ticker_symbols.add(instrument.symbol)
    requested_as_of = as_of or date.today()
    reference = resolve_trading_dataset_reference(
        db,
        snapshot_id=None,
        as_of=requested_as_of,
        symbols=sorted(ticker_symbols),
    )
    if reference.snapshot_id is None or reference.query_start is None:
        raise ValueError("证券详情必须使用 production 日线 Release。")
    loaded_bars, _evidence = load_trading_daily_bars_from_snapshot(
        db,
        snapshot_id=reference.snapshot_id,
        instruments=[
            TradingInstrumentReference(
                instrument_id=instrument.id,
                market=market_code,
                symbol=instrument.symbol,
            )
        ],
        start_date=reference.query_start,
        end_date=requested_as_of,
        settings=get_settings(),
    )
    daily_bars = sorted(loaded_bars, key=lambda row: row.trade_date, reverse=True)[:daily_bar_limit]
    return (
        instrument,
        daily_bars,
        build_instrument_data_freshness(
            db,
            market_code=market_code,
            symbols=ticker_symbols,
            daily_bars=daily_bars,
        ),
        identifiers,
        list_corporate_actions(
            db,
            instrument_id=instrument.id,
            known_at_lte=known_at_lte,
        ),
    )


def build_instrument_data_freshness(
    db: Session,
    *,
    market_code: str,
    symbols: set[str],
    daily_bars: Sequence[TradingDailyBarLike],
) -> InstrumentDataFreshness:
    latest_bar = daily_bars[0] if daily_bars else None
    expected_latest_trade_date = db.scalar(
        select(func.max(MarketCalendar.trade_date))
        .join(MarketCalendar.market)
        .where(
            Market.code == market_code,
            MarketCalendar.is_open.is_(True),
            MarketCalendar.trade_date <= date.today(),
        )
    )
    issues = list_open_quality_issues(db, asset_key="cn_a_daily_bars")
    return InstrumentDataFreshness(
        latest_trade_date=latest_bar.trade_date if latest_bar is not None else None,
        latest_provider_code=latest_bar.provider_id if latest_bar is not None else None,
        expected_latest_trade_date=expected_latest_trade_date,
        status=resolve_data_freshness_status(latest_bar, expected_latest_trade_date),
        open_quality_issue_count=len(issues),
        worst_quality_severity="warning" if issues else None,
        quality_issue_types=sorted({issue.title for issue in issues}),
    )


def resolve_data_freshness_status(
    latest_bar: TradingDailyBarLike | None,
    expected_latest_trade_date: date | None,
) -> str:
    if latest_bar is None:
        return "missing"
    if expected_latest_trade_date is None:
        return "unknown"
    if latest_bar.trade_date < expected_latest_trade_date:
        return "stale"
    return "fresh"


def resolve_worst_quality_severity(severities: list[str]) -> str | None:
    if not severities:
        return None
    rank = {"critical": 4, "error": 3, "warning": 2, "info": 1}
    return max(severities, key=lambda severity: rank.get(severity, 0))
