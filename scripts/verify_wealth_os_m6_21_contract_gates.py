#!/usr/bin/env python3
"""校验 M6.21：OpenAPI 到前端消费面的契约门禁保持闭环。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs/project/wealth-os-m6-21-contract-gates.md"


def _require_markers(
    relative_path: str,
    required: tuple[str, ...],
    errors: list[str],
) -> str:
    path = ROOT / relative_path
    if not path.is_file():
        errors.append(f"缺少契约门禁文件：{relative_path}。")
        return ""
    source = path.read_text(encoding="utf-8")
    for marker in required:
        if marker not in source:
            errors.append(f"契约门禁缺少不变量：{relative_path}:{marker}。")
    return source


def main() -> int:
    errors: list[str] = []
    _require_markers(
        "scripts/verify_wealth_os_frontend_api_contract.py",
        (
            "_matching_openapi_paths",
            "_operation_uses",
            "_find_call_end",
            'parser.add_argument("--repository-root"',
            "未由 OpenAPI 发布",
        ),
        errors,
    )
    negative_test = _require_markers(
        "scripts/tests/test_frontend_api_contract.sh",
        (
            "template-suffix",
            "wrong-method",
            "dynamic-path",
            "prefix-only",
        ),
        errors,
    )
    ci = _require_markers(
        "scripts/wealth-os-ci",
        (
            "verify_wealth_os_m6_21_contract_gates.py",
            "test_frontend_api_contract.sh",
        ),
        errors,
    )
    _require_markers(
        "apps/api/tests/test_openapi_schema_manifest.py",
        ("check_manifest",),
        errors,
    )
    _require_markers(
        "apps/api/tests/test_openapi_typescript_generation.py",
        ("check_generated_typescript",),
        errors,
    )
    data_client = _require_markers(
        "apps/web/src/lib/api/data-platform.ts",
        (
            '"/api/v1/data/standard-items"',
            '"/api/v1/quant/data/snapshots"',
            "`${apiBaseUrl}${path}${queryString}`",
        ),
        errors,
    )
    _require_markers(
        "apps/web/src/features/data-platform/data-platform-g5-milestone.test.ts",
        (
            "使用可精确审计的完整 API 路径",
            'expect(client).not.toContain("apiPrefix")',
        ),
        errors,
    )
    for forbidden in ("DATA_PLATFORM_API_PREFIX", "QUANT_RUNTIME_API_PREFIX", "apiPrefix"):
        if forbidden in data_client:
            errors.append(f"Data Platform 客户端恢复了不可精确审计的动态前缀：{forbidden}。")
    if "python3 \"${VERIFY}\" --repository-root" not in negative_test:
        errors.append("契约负向测试没有调用真实 verifier。")
    if "run_project_contracts" not in ci:
        errors.append("M6.21 门禁没有接入 policy 契约阶段。")
    if not DOCUMENT.is_file():
        errors.append("缺少 M6.21 契约门禁完成记录。")

    if errors:
        print("WealthOS M6.21 契约门禁校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.21 门禁通过：OpenAPI manifest、生成类型、完整模板路径、"
        "HTTP 方法和四类负向样本已形成闭环。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
