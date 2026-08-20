#!/usr/bin/env python3
"""验证 M6.19 development 数据库归零入口的环境与目标保护。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/wealth-os"
TEST = ROOT / "scripts/tests/test_wealth_os_cli.sh"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-19-development-database-reset.md"


def main() -> int:
    errors: list[str] = []
    cli = CLI.read_text(encoding="utf-8")
    test = TEST.read_text(encoding="utf-8")
    required_cli = (
        "reset-database 仅允许 development 环境",
        "--confirm-development-database-reset",
        '[[ "${PROJECT_NAME}" == *-development ]]',
        "validate_postgres_identifier POSTGRES_DB",
        "postgres | template0 | template1",
        'com.docker.compose.project',
        'com.docker.compose.service',
        "WHERE datname = '${postgres_database}' AND pid <> pg_backend_pid()",
        'dropdb \\\n    --if-exists --force',
        'createdb \\\n    -U "${postgres_user}" -O "${postgres_user}"',
        "uv run alembic upgrade head",
        "uv run alembic current --check-heads",
    )
    for marker in required_cli:
        if marker not in cli:
            errors.append(f"M6.19 CLI 缺少保护或重建步骤：{marker}。")

    for forbidden in ("down --volumes", "docker volume rm", "rm -rf"):
        function = cli.split("reset_development_database() {", 1)[-1].split("\n}\n", 1)[0]
        if forbidden in function:
            errors.append(f"M6.19 不得删除整个持久卷：{forbidden}。")

    for marker in (
        "必须提供 --confirm-development-database-reset",
        "reset-database 仅允许 development 环境",
        "dropdb --if-exists --force -U wealth_quant wealth_quant",
        "run --rm api uv run alembic current --check-heads",
    ):
        if marker not in test:
            errors.append(f"M6.19 CLI 测试缺少：{marker}。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.19 development 数据库归零文档。")
    else:
        document = DOCUMENT.read_text(encoding="utf-8")
        for marker in (
            "wealth-os-development",
            "wealth_quant",
            "51 个退役旧表",
            "不删除 PostgreSQL volume",
            "M6.18",
        ):
            if marker not in document:
                errors.append(f"M6.19 文档缺少边界说明：{marker}。")

    if errors:
        print("WealthOS M6.19 development 数据库归零门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.19 门禁通过：数据库归零仅限 development，"
        "精确校验 Compose 标签与数据库名，不删除持久卷，并重建到 Alembic head。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
