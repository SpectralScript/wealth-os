"""WealthOS 外部数据源健康控制面 CLI。"""

from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import select

from app.api.dependencies.data_platform import get_fixed_data_browser
from app.application.automation_plans import CALENDAR_ITEM
from app.application.source_control_contracts import CatalogPrincipal
from app.db.session import SessionLocal
from app.domain.fixed_backtest import REAL_MARKET_ITEM, RealMarketSource
from app.domain.risk_execution import canonical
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
