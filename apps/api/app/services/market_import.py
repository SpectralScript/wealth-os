import csv
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import StringIO
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    record_standard_data_import,
    require_standard_data_admission,
)
from app.models import Exchange, Instrument, Market, MarketCalendar, MarketRule, MarketSession


class MarketImportError(ValueError):
    pass


@dataclass(frozen=True)
class MarketImportRow:
    line_number: int
    values: dict[str, str]

    def __getitem__(self, key: str) -> str:
        return self.values[key]


@dataclass
class MarketImportSummary:
    rows_by_file: dict[str, int] = field(default_factory=dict)
    dry_run: bool = False

    @property
    def total_rows(self) -> int:
        return sum(self.rows_by_file.values())


Importer = Callable[[Session, list[MarketImportRow]], None]

KNOWN_MARKET_COUNTRY_CODES = {
    "CN": "CN",
    "CN_A": "CN",
    "HK": "HK",
    "US": "US",
}


def read_rows(content: bytes) -> list[MarketImportRow]:
    with StringIO(content.decode("utf-8-sig"), newline="") as handle:
        reader = csv.DictReader(handle)
        return [
            MarketImportRow(
                line_number=line_number,
                values={key: (value or "").strip() for key, value in row.items() if key},
            )
            for line_number, row in enumerate(reader, start=2)
        ]


@contextmanager
def row_error_context(row: MarketImportRow) -> Iterator[None]:
    try:
        yield
    except MarketImportError as exc:
        raise MarketImportError(f"line {row.line_number}: {exc}") from exc
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        raise MarketImportError(f"line {row.line_number}: {exc}") from exc


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def parse_time(value: str) -> time:
    if len(value) == 5:
        value = f"{value}:00"
    return time.fromisoformat(value)


def parse_bool(value: str) -> bool:
    normalized_value = value.strip().lower()
    if normalized_value in {"1", "true", "yes", "y"}:
        return True
    if normalized_value in {"0", "false", "no", "n"}:
        return False
    raise MarketImportError(f"is_open 必须是布尔值，当前值={value!r}。")


def parse_optional_date(value: str) -> date | None:
    return parse_date(value) if value else None


def parse_positive_int(value: str, *, field_name: str) -> int:
    parsed_value = int(value)
    if parsed_value <= 0:
        raise MarketImportError(f"{field_name} 必须大于 0，当前值={value!r}。")
    return parsed_value


def validate_positive_decimal_text(value: str, *, field_name: str) -> str:
    parsed_value = Decimal(value)
    if parsed_value <= 0:
        raise MarketImportError(f"{field_name} 必须大于 0，当前值={value!r}。")
    return value


def normalize_country_code(value: str, *, market_code: str) -> str | None:
    country_code = value.strip().upper() or KNOWN_MARKET_COUNTRY_CODES.get(
        market_code.strip().upper()
    )
    if country_code is None:
        return None
    if len(country_code) != 2 or not country_code.isalpha():
        raise MarketImportError(f"country_code 必须是两个英文字母，当前值={value!r}。")
    return country_code


def parse_market_session_values(row: MarketImportRow) -> tuple[time, time, int]:
    start_time = parse_time(row["start_time"])
    end_time = parse_time(row["end_time"])
    if start_time >= end_time:
        raise MarketImportError("start_time 必须早于 end_time。")
    return start_time, end_time, parse_positive_int(row["order"], field_name="order")


def parse_rule_effective_dates(row: MarketImportRow) -> tuple[date, date | None]:
    effective_from = parse_date(row["effective_from"])
    effective_to = parse_optional_date(row["effective_to"])
    if effective_to is not None and effective_to < effective_from:
        raise MarketImportError("effective_to 不能早于 effective_from。")
    return effective_from, effective_to


def validate_rule_trading_parameters(rules: dict[str, object]) -> None:
    if "price_limit_pct" in rules:
        price_limit_pct = parse_rule_decimal(rules["price_limit_pct"], field_name="price_limit_pct")
        if price_limit_pct <= 0:
            raise MarketImportError("price_limit_pct 必须大于 0。")
    if "lot_size" in rules:
        parse_rule_int(rules["lot_size"], field_name="lot_size", minimum=1)
    if "t_plus" in rules:
        parse_rule_int(rules["t_plus"], field_name="t_plus", minimum=0)


def parse_rule_decimal(value: object, *, field_name: str) -> Decimal:
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise MarketImportError(f"{field_name} 必须是数字。") from exc


def parse_rule_int(value: object, *, field_name: str, minimum: int) -> int:
    parsed_value = parse_rule_decimal(value, field_name=field_name)
    if parsed_value != parsed_value.to_integral_value():
        raise MarketImportError(f"{field_name} 必须是整数。")
    integer_value = int(parsed_value)
    if integer_value < minimum:
        if minimum == 0:
            raise MarketImportError(f"{field_name} 不能小于 0。")
        raise MarketImportError(f"{field_name} 必须大于 0。")
    return integer_value


def find_market(db: Session, market_code: str) -> Market:
    market = db.scalar(select(Market).where(Market.code == market_code))
    if market is None:
        raise MarketImportError(f"未找到市场，market_code={market_code}。")
    return market


def find_exchange(db: Session, market_id: str, exchange_code: str) -> Exchange:
    exchange = db.scalar(
        select(Exchange).where(Exchange.market_id == market_id, Exchange.code == exchange_code)
    )
    if exchange is None:
        raise MarketImportError(f"未找到交易所，exchange_code={exchange_code}。")
    return exchange


def import_markets(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = db.scalar(select(Market).where(Market.code == row["code"]))
            country_code = normalize_country_code(
                row.values.get("country_code", ""),
                market_code=row["code"],
            )
            if market is None:
                db.add(
                    Market(
                        code=row["code"],
                        name=row["name"],
                        country_code=country_code,
                        currency=row["currency"],
                        timezone=row["timezone"],
                    )
                )
            else:
                market.name = row["name"]
                market.country_code = country_code
                market.currency = row["currency"]
                market.timezone = row["timezone"]
    db.flush()


def import_exchanges(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = find_market(db, row["market_code"])
            exchange = db.scalar(
                select(Exchange).where(
                    Exchange.market_id == market.id,
                    Exchange.code == row["code"],
                )
            )
            if exchange is None:
                db.add(Exchange(market=market, code=row["code"], name=row["name"]))
            else:
                exchange.name = row["name"]
    db.flush()


def import_instruments(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = find_market(db, row["market_code"])
            exchange = find_exchange(db, market.id, row["exchange_code"])
            lot_size = parse_positive_int(row["lot_size"], field_name="lot_size")
            tick_size = validate_positive_decimal_text(row["tick_size"], field_name="tick_size")
            instrument = db.scalar(
                select(Instrument).where(
                    Instrument.market_id == market.id,
                    Instrument.symbol == row["symbol"],
                )
            )
            if instrument is None:
                db.add(
                    Instrument(
                        market=market,
                        exchange=exchange,
                        symbol=row["symbol"],
                        name=row["name"],
                        instrument_type=row["instrument_type"],
                        lot_size=lot_size,
                        tick_size=tick_size,
                        listing_status=row["listing_status"],
                    )
                )
            else:
                instrument.exchange = exchange
                instrument.name = row["name"]
                instrument.instrument_type = row["instrument_type"]
                instrument.lot_size = lot_size
                instrument.tick_size = tick_size
                instrument.listing_status = row["listing_status"]
    db.flush()


def import_calendars(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = find_market(db, row["market_code"])
            trade_date = parse_date(row["trade_date"])
            calendar = db.scalar(
                select(MarketCalendar).where(
                    MarketCalendar.market_id == market.id,
                    MarketCalendar.trade_date == trade_date,
                )
            )
            if calendar is None:
                db.add(
                    MarketCalendar(
                        market=market,
                        trade_date=trade_date,
                        is_open=parse_bool(row["is_open"]),
                        note=row["note"] or None,
                    )
                )
            else:
                calendar.is_open = parse_bool(row["is_open"])
                calendar.note = row["note"] or None
    db.flush()


def import_sessions(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = find_market(db, row["market_code"])
            start_time, end_time, order = parse_market_session_values(row)
            session = db.scalar(
                select(MarketSession).where(
                    MarketSession.market_id == market.id,
                    MarketSession.name == row["name"],
                )
            )
            if session is None:
                db.add(
                    MarketSession(
                        market=market,
                        name=row["name"],
                        start_time=start_time,
                        end_time=end_time,
                        order=order,
                    )
                )
            else:
                session.start_time = start_time
                session.end_time = end_time
                session.order = order
    db.flush()


def import_rules(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = find_market(db, row["market_code"])
            exchange = (
                find_exchange(db, market.id, row["exchange_code"]) if row["exchange_code"] else None
            )
            effective_from, effective_to = parse_rule_effective_dates(row)
            rule = db.scalar(
                select(MarketRule).where(
                    MarketRule.market_id == market.id,
                    MarketRule.exchange_id == (exchange.id if exchange else None),
                    MarketRule.rule_code == row["rule_code"],
                    MarketRule.effective_from == effective_from,
                )
            )
            rules = json.loads(row["rules_json"])
            if not isinstance(rules, dict):
                raise MarketImportError("rules_json 必须是 JSON object。")
            validate_rule_trading_parameters(rules)
            if rule is None:
                db.add(
                    MarketRule(
                        market=market,
                        exchange=exchange,
                        rule_code=row["rule_code"],
                        effective_from=effective_from,
                        effective_to=effective_to,
                        rules=rules,
                    )
                )
            else:
                rule.effective_to = effective_to
                rule.rules = rules
    db.flush()


def run_import_steps(db: Session, input_dir: Path, summary: MarketImportSummary) -> None:
    import_steps = [
        ("markets.csv", import_markets),
        ("exchanges.csv", import_exchanges),
        ("instruments.csv", import_instruments),
        ("market_calendars.csv", import_calendars),
        ("market_sessions.csv", import_sessions),
        ("market_rules.csv", import_rules),
    ]

    try:
        admission = require_standard_data_admission("market_reference_import", db=db)
    except DataSourceNotAdmittedError as error:
        raise MarketImportError(str(error)) from error
    manifest: dict[str, str] = {}
    for file_name, importer in import_steps:
        path = input_dir / file_name
        if not path.is_file():
            summary.rows_by_file[file_name] = 0
            continue
        content = path.read_bytes()
        manifest[file_name] = sha256(content).hexdigest()
        rows = read_rows(content)
        try:
            importer(db, rows)
        except MarketImportError as exc:
            raise MarketImportError(f"{file_name}: {exc}") from exc
        summary.rows_by_file[file_name] = len(rows)
    if manifest:
        digest = sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()
        record_standard_data_import(db, admission, digest)


def import_market_master_data(
    db: Session,
    input_dir: Path,
    *,
    dry_run: bool = False,
) -> MarketImportSummary:
    summary = MarketImportSummary(dry_run=dry_run)

    if dry_run:
        transaction = db.begin_nested()
        try:
            run_import_steps(db, input_dir, summary)
        finally:
            transaction.rollback()
        return summary

    run_import_steps(db, input_dir, summary)
    return summary
