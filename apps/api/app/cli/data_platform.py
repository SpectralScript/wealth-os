"""数据平台 Scheduler/Worker 运维 CLI。"""

from __future__ import annotations

import argparse

from app.workers.data.composition import (
    automation_evaluator,
    task_execution_coordinator,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("evaluate-automations", "评估到期 AutomationPolicy"),
        ("release-retries", "释放到期重试 Task"),
        ("reclaim-expired-attempts", "回收租约已过期的 Attempt"),
    ):
        child = subparsers.add_parser(command, help=help_text)
        child.add_argument("--limit", type=int, default=100)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    limit = int(args.limit)
    if not 1 <= limit <= 1000:
        raise SystemExit("--limit 必须在 1 到 1000 之间。")
    if args.command == "evaluate-automations":
        print(len(automation_evaluator().evaluate_due(limit=limit)))
    elif args.command == "release-retries":
        print(task_execution_coordinator().release_due_retries(limit=limit))
    else:
        result = task_execution_coordinator().reclaim_expired(limit=limit)
        print(result.inspected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
