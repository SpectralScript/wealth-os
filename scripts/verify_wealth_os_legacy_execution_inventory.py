#!/usr/bin/env python3
"""校验 WealthOS 遗留外部执行清单、来源快照和关键调用图事实。"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

PATH_ID_PATTERN = re.compile(r"LEG-PATH-\d{3}")
DATA_ID_PATTERN = re.compile(r"LEG-DATA-\d{3}")
CONFIG_ID_PATTERN = re.compile(r"LEG-CONFIG-\d{3}")
SOURCE_ID_PATTERN = re.compile(r"LEG-SRC-\d{3}")
CODE_TOKEN_PATTERN = re.compile(r"`([^`]+)`")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")

EXPECTED_PATH_IDS = {f"LEG-PATH-{index:03d}" for index in range(1, 26)}
EXPECTED_DATA_IDS = {f"LEG-DATA-{index:03d}" for index in range(1, 8)}
EXPECTED_CONFIG_IDS = {f"LEG-CONFIG-{index:03d}" for index in range(1, 11)}
EXPECTED_SOURCE_IDS = {f"LEG-SRC-{index:03d}" for index in range(1, 6)}
ALLOWED_REACHABILITY = {
    "CONDITIONAL_EXTERNAL_READ",
    "CONDITIONAL_EXTERNAL_WRITE",
    "DEFAULT_EXTERNAL_READ",
    "DEFAULT_INTERNAL_WRITE",
    "DORMANT_EXTENSION",
    "OFFLINE_ONLY",
    "READ_ONLY",
}
ALLOWED_DISPOSITIONS = {"保留", "迁移", "隔离", "删除候选"}
ALLOWED_DATA_DISPOSITIONS = {"保留", "迁移", "隔离", "删除候选", "拆分迁移"}

BACKEND_SIGNATURE = re.compile(
    r"BrokerAdapter|BrokerFxConnector|BrokerCredential|BrokerLiveAdmission|"
    r"BrokerAccountBinding|broker_connector_|broker_live_trading|/fx-conversions|"
    r"submit_order_plan|cancel_order|create_broker_fx_submission|"
    r"process_due_broker_fx_submissions|convert_rebalance_to_order_plans|"
    r"BrokerConnectorSnapshotPuller|IbkrClientPortal|DomesticConnector|"
    r"FutuOpenD|IbkrFlex"
)
WEB_SIGNATURE = re.compile(
    r"/api/v1/(?:brokers|orders|trading|rebalance)|fx-conversions|"
    r"approveOrderPlan|cancelOrder|submitBrokerFxConversion|"
    r"BrokerLiveAdmission|BrokerCredential"
)
RUNTIME_SIGNATURE = re.compile(
    r"BROKER_|broker-worker|broker-scheduler|ibkr-connector|wealth_quant\.broker"
)
TEST_NAME_PATTERN = re.compile(
    r"broker|order|rebalance|fx|trading|ibkr|futu|compose", re.IGNORECASE
)
MIGRATION_NAME_PATTERN = re.compile(
    r"orders_simulation|broker_adapter|rebalance|order_trade|partial_fills|"
    r"broker_events|cancel_request|broker_account_bindings|broker_credential|"
    r"broker_shadow|fx_conversion|cross_currency|broker_statement|broker_fx|"
    r"trading_dataset"
)


@dataclass(frozen=True)
class SourceSnapshot:
    source_id: str
    count: int
    digest: str


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _format_items(items: Iterable[str]) -> str:
    return "、".join(sorted(items))


def _repository_files(root: Path, directory: str, suffixes: set[str]) -> list[Path]:
    return sorted(
        path
        for path in (root / directory).rglob("*")
        if path.is_file() and path.suffix in suffixes
    )


def _discover_sources(root: Path) -> dict[str, list[Path]]:
    backend_explicit = {
        root / "apps/api/app/main.py",
        root / "apps/api/app/api/v1/rebalance.py",
        root / "apps/api/app/api/v1/settings.py",
        root / "apps/api/app/api/v1/trading.py",
        root / "apps/api/app/application/settings_overview.py",
        root / "apps/api/app/models/order.py",
        root / "apps/api/app/models/fx_conversion.py",
        root / "apps/api/app/models/rebalance.py",
        root / "apps/api/app/models/broker_statement.py",
        root / "apps/api/app/schemas/settings.py",
        root / "apps/api/app/services/broker_events.py",
        root / "apps/api/app/services/fx_conversions.py",
        root / "apps/api/app/services/trading.py",
    }
    backend = {
        path
        for path in _repository_files(root, "apps/api/app", {".py"})
        if BACKEND_SIGNATURE.search(path.read_text(encoding="utf-8"))
    } | backend_explicit

    web_explicit = {
        root / "apps/web/src/components/layout/main-navigation.ts",
        root / "apps/web/src/components/layout/foundation-modules.ts",
        root / "apps/web/src/app/(main)/portfolio/[workspace]/page.tsx",
        root / "apps/web/src/app/(main)/risk/[workspace]/page.tsx",
        root / "apps/web/src/app/(main)/decisions/[workspace]/page.tsx",
    }
    web = {
        path
        for path in _repository_files(root, "apps/web/src", {".ts", ".tsx"})
        if ".test." not in path.name
        and ".spec." not in path.name
        and WEB_SIGNATURE.search(path.read_text(encoding="utf-8"))
    } | web_explicit

    runtime_relatives = {
        ".env.development.example",
        ".env.production.example",
        ".env.staging.example",
        ".env.test.example",
        "compose.development.yml",
        "compose.production.yml",
        "compose.staging.yml",
        "compose.test.yml",
        "compose.yml",
        "infra/docker/api.Dockerfile",
        "scripts/wealth-os",
    }
    runtime = {root / relative for relative in runtime_relatives}
    for directory in (".github", "scripts"):
        for path in (root / directory).rglob("*"):
            if (
                path.is_file()
                and path.suffix in {".py", ".sh", ".yml", ".yaml"}
                and "scripts/tests" not in path.relative_to(root).as_posix()
                and not path.name.startswith("verify_wealth_os_")
                and RUNTIME_SIGNATURE.search(path.read_text(encoding="utf-8"))
            ):
                runtime.add(path)

    tests = {
        path
        for directory in ("apps/api/tests", "apps/web/src", "scripts/tests")
        for path in (root / directory).rglob("*")
        if path.is_file()
        and TEST_NAME_PATTERN.search(path.name)
        and (
            path.suffix in {".py", ".ts", ".tsx", ".sh", ".csv", ".xml"}
            or ".test." in path.name
        )
    }
    tests.update(
        {
            root / "apps/api/tests/test_architecture_boundaries.py",
            root / "apps/api/tests/test_product_boundary_architecture.py",
            root / "docs/project/wealth-os-execution-boundary-allowlist.json",
        }
    )

    migrations = {
        path
        for path in (root / "apps/api/alembic/versions").glob("*.py")
        if MIGRATION_NAME_PATTERN.search(path.name)
    }
    return {
        "LEG-SRC-001": sorted(backend),
        "LEG-SRC-002": sorted(web),
        "LEG-SRC-003": sorted(runtime),
        "LEG-SRC-004": sorted(tests),
        "LEG-SRC-005": sorted(migrations),
    }


def _snapshot(root: Path, source_id: str, paths: list[Path]) -> SourceSnapshot:
    digest = hashlib.sha256()
    for path in paths:
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).hexdigest().encode("ascii"))
        digest.update(b"\n")
    return SourceSnapshot(
        source_id=source_id, count=len(paths), digest=digest.hexdigest()
    )


def _function_body(source: str, function_name: str) -> str:
    match = re.search(rf"^def {re.escape(function_name)}\([^\n]*", source, re.MULTILINE)
    if match is None:
        return ""
    tail = source[match.start() :]
    next_function = re.search(r"\n(?=def |class )", tail[1:])
    return tail if next_function is None else tail[: next_function.start() + 1]


def _require_text(
    root: Path,
    relative: str,
    required: Sequence[str],
    errors: list[str],
) -> str:
    path = root / relative
    if not path.is_file():
        errors.append(f"调用图证据文件不存在：{relative}。")
        return ""
    source = path.read_text(encoding="utf-8")
    for marker in required:
        if marker not in source:
            errors.append(f"{relative} 缺少调用图证据：{marker}。")
    return source


def _validate_call_graph(root: Path, errors: list[str]) -> None:
    main = _require_text(
        root,
        "apps/api/app/main.py",
        [
            "include_router(fx_conversions_router",
            "include_router(rebalance_router",
            "include_router(orders_router",
            "include_router(trading_router",
            "include_router(broker_statement_imports_router",
        ],
        errors,
    )
    if "include_router(brokers_router" in main:
        errors.append("main.py 不得重新装配 brokers_router。")

    removed_paths = (
        "apps/api/app/connectors/ibkr_agent.py",
        "apps/api/app/connectors/ibkr_client_portal.py",
        "apps/api/app/connectors/domestic_agent.py",
        "apps/api/app/connectors/qmt_agent.py",
        "apps/api/app/connectors/ptrade_agent.py",
        "apps/api/app/orders/connector.py",
        "apps/api/app/orders/fx_connector.py",
        "apps/api/app/orders/paper.py",
        "apps/api/app/orders/faults.py",
        "apps/api/app/orders/provider_policy.py",
        "apps/api/app/api/v1/brokers.py",
        "apps/api/app/application/broker_operations.py",
        "apps/api/app/services/broker_accounts.py",
        "apps/api/app/services/broker_admissions.py",
        "apps/api/app/services/broker_credentials.py",
        "apps/api/app/services/broker_fx_conversions.py",
        "apps/api/app/services/broker_webhooks.py",
        "apps/api/app/services/broker_safety.py",
        "apps/api/app/security/broker_vault.py",
        "apps/api/app/workers/broker_celery_app.py",
        "apps/api/app/workers/broker_tasks.py",
    )
    for relative in removed_paths:
        if (root / relative).exists():
            errors.append(f"已退役外部执行源码不得重新出现：{relative}。")

    for relative in (
        "apps/api/app/connectors/ibkr_flex.py",
        "apps/api/app/connectors/futu_opend_cash_flow.py",
        "apps/api/app/orders/simulated.py",
        "apps/api/app/services/broker_statement_imports.py",
        "apps/api/app/services/reconciliation.py",
    ):
        if not (root / relative).is_file():
            errors.append(f"受保护的离线或历史事实能力缺失：{relative}。")

    order_service = _require_text(
        root,
        "apps/api/app/services/orders.py",
        [
            'broker_type != "simulated"',
            'environment != "sandbox"',
            'raise OrderApprovalError("WealthOS 只允许 simulated/sandbox 订单模拟。")',
        ],
        errors,
    )
    for marker in ("_default_broker_adapter", ".submit_order(", ".cancel_order("):
        if marker in order_service:
            errors.append(f"订单服务不得保留可重新装配的券商执行端口：{marker}。")

    compose = _require_text(
        root,
        "compose.yml",
        ["  api:", "  data-worker:"],
        errors,
    )
    for marker in ("broker-worker:", "broker-scheduler:", "BROKER_", "CELERY_BROKER_QUEUE"):
        if marker in compose:
            errors.append(f"compose.yml 不得重新出现 broker 装配：{marker}。")

    development_compose = _require_text(
        root,
        "compose.development.yml",
        ["services:"],
        errors,
    )
    if "ibkr-connector:" in development_compose:
        errors.append("compose.development.yml 不得重新装配 ibkr-connector。")

    dockerfile = _require_text(root, "infra/docker/api.Dockerfile", ["AS production"], errors)
    if "AS ibkr-connector" in dockerfile:
        errors.append("API Dockerfile 不得重新提供 ibkr-connector target。")

    cli = _require_text(
        root,
        "scripts/wealth-os",
        ['"${COMPOSE_COMMAND[@]}" up -d "${COMMAND_ARGS[@]}"'],
        errors,
    )
    if "exec -T broker-worker" in cli or "BROKER_LIVE_TRADING_ENABLED" in cli:
        errors.append("CLI 不得重新固化 broker Worker 或 live 配置。")

    for relative in (
        ".env.development.example",
        ".env.staging.example",
        ".env.production.example",
        ".env.test.example",
    ):
        env_text = _require_text(root, relative, ["APP_ENV="], errors)
        if "BROKER_" in env_text or "CELERY_BROKER_QUEUE" in env_text:
            errors.append(f"{relative} 不得重新公开 broker 运行配置。")

    for relative in (
        "apps/web/src/app/(main)/trading/page.tsx",
        "apps/web/src/app/(main)/trading/[workspace]/page.tsx",
        "apps/web/src/app/(main)/trading/trading-workflow.tsx",
        "apps/web/src/app/(main)/settings/settings-workflow.tsx",
    ):
        if (root / relative).exists():
            errors.append(f"生产 Web 不得恢复遗留工作流入口：{relative}。")

    foundation_modules = _require_text(
        root,
        "apps/web/src/components/layout/foundation-modules.ts",
        [
            'href: "/portfolio/accounts"',
            'href: "/risk/issues"',
            'href: "/decisions/proposals"',
        ],
        errors,
    )
    if re.search(r'^\s+href: "/(?:portfolio|risk|decisions)"', foundation_modules, re.MULTILINE):
        errors.append("基础模块定义不得把容器型一级菜单恢复为页面链接。")
    if 'href: "/trading' in foundation_modules:
        errors.append("基础模块定义不得恢复 trading 路径。")

    rebalance_panel = _require_text(
        root,
        "apps/web/src/features/trading/trading-rebalance-panel.tsx",
        ["WealthOS 已关闭券商换汇提交"],
        errors,
    )
    for marker in (
        "submitBrokerFxConversionPlan(",
        "confirmBrokerFxConversionSubmission(",
        "convertRebalanceProposal(",
    ):
        if marker in rebalance_panel:
            errors.append(f"生产再平衡面板不得重新启用外部执行动作：{marker}。")


def _parse_document(
    text: str, errors: list[str]
) -> tuple[set[str], set[str], set[str], list[SourceSnapshot]]:
    path_ids: list[str] = []
    data_ids: list[str] = []
    config_ids: list[str] = []
    source_rows: list[SourceSnapshot] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells:
            continue
        row_id = cells[0]
        if PATH_ID_PATTERN.fullmatch(row_id):
            path_ids.append(row_id)
            if len(cells) != 10:
                errors.append(
                    f"调用图第 {line_number} 行应有 10 列，实际为 {len(cells)} 列。"
                )
                continue
            if any(not cell for cell in cells[1:]):
                errors.append(f"{row_id} 存在空字段。")
            if cells[8] not in ALLOWED_REACHABILITY:
                errors.append(f"{row_id} 的生产可达性 {cells[8]} 不合法。")
            if cells[9] not in ALLOWED_DISPOSITIONS:
                errors.append(f"{row_id} 的处置 {cells[9]} 不合法。")
            if not CODE_TOKEN_PATTERN.findall(cells[2] + cells[3]):
                errors.append(f"{row_id} 缺少代码入口或调用链。")
        elif DATA_ID_PATTERN.fullmatch(row_id):
            data_ids.append(row_id)
            if len(cells) != 7 or any(not cell for cell in cells[1:]):
                errors.append(f"数据表第 {line_number} 行必须有 7 个非空字段。")
            elif cells[5] not in ALLOWED_DATA_DISPOSITIONS:
                errors.append(f"{row_id} 的处置 {cells[5]} 不合法。")
        elif CONFIG_ID_PATTERN.fullmatch(row_id):
            config_ids.append(row_id)
            if len(cells) != 7 or any(not cell for cell in cells[1:]):
                errors.append(f"配置表第 {line_number} 行必须有 7 个非空字段。")
        elif SOURCE_ID_PATTERN.fullmatch(row_id):
            if len(cells) != 5:
                errors.append(
                    f"来源快照第 {line_number} 行应有 5 列，实际为 {len(cells)} 列。"
                )
                continue
            try:
                count = int(cells[2])
            except ValueError:
                count = 0
                errors.append(f"{row_id} 的文件数必须为正整数。")
            digests = [
                token
                for token in CODE_TOKEN_PATTERN.findall(cells[3])
                if SHA256_PATTERN.fullmatch(token)
            ]
            if len(digests) != 1:
                errors.append(f"{row_id} 必须登记一个小写 SHA-256。")
            if not cells[1] or not cells[4]:
                errors.append(f"{row_id} 缺少范围或覆盖方法。")
            source_rows.append(
                SourceSnapshot(
                    source_id=row_id,
                    count=count,
                    digest=digests[0] if digests else "",
                )
            )

    for kind, ids, expected in (
        ("调用图", path_ids, EXPECTED_PATH_IDS),
        ("数据", data_ids, EXPECTED_DATA_IDS),
        ("配置", config_ids, EXPECTED_CONFIG_IDS),
    ):
        counts = Counter(ids)
        duplicates = {item for item, count in counts.items() if count > 1}
        if duplicates:
            errors.append(f"{kind} ID 重复：{_format_items(duplicates)}。")
        actual = set(ids)
        if actual != expected:
            if expected - actual:
                errors.append(f"缺少{kind} ID：{_format_items(expected - actual)}。")
            if actual - expected:
                errors.append(
                    f"存在未知{kind} ID：{_format_items(actual - expected)}。"
                )
    return set(path_ids), set(data_ids), set(config_ids), source_rows


def validate(root: Path, document: Path) -> tuple[list[str], dict[str, SourceSnapshot]]:
    errors: list[str] = []
    if not document.is_file():
        return [f"遗留外部执行清单不存在：{document}。"], {}
    _path_ids, _data_ids, _config_ids, source_rows = _parse_document(
        document.read_text(encoding="utf-8"), errors
    )
    source_counts = Counter(item.source_id for item in source_rows)
    duplicates = {item for item, count in source_counts.items() if count > 1}
    if duplicates:
        errors.append(f"来源快照 ID 重复：{_format_items(duplicates)}。")
    if set(source_counts) != EXPECTED_SOURCE_IDS:
        if EXPECTED_SOURCE_IDS - set(source_counts):
            errors.append(
                f"缺少来源快照：{_format_items(EXPECTED_SOURCE_IDS - set(source_counts))}。"
            )
        if set(source_counts) - EXPECTED_SOURCE_IDS:
            errors.append(
                f"存在未知来源快照：{_format_items(set(source_counts) - EXPECTED_SOURCE_IDS)}。"
            )

    discovered = {
        source_id: _snapshot(root, source_id, paths)
        for source_id, paths in _discover_sources(root).items()
    }
    documented = {item.source_id: item for item in source_rows}
    for source_id, actual in discovered.items():
        expected = documented.get(source_id)
        if expected is None:
            continue
        if expected.count != actual.count:
            errors.append(
                f"{source_id} 文件数漂移：清单 {expected.count}，当前 {actual.count}。"
            )
        if expected.digest != actual.digest:
            errors.append(f"{source_id} 来源快照漂移，请重新审计受影响调用图。")

    _validate_call_graph(root, errors)
    return errors, discovered


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--document",
        type=Path,
        default=Path("docs/project/wealth-os-legacy-execution-inventory.md"),
    )
    parser.add_argument(
        "--print-source-snapshots",
        action="store_true",
        help="输出当前来源组的文件数和聚合 SHA-256。",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.repository_root.resolve()
    document = args.document
    if not document.is_absolute():
        document = root / document
    errors, snapshots = validate(root, document)
    if args.print_source_snapshots:
        for source_id in sorted(snapshots):
            item = snapshots[source_id]
            print(f"{source_id} {item.count} {item.digest}")
    if errors:
        print("WealthOS 遗留外部执行清单校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS 遗留外部执行清单校验通过："
        f"{len(EXPECTED_PATH_IDS)} 条调用路径、"
        f"{len(EXPECTED_DATA_IDS)} 组数据、"
        f"{len(EXPECTED_CONFIG_IDS)} 组配置、"
        f"{len(EXPECTED_SOURCE_IDS)} 组来源快照。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
