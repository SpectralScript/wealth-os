import csv
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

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


def read_rows(input_dir: Path, file_name: str) -> list[MarketImportRow]:
    path = input_dir / file_name
    if not path.exists():
        return []

    with path.open(newline="", encoding="utf-8-sig") as handle:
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
    return value.strip().lower() in {"1", "true", "yes", "y"}


def parse_optional_date(value: str) -> date | None:
    return parse_date(value) if value else None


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
            if market is None:
                db.add(
                    Market(
                        code=row["code"],
                        name=row["name"],
                        currency=row["currency"],
                        timezone=row["timezone"],
                    )
                )
            else:
                market.name = row["name"]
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
                        lot_size=int(row["lot_size"]),
                        tick_size=row["tick_size"],
                        listing_status=row["listing_status"],
                    )
                )
            else:
                instrument.exchange = exchange
                instrument.name = row["name"]
                instrument.instrument_type = row["instrument_type"]
                instrument.lot_size = int(row["lot_size"])
                instrument.tick_size = row["tick_size"]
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
                        start_time=parse_time(row["start_time"]),
                        end_time=parse_time(row["end_time"]),
                        order=int(row["order"]),
                    )
                )
            else:
                session.start_time = parse_time(row["start_time"])
                session.end_time = parse_time(row["end_time"])
                session.order = int(row["order"])
    db.flush()


def import_rules(db: Session, rows: list[MarketImportRow]) -> None:
    for row in rows:
        with row_error_context(row):
            market = find_market(db, row["market_code"])
            exchange = (
                find_exchange(db, market.id, row["exchange_code"]) if row["exchange_code"] else None
            )
            effective_from = parse_date(row["effective_from"])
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
            if rule is None:
                db.add(
                    MarketRule(
                        market=market,
                        exchange=exchange,
                        rule_code=row["rule_code"],
                        effective_from=effective_from,
                        effective_to=parse_optional_date(row["effective_to"]),
                        rules=rules,
                    )
                )
            else:
                rule.effective_to = parse_optional_date(row["effective_to"])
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

    for file_name, importer in import_steps:
        rows = read_rows(input_dir, file_name)
        try:
            importer(db, rows)
        except MarketImportError as exc:
            raise MarketImportError(f"{file_name}: {exc}") from exc
        summary.rows_by_file[file_name] = len(rows)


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
