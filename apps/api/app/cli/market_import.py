import argparse
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import engine_kwargs
from app.services.market_import import MarketImportError, import_market_master_data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Import market master data from CSV files.")
    parser.add_argument("--input-dir", required=True, help="Directory containing market CSV files.")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Override database URL. Defaults to application DATABASE_URL.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and summarize CSV files without committing changes.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    input_dir = Path(args.input_dir)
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
            summary = import_market_master_data(db, input_dir, dry_run=args.dry_run)
            if args.dry_run:
                db.rollback()
            else:
                db.commit()
        except MarketImportError as exc:
            db.rollback()
            parser.exit(status=1, message=f"导入失败：{exc}\n")

    counts = " ".join(f"{file_name}={count}" for file_name, count in summary.rows_by_file.items())
    status_text = "试运行完成" if summary.dry_run else "导入完成"
    print(f"{status_text}：total_rows={summary.total_rows} {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
