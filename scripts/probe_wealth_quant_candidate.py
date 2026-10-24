#!/usr/bin/env python3
"""离线检查候选 wheel 是否仍声明 WealthOS 使用的导入，不安装或执行候选代码。"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
import zipfile
from collections import Counter
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "apps/api/app/infrastructure/wealth_quant"


def _declared_names(source: bytes) -> tuple[set[str], bool]:
    tree = ast.parse(source)
    names: set[str] = set()
    dynamic = False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            dynamic |= node.name == "__getattr__"
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                dynamic |= alias.name == "*"
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
                    if target.id == "__all__" and node.value is not None:
                        try:
                            exported = ast.literal_eval(node.value)
                        except (ValueError, TypeError):
                            dynamic = True
                        else:
                            if isinstance(exported, (list, tuple)) and all(
                                isinstance(item, str) for item in exported
                            ):
                                names.update(exported)
                            else:
                                dynamic = True
        elif isinstance(
            node, (ast.If, ast.Try, ast.With, ast.For, ast.While, ast.Match)
        ):
            dynamic = True
    return names, dynamic


def inspect_candidate(wheel: Path, adapter: Path = ADAPTER) -> dict[str, object]:
    consumers = sorted(adapter.rglob("*.py"))
    if not consumers:
        raise ValueError("未找到需要检查的 adapter Python 文件。")
    checks: list[dict[str, object]] = []
    source_hashes: dict[str, str] = {}
    with zipfile.ZipFile(wheel) as archive:
        members = archive.namelist()
        if len(members) != len(set(members)):
            raise ValueError("候选 wheel 包含重复成员。")
        metadata_files = [
            name for name in members if name.endswith(".dist-info/METADATA")
        ]
        if len(metadata_files) != 1:
            raise ValueError("候选 wheel 必须包含唯一 METADATA。")
        metadata = BytesParser().parsebytes(archive.read(metadata_files[0]))
        if metadata.get("Name") != "wealth-quant" or not metadata.get("Version"):
            raise ValueError("候选 wheel 必须声明 wealth-quant 名称和非空版本。")
        surfaces: dict[str, tuple[set[str], bool] | None] = {}

        def surface(module: str) -> tuple[set[str], bool] | None:
            if module not in surfaces:
                prefix = module.replace(".", "/")
                filename = next(
                    (
                        name
                        for name in (f"{prefix}/__init__.py", f"{prefix}.py")
                        if name in members
                    ),
                    None,
                )
                surfaces[module] = (
                    _declared_names(archive.read(filename))
                    if filename is not None
                    else None
                )
            return surfaces[module]

        for path in consumers:
            source = path.read_bytes()
            relative = path.relative_to(adapter).as_posix()
            source_hashes[relative] = hashlib.sha256(source).hexdigest()
            for node in ast.walk(ast.parse(source)):
                imports: list[tuple[str, str | None]] = []
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    imports = [(node.module, alias.name) for alias in node.names]
                elif isinstance(node, ast.Import):
                    imports = [(alias.name, None) for alias in node.names]
                for module, symbol in imports:
                    if module != "wealth_quant" and not module.startswith(
                        "wealth_quant."
                    ):
                        continue
                    declared = surface(module)
                    if declared is None:
                        status = "missing_module"
                    elif symbol is None or symbol in declared[0]:
                        status = "declared"
                    elif symbol == "*":
                        status = "unresolved"
                    elif surface(f"{module}.{symbol}") is not None:
                        status = "declared"
                    elif declared[1]:
                        status = "unresolved"
                    else:
                        status = "missing_symbol"
                    checks.append(
                        {
                            "file": relative,
                            "line": node.lineno,
                            "module": module,
                            "symbol": symbol,
                            "status": status,
                        }
                    )
        if not checks:
            raise ValueError("adapter 中未找到 WealthQuant 导入，不能产生通过报告。")
        counts = Counter(str(check["status"]) for check in checks)
        return {
            "schema_version": "wealth-os.quant-candidate-import-probe/v1",
            "candidate": {
                "filename": wheel.name,
                "version": metadata["Version"],
                "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
            },
            "consumer_sha256": source_hashes,
            "status": "blocked"
            if any(check["status"] != "declared" for check in checks)
            else "static_imports_declared",
            "summary": dict(sorted(counts.items())),
            "checks": checks,
            "limitations": [
                "仅检查导入声明；不执行候选代码，也不证明签名、数值、制品或运行时兼容。",
                "动态导出无法静态确认时记为 unresolved，须人工核对并做真实契约测试。",
                "此报告不替代独立发布清单、锁文件、事实所有权和消费方等价验收。",
            ],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--wheel", required=True, type=Path, help="候选 WealthQuant wheel 路径"
    )
    parser.add_argument(
        "--output", type=Path, help="将 JSON 报告写入文件，默认输出到标准输出"
    )
    args = parser.parse_args(argv)
    try:
        report = inspect_candidate(args.wheel)
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output is not None:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile) as exc:
        print(f"候选制品预检失败：{exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
