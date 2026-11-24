"""候选制品预检必须在不执行包代码的情况下识别接入阻断。"""

from __future__ import annotations

import ast
import runpy
import shutil
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
probe = runpy.run_path(str(ROOT / "scripts/probe_wealth_quant_candidate.py"))["inspect_candidate"]


def _wheel(tmp_path: Path, modules: dict[str, str], name: str = "wealth-quant") -> Path:
    path = tmp_path / "candidate.whl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("wealth_quant-0.2.0.dist-info/METADATA", f"Name: {name}\nVersion: 0.2.0\n")
        for filename, source in modules.items():
            archive.writestr(filename, source)
    return path


def _adapter(tmp_path: Path, source: str) -> Path:
    directory = tmp_path / "adapter"
    directory.mkdir()
    (directory / "gateway.py").write_text(source, encoding="utf-8")
    return directory


def test_candidate_probe_detects_removed_modules_and_symbols(tmp_path: Path) -> None:
    adapter = _adapter(
        tmp_path,
        "from wealth_quant import QuantConfig\nfrom wealth_quant.models import ModelStatus",
    )
    wheel = _wheel(tmp_path, {"wealth_quant/__init__.py": "__version__ = '0.2.0'"})
    report = probe(wheel, adapter)
    assert report["status"] == "blocked"
    assert report["summary"] == {"missing_module": 1, "missing_symbol": 1}
    assert report["checks"][0]["line"] == 1
    assert len(report["candidate"]["sha256"]) == 64


def test_candidate_probe_reads_lazy_exports_without_executing_code(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, "from wealth_quant import WorkspaceConfig as Config")
    wheel = _wheel(
        tmp_path,
        {
            "wealth_quant/__init__.py": (
                "__all__ = ['WorkspaceConfig']\nraise RuntimeError('禁止执行候选代码')"
            )
        },
    )
    report = probe(wheel, adapter)
    assert report["status"] == "static_imports_declared"
    assert report["summary"] == {"declared": 1}


def test_candidate_probe_does_not_approve_unknown_dynamic_exports(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, "from wealth_quant import QuantConfig")
    wheel = _wheel(
        tmp_path,
        {"wealth_quant/__init__.py": ("def __getattr__(name):\n    raise AttributeError(name)")},
    )
    assert probe(wheel, adapter)["summary"] == {"unresolved": 1}


def test_candidate_probe_accepts_submodules_and_direct_imports(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, "from wealth_quant import risk\nimport wealth_quant.risk")
    wheel = _wheel(
        tmp_path,
        {
            "wealth_quant/__init__.py": "",
            "wealth_quant/risk/__init__.py": "",
        },
    )
    assert probe(wheel, adapter)["summary"] == {"declared": 2}


def test_candidate_probe_binds_report_to_consumer_content(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, "from wealth_quant import WorkspaceConfig")
    wheel = _wheel(tmp_path, {"wealth_quant/__init__.py": "__all__ = ['WorkspaceConfig']"})
    before = probe(wheel, adapter)
    (adapter / "gateway.py").write_text("from wealth_quant import QuantConfig", encoding="utf-8")
    after = probe(wheel, adapter)
    assert before["consumer_sha256"] != after["consumer_sha256"]
    assert after["status"] == "blocked"


def test_candidate_probe_rejects_wrong_package(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, "import wealth_quant")
    wheel = _wheel(tmp_path, {}, name="another-package")
    with pytest.raises(ValueError, match="wealth-quant 名称"):
        probe(wheel, adapter)


def test_candidate_probe_rejects_empty_consumers(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, "import json")
    wheel = _wheel(tmp_path, {"wealth_quant/__init__.py": ""})
    with pytest.raises(ValueError, match="未找到 WealthQuant 导入"):
        probe(wheel, adapter)


def test_pinned_release_still_declares_existing_adapter_imports(tmp_path: Path) -> None:
    wheel = ROOT / "apps/api/vendor/wealth_quant-0.1.0a6-py3-none-any.whl"
    adapter = tmp_path / "legacy_adapter"
    shutil.copytree(ROOT / "apps/api/app/infrastructure/wealth_quant", adapter)
    for source_module in (
        "fixed_data.py",
        "fixed_data_fixture.py",
        "data_preparation.py",
        "data_preparation_fixture.py",
        "input_configuration.py",
        "dataset_execution.py",
        "dataset_inspection.py",
    ):
        (adapter / source_module).unlink()
    path = adapter / "gateway.py"
    tree = ast.parse(path.read_text())
    gateway = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "WealthQuantGateway"
    )
    source_only = {
        "save_risk_result",
        "read_risk_result",
        "describe_sources",
        "catalog_data_versions",
        "describe_data_version",
        "query_data_version",
        "_call_fixed_data",
        "prepare_data",
        "describe_input_definitions",
        "inspect_data_version",
        "create_dataset",
        "read_dataset",
        "inspect_dataset",
        "require_dataset_ready",
        "_inspect_dataset",
    }
    assert source_only <= {node.name for node in gateway.body if isinstance(node, ast.FunctionDef)}
    gateway.body = [
        node
        for node in gateway.body
        if not isinstance(node, ast.FunctionDef) or node.name not in source_only
    ]
    path.write_text(ast.unparse(tree))
    report = probe(wheel, adapter)
    assert report["status"] == "static_imports_declared"
    assert report["summary"]["declared"] > 0


@pytest.mark.parametrize(
    "method",
    [
        "save_risk_result",
        "read_risk_result",
        "describe_sources",
        "catalog_data_versions",
        "describe_data_version",
        "query_data_version",
        "prepare_data",
        "create_dataset",
        "read_dataset",
        "inspect_dataset",
        "require_dataset_ready",
    ],
)
def test_source_only_methods_reject_a6_before_import(tmp_path, monkeypatch, method):
    from app.application.quant_gateway import QuantGatewayIncompatibleError
    from app.infrastructure.wealth_quant import WealthQuantGateway

    gateway = WealthQuantGateway(runtime_root=tmp_path)
    monkeypatch.setattr(gateway, "_require_risk_operation", lambda: False)
    with pytest.raises(QuantGatewayIncompatibleError):
        if method == "save_risk_result":
            from datetime import UTC, datetime

            gateway.save_risk_result(
                {}, store_root=tmp_path, created_at=datetime.now(UTC), metadata={}
            )
        elif method == "read_risk_result":
            gateway.read_risk_result({}, store_root=tmp_path)
        elif method == "describe_sources":
            gateway.describe_sources()
        elif method == "read_dataset":
            gateway.read_dataset("sha256:" + "a" * 64, workspace_key="a" * 64)
        else:
            getattr(gateway, method)(None)
