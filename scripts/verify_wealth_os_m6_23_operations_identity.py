#!/usr/bin/env python3
"""验证 WealthOS 运维身份不再复用 WealthQuant 平台存储身份。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_MARKERS: dict[str, tuple[str, ...]] = {
    ".env.development.example": (
        "WEALTH_OS_COMPOSE_PROJECT_PREFIX=wealth-os",
        "POSTGRES_DB=wealth_os",
        "POSTGRES_USER=wealth_os",
        "POSTGRES_PASSWORD=wealth_os_dev",
        "DATABASE_URL=postgresql+psycopg://wealth_os:wealth_os_dev@postgres:5432/wealth_os",
    ),
    ".env.test.example": (
        "POSTGRES_DB=wealth_os_test",
        "POSTGRES_USER=wealth_os_test",
        "POSTGRES_PASSWORD=wealth_os_test",
        "DATABASE_URL=postgresql+psycopg://wealth_os_test:wealth_os_test@postgres:5432/wealth_os_test",
    ),
    ".env.staging.example": (
        "CORS_ORIGINS=https://wealth-os-staging.example.com",
        "POSTGRES_DB=wealth_os",
        "POSTGRES_USER=wealth_os",
        "DATABASE_URL=postgresql+psycopg://wealth_os:replace-with-strong-postgres-password@postgres:5432/wealth_os",
        "BACKUP_ROOT=/backups/wealth-os",
        "CLICKHOUSE_USER=wealth_os",
        "CLICKHOUSE_DB=wealth_os",
        "MINIO_ROOT_USER=wealthos",
        "NEXT_PUBLIC_API_BASE_URL=https://api-staging.wealth-os.example.com",
        "CADDY_WEB_HOST=wealth-os-staging.example.com",
        "CADDY_API_HOST=api-staging.wealth-os.example.com",
    ),
    ".env.production.example": (
        "CORS_ORIGINS=https://wealth-os.example.com",
        "POSTGRES_DB=wealth_os",
        "POSTGRES_USER=wealth_os",
        "DATABASE_URL=postgresql+psycopg://wealth_os:replace-with-strong-postgres-password@postgres:5432/wealth_os",
        "BACKUP_ROOT=/backups/wealth-os",
        "CLICKHOUSE_USER=wealth_os",
        "CLICKHOUSE_DB=wealth_os",
        "MINIO_ROOT_USER=wealthos",
        "NEXT_PUBLIC_API_BASE_URL=https://api.wealth-os.example.com",
        "CADDY_WEB_HOST=wealth-os.example.com",
        "CADDY_API_HOST=api.wealth-os.example.com",
    ),
    "apps/api/app/core/config.py": (
        'database_url: str = "sqlite:///./wealth_os.db"',
        'postgres_db: str = "wealth_os"',
        'postgres_user: str = "wealth_os"',
    ),
    "apps/api/alembic.ini": ("sqlalchemy.url = sqlite:///./wealth_os.db",),
    "scripts/wealth-os": (
        'configured_prefix:-wealth-os',
        'PROJECT_NAME="${project_prefix}-${ENVIRONMENT}"',
    ),
    "scripts/wealth-quant": (
        'export WEALTH_OS_COMPOSE_PROJECT_PREFIX="wealth-os"',
        'exec "${SCRIPT_DIR}/wealth-os" "$@"',
    ),
    "scripts/ops/backup_postgres.sh": (
        "/backups/wealth-os",
        "wealth-os-development-postgres-1",
        'POSTGRES_DB="${POSTGRES_DB:-wealth_os}"',
        'POSTGRES_USER="${POSTGRES_USER:-wealth_os}"',
    ),
    "scripts/ops/restore_postgres.sh": (
        "/backups/wealth-os",
        "wealth-os-development-postgres-1",
        'POSTGRES_DB="${POSTGRES_DB:-wealth_os_restore}"',
        'POSTGRES_USER="${POSTGRES_USER:-wealth_os}"',
    ),
    "scripts/ops/backup_clickhouse.sh": (
        "/backups/wealth-os",
        "wealth-os-development-clickhouse-1",
        'CLICKHOUSE_DB="${CLICKHOUSE_DB:-wealth_os}"',
    ),
    "scripts/ops/sync_minio.sh": (
        'MINIO_ALIAS="${MINIO_ALIAS:-wealth-os}"',
        "${MINIO_ALIAS}/wealthquant-artifacts",
        "/backups/wealth-os/minio",
    ),
    "docs/reference/configuration.md": (
        "显式配置和缺省值均为 `wealth-os`",
        "禁止隐式回退旧身份",
    ),
    "docs/operations/deployment.md": (
        "CLI 缺省值都通过 `WEALTH_OS_COMPOSE_PROJECT_PREFIX=wealth-os`",
        "强制使用 `wealth-os` 前缀",
    ),
    "docs/operations/release-validation.md": (
        "sqlite:////private/tmp/wealth_os_alembic.sqlite",
    ),
}

MANAGED_PATHS = tuple(EXPECTED_MARKERS) + (
    ".github/workflows/ci.yml",
    "scripts/tests/rehearse_postgres_backup_restore.sh",
    "scripts/tests/test_compose_config.sh",
    "scripts/tests/test_postgres_backup_restore.sh",
    "scripts/tests/test_wealth_os_cli.sh",
)

FORBIDDEN_PATTERNS = (
    re.compile(r"POSTGRES_(?:DB|USER|PASSWORD)[=:]\s*wealth_quant(?:_test)?(?:\s|$)"),
    re.compile(r"postgresql\+psycopg://wealth_quant(?:_test)?[:@/]"),
    re.compile(r"sqlite:///\./wealth_quant\.db"),
    re.compile(r"/backups/wealth-quant(?:/|\s|$)"),
    re.compile(r"wealth-quant-(?:postgres|clickhouse)-1"),
    re.compile(r"wealth_quant_(?:test|restore)(?:\s|[\"'])"),
    re.compile(r"MINIO_ROOT_USER=wealthquant(?:\s|$)"),
    re.compile(r"https?://(?:api(?:-staging)?\.)?quant(?:-staging)?\.(?:example\.com|internal)"),
    re.compile(r"wealth-quant-<environment>"),
    re.compile(r"sqlite:////private/tmp/wealth_quant_alembic\.sqlite"),
)


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def main() -> int:
    errors: list[str] = []
    for relative, markers in EXPECTED_MARKERS.items():
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"缺少运维身份受控文件：{relative}。")
            continue
        source = path.read_text(encoding="utf-8")
        for marker in markers:
            if marker not in source:
                errors.append(f"{relative} 缺少 WealthOS 运维身份：{marker}。")

    local_env = ROOT / ".env.development"
    if local_env.exists():
        local_source = local_env.read_text(encoding="utf-8")
        for marker in (
            "POSTGRES_DB=wealth_os",
            "POSTGRES_USER=wealth_os",
            "POSTGRES_PASSWORD=wealth_os_dev",
            "DATABASE_URL=postgresql+psycopg://wealth_os:wealth_os_dev@postgres:5432/wealth_os",
        ):
            if marker not in local_source:
                errors.append(f"本地 development 配置缺少 WealthOS 运维身份：{marker}。")

    for relative in MANAGED_PATHS:
        source = _read(relative)
        for pattern in FORBIDDEN_PATTERNS:
            match = pattern.search(source)
            if match:
                errors.append(
                    f"{relative} 仍含 WealthQuant 运维身份残留：{match.group(0)!r}。"
                )

    compose = _read("compose.yml")
    for preserved in (
        "wealth_quant_runtime_data:",
        "/var/lib/wealthquant/runtime",
        "wealthquant-artifacts",
    ):
        if preserved not in compose:
            errors.append(f"不得误删真正的 WealthQuant runtime/artifact 身份：{preserved}。")

    if errors:
        print("WealthOS M6.23 运维身份门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.23 门禁通过：PostgreSQL、SQLite、ClickHouse、MinIO、备份与 Compose "
        "运维身份已归属 WealthOS，并保留 WealthQuant runtime/artifact 技术身份。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
