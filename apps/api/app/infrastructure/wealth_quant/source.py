"""源码开发身份：共享内容摘要、Git 身份与 editable 来源校验，不加载量化算法。"""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata as metadata
import importlib.util
import json
import os
import re
import subprocess
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[5]
VERSION = "0.2.0"
FORBIDDEN_IMPORTS = {"wealth_os", "wealth_agent", "app", "fastapi", "sqlalchemy", "celery"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_files(directory: Path) -> Iterator[Path]:
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_symlink():
                raise ValueError("量化源码不能通过符号链接越过固定工作树。")
            if entry.is_dir(follow_symlinks=False):
                yield from _source_files(Path(entry.path))
            elif os.path.splitext(entry.name)[1] in {".py", ".json", ".typed"} and entry.is_file(
                follow_symlinks=False
            ):
                yield Path(entry.path)


def source_content(root: Path, *, audit: bool = True) -> dict[str, Any]:
    root = root.resolve(strict=True)
    project_bytes = (root / "pyproject.toml").read_bytes()
    metadata = tomllib.loads(project_bytes.decode("utf-8"))
    if metadata["project"]["name"] != "wealth-quant" or metadata["project"]["version"] != VERSION:
        raise ValueError("源码包名或版本不符合当前消费目标。")
    package = root / "src/wealth_quant"
    if not (package / "__init__.py").is_file():
        raise ValueError("缺少 WealthQuant src 包，不能回退到已安装版本。")
    files = {"pyproject.toml": hashlib.sha256(project_bytes).hexdigest()}
    for path in _source_files(package):
        content = path.read_bytes()
        if audit and path.suffix == ".py":
            for node in ast.walk(ast.parse(content, filename=str(path))):
                imported = []
                if isinstance(node, ast.Import):
                    imported = [alias.name for alias in node.names]
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imported = [node.module]
                if any(name.split(".", 1)[0] in FORBIDDEN_IMPORTS for name in imported):
                    raise ValueError(f"量化源码反向导入宿主：{path.relative_to(root)}。")
        files[path.relative_to(root).as_posix()] = hashlib.sha256(content).hexdigest()
    fact = json.loads((package / "contracts/fact-ownership-v2.json").read_text())
    if (
        fact.get("schema_version") != "wealth-quant.fact-ownership/v2"
        or fact.get("dependency_direction") != "wealth-os -> wealth-quant"
        or fact.get("rules", {}).get("single_canonical_writer") is not True
        or fact.get("rules", {}).get("dual_write") != "forbidden"
    ):
        raise ValueError("源码事实契约没有保持单向依赖、唯一 writer 和禁止双写。")
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return {
        "version": VERSION,
        "source_tree_sha256": hashlib.sha256(encoded).hexdigest(),
        "source_file_count": len(files),
        "fact_contract_sha256": digest(package / "contracts/fact-ownership-v2.json"),
    }


def git_commit(root: Path) -> str:
    git = root / ".git"
    if git.is_file():
        git = (root / git.read_text().strip().removeprefix("gitdir: ")).resolve()
    head = (git / "HEAD").read_text().strip()
    if not head.startswith("ref: "):
        commit = head
    else:
        ref = head.removeprefix("ref: ")
        common = git
        if (git / "commondir").is_file():
            common = (git / (git / "commondir").read_text().strip()).resolve()
        candidates = (git / ref, common / ref)
        found = next((p for p in candidates if p.is_file()), None)
        if found:
            commit = found.read_text().strip()
        else:
            packed = (common / "packed-refs").read_text().splitlines()
            commit = next(line.split()[0] for line in packed if line.endswith(" " + ref))
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise ValueError("源码 commit 无效。")
    return commit


def source_snapshot(root: Path) -> dict[str, Any]:
    content = source_content(root)
    commit = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = subprocess.check_output(
        [
            "git",
            "-C",
            str(root),
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "pyproject.toml",
            "src",
        ],
        text=True,
    )
    return {
        "root": str(root.resolve()),
        **content,
        "git_commit": commit,
        "source_dirty": bool(dirty.strip()),
    }


def source_root() -> Path:
    value = Path(os.environ.get("WEALTH_QUANT_SOURCE_ROOT", str(ROOT.parent / "wealth-quant")))
    return (value if value.is_absolute() else ROOT / value).resolve(strict=True)


def execution_identity(root: Path | None = None) -> dict[str, Any]:
    selected = source_root() if root is None else root.resolve(strict=True)
    value = {
        **source_content(selected, audit=False),
        "git_commit": git_commit(selected),
        "dependency_lock_sha256": digest(ROOT / "infra/quant-development/uv.lock"),
    }
    identity = hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {**value, "execution_environment_id": "sha256:" + identity}


def verify_source_runtime(root: Path | None = None, expected: str | None = None) -> dict[str, Any]:
    selected = source_root() if root is None else root.resolve(strict=True)
    distribution = metadata.distribution("wealth-quant")
    direct = json.loads(distribution.read_text("direct_url.json") or "{}")
    spec = importlib.util.find_spec("wealth_quant")
    if (
        distribution.version != VERSION
        or not direct.get("dir_info", {}).get("editable")
        or Path(unquote(urlparse(direct.get("url", "")).path)).resolve() != selected
        or spec is None
        or spec.origin is None
        or Path(spec.origin).resolve() != selected / "src/wealth_quant/__init__.py"
    ):
        raise ValueError("量化运行时必须来自指定 editable 源码，不能回退到 wheel。")
    current = execution_identity(selected)
    if expected is not None and current["execution_environment_id"] != expected:
        raise ValueError("量化源码、commit 或依赖锁已漂移，请在新环境下重新提交。")
    return current
