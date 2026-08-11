#!/usr/bin/env python3
"""以 SQLite 只读连接统计遗留执行表、危险状态和凭证版本，不输出 secret。"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import quote

IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")


class AuditError(RuntimeError):
    """只读审计无法安全完成。"""


def _ident(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise AuditError(f"非法 SQLite 标识符：{value}。")
    return value


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    safe_table = _ident(table)
    return {str(row[1]) for row in connection.execute(f"PRAGMA table_info({safe_table})")}


def _group_counts(
    connection: sqlite3.Connection,
    table: str,
    fields: Sequence[str],
) -> list[dict[str, object]]:
    safe_table = _ident(table)
    safe_fields = [_ident(field) for field in fields]
    if not set(safe_fields) <= _columns(connection, safe_table):
        return []
    selection = ", ".join(safe_fields)
    rows = connection.execute(
        f"SELECT {selection}, COUNT(*) AS row_count "
        f"FROM {safe_table} GROUP BY {selection} ORDER BY {selection}"
    ).fetchall()
    return [
        {**dict(zip(safe_fields, row[:-1], strict=True)), "row_count": int(row[-1])}
        for row in rows
    ]


def audit_sqlite(database: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    if not database.is_file():
        raise AuditError(f"SQLite 数据库不存在：{database}。")
    resolved = database.resolve()
    uri = f"file:{quote(str(resolved), safe='/')}?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise AuditError(f"无法以只读模式打开 SQLite：{exc}。") from exc
    try:
        existing_tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        table_entries = manifest.get("tables")
        tracked_tables = sorted(
            str(item["table"])
            for item in table_entries
            if isinstance(item, dict) and isinstance(item.get("table"), str)
        ) if isinstance(table_entries, list) else []
        table_counts: dict[str, int | None] = {}
        for table in tracked_tables:
            safe_table = _ident(table)
            table_counts[table] = (
                int(connection.execute(f"SELECT COUNT(*) FROM {safe_table}").fetchone()[0])
                if safe_table in existing_tables
                else None
            )

        requirements = manifest.get("runtime_audit_requirements")
        runtime = requirements if isinstance(requirements, dict) else {}
        active_order_statuses = [
            str(item) for item in runtime.get("active_order_statuses", [])
        ]
        dangerous_fx_statuses = [
            str(item) for item in runtime.get("dangerous_fx_statuses", [])
        ]

        order_risk = {
            "non_simulated_total": 0,
            "non_simulated_active": 0,
            "with_broker_order_id": 0,
            "status_distribution": [],
        }
        if "orders" in existing_tables:
            order_columns = _columns(connection, "orders")
            if {"broker_type", "status"} <= order_columns:
                placeholders = ",".join("?" for _ in active_order_statuses)
                order_risk["non_simulated_total"] = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM orders WHERE broker_type != 'simulated'"
                    ).fetchone()[0]
                )
                order_risk["non_simulated_active"] = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM orders "
                        f"WHERE broker_type != 'simulated' AND status IN ({placeholders})",
                        active_order_statuses,
                    ).fetchone()[0]
                )
                if "broker_order_id" in order_columns:
                    order_risk["with_broker_order_id"] = int(
                        connection.execute(
                            "SELECT COUNT(*) FROM orders "
                            "WHERE broker_order_id IS NOT NULL AND broker_order_id != ''"
                        ).fetchone()[0]
                    )
                order_risk["status_distribution"] = _group_counts(
                    connection, "orders", ["broker_type", "environment", "status"]
                )

        credential_distribution = (
            _group_counts(
                connection,
                "broker_credentials",
                ["status", "encryption_version", "key_version"],
            )
            if "broker_credentials" in existing_tables
            else []
        )

        fx_risk = {"dangerous_total": 0, "status_distribution": []}
        if "fx_conversion_submissions" in existing_tables:
            placeholders = ",".join("?" for _ in dangerous_fx_statuses)
            fx_risk["dangerous_total"] = int(
                connection.execute(
                    "SELECT COUNT(*) FROM fx_conversion_submissions "
                    f"WHERE status IN ({placeholders})",
                    dangerous_fx_statuses,
                ).fetchone()[0]
            )
            fx_risk["status_distribution"] = _group_counts(
                connection, "fx_conversion_submissions", ["status", "reservation_status"]
            )

        reconciliation = {
            table: _group_counts(connection, table, ["status"])
            if table in existing_tables
            else []
            for table in ("reconciliation_runs", "reconciliation_issues")
        }
        return {
            "database": str(resolved),
            "mode": "sqlite-read-only",
            "tracked_table_count": len(tracked_tables),
            "existing_tracked_table_count": sum(
                count is not None for count in table_counts.values()
            ),
            "missing_tables": [
                table for table, count in table_counts.items() if count is None
            ],
            "table_counts": table_counts,
            "order_risk": order_risk,
            "fx_submission_risk": fx_risk,
            "credential_distribution": credential_distribution,
            "reconciliation_distribution": reconciliation,
        }
    except sqlite3.Error as exc:
        raise AuditError(f"SQLite 只读审计失败：{exc}。") from exc
    finally:
        connection.close()


def build_parser() -> argparse.ArgumentParser:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=root / "apps/api/wealth_quant.db",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=root / "docs/project/wealth-os-legacy-execution-disposition.json",
    )
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        report = audit_sqlite(args.database, manifest)
    except (OSError, json.JSONDecodeError, AuditError) as exc:
        print(f"遗留执行数据只读审计失败：{exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    counts = report["table_counts"]
    assert isinstance(counts, dict)
    order_risk = report["order_risk"]
    fx_risk = report["fx_submission_risk"]
    assert isinstance(order_risk, dict)
    assert isinstance(fx_risk, dict)
    present_rows = sum(value for value in counts.values() if isinstance(value, int))
    print(
        "遗留执行数据只读审计完成："
        f"跟踪 {report['tracked_table_count']} 张表，"
        f"当前存在 {report['existing_tracked_table_count']} 张、{present_rows} 行；"
        f"非 simulated 活动订单 {order_risk['non_simulated_active']} 行，"
        f"危险 FX submission {fx_risk['dangerous_total']} 行。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
