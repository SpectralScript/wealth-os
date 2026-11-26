#!/usr/bin/env python3
"""核对 S08 的核心轮次、证据摘要和非开发发布状态。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from verify_wealth_quant_release_bundle import digest

ROOT = Path(__file__).resolve().parents[1]
PLAN = "wealth-os-development-plan.md"
MANIFEST = "wealth-os-core-delivery-evidence.json"
RELEASE_ROUND = "OS-P08-S07"
EXCLUDED = {"OS-P06-S03", "OS-P08-S04", "OS-P08-S08"}
RELEASE_CHECKS = {
    "api": "API 验证",
    "web": "Web 验证",
    "policy": "CI 门禁",
    "chrome": "Chrome 复验",
    "recovery": "恢复验收",
}
ARTIFACT_FIELDS = (
    "evidence_files",
    "evidence_sha256",
    "artifact_sha256",
    "artifacts_sha256",
    "screenshot_sha256",
    "fixture_sha256",
)


def verify_file(root: Path, expected: str, *candidates: Path) -> Path:
    for path in candidates:
        path = path.resolve()
        if path.is_relative_to(root) and path.is_file() and digest(path) == expected:
            return path
    raise ValueError(f"证据文件缺失、越界或摘要不一致：{candidates[0].name}。")


def verify_members(root: Path, project: Path, record: dict[str, Any]) -> set[Path]:
    files = set()
    directory = project / record.get("evidence_directory", "")
    for field in ARTIFACT_FIELDS:
        for name, expected in record.get(field, {}).items():
            files.add(
                verify_file(
                    root, expected, directory / name, project / name, root / name
                )
            )
    return files


def verify(root: Path, record: dict[str, Any]) -> tuple[int, int, bool]:
    project = root / "docs/project"
    if (
        record["schema_version"] != "wealth-os.core-delivery/v1"
        or record["round"] != "OS-P08-S08"
    ):
        raise ValueError("核心交付清单标识不匹配。")
    expected = (
        set(
            re.findall(
                r"^\| (OS-P0[123468]-S\d{2})\s",
                (project / PLAN).read_text(),
                re.MULTILINE,
            )
        )
        - EXCLUDED
    )
    coverage = record["core_rounds"]
    by_round = {entry["round"]: entry for entry in coverage}
    if set(by_round) != expected or len(by_round) != len(coverage):
        raise ValueError("核心轮次覆盖有缺项、重复或混入扩展轮次。")
    files = 0
    for round_id, entry in by_round.items():
        path = verify_file(root, entry["sha256"], project / entry["path"])
        if path.suffix == ".json":
            source = json.loads(path.read_text())
            if source.get("round", round_id) != round_id:
                raise ValueError(f"{round_id} 的证据属于另一轮次。")
        else:
            source = {}
        count = len(verify_members(root, project, source))
        if entry["verified_files"] != count:
            raise ValueError(f"{round_id} 的证据成员数不匹配。")
        files += count
    release = json.loads((project / by_round[RELEASE_ROUND]["path"]).read_text())
    admitted = release["wealth_quant"]["release_admitted"] is True and not release.get(
        "blockers"
    )
    if record["release_admitted"] is not admitted:
        raise ValueError("S08 发布状态与 S07 非开发证据不一致。")
    if not verify_members(root, project, record):
        raise ValueError("缺少 S08 本轮验收证据。")
    return len(coverage), files, admitted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-release", action="store_true", help="正式交付闸口要求 S07 非开发准入"
    )
    args = parser.parse_args()
    try:
        manifest = json.loads((ROOT / "docs/project" / MANIFEST).read_text())
        rounds, files, admitted = verify(ROOT, manifest)
        pending = pending_release_checks(ROOT, manifest) if admitted else []
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"核心交付证据校验失败：{error}", file=sys.stderr)
        return 1
    print(f"已核对 {rounds} 个核心前置轮次和 {files} 项前置证据成员引用。")
    if not admitted:
        print("正式交付仍等待 S07 非开发发布复验。")
        return int(args.require_release)
    print("S07 非开发发布证据已准入。")
    if pending:
        print(f"正式交付仍缺少{'、'.join(pending)}。")
        return int(args.require_release)
    return 0


def pending_release_checks(root: Path, record: dict[str, Any]) -> list[str]:
    project = root / "docs/project"
    release = next(
        entry for entry in record["core_rounds"] if entry["round"] == RELEASE_ROUND
    )
    verification = record.get("release_verification", {})
    if verification.get("s07_manifest_sha256") != release["sha256"]:
        return list(RELEASE_CHECKS.values())

    source_digests = {
        expected
        for field in ARTIFACT_FIELDS
        for expected in record.get(field, {}).values()
    }
    checks = verification.get("checks", {})
    pending = []
    for key, label in RELEASE_CHECKS.items():
        check = checks.get(key, {})
        if check.get("status") != "passed":
            pending.append(label)
            continue
        if check["sha256"] in source_digests:
            raise ValueError(f"{label}引用了 S08 源码验收证据。")
        name = check["path"]
        verify_file(root, check["sha256"], project / name, root / name)
    return pending


if __name__ == "__main__":
    raise SystemExit(main())
