#!/usr/bin/env python3
"""验证消费盘点完整覆盖当前 Gateway、调用点和 Worker 派发，并检查审阅输入漂移。"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/project/wealth-quant-consumption-inventory.json"
GATEWAY = "apps/api/app/infrastructure/wealth_quant/gateway.py"


def scan(
    root: Path,
) -> tuple[set[str], dict[str, list[dict[str, object]]], dict[str, str]]:
    tree = ast.parse((root / GATEWAY).read_text())
    gateway = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == "WealthQuantGateway"
    )
    methods = {
        n.name
        for n in gateway.body
        if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")
    }
    calls: dict[str, list[dict[str, object]]] = {name: [] for name in methods}
    for path in sorted((root / "apps/api/app").rglob("*.py")):
        if "/infrastructure/wealth_quant/" in str(path):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in methods
            ):
                calls[node.func.attr].append(
                    {
                        "file": str(path.relative_to(root)),
                        "line": node.lineno,
                        "expression": ast.unparse(node.func),
                    }
                )
    tree = ast.parse((root / "apps/api/app/services/quant_jobs.py").read_text())
    dispatch: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        condition = ast.unparse(node.test)
        if not condition.startswith("job_type is JobType."):
            continue
        targets = [
            n.func.attr
            for stmt in node.body
            for n in ast.walk(stmt)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and ast.unparse(n.func.value) == "gateway"
        ]
        if targets:
            if len(targets) != 1:
                raise ValueError("Worker 分支结构已变化，须重新审阅派发映射。")
            dispatch[condition.removeprefix("job_type is JobType.")] = targets[0]
    return methods, calls, dispatch


def validate(inventory: dict, root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    if inventory.get("schema_version") != "wealth-os.quant-consumption-inventory/v1":
        errors.append("消费清单版本无效。")
    methods, calls, dispatch = scan(root)
    entries = inventory["operations"]
    names = [entry["method"] for entry in entries]
    if len(names) != len(set(names)) or set(names) != methods:
        errors.append("Gateway 方法覆盖不完整或重复，必须逐项登记 owner 和去向。")
    for entry in entries:
        name = entry["method"]
        if entry["call_sites"] != calls.get(name):
            errors.append(f"调用点漂移：{name}。")
        if entry["mode"] not in {"host_control", "pure", "domain_io", "research"}:
            errors.append(f"调用方式无效：{name}。")
        if entry["owner"] not in {"wealth-os", "wealth-quant"} or any(
            not entry.get(key) for key in ("target", "round", "gap", "disposition")
        ):
            errors.append(f"职责/处置缺失：{name}。")
    if inventory["worker_dispatch"] != dispatch:
        errors.append("Worker 派发覆盖漂移。")
    for filename, expected in inventory["source_sha256"].items():
        path = root / filename
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            errors.append(f"审阅输入漂移：{filename}。")
    wheel = root / "apps/api/vendor" / inventory["pinned"]["filename"]
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != inventory["pinned"]["sha256"]:
        errors.append("当前固定 wheel 漂移。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-wheel", type=Path)
    args = parser.parse_args()
    try:
        inventory = json.loads(INVENTORY.read_text())
        errors = validate(inventory)
        if (
            args.candidate_wheel
            and hashlib.sha256(args.candidate_wheel.read_bytes()).hexdigest()
            != inventory["candidate"]["sha256"]
        ):
            errors.append("候选 wheel 漂移，须重新运行预检和样本，不能沿用准入结论。")
    except (OSError, ValueError, KeyError, TypeError) as error:
        errors = [f"盘点输入无效：{error}"]
    if errors:
        print("消费盘点校验失败：\n" + "\n".join(errors))
        return 1
    print(
        f"消费盘点通过：{len(inventory['operations'])} 个 Gateway 方法、"
        f"{sum(len(entry['call_sites']) for entry in inventory['operations'])} 处命名调用及 "
        f"{len(inventory['worker_dispatch'])} 条 Worker 派发完整登记；不代表新版运行准入。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
