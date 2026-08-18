"""WealthOS 外部数据源健康控制面 CLI。"""

from __future__ import annotations

import argparse

from app.workers.data.composition import source_health_service


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    child = subparsers.add_parser("check-source-health", help="检查到期外部数据源")
    child.add_argument("--limit", type=int, default=100)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    limit = int(args.limit)
    if not 1 <= limit <= 1000:
        raise SystemExit("--limit 必须在 1 到 1000 之间。")
    print(source_health_service().probe_due(limit=limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
