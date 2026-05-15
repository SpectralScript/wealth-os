import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class DailyBar:
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


class DataProvider(Protocol):
    async def get_symbols(self, market: str) -> list[str]: ...

    async def get_daily_bars(
        self,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[DailyBar]: ...


class CsvDailyBarProvider:
    def __init__(self, csv_path: Path) -> None:
        self.csv_path = csv_path

    async def get_symbols(self, market: str) -> list[str]:
        symbols = {
            row.symbol
            for row in self._read_bars()
            if row.market == market
        }
        return sorted(symbols)

    async def get_daily_bars(
        self,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[DailyBar]:
        symbol_set = set(symbols)
        return [
            row
            for row in self._read_bars()
            if row.symbol in symbol_set and start <= row.trade_date <= end
        ]

    def read_all_bars(self) -> list[DailyBar]:
        return self._read_bars()

    def _read_bars(self) -> list[DailyBar]:
        with self.csv_path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            return [self._parse_row(row) for row in reader]

    def _parse_row(self, row: dict[str, str]) -> DailyBar:
        return DailyBar(
            market=row["market"].strip(),
            symbol=row["symbol"].strip(),
            trade_date=date.fromisoformat(row["trade_date"].strip()),
            open=Decimal(row["open"].strip()),
            high=Decimal(row["high"].strip()),
            low=Decimal(row["low"].strip()),
            close=Decimal(row["close"].strip()),
            volume=int(row["volume"].strip()),
            amount=Decimal(row["amount"].strip()),
        )
