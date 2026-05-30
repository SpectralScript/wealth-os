import argparse
import asyncio

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.datahub.jobs.stock_research_raw import (
    RawFetcher,
    run_next_stock_research_raw_jobs,
)
from app.datahub.providers.akshare_provider import load_akshare_client
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.raw_fetcher import (
    RawDataRequest,
    RawDataResult,
    TushareQueryClient,
    fetch_raw_data,
)
from app.datahub.registry import config_text, initialize_dynamic_provider_config
from app.db.session import engine_kwargs
from app.models import DataProviderRecord


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="消费 DataHub 股票投研原始抓取排队任务。")
    parser.add_argument("--database-url", default=None, help="覆盖数据库 URL。")
    parser.add_argument("--limit", default=10, type=int, help="本次最多消费的排队任务数。")
    return parser


class ProviderRawFetcher:
    def __init__(self, db: Session) -> None:
        self.db = db

    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
    ) -> RawDataResult:
        provider = self.db.scalar(
            select(DataProviderRecord).where(DataProviderRecord.code == provider_code)
        )
        if provider is None:
            raise ValueError(f"Data provider does not exist: {provider_code}")
        if provider_code == "tushare":
            return await fetch_raw_data(
                RawDataRequest(provider_code=provider_code, api_name=api_name, params=params),
                tushare_client=build_tushare_query_client(provider),
            )
        if provider_code == "akshare":
            return await fetch_raw_data(
                RawDataRequest(provider_code=provider_code, api_name=api_name, params=params),
                akshare_client=load_akshare_client(),
            )
        raise ValueError(f"Unsupported raw data provider: {provider_code}")


def build_tushare_query_client(provider: DataProviderRecord) -> TushareQueryClient:
    settings = get_settings()
    config = initialize_dynamic_provider_config(provider.code, provider.config or {})
    provider.config = config
    token = config_text(config.get("api_token")) or settings.tushare_token
    base_url = str(config.get("base_url") or settings.tushare_base_url)
    return TushareProvider(token=token, base_url=base_url).get_pro_client()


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
