import argparse
import asyncio

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.datahub.jobs.stock_research_raw import (
    RawFetcher,
    run_next_stock_research_raw_jobs,
)
from app.datahub.provider_raw_fetcher import ProviderRawFetcher
from app.db.session import engine_kwargs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="消费 DataHub 股票投研原始抓取排队任务。")
    parser.add_argument("--database-url", default=None, help="覆盖数据库 URL。")
    parser.add_argument("--limit", default=10, type=int, help="本次最多消费的排队任务数。")
    return parser


async def run_cli_worker(db: Session, *, limit: int) -> int:
    raw_fetcher: RawFetcher = ProviderRawFetcher(db)
    results = await run_next_stock_research_raw_jobs(db, raw_fetcher=raw_fetcher, limit=limit)
    return len(results)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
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
            processed = asyncio.run(run_cli_worker(db, limit=args.limit))
            db.commit()
        except Exception as exc:
            db.rollback()
            parser.exit(status=1, message=f"DataHub 原始抓取任务消费失败：{exc}\n")

    print(f"DataHub 原始抓取任务消费完成：processed={processed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
