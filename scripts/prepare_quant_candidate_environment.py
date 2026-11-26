#!/usr/bin/env python3
"""装配一次性候选环境；不修改 API/Worker 的 vendor、依赖锁或运行目录。"""

from __future__ import annotations

import argparse
import json
import platform
import runpy
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "infra/quant-candidate"
CHECKER = ROOT / "apps/api/app/infrastructure/wealth_quant/environment.py"
helpers = runpy.run_path(str(CHECKER))
digest = helpers["digest"]
identity = helpers["identity"]
storage_paths = helpers["storage_paths"]


def verify_wheel(path: Path, expected: str) -> None:
    if digest(path) != expected:
        raise ValueError("wheel 摘要不符，拒绝装配。")


def selected_artifacts(profile: dict, target: str) -> list[dict]:
    tags = {
        "darwin-arm64": "macosx_12_0_arm64",
        "linux-aarch64": "manylinux_2_28_aarch64",
        "linux-x86_64": "manylinux_2_28_x86_64",
    }
    if target not in tags:
        raise ValueError("不支持该候选平台。")
    return [
        artifact
        for artifact in profile["dependency_artifacts"]
        if "none-any" in artifact["filename"] or tags[target] in artifact["filename"]
    ]


def child_environment(root: Path) -> dict[str, str]:
    # 样本无需凭证；不继承 PYTHONPATH、来源 token、云凭证或当前应用配置。
    return {
        "PATH": str(root / ".venv/bin"),
        "HOME": str(root / "storage/work"),
        "TMPDIR": str(root / "storage/work"),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def prepare(
    destination: Path,
    wheel: Path,
    *,
    target: str,
    wheelhouse: Path | None,
    offline: bool,
    stage_only: bool,
    uv: str,
) -> dict:
    destination = destination.resolve()
    if destination.is_relative_to(ROOT) or ROOT.is_relative_to(destination):
        raise ValueError("候选环境必须使用仓库之外的新目录。")
    if destination.exists():
        raise ValueError("目标目录已存在；请使用新目录，不覆盖已有环境或数据。")
    profile = json.loads((PROFILE / "environment.json").read_text())
    verify_wheel(wheel, profile["candidate"]["sha256"])
    runtime_errors = helpers["verify_runtime"](
        profile, platform.python_version(), platform.python_implementation(), target
    )
    if runtime_errors:
        raise ValueError("Python 或平台不匹配：" + ",".join(runtime_errors))
    if not stage_only and target != sys.platform + "-" + platform.machine():
        raise ValueError("跨平台只能生成镜像输入，不能在本机安装。")
    artifacts = selected_artifacts(profile, target)
    destination.mkdir(mode=0o700, parents=True)
    inputs = {
        "environment.json": PROFILE / "environment.json",
        "requirements.lock": PROFILE / "requirements.lock",
        "sample.py": ROOT / "scripts/probe_wealth_quant_runtime_sample.py",
        "risk.json": ROOT / "apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json",
        "check.py": CHECKER,
    }
    for name, source in inputs.items():
        shutil.copyfile(source, destination / name)
    shutil.copyfile(PROFILE / "Dockerfile", destination / "Dockerfile")
    wheels = destination / "wheels"
    wheels.mkdir()
    shutil.copyfile(wheel, wheels / profile["candidate"]["filename"])
    for artifact in artifacts:
        output = wheels / artifact["filename"]
        cached = wheelhouse / artifact["filename"] if wheelhouse else None
        if cached and cached.is_file():
            shutil.copyfile(cached, output)
        elif offline:
            raise ValueError("离线 wheelhouse 缺少固定依赖：" + artifact["filename"])
        else:
            with (
                urllib.request.urlopen(artifact["url"], timeout=60) as response,
                output.open("wb") as stream,
            ):
                shutil.copyfileobj(response, stream)
        verify_wheel(output, artifact["sha256"])
    for path in storage_paths(destination, profile["storage"]).values():
        path.mkdir(mode=0o700, parents=True)
    environment_identity = identity(destination, target)
    (destination / "identity.json").write_text(json.dumps(environment_identity, indent=2) + "\n")
    if stage_only:
        return {"status": "image_inputs_staged", **environment_identity, "release_admitted": False}
    subprocess.run(
        [
            uv,
            "venv",
            "--python",
            sys.executable,
            "--no-python-downloads",
            str(destination / ".venv"),
        ],
        check=True,
    )
    python = destination / ".venv/bin/python"
    subprocess.run(
        [
            uv,
            "pip",
            "sync",
            "--python",
            str(python),
            "--no-index",
            "--no-build",
            "--require-hashes",
            "--find-links",
            str(wheels),
            str(destination / "requirements.lock"),
        ],
        check=True,
    )
    completed = subprocess.run(
        [
            str(python),
            "-I",
            "-B",
            str(destination / "check.py"),
            "--root",
            str(destination),
            "--sample",
        ],
        env=child_environment(destination),
        cwd=destination,
        text=True,
        capture_output=True,
        timeout=60,
        check=True,
    )
    report = json.loads(completed.stdout)
    (destination / "readiness.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--target", default=sys.platform + "-" + platform.machine())
    parser.add_argument("--wheelhouse", type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--stage-only", action="store_true")
    parser.add_argument("--uv", default="uv")
    args = parser.parse_args()
    try:
        report = prepare(
            args.destination,
            args.wheel,
            target=args.target,
            wheelhouse=args.wheelhouse,
            offline=args.offline,
            stage_only=args.stage_only,
            uv=args.uv,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"候选环境装配失败：{error}", file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError) and error.stdout:
            print(error.stdout, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
