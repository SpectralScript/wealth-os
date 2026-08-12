#!/usr/bin/env python3
"""直接校验当前 WealthOS 产品与运维文档中的永久产品边界。"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

EXPECTED_OVERVIEW_SOURCES = {
    "docs/overview/product-boundaries.md",
    "docs/overview/wealth-os-platform.md",
    "docs/overview/system-function-architecture.md",
    "docs/overview/system-architecture.md",
    "docs/overview/domain-model.md",
}

PRODUCT_BOUNDARY_CONTRACT = {
    "required": (
        "处理券商登录、二次验证或验证码",
        "调用券商写接口提交、修改或撤销订单",
        "自动下单、无人值守执行或按 AI 输出交易",
        "将决定自动转换为外部订单",
        "导出供用户在外部手工执行的清单",
        "只读导入、候选匹配、确认和对账",
    ),
    "forbidden": (
        "真实交易保持关闭，除非另有独立交易授权",
        "允许自动下单",
        "允许券商写接口",
    ),
}

TEXT_CONTRACTS: Mapping[str, Mapping[str, tuple[str, ...]]] = {
    "docs/operations/data-platform.md": {
        "required": (
            "WealthOS 永久不提供券商写接口或自动下单",
            "只表示数据质量准入，不授予任何券商连接、订单提交或自动执行能力",
            "**生产级数据准入阻断**",
        ),
        "forbidden": (
            "真实交易保持关闭，除非另有独立交易授权",
            "研究使用 research Release；交易使用 production Release",
            "**交易阻断**",
        ),
    },
    "docs/operations/deployment.md": {
        "required": (
            "自动暂停新的研究采用和作为人工投资决策输入的资格",
            "该字段只属于待审计的迁移数据",
        ),
        "forbidden": ("自动暂停新的研究/交易准入",),
    },
    "docs/operations/futu-opend-cash-dividends.md": {
        "required": (
            "该名称只描述尚未迁移的",
            "不表示 WealthOS 提供券商连接或交易接入",
            "页面只能接收用户已离线导出的",
        ),
        "forbidden": ("1. 进入“设置 → 交易接入 → 导入券商账单”。",),
    },
    "docs/operations/ibkr-flex-corporate-actions.md": {
        "required": (
            "该名称只描述尚未迁移的",
            "不表示 WealthOS 提供券商连接或交易接入",
            "不是 WealthOS 可执行环境",
        ),
        "forbidden": ("在“设置 → 交易接入”选择“导入券商账单”：",),
    },
}


def _validate_contract(
    repository_root: Path,
    relative_path: str,
    contract: Mapping[str, tuple[str, ...]],
    errors: list[str],
) -> None:
    path = repository_root / relative_path
    if not path.is_file():
        errors.append(f"产品边界来源不存在：{relative_path}。")
        return
    text = path.read_text(encoding="utf-8")
    for required in contract.get("required", ()):
        if required not in text:
            errors.append(f"{relative_path} 缺少产品边界说明：{required}。")
    for forbidden in contract.get("forbidden", ()):
        if forbidden in text:
            errors.append(f"{relative_path} 恢复了已禁止的产品口径：{forbidden}。")


def validate(repository_root: Path) -> tuple[list[str], int]:
    errors: list[str] = []
    operation_sources = {
        path.relative_to(repository_root).as_posix()
        for path in (repository_root / "docs/operations").glob("*.md")
    }
    sources = EXPECTED_OVERVIEW_SOURCES | operation_sources
    for relative_path in sorted(sources):
        if not (repository_root / relative_path).is_file():
            errors.append(f"产品边界来源不存在：{relative_path}。")

    _validate_contract(
        repository_root,
        "docs/overview/product-boundaries.md",
        PRODUCT_BOUNDARY_CONTRACT,
        errors,
    )
    for relative_path, contract in TEXT_CONTRACTS.items():
        _validate_contract(repository_root, relative_path, contract, errors)
    return errors, len(sources)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args(argv)
    errors, source_count = validate(args.repository_root.resolve())
    if errors:
        print("WealthOS 产品边界文档校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(f"WealthOS 产品边界文档校验通过：{source_count} 份当前文档符合永久边界。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
