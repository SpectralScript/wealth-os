import argparse
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import engine_kwargs
from app.services.news import import_news_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="从 CSV 文件导入新闻公告数据。")
    parser.add_argument("--input-file", required=True, help="包含新闻公告数据的 CSV 文件。")
    parser.add_argument(
        "--database-url",
        default=None,
        help="覆盖数据库 URL；默认使用应用 DATABASE_URL。",
    )
    return parser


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
            summary = import_news_csv(db, input_file)
            db.commit()
        except Exception as exc:
            db.rollback()
            parser.exit(status=1, message=f"导入失败：{exc}\n")

    print(
        "导入完成："
        f"created={summary.created} "
        f"updated={summary.updated} "
        f"skipped={summary.skipped}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
