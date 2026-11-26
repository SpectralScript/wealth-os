"""消费盘点必须拒绝遗漏、职责丢失及错误候选身份。"""

from __future__ import annotations

import hashlib
import json
import runpy
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
validate = runpy.run_path(str(ROOT / "scripts/verify_wealth_quant_consumption_inventory.py"))[
    "validate"
]
probe = runpy.run_path(str(ROOT / "scripts/probe_wealth_quant_runtime_sample.py"))["probe"]


def inventory() -> dict:
    return json.loads((ROOT / "docs/project/wealth-quant-consumption-inventory.json").read_text())


def test_current_consumption_inventory_is_complete() -> None:
    assert validate(inventory()) == []


@pytest.mark.parametrize("missing", ["method", "call", "worker", "owner", "schema"])
def test_inventory_rejects_lost_contract(missing: str) -> None:
    document = inventory()
    if missing == "method":
        document["operations"].pop()
    elif missing == "call":
        next(row for row in document["operations"] if row["call_sites"])["call_sites"].pop()
    elif missing == "worker":
        document["worker_dispatch"].popitem()
    elif missing == "owner":
        document["operations"][0]["owner"] = ""
    else:
        document["schema_version"] = "unknown"
    assert validate(document)


def test_runtime_probe_rejects_wrong_digest_before_loading(tmp_path: Path) -> None:
    wheel = tmp_path / "candidate.whl"
    wheel.write_bytes(b"not a wheel")
    with pytest.raises(ValueError, match="摘要不符"):
        probe(wheel, "0" * 64)


def test_runtime_probe_rejects_archive_path_escape(tmp_path: Path) -> None:
    wheel = tmp_path / "candidate.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("../outside.py", "raise RuntimeError('不得执行')")
    with pytest.raises(ValueError, match="路径越界"):
        probe(wheel, hashlib.sha256(wheel.read_bytes()).hexdigest())
