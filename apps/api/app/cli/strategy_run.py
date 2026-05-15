import argparse

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import engine_kwargs
from app.services.strategy_signals import run_strategy_version, seed_default_strategies


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行内置策略并生成策略信号。")
    parser.add_argument("--strategy", required=True, help="策略代码，例如 simple_momentum。")
    parser.add_argument("--market", required=True, help="市场代码，例如 CN。")
    parser.add_argument(
        "--symbol",
        action="append",
        required=True,
        help="证券代码，可重复传入多个 --symbol。",
    )
    parser.add_argument("--version", default="v1", help="策略版本，默认 v1。")
    parser.add_argument(
        "--database-url",
        default=None,
        help="覆盖数据库 URL；默认使用应用 DATABASE_URL。",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    database_url = args.database_url or get_settings().database_url

    engine = create_engine(database_url, **engine_kwargs(database_url))
    if database_url.startswith("sqlite"):
        Base.metadata.create_all(engine)

    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    with session_local() as db:
        try:
            seed_default_strategies(db)
            summary = run_strategy_version(
                db,
                strategy_code=args.strategy,
                version=args.version,
                market=args.market,
                symbols=args.symbol,
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            parser.exit(status=1, message=f"策略运行失败：{exc}\n")

    print(
        f"strategy={args.strategy} "
        f"version={args.version} "
        f"run_id={summary.run_id} "
        f"created_or_updated_signals={summary.created_or_updated_signals} "
        f"status={summary.status}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
