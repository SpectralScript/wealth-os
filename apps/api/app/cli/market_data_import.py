import argparse
import asyncio
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.session import engine_kwargs
from app.models import DataProviderRecord
from app.providers.market_data import CsvDailyBarProvider
from app.services.market_data_import import MarketDataImportSummary, import_daily_bars


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Import daily market bars from a CSV file.")
    parser.add_argument("--input-file", required=True, help="CSV file containing daily bars.")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Override database URL. Defaults to application DATABASE_URL.",
    )
    parser.add_argument(
        "--provider-code",
        default="csv-daily-bars",
        help="Data provider code to create or reuse.",
    )
    return parser


def get_or_create_provider(db: Session, provider_code: str, input_file: Path) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == provider_code))
    if provider is None:
        provider = DataProviderRecord(
            code=provider_code,
            name="CSV Daily Bars",
            provider_type="csv",
            config={"path": str(input_file)},
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider

    provider.config = {"path": str(input_file)}
    provider.is_active = True
    return provider


async def run_import(
    db: Session,
    *,
    input_file: Path,
    provider_code: str,
) -> MarketDataImportSummary:
    data_provider = CsvDailyBarProvider(input_file)
    bars = data_provider.read_all_bars()
    if not bars:
        raise ValueError("CSV 文件没有可导入的日 K。")

    provider_record = get_or_create_provider(db, provider_code, input_file)
    symbols = sorted({bar.symbol for bar in bars})
    start = min(bar.trade_date for bar in bars)
    end = max(bar.trade_date for bar in bars)
    return await import_daily_bars(
        db,
        provider_record=provider_record,
        data_provider=data_provider,
        symbols=symbols,
        start=start,
        end=end,
        source_path=str(input_file),
    )


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    input_file = Path(args.input_file)
    database_url = args.database_url or get_settings().database_url

    engine = create_engine(database_url, **engine_kwargs(database_url))
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    with session_local() as db:
        try:
            summary = asyncio.run(
                run_import(db, input_file=input_file, provider_code=args.provider_code)
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            parser.exit(status=1, message=f"导入失败：{exc}\n")

    print(
        "导入完成："
        f"job_id={summary.job_id} "
        f"imported_rows={summary.imported_rows} "
        f"quality_errors={summary.quality_error_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
