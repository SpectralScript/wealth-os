"""验证开发依赖直接加载源码、保留 extras，并阻断错误来源和反向依赖。"""

import copy
import json
import runpy
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
CHECKER = ROOT / "scripts/verify_wealth_quant_development.py"


@pytest.fixture
def verifier():
    return runpy.run_path(str(CHECKER))


@pytest.fixture
def source(tmp_path, monkeypatch, verifier):
    package = tmp_path / "src/wealth_quant"
    package.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text('[project]\nname="wealth-quant"\nversion="0.2.0"\n')
    (package / "__init__.py").write_text('__version__ = "0.2.0"\n')
    contracts = package / "contracts"
    contracts.mkdir()
    (contracts / "fact-ownership-v2.json").write_text(
        json.dumps(
            {
                "schema_version": "wealth-quant.fact-ownership/v2",
                "dependency_direction": "wealth-os -> wealth-quant",
                "rules": {"single_canonical_writer": True, "dual_write": "forbidden"},
            }
        )
    )
    monkeypatch.setattr(verifier["subprocess"], "check_output", lambda *args, **kwargs: "")
    return tmp_path


def test_development_configuration_uses_source_and_real_extra_dependencies(verifier):
    verifier["check_configuration"]()


def test_development_dependencies_are_derived_from_the_single_api_declaration(verifier):
    api = tomllib.loads((ROOT / "apps/api/pyproject.toml").read_text())
    changed = copy.deepcopy(api)
    changed["project"]["dependencies"].append("new-host-adapter==1.0")
    project = tomllib.loads(verifier["development_project"](changed))
    assert "new-host-adapter==1.0" in project["project"]["dependencies"]
    assert "wealth-quant==0.2.0" in project["project"]["dependencies"]
    assert project["project"]["optional-dependencies"]["quant-optimization"] == [
        "wealth-quant[optimization]==0.2.0"
    ]
    assert project["tool"]["uv"]["sources"]["wealth-quant"]["editable"] is True
    assert "override-dependencies" not in project["tool"]["uv"]


@pytest.mark.parametrize(
    "source_record",
    [
        '{ registry = "https://pypi.org/simple" }',
        '{ path = "vendor/wealth_quant-0.2.0.whl" }',
    ],
)
def test_development_lock_rejects_registry_or_wheel_fallback(tmp_path, verifier, source_record):
    for relative in ("apps/api/pyproject.toml", "infra/quant-development/pyproject.toml"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / relative).read_bytes())
    path = tmp_path / "infra/quant-development/uv.lock"
    path.write_text(
        (ROOT / path.relative_to(tmp_path))
        .read_text()
        .replace('{ editable = "../../../wealth-quant" }', source_record)
    )
    with pytest.raises(ValueError, match="不能回退"):
        verifier["check_configuration"](tmp_path)


def test_source_identity_changes_when_uncommitted_code_changes(source, verifier):
    before = verifier["source_snapshot"](source)
    (source / "src/wealth_quant/__init__.py").write_text('__version__ = "0.2.0"\nVALUE = 1\n')
    after = verifier["source_snapshot"](source)
    assert before["git_commit"] == after["git_commit"]
    assert before["version"] == after["version"]
    assert before["source_tree_sha256"] != after["source_tree_sha256"]


@pytest.mark.parametrize(
    "statement",
    [
        "import wealth_os",
        "import wealth_agent",
        "from fastapi import FastAPI",
    ],
)
def test_source_rejects_reverse_host_or_agent_imports(source, verifier, statement):
    (source / "src/wealth_quant/invalid.py").write_text(statement)
    with pytest.raises(ValueError, match="反向导入宿主"):
        verifier["source_snapshot"](source)


def test_source_rejects_symlinks_outside_the_worktree(source, tmp_path, verifier):
    outside = tmp_path / "outside.py"
    outside.write_text("VALUE = 1")
    (source / "src/wealth_quant/linked.py").symlink_to(outside)
    with pytest.raises(ValueError, match="符号链接"):
        verifier["source_snapshot"](source)


def test_missing_source_does_not_reuse_installed_package(tmp_path, verifier):
    (tmp_path / "pyproject.toml").write_text('[project]\nname="wealth-quant"\nversion="0.2.0"\n')
    with pytest.raises(ValueError, match="不能回退"):
        verifier["source_snapshot"](tmp_path)


def test_source_rejects_changed_writer_contract(source, verifier):
    path = source / "src/wealth_quant/contracts/fact-ownership-v2.json"
    value = json.loads(path.read_text())
    value["rules"]["dual_write"] = "allowed"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="禁止双写"):
        verifier["source_snapshot"](source)


def test_probe_keeps_the_selected_virtualenv_interpreter(tmp_path, monkeypatch, verifier):
    executable = tmp_path / "base-python"
    executable.touch()
    python = tmp_path / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to(executable)
    observed = []

    def run(command, **kwargs):
        observed.append((command, kwargs))
        return SimpleNamespace(stdout='{"editable": true}')

    monkeypatch.setattr(verifier["subprocess"], "run", run)
    assert verifier["probe"](python, tmp_path) == {"editable": True}
    assert observed[0][0][0] == str(python)
    assert "PYTHONPATH" not in observed[0][1]["env"]
