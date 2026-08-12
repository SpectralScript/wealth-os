#!/usr/bin/env python3
"""阻止 WealthOS 新增或重新装配券商写接口、真实订单提交与自动执行依赖。"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
RISK_PATTERN = re.compile(
    r"broker|order|trading|rebalance|fx[_-]?conversion|live[_-]?admission|connector",
    re.IGNORECASE,
)
ROUTE_RISK_PATTERN = re.compile(
    r"broker|order|trading|rebalance|fx[_-]?conversion|live[_-]?admission",
    re.IGNORECASE,
)
BROKER_SDK_MODULES = frozenset(
    {
        "futu",
        "ibapi",
        "ib_insync",
        "ptrade",
        "qmt",
        "xtquant",
    }
)
MUTATION_MARKERS = (
    "postJson<",
    "patchJson<",
    'method: "DELETE"',
    "method: 'DELETE'",
)
CLASSIFICATIONS = frozenset(
    {
        "LEGACY_FROZEN",
        "ALLOWED_OFFLINE_FACT",
        "ALLOWED_SIMULATION",
        "ALLOWED_READ_ONLY",
        "ALLOWED_INTERNAL_DECISION",
    }
)
LEGACY_ONLY_CATEGORIES = frozenset(
    {
        "external_http_writes",
        "broker_schedules",
        "compose_services",
        "broker_sdk_imports",
        "public_broker_settings",
    }
)
EXPECTED_CATEGORIES = frozenset(
    {
        "api_route_mounts",
        "api_mutation_routes",
        "external_http_writes",
        "broker_adapter_implementations",
        "broker_adapter_calls",
        "default_broker_adapter",
        "broker_schedules",
        "compose_services",
        "public_broker_settings",
        "web_mutation_clients",
        "web_navigation",
        "broker_sdk_imports",
    }
)
TARGET_NAVIGATION_FILES = (
    "apps/web/src/components/layout/main-navigation.ts",
    "apps/web/src/components/layout/workflow-definitions.ts",
)
TARGET_ROUTE_MODULES = frozenset(
    {
        "broker_statement_imports",
        "brokers",
        "fx_conversions",
        "orders",
        "rebalance",
        "trading",
    }
)
OFFLINE_CONNECTOR_FILES = (
    "apps/api/app/connectors/futu_opend_cash_flow.py",
    "apps/api/app/connectors/ibkr_flex.py",
)


@dataclass(frozen=True)
class BoundaryManifest:
    document: str
    classes: dict[str, dict[str, set[str]]]


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _literal_string(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _call_name(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except AttributeError:
        return node.__class__.__name__


class _ContextVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.context: list[str] = []

    @property
    def qualname(self) -> str:
        return ".".join(self.context) or "<module>"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.context.append(node.name)
        self.generic_visit(node)
        self.context.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.context.append(node.name)
        self.generic_visit(node)
        self.context.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self.context.append(node.name)
        self.generic_visit(node)
        self.context.pop()


def discover_route_mounts(root: Path) -> set[str]:
    path = root / "apps/api/app/main.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    surfaces: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "include_router" or not node.args:
            continue
        router = _call_name(node.args[0])
        if RISK_PATTERN.search(router):
            surfaces.add(f"apps/api/app/main.py:{router}")
    return surfaces


def discover_mutation_routes_from_source(relative: str, source: str) -> set[str]:
    tree = ast.parse(source)
    surfaces: set[str] = set()
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        function_source = ast.get_source_segment(source, node) or ""
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(
                decorator.func, ast.Attribute
            ):
                continue
            method = decorator.func.attr.upper()
            route = _literal_string(decorator.args[0]) if decorator.args else None
            if method not in WRITE_METHODS or route is None:
                continue
            evidence = " ".join((relative, route, node.name, function_source))
            if ROUTE_RISK_PATTERN.search(evidence):
                surfaces.add(f"{relative}:{method}:{route}:{node.name}")
    return surfaces


def discover_mutation_routes(root: Path) -> set[str]:
    route_root = root / "apps/api/app/api/v1"
    main_tree = ast.parse((root / "apps/api/app/main.py").read_text(encoding="utf-8"))
    imported_router_modules: dict[str, str] = {}
    for node in main_tree.body:
        if not isinstance(node, ast.ImportFrom) or not node.module:
            continue
        if not node.module.startswith("app.api.v1."):
            continue
        module_name = node.module.rsplit(".", maxsplit=1)[-1]
        for imported in node.names:
            if imported.name == "router":
                imported_router_modules[imported.asname or imported.name] = module_name
    mounted_router_names = {
        _call_name(node.args[0])
        for node in ast.walk(main_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "include_router"
        and node.args
    }
    mounted_modules = {
        imported_router_modules[name]
        for name in mounted_router_names
        if name in imported_router_modules
    }
    surfaces: set[str] = set()
    for path in sorted(route_root.glob("*.py")):
        if path.stem not in mounted_modules:
            continue
        relative = _relative(path, root)
        source = path.read_text(encoding="utf-8")
        explicit_signature = re.search(
            r"broker_|broker-|Broker|submit_order|cancel_order|"
            r"fx_conversion|fx-conversion|live_admission",
            source,
        )
        if path.stem not in TARGET_ROUTE_MODULES and explicit_signature is None:
            continue
        surfaces.update(
            discover_mutation_routes_from_source(
                relative,
                source,
            )
        )
    return surfaces


class _HttpWriteVisitor(_ContextVisitor):
    def __init__(self, relative: str) -> None:
        super().__init__()
        self.relative = relative
        self.surfaces: set[str] = set()

    def visit_Call(self, node: ast.Call) -> None:
        method = next(
            (
                _literal_string(keyword.value)
                for keyword in node.keywords
                if keyword.arg == "method"
            ),
            None,
        )
        positional_target: ast.AST | None = None
        if method is None and isinstance(node.func, ast.Attribute):
            candidate = node.func.attr.upper()
            if candidate in WRITE_METHODS:
                method = candidate
                positional_target = node.args[0] if node.args else None
            elif node.args:
                method = _literal_string(node.args[0])
                positional_target = node.args[1] if len(node.args) > 1 else None
        if method is not None and method.upper() in WRITE_METHODS:
            target = next(
                (
                    _call_name(keyword.value)
                    for keyword in node.keywords
                    if keyword.arg in {"path", "url"}
                ),
                _call_name(positional_target)
                if positional_target is not None
                else _call_name(node.func),
            )
            self.surfaces.add(
                f"{self.relative}:{self.qualname}:{method.upper()}:{target}"
            )
        self.generic_visit(node)


def discover_external_http_writes_from_source(relative: str, source: str) -> set[str]:
    visitor = _HttpWriteVisitor(relative)
    visitor.visit(ast.parse(source))
    return visitor.surfaces


def discover_external_http_writes(root: Path) -> set[str]:
    surfaces: set[str] = set()
    for directory in ("apps/api/app/connectors", "apps/api/app/orders"):
        for path in sorted((root / directory).glob("*.py")):
            source = path.read_text(encoding="utf-8")
            if not RISK_PATTERN.search(f"{path.name} {source}"):
                continue
            surfaces.update(
                discover_external_http_writes_from_source(
                    _relative(path, root),
                    source,
                )
            )
    return surfaces


class _AdapterVisitor(_ContextVisitor):
    def __init__(self, relative: str) -> None:
        super().__init__()
        self.relative = relative
        self.implementations: set[str] = set()
        self.calls: set[str] = set()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if self.context and node.name in {"submit_order", "cancel_order"}:
            class_name = self.context[-1]
            self.implementations.add(f"{self.relative}:{class_name}.{node.name}")
        super().visit_FunctionDef(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute):
            attribute = node.func.attr
            receiver = _call_name(node.func.value)
            is_order_call = attribute in {"submit_order", "cancel_order"}
            is_fx_call = (
                self.relative.endswith("services/broker_fx_conversions.py")
                and attribute in {"submit", "confirm", "status"}
                and "adapter" in receiver
            )
            if is_order_call or is_fx_call:
                self.calls.add(
                    f"{self.relative}:{self.qualname}:{receiver}.{attribute}"
                )
        self.generic_visit(node)


def discover_adapter_surfaces(root: Path) -> tuple[set[str], set[str]]:
    implementations: set[str] = set()
    calls: set[str] = set()
    for path in sorted((root / "apps/api/app").rglob("*.py")):
        relative = _relative(path, root)
        source = path.read_text(encoding="utf-8")
        if not re.search(
            r"submit_order|cancel_order|active_adapter\.(?:submit|confirm|status)",
            source,
        ):
            continue
        visitor = _AdapterVisitor(relative)
        visitor.visit(ast.parse(source))
        implementations.update(visitor.implementations)
        calls.update(visitor.calls)
    return implementations, calls


def discover_default_broker_adapter(root: Path) -> set[str]:
    relative = "apps/api/app/services/orders.py"
    source = (root / relative).read_text(encoding="utf-8")
    tree = ast.parse(source)
    function = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_default_broker_adapter"
        ),
        None,
    )
    if function is None:
        return set()
    surfaces: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in {"paper", "qmt", "ptrade", "ibkr", "futu"}:
                surfaces.add(f"{relative}:broker_type={node.value}")
        elif isinstance(node, ast.Call):
            name = _call_name(node.func)
            if name.endswith("BrokerAdapter"):
                surfaces.add(f"{relative}:adapter={name}")
    return surfaces


def discover_broker_schedules_from_source(relative: str, source: str) -> set[str]:
    surfaces: set[str] = set()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value.startswith("wealth_quant.broker.")
        ):
            surfaces.add(f"{relative}:{node.value}")
    return surfaces


def discover_broker_schedules(root: Path) -> set[str]:
    surfaces: set[str] = set()
    worker_root = root / "apps/api/app/workers"
    for path in sorted(worker_root.rglob("*.py")):
        relative = _relative(path, root)
        source = path.read_text(encoding="utf-8")
        if "wealth_quant.broker." not in source:
            continue
        surfaces.update(discover_broker_schedules_from_source(relative, source))
    return surfaces


def discover_compose_services_from_source(relative: str, source: str) -> set[str]:
    lines = source.splitlines()
    in_services = False
    services: list[tuple[str, list[str]]] = []
    current_name: str | None = None
    current_body: list[str] = []
    for line in lines:
        if line == "services:":
            in_services = True
            continue
        if in_services and line and not line.startswith(" "):
            break
        service_match = re.match(r"^  ([a-zA-Z0-9_-]+):\s*$", line)
        if in_services and service_match:
            if current_name is not None:
                services.append((current_name, current_body))
            current_name = service_match.group(1)
            current_body = []
        elif current_name is not None:
            current_body.append(line)
    if current_name is not None:
        services.append((current_name, current_body))

    surfaces: set[str] = set()
    for name, body_lines in services:
        body = "\n".join(body_lines)
        is_target = RISK_PATTERN.search(name) is not None or re.search(
            r"broker_celery_app|ibkr_agent|qmt_agent|ptrade_agent|"
            r"BROKER_CONNECTOR_ENDPOINTS",
            body,
            re.IGNORECASE,
        )
        if not is_target:
            continue
        profiles: list[str] = []
        for index, line in enumerate(body_lines):
            inline_profiles = re.match(r"^    profiles:\s*\[([^]]*)\]\s*$", line)
            if inline_profiles:
                profiles.extend(
                    item.strip().strip("\"'")
                    for item in inline_profiles.group(1).split(",")
                    if item.strip()
                )
                continue
            if not re.match(r"^    profiles:\s*$", line):
                continue
            for candidate in body_lines[index + 1 :]:
                profile = re.match(r"^      -\s+([^\s#]+)", candidate)
                if profile:
                    profiles.append(profile.group(1))
                    continue
                if candidate.strip():
                    break
        profile_value = ",".join(sorted(profiles)) if profiles else "DEFAULT"
        surfaces.add(f"{relative}:{name}:profile={profile_value}")
    return surfaces


def discover_compose_services(root: Path) -> set[str]:
    surfaces: set[str] = set()
    for path in sorted(root.glob("compose*.yml")):
        surfaces.update(
            discover_compose_services_from_source(
                _relative(path, root),
                path.read_text(encoding="utf-8"),
            )
        )
    return surfaces


def discover_public_broker_settings(root: Path) -> set[str]:
    relative = "apps/api/app/core/config.py"
    tree = ast.parse((root / relative).read_text(encoding="utf-8"))
    settings = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Settings"
    )
    return {
        f"{relative}:{node.target.id}"
        for node in settings.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and (
            node.target.id.startswith("broker_")
            or node.target.id == "celery_broker_queue"
        )
    }


def _typescript_function_blocks(source: str) -> Iterable[tuple[str, str]]:
    pattern = re.compile(r"^export\s+(?:async\s+)?function\s+(\w+)\s*\(", re.MULTILINE)
    matches = list(pattern.finditer(source))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(source)
        yield match.group(1), source[match.start() : end]


def discover_web_mutations_from_source(relative: str, source: str) -> set[str]:
    surfaces: set[str] = set()
    for function_name, block in _typescript_function_blocks(source):
        if not any(marker in block for marker in MUTATION_MARKERS):
            continue
        if RISK_PATTERN.search(f"{relative} {function_name} {block}"):
            surfaces.add(f"{relative}:{function_name}")
    return surfaces


def discover_web_mutations(root: Path) -> set[str]:
    surfaces: set[str] = set()
    for path in sorted((root / "apps/web/src/lib/api").glob("*.ts")):
        surfaces.update(
            discover_web_mutations_from_source(
                _relative(path, root),
                path.read_text(encoding="utf-8"),
            )
        )
    return surfaces


def discover_web_navigation(root: Path) -> set[str]:
    surfaces: set[str] = set()
    path_pattern = re.compile(r"[\"'](/(?:orders|brokers|trading)(?:/[^\"']*)?)[\"']")
    for relative in TARGET_NAVIGATION_FILES:
        source = (root / relative).read_text(encoding="utf-8")
        surfaces.update(f"{relative}:{match}" for match in path_pattern.findall(source))
    return surfaces


def discover_broker_sdk_imports(root: Path) -> set[str]:
    surfaces: set[str] = set()
    for path in sorted((root / "apps/api/app").rglob("*.py")):
        relative = _relative(path, root)
        source = path.read_text(encoding="utf-8")
        if not any(
            re.search(rf"\b{re.escape(module)}\b", source)
            for module in BROKER_SDK_MODULES
        ):
            continue
        for node in ast.walk(ast.parse(source)):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)
            for module in modules:
                if module.split(".", 1)[0] in BROKER_SDK_MODULES:
                    surfaces.add(f"{relative}:{module}")
    return surfaces


def discover_surfaces(root: Path) -> dict[str, set[str]]:
    implementations, calls = discover_adapter_surfaces(root)
    return {
        "api_route_mounts": discover_route_mounts(root),
        "api_mutation_routes": discover_mutation_routes(root),
        "external_http_writes": discover_external_http_writes(root),
        "broker_adapter_implementations": implementations,
        "broker_adapter_calls": calls,
        "default_broker_adapter": discover_default_broker_adapter(root),
        "broker_schedules": discover_broker_schedules(root),
        "compose_services": discover_compose_services(root),
        "public_broker_settings": discover_public_broker_settings(root),
        "web_mutation_clients": discover_web_mutations(root),
        "web_navigation": discover_web_navigation(root),
        "broker_sdk_imports": discover_broker_sdk_imports(root),
    }


def load_manifest(path: Path) -> BoundaryManifest:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("执行边界 allowlist 的 schema_version 必须为 1。")
    document = payload.get("boundary_document")
    if not isinstance(document, str) or not document:
        raise ValueError("执行边界 allowlist 缺少 boundary_document。")
    raw_classes = payload.get("classes")
    if not isinstance(raw_classes, dict):
        raise ValueError("执行边界 allowlist 缺少 classes。")
    classes: dict[str, dict[str, set[str]]] = {}
    for classification, definition in raw_classes.items():
        if classification not in CLASSIFICATIONS or not isinstance(definition, dict):
            raise ValueError(f"执行边界分类不合法：{classification}。")
        if not isinstance(definition.get("reason"), str) or not definition["reason"]:
            raise ValueError(f"{classification} 缺少 reason。")
        if classification == "LEGACY_FROZEN" and definition.get("control_id") != (
            "external-execution-boundary-v1"
        ):
            raise ValueError("LEGACY_FROZEN 必须关联稳定的执行边界控制 ID。")
        raw_surfaces = definition.get("surfaces")
        if not isinstance(raw_surfaces, dict):
            raise ValueError(f"{classification} 缺少 surfaces。")
        parsed: dict[str, set[str]] = {}
        for category, items in raw_surfaces.items():
            if category not in EXPECTED_CATEGORIES or not isinstance(items, list):
                raise ValueError(
                    f"{classification} 的 surface 分类不合法：{category}。"
                )
            if not all(isinstance(item, str) and item for item in items):
                raise ValueError(f"{classification}/{category} 包含无效条目。")
            if len(items) != len(set(items)):
                raise ValueError(f"{classification}/{category} 包含重复条目。")
            parsed[category] = set(items)
        classes[classification] = parsed
    return BoundaryManifest(document=document, classes=classes)


def compare_surfaces(
    actual: Mapping[str, set[str]], manifest: BoundaryManifest
) -> list[str]:
    errors: list[str] = []
    if set(actual) != EXPECTED_CATEGORIES:
        errors.append("执行边界扫描器的分类集合发生漂移。")
    registered_by_category: dict[str, set[str]] = defaultdict(set)
    owners: dict[tuple[str, str], str] = {}
    for classification, categories in manifest.classes.items():
        for category, items in categories.items():
            for item in items:
                key = (category, item)
                if key in owners:
                    errors.append(
                        f"allowlist 条目重复归类：{category} / {item}（{owners[key]}、{classification}）。"
                    )
                owners[key] = classification
                registered_by_category[category].add(item)
                if (
                    category in LEGACY_ONLY_CATEGORIES
                    and classification != "LEGACY_FROZEN"
                ):
                    errors.append(f"{category} 只能登记为 LEGACY_FROZEN：{item}。")

    for category in sorted(EXPECTED_CATEGORIES):
        current = actual.get(category, set())
        registered = registered_by_category.get(category, set())
        additions = current - registered
        if additions:
            errors.append(
                f"发现未登记的 {category}，禁止新增或重新启用："
                f"{'、'.join(sorted(additions))}。"
            )
        protected = {
            item for item in registered if owners[(category, item)] != "LEGACY_FROZEN"
        }
        missing_protected = protected - current
        if missing_protected:
            errors.append(
                f"合法边界项从 {category} 消失，必须先更新迁移设计："
                f"{'、'.join(sorted(missing_protected))}。"
            )
    return errors


def validate_offline_connectors(root: Path) -> list[str]:
    errors: list[str] = []
    forbidden_imports = {"http", "requests", "urllib", "websocket", "websockets"}
    for relative in OFFLINE_CONNECTOR_FILES:
        tree = ast.parse((root / relative).read_text(encoding="utf-8"))
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".", 1)[0])
        violation = imports & forbidden_imports
        if violation:
            errors.append(
                f"离线事实解析器不得新增网络依赖：{relative} -> "
                f"{'、'.join(sorted(violation))}。"
            )
    return errors


def validate(root: Path, manifest_path: Path) -> tuple[list[str], dict[str, set[str]]]:
    errors: list[str] = []
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [str(exc)], {}
    if not (root / manifest.document).is_file():
        errors.append(f"执行边界文档不存在：{manifest.document}。")
    actual = discover_surfaces(root)
    errors.extend(compare_surfaces(actual, manifest))
    errors.extend(validate_offline_connectors(root))
    return errors, actual


def _dump_surfaces(surfaces: Mapping[str, set[str]]) -> str:
    return json.dumps(
        {category: sorted(items) for category, items in sorted(surfaces.items())},
        ensure_ascii=False,
        indent=2,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("docs/project/wealth-os-execution-boundary-allowlist.json"),
    )
    parser.add_argument(
        "--dump-current",
        action="store_true",
        help="输出当前扫描到的 surface，供人工分类；不会修改 allowlist。",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.repository_root.resolve()
    manifest_path = args.manifest
    if not manifest_path.is_absolute():
        manifest_path = root / manifest_path
    if args.dump_current:
        print(_dump_surfaces(discover_surfaces(root)))
        return 0
    errors, actual = validate(root, manifest_path)
    if errors:
        print("WealthOS 外部执行架构门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS 外部执行架构门禁通过："
        f"{sum(len(items) for items in actual.values())} 个 surface 均已明确归类，"
        "现有遗留项只允许减少、不允许新增。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
