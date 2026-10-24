#!/usr/bin/env python3
"""重新打开 S07 固定样本；通过公共 reader 验证原值、缺失和篡改拒绝。"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))


def main() -> None:
    from app.application.program_runs import ExecutionRecord
    from app.domain.risk_execution import freeze_risk_input
    from app.infrastructure.program_runs.results import ManagedResults, ResultUnavailable

    fixture = ROOT / "apps/api/tests/fixtures/wealth_os/risk_result_store"
    entry = json.loads((fixture / "golden-entry.json").read_text())
    run_id = entry["run"]["run_id"]
    receipt = json.loads((fixture / run_id / "receipt.json").read_text())
    value = entry["input"]
    record = ExecutionRecord(
        run=SimpleNamespace(run_id=run_id),
        request_hash=receipt["request_hash"],
        result_reference=receipt["reference"],
        input_json=freeze_risk_input(
            value["covariance"], value["weights"], value["annualization_factor"]
        ),
        environment_json=json.dumps(entry["environment"]),
    )
    actual = ManagedResults(fixture).read(record, max_bytes=32768)
    assert actual["daily_variance"] == 0.00033600000000000004
    results = {"reopened_public_reader": True}
    with tempfile.TemporaryDirectory(prefix="wealth-os-s07-corruption-") as directory:
        copied = Path(directory) / "results"
        shutil.copytree(fixture, copied)
        store = copied / run_id / "store"
        # 仅故障探针使用公开 locator 注入损坏；生产读写布局仍由公共 store 处理。
        content = store / receipt["reference"]["locator"].removeprefix("file:")
        original = content.read_bytes()
        content.write_bytes(b"x" * len(original))
        try:
            ManagedResults(copied).read(record, max_bytes=32768)
        except ResultUnavailable:
            results["tampered_content_rejected"] = True
        else:
            raise AssertionError("篡改内容未被拒绝")
        content.unlink()
        try:
            ManagedResults(copied).read(record, max_bytes=32768)
        except ResultUnavailable:
            results["missing_content_rejected"] = True
        else:
            raise AssertionError("失效引用未被拒绝")
    Path(sys.argv[1]).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print("S07 重新打开、篡改和失效引用检查通过。")


if __name__ == "__main__":
    main()
