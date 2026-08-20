#!/usr/bin/env python3
"""校验 M6.18A：12 个旧量化 ORM 消费者已经拆除。"""

from __future__ import annotations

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
    for marker in (
        'self._config.root_path / "contracts"',
        "ManifestCatalogQuery(",
        'item.manifest.disposition.value == "canonical"',
        'item.manifest.quality.status.value == "pass"',
        "BoundedPartitionReadRequest(",
    ):
        if marker not in adapter:
            errors.append(f"WealthQuant adapter 缺少安全读取约束：{marker}。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.18A 关闭文档。")
    if errors:
        print("WealthOS M6.18A 门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.18A 门禁通过：12 个旧 ORM 消费者已拆除，"
        "量化数据只经 QuantGateway canonical catalog 与有界分区读取。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
