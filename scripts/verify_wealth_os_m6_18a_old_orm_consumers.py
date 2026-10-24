#!/usr/bin/env python3
"""校验 M6.18A：12 个旧量化 ORM 消费者已经拆除。"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = (
    "apps/api/app/application/market_state_data.py",
    "apps/api/app/application/performance_data.py",
    "apps/api/app/application/research_data.py",
    "apps/api/app/application/research_data_context.py",
    "apps/api/app/application/risk_data.py",
    "apps/api/app/application/trading_data.py",
    "apps/api/app/services/data_platform_quality.py",
    "apps/api/app/services/data_platform_sources.py",
    "apps/api/app/services/factor_exposures.py",
    "apps/api/app/services/fx_rates.py",
    "apps/api/app/services/market.py",
    "apps/api/app/services/orders.py",
)
FORBIDDEN = (
    "DataAssetModel",
    "DataContractModel",
    "DatasetSnapshotModel",
    "AssetReleaseModel",
    "QualityIssueModel",
    "SourceSelectionPolicyModel",
    "SourceSelectionPolicyEntryModel",
    "build_consumer_query_port",
)
GATEWAY_PORT = ROOT / "apps/api/app/application/quant_gateway.py"
GATEWAY_ADAPTER = ROOT / "apps/api/app/infrastructure/wealth_quant/gateway.py"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-18a-old-orm-consumers.md"


def main() -> int:
    errors: list[str] = []
    for relative in TARGETS:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"M6.18A 目标文件不存在：{relative}。")
            continue
        source = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if token in source:
                errors.append(f"旧 ORM 消费重新出现：{relative}:{token}。")

    port = GATEWAY_PORT.read_text(encoding="utf-8")
    adapter = GATEWAY_ADAPTER.read_text(encoding="utf-8")
    for marker in (
        "class QuantCanonicalDataReadRequest",
        "class QuantCanonicalDataReadResult",
        "def read_canonical_data",
    ):
        if marker not in port:
            errors.append(f"QuantGateway 缺少 canonical 有界读取契约：{marker}。")
    # S10 已退役 a6 实现；P02 迁移公开契约前，不允许静默恢复读取或来源执行。
    tree = ast.parse(adapter)
    gateway = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "WealthQuantGateway"
    )
    operation = next(
        node
        for node in gateway.body
        if isinstance(node, ast.FunctionDef) and node.name == "read_canonical_data"
    )
    body = operation.body
    blocked = (
        len(body) == 1
        and isinstance(body[0], ast.Raise)
        and isinstance(body[0].exc, ast.Call)
        and isinstance(body[0].exc.func, ast.Name)
        and body[0].exc.func.id == "QuantGatewayIncompatibleError"
    )
    if not blocked:
        errors.append("read_canonical_data 尚未按 P02 公开契约准入，必须在任何库调用前明确拒绝。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.18A 关闭文档。")
    if errors:
        print("WealthOS M6.18A 门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.18A 门禁通过：12 个旧 ORM 消费者已拆除，"
        "旧 canonical 端口保持失败关闭，P02 验收有界读取后才能开放。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
