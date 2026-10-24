#!/usr/bin/env python3
"""从固定候选 wheel 隔离加载最小样本；不安装依赖、不修改现有环境。"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json"


def run_child(package_root: Path, fixture_path: Path) -> dict[str, object]:
    import importlib.metadata
    import math
    import platform
    from dataclasses import asdict
    from datetime import datetime

    # 只从已解包的指定 wheel 解析量化包，依赖来自调用 Python 的既有环境。
    sys.path.insert(0, str(package_root))
    import wealth_quant
    from wealth_quant.artifacts import ArtifactKind, LocalArtifactStore
    from wealth_quant.risk import calculate_portfolio_risk

    fixture = json.loads(fixture_path.read_text())
    result = calculate_portfolio_risk(
        fixture["covariance"],
        fixture["weights"],
        annualization_factor=fixture["annualization_factor"],
        covariance_scale="daily",
    )
    for field in ("daily_variance", "concentration_hhi"):
        if not math.isclose(
            getattr(result, field),
            fixture[f"expected_{field}"],
            abs_tol=fixture["absolute_tolerance"],
            rel_tol=0,
        ):
            raise ValueError(f"黄金样本不一致：{field}")
    payload = json.loads(json.dumps(asdict(result)))
    repeated = json.loads(
        json.dumps(
            asdict(
                calculate_portfolio_risk(
                    fixture["covariance"],
                    fixture["weights"],
                    annualization_factor=fixture["annualization_factor"],
                    covariance_scale="daily",
                )
            )
        )
    )
    if payload != repeated:
        raise ValueError("相同固定输入未返回一致结果。")
    try:
        calculate_portfolio_risk(fixture["covariance"], {"A": 1.0})
    except ValueError as error:
        invalid_input = {"type": type(error).__name__, "message": str(error)}
    else:
        raise ValueError("不完整输入未被拒绝。")

    with tempfile.TemporaryDirectory(prefix="wealth-os-s01-artifacts-") as directory:
        store = LocalArtifactStore(Path(directory))
        created_at = datetime.fromisoformat(fixture["created_at"])
        # 用库公共 writer 序列化原样数值；平台不实现格式、hash 或文件布局。
        reference = store.put_json(
            ArtifactKind.RISK_REPORT, payload, created_at=created_at
        )
        second = store.put_json(
            ArtifactKind.RISK_REPORT, payload, created_at=created_at
        )
        if reference != second or store.read_json(reference) != payload:
            raise ValueError("公共制品写入/幂等回读不一致。")
        reopened = LocalArtifactStore(Path(directory))
        if reopened.read_json(reference) != payload:
            raise ValueError("重新打开存储后回读不一致。")
        artifact = {
            "artifact_hash": str(reference.artifact_hash),
            "manifest_hash": str(reference.manifest_hash),
            "kind": str(reference.kind),
            "media_type": reference.media_type,
            "byte_count": reference.byte_count,
        }
    loaded = [
        m
        for name, m in sys.modules.items()
        if name == "wealth_quant" or name.startswith("wealth_quant.")
    ]
    if any(
        not Path(m.__file__).resolve().is_relative_to(package_root)
        for m in loaded
        if getattr(m, "__file__", None)
    ):
        raise ValueError("检测到指定 wheel 之外的量化模块。")
    dependencies = {}
    for name in ("pyarrow", "filelock"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    return {
        "package_version": wealth_quant.__version__,
        "python": platform.python_version(),
        "dependencies": dependencies,
        "risk": payload,
        "invalid_input": invalid_input,
        "artifact": artifact,
        "repeat_equal": True,
        "artifact_reopen_equal": True,
        "loaded_quant_modules": len(loaded),
        "quant_modules_from_candidate_only": True,
    }


def probe(
    wheel: Path, expected_sha256: str, fixture: Path = FIXTURE
) -> dict[str, object]:
    content = wheel.read_bytes()
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected_sha256:
        raise ValueError("候选 wheel 摘要不符，停止执行。")
    with tempfile.TemporaryDirectory(prefix="wealth-os-s01-wheel-") as directory:
        package_root = Path(directory).resolve()
        with zipfile.ZipFile(wheel) as archive:
            for entry in archive.infolist():
                target = (package_root / entry.filename).resolve()
                if not target.is_relative_to(package_root):
                    raise ValueError("wheel 成员路径越界。")
            archive.extractall(package_root)
        completed = subprocess.run(
            [
                sys.executable,
                "-I",
                str(Path(__file__).resolve()),
                "--child",
                str(package_root),
                "--fixture",
                str(fixture.resolve()),
            ],
            cwd=package_root,
            text=True,
            capture_output=True,
            timeout=30,
            check=True,
        )
        result = json.loads(completed.stdout)
    return {
        "schema_version": "wealth-os.quant-candidate-runtime-probe/v1",
        "wheel_sha256": actual,
        "fixture_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
        "result": result,
        "scope": "仅候选 wheel 的纯计算和公共 writer 样本；未验证新版 Gateway、队列或发布环境。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.child is not None:
            report = run_child(args.child, args.fixture)
        else:
            if args.wheel is None or args.sha256 is None:
                parser.error("必须提供 --wheel 与 --sha256")
            report = probe(args.wheel, args.sha256, args.fixture)
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(rendered)
        else:
            print(rendered, end="")
    except (
        OSError,
        ValueError,
        zipfile.BadZipFile,
        subprocess.SubprocessError,
    ) as error:
        print(f"候选运行样本失败：{error}", file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stderr, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
