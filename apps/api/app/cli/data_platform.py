"""WealthOS 外部数据源健康控制面 CLI。"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.api.dependencies.data_platform import get_fixed_data_browser
from app.application.automation_plans import CALENDAR_ITEM
from app.application.source_control_contracts import CatalogPrincipal
from app.db.session import SessionLocal
from app.domain.execution_identity import canonical
from app.domain.fixed_backtest import REAL_MARKET_ITEM, RealMarketSource
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models import User
from app.models.fixed_data import FixedDataAccessReference
from app.services.auth import write_audit
from app.workers.data.composition import source_health_service


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    child = subparsers.add_parser("check-source-health", help="检查到期外部数据源")
    child.add_argument("--limit", type=int, default=100)
    market = subparsers.add_parser("grant-backtest-market", help="登记已核验的私有归档行情")
    market.add_argument("--owner-email", required=True)
    market.add_argument("--label", required=True)
    market.add_argument("--manifest", required=True, type=Path)
    calendar = subparsers.add_parser("grant-trading-calendar", help="登记私有固定交易日历")
    calendar.add_argument("--owner-email", required=True)
    calendar.add_argument("--label", required=True)
    calendar.add_argument("--version-id", required=True)
    feed = subparsers.add_parser(
        "configure-factor-close-feed", help="为指定账号登记 TuShare 盘后评估样本"
    )
    feed.add_argument("--owner-email")
    feed.add_argument("--symbols", nargs="+", required=True)
    feed.add_argument(
        "--market-wide", action="store_true", help="启用全市场 A 股和 ETF，指定股票用于补充数据"
    )
    feed.add_argument("--history-days", type=int, default=540)
    close = subparsers.add_parser("refresh-factor-close-inputs", help="同步一个已收盘批次")
    close.add_argument("--through", type=date.fromisoformat)
    subparsers.add_parser("refresh-market-return-history", help="为 M01 补齐近十年指数标准数据")
    subparsers.add_parser("refresh-stock-selection-history", help="为 S01 补齐全市场长历史")
    return parser


def grant_backtest_market(owner_email: str, label: str, source: RealMarketSource) -> str:
    label = label.strip()
    if not 1 <= len(label) <= 200:
        raise ValueError("行情标签须为 1 至 200 个字符。")
    get_quant_gateway().freeze_backtest_market(source)
    with SessionLocal.begin() as db:
        owner = db.scalar(select(User).where(User.email == owner_email, User.is_active.is_(True)))
        if owner is None:
            raise ValueError("归档行情须登记给一个启用的平台账号。")
        subject = f"user:{owner.id}"
        manifest = canonical(source.model_dump(mode="json"))
        existing = db.scalar(
            select(FixedDataAccessReference).filter_by(
                item_code=REAL_MARKET_ITEM,
                version_id=source.execution,
                owner_subject=subject,
                workspace_key="",
            )
        )
        if existing:
            if (existing.input_versions_json, existing.label, existing.shared) != (
                manifest,
                label,
                False,
            ):
                raise ValueError("已有行情授权与本次登记不同，请保留原固定证据。")
            return existing.id
        reference = FixedDataAccessReference(
            item_code=REAL_MARKET_ITEM,
            version_id=source.execution,
            owner_subject=subject,
            workspace_key="",
            label=label,
            input_versions_json=manifest,
            shared=False,
        )
        db.add(reference)
        db.flush()
        write_audit(
            db,
            "fixed_backtest.market_granted",
            "FixedDataAccessReference",
            "为账号登记已验真的固定归档行情。",
            entity_id=reference.id,
            details={"owner_user_id": owner.id, "source": source.model_dump(mode="json")},
        )
        return reference.id


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "configure-factor-close-feed":
        from app.infrastructure.wealth_quant.factor_close_feed import configure_factor_close_feed

        configure_factor_close_feed(
            args.owner_email, tuple(args.symbols), args.history_days, market_wide=args.market_wide
        )
        print("已登记 TuShare 盘后因子标准数据订阅。")
        return 0
    if args.command in {"refresh-market-return-history", "refresh-stock-selection-history"}:
        from app.infrastructure.wealth_quant.factor_close_feed import (
            refresh_market_return_histories,
            refresh_stock_selection_histories,
        )

        batches = (
            refresh_stock_selection_histories()
            if args.command == "refresh-stock-selection-history"
            else refresh_market_return_histories()
        )
        if not batches:
            raise SystemExit("暂无可补齐的全市场盘后授权批次。")
        for day, count in batches:
            print(f"已为 {day} 绑定 {count} 项长期市场标准输入。")
        return 0
    if args.command == "refresh-factor-close-inputs":
        from app.infrastructure.wealth_quant.factor_close_feed import refresh_factor_close_feeds

        for _, day, count in refresh_factor_close_feeds(args.through):
            print(f"已发布 {day} 收盘批次，共 {count} 项标准输入。")
        return 0
    if args.command == "grant-trading-calendar":
        detail = get_quant_gateway().describe_data_version(args.version_id)
        if detail.kind != "standard" or detail.data_name != "trading_calendar":
            raise SystemExit("须选择受管运行根目录中的标准交易日历版本。")
        with SessionLocal() as db:
            owner = db.scalar(
                select(User.id).where(User.email == args.owner_email, User.is_active.is_(True))
            )
        if owner is None:
            raise SystemExit("交易日历须登记给一个启用的平台账号。")
        print(
            get_fixed_data_browser().register(
                CatalogPrincipal(f"user:{owner}", frozenset({"admin"})),
                item_code=CALENDAR_ITEM,
                version_id=args.version_id,
                label=args.label.strip(),
            )
        )
        return 0
    if args.command == "grant-backtest-market":
        with args.manifest.open("rb") as stream:
            body = stream.read(4097)
        if len(body) > 4096:
            raise SystemExit("行情登记清单超过 4 KiB。")
        print(
            grant_backtest_market(
                args.owner_email, args.label, RealMarketSource.model_validate_json(body)
            )
        )
        return 0
    limit = int(args.limit)
    if not 1 <= limit <= 1000:
        raise SystemExit("--limit 必须在 1 到 1000 之间。")
    print(source_health_service().probe_due(limit=limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
