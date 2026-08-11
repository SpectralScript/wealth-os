#!/usr/bin/env python3
"""校验 WealthOS 产品边界文档审计的来源覆盖、快照与冲突处置。"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

SOURCE_ID_PATTERN = re.compile(r"BND-SRC-\d{3}")
FINDING_ID_PATTERN = re.compile(r"BND-\d{3}")
RULE_ID_PATTERN = re.compile(r"BND-RULE-\d{3}")
CODE_TOKEN_PATTERN = re.compile(r"`([^`]+)`")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
TASK_PATTERN = re.compile(r"P\d{2}-G\d{2}(?:-T\d{2})?")

EXPECTED_OVERVIEW_SOURCES = {
    "docs/overview/product-boundaries.md",
    "docs/overview/wealth-os-platform.md",
    "docs/overview/system-function-architecture.md",
    "docs/overview/system-architecture.md",
    "docs/overview/domain-model.md",
}
EXPECTED_RULES = {f"BND-RULE-{index:03d}" for index in range(1, 9)}
ALLOWED_RESULTS = {"PASS", "PASS_WITH_CONTROL", "ACTION_REQUIRED"}
ALLOWED_CLASSIFICATIONS = {
    "DIRECT_CONFLICT",
    "AMBIGUOUS_CURRENT_TERM",
    "AMBIGUOUS_SOURCE_LABEL",
    "HISTORICAL_RUNTIME_EXPOSURE",
    "HISTORICAL_EVIDENCE",
    "ALLOWED_EXTERNAL_MANUAL",
    "CONSISTENT_GUARD",
}
ALLOWED_STATUSES = {"OPEN", "CONTROLLED", "RESOLVED"}
RESULTS_REQUIRING_FINDINGS = {"PASS_WITH_CONTROL", "ACTION_REQUIRED"}
TEXT_CONTRACTS = {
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


@dataclass(frozen=True)
class AuditSource:
    source_id: str
    path: str
    sha256: str
    lines: int
    result: str
    finding_ids: frozenset[str]


@dataclass(frozen=True)
class Finding:
    finding_id: str
    source_ids: frozenset[str]
    location_paths: frozenset[str]
    classification: str
    follow_up: str
    status: str


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _format_items(items: set[str]) -> str:
    return "、".join(sorted(items))


def _extract_single_path(cell: str, row_id: str, errors: list[str]) -> str:
    paths = [token.split(":", 1)[0] for token in CODE_TOKEN_PATTERN.findall(cell)]
    paths = [path for path in paths if path.startswith("docs/") and path.endswith(".md")]
    if len(paths) != 1:
        errors.append(f"{row_id} 必须登记一个 docs/ 下的 Markdown 文件。")
        return ""
    return paths[0]


def _parse_source(cells: list[str], line_number: int, errors: list[str]) -> AuditSource:
    if len(cells) != 7:
        errors.append(f"来源表第 {line_number} 行应有 7 列，实际为 {len(cells)} 列。")
        cells = (cells + [""] * 7)[:7]
    source_id, _scope, path_cell, sha_cell, lines_cell, result, findings_cell = cells
    path = _extract_single_path(path_cell, source_id, errors)
    sha_tokens = [
        token for token in CODE_TOKEN_PATTERN.findall(sha_cell) if SHA256_PATTERN.fullmatch(token)
    ]
    if len(sha_tokens) != 1:
        errors.append(f"{source_id} 必须登记一个小写 SHA-256。")
    try:
        lines = int(lines_cell)
    except ValueError:
        lines = 0
        errors.append(f"{source_id} 的行数必须是正整数。")
    if lines <= 0:
        errors.append(f"{source_id} 的行数必须大于 0。")
    if result not in ALLOWED_RESULTS:
        errors.append(f"{source_id} 的结论 {result or '空'} 不合法。")
    return AuditSource(
        source_id=source_id,
        path=path,
        sha256=sha_tokens[0] if sha_tokens else "",
        lines=lines,
        result=result,
        finding_ids=frozenset(FINDING_ID_PATTERN.findall(findings_cell)),
    )


def _parse_finding(cells: list[str], line_number: int, errors: list[str]) -> Finding:
    if len(cells) != 8:
        errors.append(f"冲突表第 {line_number} 行应有 8 列，实际为 {len(cells)} 列。")
        cells = (cells + [""] * 8)[:8]
    (
        finding_id,
        sources_cell,
        locations_cell,
        classification,
        judgment,
        disposition,
        follow_up,
        status,
    ) = cells
    source_ids = frozenset(SOURCE_ID_PATTERN.findall(sources_cell))
    locations = {
        token.split(":", 1)[0]
        for token in CODE_TOKEN_PATTERN.findall(locations_cell)
        if token.startswith("docs/") and ".md:" in token
    }
    if not source_ids:
        errors.append(f"{finding_id} 缺少来源 ID。")
    if not locations:
        errors.append(f"{finding_id} 缺少带行号的文档定位。")
    if classification not in ALLOWED_CLASSIFICATIONS:
        errors.append(f"{finding_id} 的分类 {classification or '空'} 不合法。")
    if not judgment:
        errors.append(f"{finding_id} 缺少当前判断。")
    if not disposition:
        errors.append(f"{finding_id} 缺少处置。")
    if TASK_PATTERN.search(follow_up) is None:
        errors.append(f"{finding_id} 缺少后续稳定任务 ID。")
    if status not in ALLOWED_STATUSES:
        errors.append(f"{finding_id} 的状态 {status or '空'} 不合法。")
    return Finding(
        finding_id=finding_id,
        source_ids=source_ids,
        location_paths=frozenset(locations),
        classification=classification,
        follow_up=follow_up,
        status=status,
    )


def _parse_document(
    text: str, errors: list[str]
) -> tuple[list[AuditSource], list[Finding], set[str]]:
    sources: list[AuditSource] = []
    findings: list[Finding] = []
    rules: set[str] = set()
    for line_number, line in enumerate(text.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells:
            continue
        row_id = cells[0]
        if RULE_ID_PATTERN.fullmatch(row_id):
            rules.add(row_id)
            if len(cells) != 4 or any(not cell for cell in cells):
                errors.append(f"边界规则第 {line_number} 行必须有 4 个非空字段。")
        elif SOURCE_ID_PATTERN.fullmatch(row_id):
            sources.append(_parse_source(cells, line_number, errors))
        elif FINDING_ID_PATTERN.fullmatch(row_id):
            findings.append(_parse_finding(cells, line_number, errors))
    return sources, findings, rules


def _expected_sources(repository_root: Path) -> set[str]:
    operation_sources = {
        path.relative_to(repository_root).as_posix()
        for path in (repository_root / "docs/operations").glob("*.md")
    }
    return EXPECTED_OVERVIEW_SOURCES | operation_sources


def _actual_line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def _validate_text_contracts(repository_root: Path, errors: list[str]) -> None:
    for relative_path, contract in TEXT_CONTRACTS.items():
        text = (repository_root / relative_path).read_text(encoding="utf-8")
        for required in contract["required"]:
            if required not in text:
                errors.append(f"{relative_path} 缺少产品边界说明：{required}。")
        for forbidden in contract["forbidden"]:
            if forbidden in text:
                errors.append(f"{relative_path} 恢复了已解决的冲突口径：{forbidden}。")


def validate(repository_root: Path, document_path: Path) -> tuple[list[str], int, int]:
    errors: list[str] = []
    if not document_path.is_file():
        return [f"产品边界冲突清单不存在：{document_path}。"], 0, 0
    sources, findings, rules = _parse_document(document_path.read_text(encoding="utf-8"), errors)
    if rules != EXPECTED_RULES:
        missing = EXPECTED_RULES - rules
        extra = rules - EXPECTED_RULES
        if missing:
            errors.append(f"缺少边界规则：{_format_items(missing)}。")
        if extra:
            errors.append(f"存在未知边界规则：{_format_items(extra)}。")

    source_counts = Counter(source.source_id for source in sources)
    finding_counts = Counter(finding.finding_id for finding in findings)
    duplicate_sources = {key for key, count in source_counts.items() if count > 1}
    duplicate_findings = {key for key, count in finding_counts.items() if count > 1}
    if duplicate_sources:
        errors.append(f"来源 ID 重复：{_format_items(duplicate_sources)}。")
    if duplicate_findings:
        errors.append(f"冲突 ID 重复：{_format_items(duplicate_findings)}。")

    expected_ids = {f"BND-SRC-{index:03d}" for index in range(1, 14)}
    actual_ids = set(source_counts)
    if actual_ids != expected_ids:
        errors.append("来源 ID 必须连续覆盖 BND-SRC-001..013。")

    expected_paths = _expected_sources(repository_root)
    documented_paths = {source.path for source in sources if source.path}
    missing_paths = expected_paths - documented_paths
    stale_paths = documented_paths - expected_paths
    if missing_paths:
        errors.append(f"存在未审计文档：{_format_items(missing_paths)}。")
    if stale_paths:
        errors.append(f"清单登记了不存在或越界文档：{_format_items(stale_paths)}。")
    if len(documented_paths) != len(sources):
        errors.append("审计来源文件存在重复登记。")
    _validate_text_contracts(repository_root, errors)

    source_by_id = {source.source_id: source for source in sources}
    finding_by_id = {finding.finding_id: finding for finding in findings}
    for source in sources:
        path = repository_root / source.path
        if not path.is_file():
            continue
        actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if source.sha256 != actual_sha:
            errors.append(
                f"{source.source_id} 快照已变化：{source.path}；请重新逐份审计并更新 SHA-256。"
            )
        actual_lines = _actual_line_count(path)
        if source.lines != actual_lines:
            errors.append(f"{source.source_id} 行数应为 {actual_lines}，实际登记 {source.lines}。")
        unknown_findings = set(source.finding_ids) - set(finding_by_id)
        if unknown_findings:
            errors.append(f"{source.source_id} 引用了未知冲突：{_format_items(unknown_findings)}。")
        if source.result in RESULTS_REQUIRING_FINDINGS and not source.finding_ids:
            errors.append(f"{source.source_id} 的结论 {source.result} 必须关联冲突项。")
        source_findings = [
            finding_by_id[finding_id]
            for finding_id in source.finding_ids
            if finding_id in finding_by_id
        ]
        if source.result == "PASS" and any(finding.status == "OPEN" for finding in source_findings):
            errors.append(f"{source.source_id} 的 PASS 结论不能关联 OPEN 冲突项。")
        if source.result == "ACTION_REQUIRED" and not any(
            finding.status == "OPEN" for finding in source_findings
        ):
            errors.append(f"{source.source_id} 的 ACTION_REQUIRED 必须至少关联一项 OPEN 冲突。")

    for finding in findings:
        unknown_sources = set(finding.source_ids) - set(source_by_id)
        if unknown_sources:
            errors.append(
                f"{finding.finding_id} 引用了未知来源：{_format_items(unknown_sources)}。"
            )
        for source_id in finding.source_ids:
            source = source_by_id.get(source_id)
            if source is not None and finding.finding_id not in source.finding_ids:
                errors.append(f"{finding.finding_id} 与 {source_id} 必须双向关联。")
        for location_path in finding.location_paths:
            if location_path not in documented_paths:
                errors.append(f"{finding.finding_id} 的定位文件未纳入审计：{location_path}。")
    open_document_findings = {
        finding.finding_id
        for finding in findings
        if finding.status == "OPEN"
        and finding.classification
        in {
            "DIRECT_CONFLICT",
            "AMBIGUOUS_CURRENT_TERM",
            "AMBIGUOUS_SOURCE_LABEL",
        }
    }
    if open_document_findings and "下一可执行任务是 `P00-G02-T02`" not in document_path.read_text(
        encoding="utf-8"
    ):
        errors.append("清单必须明确因残余冲突重新打开 P00-G02-T02。")
    return errors, len(sources), len(findings)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--document",
        type=Path,
        default=None,
        help="冲突清单路径；默认读取 docs/project/wealth-os-product-boundary-conflicts.md。",
    )
    args = parser.parse_args(argv)
    repository_root = args.repository_root.resolve()
    document_path = (
        args.document.resolve()
        if args.document is not None
        else repository_root / "docs/project/wealth-os-product-boundary-conflicts.md"
    )
    errors, source_count, finding_count = validate(repository_root, document_path)
    if errors:
        print("WealthOS 产品边界审计校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        f"WealthOS 产品边界审计校验通过：{source_count} 份文档和 "
        f"{finding_count} 项冲突/控制均已登记，来源快照一致。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
