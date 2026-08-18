"""执行 WealthQuant 迁移的生产只读盘点。"""

from __future__ import annotations

import argparse
import json
import sys

from app.core.config import get_settings
from app.infrastructure.wealth_quant.migration_inventory import (
    MAX_OBJECTS_LIMIT,
    MAX_OBSERVATION_SECONDS,
    MAX_REFERENCES_LIMIT,
    MigrationInventoryError,
    build_inventory_report,
    build_preflight_report,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    preflight = subparsers.add_parser(
        "preflight",
        help="仅核对配置是否具备执行条件，不连接数据库或对象存储。",
    )
    preflight.add_argument("--json", action="store_true", help="输出 JSON。")

    collect = subparsers.add_parser(
        "collect",
        help="通过强制只读连接采集数据库和对象存储证据。",
    )
    collect.add_argument(
        "--scope",
        choices=("database", "objects", "all"),
        default="all",
    )
    collect.add_argument(
        "--confirm-read-only",
        action="store_true",
        help="确认目标和只读权限已经过人工核验。",
    )
    collect.add_argument(
        "--exact-counts",
        action="store_true",
        help="执行有超时保护的精确行数、时间、NULL 和孤儿核对。",
    )
    collect.add_argument(
        "--observe-seconds",
        type=int,
        default=0,
        help=f"活跃 writer 观察窗口，0 到 {MAX_OBSERVATION_SECONDS} 秒。",
    )
    collect.add_argument(
        "--max-references",
        type=int,
        default=250_000,
        help=f"最多读取的对象引用数，上限 {MAX_REFERENCES_LIMIT}。",
    )
    collect.add_argument(
        "--max-objects",
        type=int,
        default=250_000,
        help=f"最多列举的对象数，上限 {MAX_OBJECTS_LIMIT}。",
    )
    collect.add_argument("--sample-per-prefix", type=int, default=2)
    collect.add_argument("--sample-max-bytes", type=int, default=16 * 1024 * 1024)
    collect.add_argument(
        "--object-base-prefix",
        default="",
        help="bucket 内的可选根前缀，不含 bucket 名。",
    )
    return parser


def _print_preflight(report: dict[str, object], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        return
    blockers = report.get("blockers", [])
    blocker_count = len(blockers) if isinstance(blockers, list) else 0
    print(f"M6.1 只读盘点预检：status={report['status']} blockers={blocker_count}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.command == "preflight":
        _print_preflight(build_preflight_report(settings), as_json=bool(args.json))
        return 0
    if not args.confirm_read_only:
        print(
            "M6.1 只读盘点拒绝执行：必须提供 --confirm-read-only。",
            file=sys.stderr,
        )
        return 2
    try:
        report = build_inventory_report(
            settings,
            scope=str(args.scope),
            exact_counts=bool(args.exact_counts),
            observe_seconds=int(args.observe_seconds),
            max_references=int(args.max_references),
            max_objects=int(args.max_objects),
            sample_per_prefix=int(args.sample_per_prefix),
            sample_max_bytes=int(args.sample_max_bytes),
            object_base_prefix=str(args.object_base_prefix),
        )
    except MigrationInventoryError as exc:
        print(f"M6.1 只读盘点失败：{exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["status"] == "COMPLETE" else 3


if __name__ == "__main__":
    raise SystemExit(main())
