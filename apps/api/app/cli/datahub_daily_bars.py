import argparse
import asyncio
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.datahub.jobs.daily_bars import (
    DailyBarDataJobRequest,
    DailyBarDataJobResult,
    DailyBarFetcher,
    run_daily_bar_data_job,
)
from app.datahub.providers.common import NormalizedDailyBar
from app.datahub.providers.tushare_provider import TushareProvider
from app.db.session import engine_kwargs
from app.models import DataProviderRecord


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="执行 DataHub A 股日 K 同步任务。")
    parser.add_argument("--database-url", default=None, help="覆盖数据库 URL。")
    parser.add_argument("--provider-code", default="tushare", help="数据源代码。")
    parser.add_argument("--job-code", default="manual_cn_a_daily_bars", help="DataJob 代码。")
    parser.add_argument("--symbols", required=True, help="逗号分隔的证券代码，例如 600000.SH。")
    parser.add_argument("--start", required=True, help="开始日期，格式 YYYY-MM-DD。")
    parser.add_argument("--end", required=True, help="结束日期，格式 YYYY-MM-DD。")
    parser.add_argument(
        "--fixture-file",
        default=None,
        help="使用本地 TuShare daily fixture payload，主要用于离线验证。",
    )
    return parser


class TushareFixtureDailyBarProvider:
    def __init__(self, fixture_file: Path) -> None:
        self.fixture_file = fixture_file
        self.provider = TushareProvider(token="fixture-token")

    async def fetch_daily_bars(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedDailyBar]:
        import json

        payload = json.loads(self.fixture_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("fixture payload must be a JSON object.")
        symbol_set = set(symbols)
        return [
            bar
            for bar in self.provider.normalize_daily_bars(payload)
            if bar.symbol in symbol_set and start <= bar.trade_date <= end
        ]


def get_or_create_provider(db: Session, provider_code: str) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == provider_code))
    if provider is None:
        provider = DataProviderRecord(
            code=provider_code,
            name=provider_code.upper(),
            provider_type="primary" if provider_code == "tushare" else "supplemental",
            config={"dataset": "cn_a_daily_bars"},
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider

    provider.is_active = True
    return provider


async def run_cli_job(
    db: Session,
    *,
    provider_code: str,
    job_code: str,
    symbols: list[str],
    start: date,
    end: date,
    fixture_file: Path | None,
) -> DailyBarDataJobResult:
    get_or_create_provider(db, provider_code)
    if fixture_file is not None:
        provider: DailyBarFetcher = TushareFixtureDailyBarProvider(fixture_file)
    elif provider_code == "tushare":
        provider = TushareProvider.from_settings(get_settings())
    else:
        raise ValueError("当前 CLI 仅支持 tushare 或 --fixture-file。")

    return await run_daily_bar_data_job(
        db,
        request=DailyBarDataJobRequest(
            job_code=job_code,
            provider_code=provider_code,
            symbols=symbols,
            start=start,
            end=end,
        ),
        provider=provider,
    )


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    database_url = args.database_url or get_settings().database_url
    fixture_file = Path(args.fixture_file) if args.fixture_file else None
    symbols = [symbol.strip() for symbol in args.symbols.split(",") if symbol.strip()]
    if not symbols:
        parser.exit(status=2, message="--symbols 至少需要一个证券代码。\n")

    engine = create_engine(database_url, **engine_kwargs(database_url))
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    with session_local() as db:
        try:
            result = asyncio.run(
                run_cli_job(
                    db,
                    provider_code=args.provider_code,
                    job_code=args.job_code,
                    symbols=symbols,
                    start=date.fromisoformat(args.start),
                    end=date.fromisoformat(args.end),
                    fixture_file=fixture_file,
                )
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            parser.exit(status=1, message=f"DataHub 日 K 同步失败：{exc}\n")

    print(
        "DataHub 日 K 同步完成："
        f"job_id={result.job_id} "
        f"records_fetched={result.records_fetched} "
        f"records_inserted={result.records_inserted} "
        f"records_updated={result.records_updated} "
        f"quality_issues={result.quality_issue_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
