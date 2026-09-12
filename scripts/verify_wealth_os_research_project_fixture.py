#!/usr/bin/env python3
"""校验 fixture-research-project-v1 研究项目样本的引用、证据、版本、结论和边界。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlparse

EXPECTED_FILES = {
    "README.md",
    "activity.json",
    "conclusion.json",
    "evidence.json",
    "expected-traceability.json",
    "hypothesis-history.json",
    "materials/obsidian-links.json",
    "materials/zotero-items.json",
    "project.json",
}
EXPECTED_ACTIVITY_TYPES = [
    "project_created",
    "materials_linked",
    "hypothesis_created",
    "counter_evidence_recorded",
    "hypothesis_superseded",
    "hypothesis_approved",
    "conclusion_confirmed",
]
ALLOWED_STRENGTHS = {"low", "medium", "high"}
ALLOWED_CREDIBILITY = {"low", "medium", "high"}
FORBIDDEN_DATA_KEYS = {
    "password",
    "token",
    "secret",
    "absolute_local_path",
    "zotero_full_text",
    "obsidian_note_body",
    "attachment_binary",
    "full_text",
    "raw_text",
    "attachment_content",
}
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
MAINLAND_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _objects(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path, errors: list[str]) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"无法读取 {path.name}：{exc}。")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{path.name} 顶层必须是对象。")
        return {}
    return value


def _datetime(value: object, *, label: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str):
        errors.append(f"{label} 必须是带时区的 ISO 时间。")
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        errors.append(f"{label} 不是有效 ISO 时间。")
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        errors.append(f"{label} 必须包含时区。")
        return None
    return parsed


def _find_forbidden_keys(value: object, *, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            current = f"{prefix}.{key}" if prefix else str(key)
            if str(key).lower() in FORBIDDEN_DATA_KEYS:
                found.append(current)
            found.extend(_find_forbidden_keys(item, prefix=current))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_find_forbidden_keys(item, prefix=f"{prefix}[{index}]"))
    return found


def _validate_file_contract(
    fixture_root: Path,
    manifest: Mapping[str, object],
    errors: list[str],
) -> None:
    registered = {
        str(path): str(digest)
        for path, digest in _mapping(manifest.get("files")).items()
    }
    actual = {
        path.relative_to(fixture_root).as_posix()
        for path in fixture_root.rglob("*")
        if path.is_file() and path.name != "fixture-manifest.json"
    }
    if set(registered) != EXPECTED_FILES or actual != EXPECTED_FILES:
        errors.append("研究样本文件集合必须与冻结清单精确一致。")
    for relative, expected_hash in registered.items():
        path = fixture_root / relative
        if not path.is_file():
            continue
        if not SHA256_PATTERN.fullmatch(expected_hash):
            errors.append(f"manifest 中的 hash 无效：{relative}。")
        elif _sha256(path) != expected_hash:
            errors.append(f"研究样本文件 hash 漂移：{relative}。")
        text = path.read_text(encoding="utf-8")
        if EMAIL_PATTERN.search(text) or MAINLAND_PHONE_PATTERN.search(text):
            errors.append(f"研究样本疑似包含邮箱或手机号：{relative}。")
        if "/Users/" in text or "file://" in text:
            errors.append(f"研究样本不得包含绝对本地路径：{relative}。")


def _validate_project(
    document: Mapping[str, object], errors: list[str]
) -> tuple[str, datetime | None]:
    if (
        document.get("fixture_id") != "fixture-research-project-v1"
        or document.get("synthetic") is not True
        or document.get("license") != "CC0-1.0"
    ):
        errors.append("project 必须声明 fixture-research-project-v1、synthetic=true 和 CC0-1.0。")
    project = _mapping(document.get("project"))
    project_id = str(project.get("id", ""))
    if not project_id or project.get("status") != "active":
        errors.append("研究项目必须具有稳定 ID 且状态为 active。")
    primary = _mapping(project.get("primary_object"))
    if primary.get("type") != "instrument" or not all(
        primary.get(key) for key in ("id", "market", "symbol")
    ):
        errors.append("研究项目必须关联一个可定位的主投资对象。")
    if not project.get("research_question") or not project.get("scope"):
        errors.append("研究项目必须声明研究问题和适用范围。")
    boundary = _mapping(project.get("decision_boundary"))
    if boundary != {
        "creates_investment_decision": False,
        "creates_portfolio_fact": False,
        "requires_separate_human_decision": True,
    }:
        errors.append("研究项目必须明确不自动创建投资决定或组合事实。")
    created_at = _datetime(
        project.get("created_at"), label="project.created_at", errors=errors
    )
    as_of = _datetime(project.get("as_of"), label="project.as_of", errors=errors)
    if created_at is not None and as_of is not None and created_at >= as_of:
        errors.append("研究项目 as_of 必须晚于 created_at。")
    return project_id, as_of


def _validate_materials(
    zotero: Mapping[str, object],
    obsidian: Mapping[str, object],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], dict[str, str]]:
    if (
        zotero.get("provider") != "zotero"
        or zotero.get("read_only") is not True
        or zotero.get("metadata_only") is not True
        or not zotero.get("connection_ref")
    ):
        errors.append("Zotero 材料必须声明只读、仅元数据和连接引用。")
    items = _objects(zotero.get("items"))
    if len(items) != 2:
        errors.append("研究样本必须精确包含两个 Zotero 引用。")

    materials: dict[str, dict[str, object]] = {}
    providers: dict[str, str] = {}
    for index, item in enumerate(items):
        material_id = str(item.get("material_ref_id", ""))
        if not material_id or material_id in materials:
            errors.append(f"Zotero items[{index}] 的 material_ref_id 缺失或重复。")
            continue
        if not all(item.get(key) for key in ("item_key", "title", "citation_label")):
            errors.append(f"{material_id} 缺少稳定 item key、标题或引用标签。")
        if not str(item.get("canonical_uri", "")).startswith(
            "zotero://select/library/items/"
        ):
            errors.append(f"{material_id} 的 Zotero 条目 URI 无效。")
        attachment = _mapping(item.get("attachment"))
        if (
            not str(attachment.get("locator_uri", "")).startswith(
                "zotero://open-pdf/library/items/"
            )
            or not isinstance(attachment.get("page"), int)
            or not SHA256_PATTERN.fullmatch(str(attachment.get("content_sha256", "")))
        ):
            errors.append(f"{material_id} 缺少稳定附件页码定位或 content hash。")
        health = _mapping(item.get("health"))
        if health.get("status") != "available":
            errors.append(f"{material_id} 的 Zotero 健康状态必须为 available。")
        _datetime(
            health.get("checked_at"),
            label=f"{material_id}.health.checked_at",
            errors=errors,
        )
        materials[material_id] = item
        providers[material_id] = "zotero"

    if (
        obsidian.get("provider") != "obsidian"
        or obsidian.get("read_only") is not True
        or obsidian.get("body_copied") is not False
        or not obsidian.get("connection_ref")
    ):
        errors.append("Obsidian 材料必须声明只读、不复制正文和连接引用。")
    links = _objects(obsidian.get("links"))
    if len(links) != 2:
        errors.append("研究样本必须精确包含两个 Obsidian 链接。")
    health_statuses: set[str] = set()
    for index, item in enumerate(links):
        material_id = str(item.get("material_ref_id", ""))
        if not material_id or material_id in materials:
            errors.append(f"Obsidian links[{index}] 的 material_ref_id 缺失或重复。")
            continue
        relative_path = str(item.get("relative_path", ""))
        if (
            not relative_path
            or PurePosixPath(relative_path).is_absolute()
            or ".." in PurePosixPath(relative_path).parts
        ):
            errors.append(f"{material_id} 必须使用安全的 vault 相对路径。")
        uri = urlparse(str(item.get("canonical_uri", "")))
        query = parse_qs(uri.query)
        if uri.scheme != "obsidian" or not query.get("vault") or not query.get("file"):
            errors.append(f"{material_id} 的 Obsidian URI 无效。")
        if not all(
            item.get(key) for key in ("note_ref", "title", "heading", "block_id")
        ):
            errors.append(f"{material_id} 缺少笔记、heading 或 block 定位。")
        if not SHA256_PATTERN.fullmatch(str(item.get("content_sha256", ""))):
            errors.append(f"{material_id} 缺少有效 content hash。")
        health = _mapping(item.get("health"))
        health_status = str(health.get("status", ""))
        health_statuses.add(health_status)
        if health_status not in {"available", "stale"}:
            errors.append(f"{material_id} 的链接健康状态无效。")
        if health_status == "stale" and not health.get("finding"):
            errors.append(f"{material_id} 的 stale 状态必须说明影响。")
        _datetime(
            health.get("checked_at"),
            label=f"{material_id}.health.checked_at",
            errors=errors,
        )
        materials[material_id] = item
        providers[material_id] = "obsidian"
    if health_statuses != {"available", "stale"}:
        errors.append("Obsidian 样本必须同时覆盖可用和 stale 链接。")
    if len(materials) != 4:
        errors.append("材料引用 ID 必须全局唯一并精确覆盖四项。")
    return materials, providers


def _validate_evidence(
    document: Mapping[str, object],
    project_id: str,
    project_as_of: datetime | None,
    materials: Mapping[str, dict[str, object]],
    providers: Mapping[str, str],
    errors: list[str],
) -> dict[str, dict[str, object]]:
    if document.get("project_id") != project_id:
        errors.append("evidence 的 project_id 与研究项目不一致。")
    items = _objects(document.get("evidence"))
    if len(items) != 5:
        errors.append("研究样本必须精确包含五条证据。")
    evidence: dict[str, dict[str, object]] = {}
    directions: Counter[str] = Counter()
    for index, item in enumerate(items):
        evidence_id = str(item.get("id", ""))
        if not evidence_id or evidence_id in evidence:
            errors.append(f"evidence[{index}] 的 ID 缺失或重复。")
            continue
        material_id = str(item.get("material_ref_id", ""))
        if material_id not in materials:
            errors.append(f"{evidence_id} 引用了未知材料。")
        direction = str(item.get("direction", ""))
        directions[direction] += 1
        if direction not in {"support", "oppose"}:
            errors.append(f"{evidence_id} 的证据方向无效。")
        if item.get("strength") not in ALLOWED_STRENGTHS:
            errors.append(f"{evidence_id} 的 strength 无效。")
        if item.get("credibility") not in ALLOWED_CREDIBILITY:
            errors.append(f"{evidence_id} 的 credibility 无效。")
        if not item.get("claim"):
            errors.append(f"{evidence_id} 缺少结构化 claim。")
        hypothesis_ref = _mapping(item.get("hypothesis_ref"))
        if hypothesis_ref.get("id") != "hypothesis-margin-001" or hypothesis_ref.get(
            "version"
        ) not in {1, 2, 3}:
            errors.append(f"{evidence_id} 的假设版本引用无效。")
        locator = _mapping(item.get("source_locator"))
        provider = providers.get(material_id)
        material = materials.get(material_id, {})
        if provider == "zotero":
            attachment = _mapping(material.get("attachment"))
            if not isinstance(locator.get("page"), int) or locator.get(
                "attachment_key"
            ) != attachment.get("attachment_key"):
                errors.append(f"{evidence_id} 的 Zotero 附件/页码定位无效。")
        if provider == "obsidian" and (
            locator.get("heading") != material.get("heading")
            or locator.get("block_id") != material.get("block_id")
        ):
            errors.append(f"{evidence_id} 的 Obsidian heading/block 定位无效。")
        effective_at = _datetime(
            item.get("effective_at"),
            label=f"{evidence_id}.effective_at",
            errors=errors,
        )
        known_at = _datetime(
            item.get("known_at"), label=f"{evidence_id}.known_at", errors=errors
        )
        if (
            effective_at is not None
            and known_at is not None
            and effective_at > known_at
        ):
            errors.append(f"{evidence_id} 的 known_at 不能早于 effective_at。")
        if (
            project_as_of is not None
            and known_at is not None
            and known_at > project_as_of
        ):
            errors.append(f"{evidence_id} 不能使用项目 as_of 之后才知道的证据。")
        status = item.get("status")
        material_health = _mapping(materials.get(material_id, {}).get("health")).get(
            "status"
        )
        if status == "source_stale" and material_health != "stale":
            errors.append(f"{evidence_id} 的 source_stale 未对应 stale 材料。")
        if status not in {"active", "source_stale"}:
            errors.append(f"{evidence_id} 的状态无效。")
        evidence[evidence_id] = item
    if directions != Counter({"support": 3, "oppose": 2}):
        errors.append("证据必须精确包含三条支持和两条反对。")
    return evidence


def _validate_hypotheses(
    document: Mapping[str, object],
    project_id: str,
    project_as_of: datetime | None,
    evidence: Mapping[str, dict[str, object]],
    errors: list[str],
) -> list[dict[str, object]]:
    if (
        document.get("project_id") != project_id
        or document.get("hypothesis_id") != "hypothesis-margin-001"
        or document.get("current_version") != 3
    ):
        errors.append("假设历史的项目、ID 或当前版本无效。")
    versions = _objects(document.get("versions"))
    if [item.get("version") for item in versions] != [1, 2, 3]:
        errors.append("假设版本必须按 1、2、3 连续排列。")
        return versions
    if [item.get("status") for item in versions] != [
        "superseded",
        "superseded",
        "approved",
    ]:
        errors.append("假设版本状态必须为 superseded、superseded、approved。")
    created_times: list[datetime] = []
    for item in versions:
        version = item.get("version")
        if not item.get("statement") or not _strings(item.get("validation_criteria")):
            errors.append(f"hypothesis@{version} 缺少陈述或验证标准。")
        if not _strings(item.get("falsification_conditions")):
            errors.append(f"hypothesis@{version} 缺少反证条件。")
        if not item.get("change_summary"):
            errors.append(f"hypothesis@{version} 缺少变更说明。")
        created_at = _datetime(
            item.get("created_at"),
            label=f"hypothesis@{version}.created_at",
            errors=errors,
        )
        if created_at is not None:
            created_times.append(created_at)
        change_ids = _strings(item.get("change_evidence_ids"))
        if not change_ids or not set(change_ids).issubset(evidence):
            errors.append(f"hypothesis@{version} 的变更证据引用无效。")
    if created_times != sorted(created_times) or len(set(created_times)) != 3:
        errors.append("假设版本创建时间必须严格递增。")
    if (
        versions[0].get("superseded_by_version") != 2
        or versions[1].get("supersedes_version") != 1
        or versions[1].get("superseded_by_version") != 3
        or versions[2].get("supersedes_version") != 2
    ):
        errors.append("假设 supersedes 链必须完整连接 1 → 2 → 3。")
    approved_at = _datetime(
        versions[2].get("approved_at"),
        label="hypothesis@3.approved_at",
        errors=errors,
    )
    if not versions[2].get("approved_by") or approved_at is None:
        errors.append("当前假设版本必须保留人工批准记录。")
    if (
        project_as_of is not None
        and approved_at is not None
        and approved_at > project_as_of
    ):
        errors.append("当前假设不能在项目 as_of 之后才批准。")
    return versions


def _validate_conclusion(
    document: Mapping[str, object],
    project_id: str,
    project_as_of: datetime | None,
    materials: Mapping[str, dict[str, object]],
    providers: Mapping[str, str],
    evidence: Mapping[str, dict[str, object]],
    errors: list[str],
) -> dict[str, object]:
    if document.get("project_id") != project_id:
        errors.append("conclusion 的 project_id 与研究项目不一致。")
    conclusion = dict(_mapping(document.get("conclusion")))
    if conclusion.get("status") != "confirmed" or not conclusion.get("summary"):
        errors.append("研究结论必须具有摘要且状态为 confirmed。")
    if _mapping(conclusion.get("hypothesis_ref")) != {
        "id": "hypothesis-margin-001",
        "version": 3,
    }:
        errors.append("研究结论必须引用当前已批准假设版本。")
    evidence_ids = _strings(conclusion.get("evidence_ids"))
    material_ids = _strings(conclusion.get("material_ref_ids"))
    if set(evidence_ids) != set(evidence):
        errors.append("研究结论必须引用全部正反证据。")
    if set(material_ids) != set(materials):
        errors.append("研究结论必须保留全部材料引用。")
    directions = {
        str(evidence[item].get("direction"))
        for item in evidence_ids
        if item in evidence
    }
    used_providers = {providers[item] for item in material_ids if item in providers}
    if directions != {"support", "oppose"} or used_providers != {"zotero", "obsidian"}:
        errors.append("研究结论必须同时追溯正反证据和两类外部材料。")
    if not conclusion.get("applicable_scope") or not _strings(
        conclusion.get("invalidation_conditions")
    ):
        errors.append("研究结论必须声明适用范围和失效条件。")
    valid_as_of = _datetime(
        conclusion.get("valid_as_of"), label="conclusion.valid_as_of", errors=errors
    )
    confirmation = _mapping(conclusion.get("confirmation"))
    confirmed_at = _datetime(
        confirmation.get("confirmed_at"),
        label="conclusion.confirmed_at",
        errors=errors,
    )
    if (
        confirmation.get("confirmed_by_human") is not True
        or not confirmation.get("confirmed_by")
        or not confirmation.get("reason")
    ):
        errors.append("研究结论必须保留人工确认身份和理由。")
    if (
        valid_as_of is not None
        and confirmed_at is not None
        and confirmed_at < valid_as_of
    ):
        errors.append("结论确认时间不能早于 valid_as_of。")
    if project_as_of is not None and valid_as_of != project_as_of:
        errors.append("结论 valid_as_of 必须与项目 as_of 一致。")
    if (
        conclusion.get("decision_effect") != "none"
        or conclusion.get("decision_id") is not None
        or conclusion.get("creates_portfolio_fact") is not False
    ):
        errors.append("研究结论不得自动创建投资决定或组合事实。")
    return conclusion


def _validate_activity(
    document: Mapping[str, object], project_id: str, errors: list[str]
) -> None:
    if document.get("project_id") != project_id:
        errors.append("activity 的 project_id 与研究项目不一致。")
    events = _objects(document.get("events"))
    if [item.get("event_type") for item in events] != EXPECTED_ACTIVITY_TYPES:
        errors.append("研究活动必须覆盖创建、材料、反证、假设变化和结论确认。")
    ids = [str(item.get("id", "")) for item in events]
    if len(ids) != len(set(ids)) or not all(ids):
        errors.append("研究活动事件 ID 必须非空且唯一。")
    times = [
        parsed
        for index, item in enumerate(events)
        if (
            parsed := _datetime(
                item.get("occurred_at"),
                label=f"events[{index}].occurred_at",
                errors=errors,
            )
        )
        is not None
    ]
    if times != sorted(times) or len(set(times)) != len(events):
        errors.append("研究活动时间必须完整且严格递增。")
    if any(not item.get("object_ref") for item in events):
        errors.append("研究活动必须保留 object_ref。")


def _validate_expected_trace(
    document: Mapping[str, object],
    project_id: str,
    materials: Mapping[str, dict[str, object]],
    providers: Mapping[str, str],
    evidence: Mapping[str, dict[str, object]],
    versions: list[dict[str, object]],
    conclusion: Mapping[str, object],
    errors: list[str],
) -> None:
    if document.get("project_id") != project_id:
        errors.append("expected trace 的 project_id 与研究项目不一致。")
    counts = _mapping(document.get("expected_counts"))
    directions = Counter(str(item.get("direction", "")) for item in evidence.values())
    actual_counts = {
        "zotero_materials": sum(value == "zotero" for value in providers.values()),
        "obsidian_materials": sum(value == "obsidian" for value in providers.values()),
        "evidence": len(evidence),
        "supporting_evidence": directions["support"],
        "opposing_evidence": directions["oppose"],
        "hypothesis_versions": len(versions),
        "activity_events": len(EXPECTED_ACTIVITY_TYPES),
    }
    if dict(counts) != actual_counts:
        errors.append("expected_counts 与实际研究图谱不一致。")
    current = _mapping(document.get("current_hypothesis"))
    if not versions or current != {
        "id": "hypothesis-margin-001",
        "version": versions[-1].get("version"),
        "status": versions[-1].get("status"),
    }:
        errors.append("expected trace 的当前假设与版本历史不一致。")
    trace = _mapping(document.get("conclusion_trace"))
    if (
        trace.get("conclusion_id") != conclusion.get("id")
        or set(_strings(trace.get("required_directions"))) != {"support", "oppose"}
        or set(_strings(trace.get("required_providers"))) != {"zotero", "obsidian"}
        or trace.get("requires_human_confirmation") is not True
        or trace.get("creates_investment_decision") is not False
    ):
        errors.append("expected conclusion trace 未冻结完整追溯与人工边界。")
    degraded = _mapping(document.get("degraded_connection_case"))
    degraded_id = str(degraded.get("material_ref_id", ""))
    degraded_health = _mapping(materials.get(degraded_id, {}).get("health"))
    if (
        degraded_health.get("status") != degraded.get("health_status")
        or degraded.get("relationship_retained") is not True
        or degraded_id not in _strings(conclusion.get("material_ref_ids"))
    ):
        errors.append("stale 外部链接必须保留到结论的引用关系。")


def validate(fixture_root: Path) -> list[str]:
    """返回研究项目 fixture 契约错误；空列表表示通过。"""

    errors: list[str] = []
    manifest = _load_json(fixture_root / "fixture-manifest.json", errors)
    if (
        manifest.get("fixture_id") != "fixture-research-project-v1"
        or manifest.get("synthetic") is not True
        or manifest.get("contains_personal_data") is not False
        or manifest.get("contains_external_full_text") is not False
        or manifest.get("license") != "CC0-1.0"
        or manifest.get("target_contract_status") != "REFERENCE_OS_P03"
    ):
        errors.append(
            "manifest 必须声明稳定 fixture、合成、无个人数据/外部全文和参考契约状态。"
        )
    _validate_file_contract(fixture_root, manifest, errors)

    project_document = _load_json(fixture_root / "project.json", errors)
    zotero = _load_json(fixture_root / "materials/zotero-items.json", errors)
    obsidian = _load_json(fixture_root / "materials/obsidian-links.json", errors)
    evidence_document = _load_json(fixture_root / "evidence.json", errors)
    hypothesis_document = _load_json(fixture_root / "hypothesis-history.json", errors)
    conclusion_document = _load_json(fixture_root / "conclusion.json", errors)
    activity_document = _load_json(fixture_root / "activity.json", errors)
    expected_document = _load_json(fixture_root / "expected-traceability.json", errors)
    documents = [
        manifest,
        project_document,
        zotero,
        obsidian,
        evidence_document,
        hypothesis_document,
        conclusion_document,
        activity_document,
        expected_document,
    ]
    forbidden = [
        path for document in documents for path in _find_forbidden_keys(document)
    ]
    if forbidden:
        errors.append(f"研究样本包含禁止托管的字段：{'、'.join(sorted(forbidden))}。")

    project_id, project_as_of = _validate_project(project_document, errors)
    materials, providers = _validate_materials(zotero, obsidian, errors)
    evidence = _validate_evidence(
        evidence_document,
        project_id,
        project_as_of,
        materials,
        providers,
        errors,
    )
    versions = _validate_hypotheses(
        hypothesis_document, project_id, project_as_of, evidence, errors
    )
    conclusion = _validate_conclusion(
        conclusion_document,
        project_id,
        project_as_of,
        materials,
        providers,
        evidence,
        errors,
    )
    _validate_activity(activity_document, project_id, errors)
    _validate_expected_trace(
        expected_document,
        project_id,
        materials,
        providers,
        evidence,
        versions,
        conclusion,
        errors,
    )
    readme = (fixture_root / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "不复制原文或附件",
        "不保存绝对本地路径或笔记正文",
        "支持与反对",
        "不会自动创建投资决定",
        "CC0-1.0",
    ):
        if phrase not in readme:
            errors.append(f"README 缺少关键边界：{phrase}。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=(
            Path(__file__).resolve().parents[1]
            / "apps/api/tests/fixtures/wealth_os/research_project"
        ),
    )
    args = parser.parse_args()
    errors = validate(args.fixture_root.resolve())
    if errors:
        print("WealthOS 研究项目样本校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("WealthOS 研究项目样本校验通过：材料、正反证据、假设版本和人工结论均可追溯。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
