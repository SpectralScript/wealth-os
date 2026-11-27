#!/usr/bin/env python3
"""校验 fixture-page-state-catalog-v1 核心页面状态、响应式与恢复语义清单。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

EXPECTED_FILES = {
    "README.md",
    "component-contract.json",
    "expected-contract.json",
    "journeys.json",
    "page-state-catalog.json",
}
EXPECTED_SURFACE_KEYS = [
    "HOME",
    "MARKET",
    "DATA",
    "RESEARCH",
    "QUANT",
    "PORTFOLIO",
    "RISK",
    "DECISIONS",
    "REVIEWS",
    "TASKS",
    "SETTINGS",
    "AI",
]
EXPECTED_STATE_CODES = [
    "LOADING",
    "EMPTY",
    "READY",
    "WAITING_HUMAN",
    "BLOCKED",
    "FAILED",
    "RECOVERY",
]
EXPECTED_CANONICAL_ENTRIES = {
    "HOME": "/home",
    "MARKET": "/market/overview",
    "DATA": "/data/assets",
    "RESEARCH": "/research/projects",
    "QUANT": "/quant/projects",
    "PORTFOLIO": "/portfolio/accounts",
    "RISK": "/risk/issues",
    "DECISIONS": "/decisions/proposals",
    "REVIEWS": "/reviews/decisions",
    "TASKS": "/tasks/attention",
    "SETTINGS": "/settings/onboarding",
    "AI": "global://ai-drawer",
}
EXPECTED_AVAILABILITY = {
    "HOME": "EXISTING",
    "MARKET": "EXISTING",
    "DATA": "EXISTING",
    "RESEARCH": "EXISTING",
    "QUANT": "EXISTING",
    "PORTFOLIO": "EXISTING",
    "RISK": "EXISTING",
    "DECISIONS": "EXISTING",
    "REVIEWS": "EXISTING",
    "TASKS": "EXISTING",
    "SETTINGS": "EXISTING",
    "AI": "GLOBAL_ACTION",
}
EXPECTED_FIXTURE_REFS = {
    "fixture-representative-portfolio-v1",
    "fixture-import-failures-v1",
    "fixture-research-project-v1",
    "fixture-quant-project-v1",
    "fixture-decision-review-v1",
}
EXPECTED_PROHIBITED_PATTERNS = {
    "raw_form_controls_in_business_pages",
    "color_only_status",
    "hidden_high_risk_evidence_on_narrow",
    "horizontal_scroll_as_only_access_to_information",
    "automatic_business_approval",
    "automatic_broker_order",
    "front_end_authoritative_financial_calculation",
}
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
REQUIREMENT_ID_PATTERN = re.compile(
    r"\b(?:HOME|DATA|RES|QNT|PTF|RSK|DEC|REV|AI|CONN|TASK|SYS)-\d{2}\b"
)
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
MAINLAND_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
FORBIDDEN_KEYS = {
    "password",
    "token",
    "secret",
    "broker_credential",
    "real_account_id",
    "real_portfolio_value",
}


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


def _find_forbidden_keys(value: object, *, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            current = f"{prefix}.{key}" if prefix else str(key)
            if str(key).lower() in FORBIDDEN_KEYS:
                found.append(current)
            found.extend(_find_forbidden_keys(item, prefix=current))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_find_forbidden_keys(item, prefix=f"{prefix}[{index}]"))
    return found


def _validate_files(
    fixture_root: Path,
    manifest: Mapping[str, object],
    errors: list[str],
) -> None:
    registered = {
        str(relative): str(digest)
        for relative, digest in _mapping(manifest.get("files")).items()
    }
    actual = {
        path.relative_to(fixture_root).as_posix()
        for path in fixture_root.rglob("*")
        if path.is_file() and path.name != "fixture-manifest.json"
    }
    if set(registered) != EXPECTED_FILES or actual != EXPECTED_FILES:
        errors.append("页面状态清单文件集合必须与冻结 manifest 精确一致。")
    for relative, expected_hash in registered.items():
        file_path = fixture_root / relative
        if not file_path.is_file():
            continue
        if not SHA256_PATTERN.fullmatch(expected_hash):
            errors.append(f"manifest 中的 hash 无效：{relative}。")
        elif _sha256(file_path) != expected_hash:
            errors.append(f"页面状态清单文件 hash 漂移：{relative}。")
        text = file_path.read_text(encoding="utf-8")
        if EMAIL_PATTERN.search(text) or MAINLAND_PHONE_PATTERN.search(text):
            errors.append(f"页面状态清单疑似包含邮箱或手机号：{relative}。")


def _index_surfaces(
    document: Mapping[str, object], errors: list[str]
) -> dict[str, dict[str, object]]:
    surfaces: dict[str, dict[str, object]] = {}
    for item in _objects(document.get("surfaces")):
        key = str(item.get("key", ""))
        if not key or key in surfaces:
            errors.append("surface key 必须非空且唯一。")
            continue
        surfaces[key] = item
    if list(surfaces) != EXPECTED_SURFACE_KEYS:
        errors.append("页面状态清单必须按最终 IA 精确覆盖十个入口和全局 AI。")
    return surfaces


def _validate_catalog_header(document: Mapping[str, object], errors: list[str]) -> None:
    if (
        document.get("fixture_id") != "fixture-page-state-catalog-v1"
        or document.get("schema_version") != 1
        or document.get("synthetic") is not True
        or document.get("license") != "CC0-1.0"
        or document.get("target_contract_status") != "REFERENCE_PRODUCT_CONTRACT"
    ):
        errors.append("page catalog 必须声明稳定 fixture、schema、合成许可和参考状态。")
    if _strings(document.get("state_codes")) != EXPECTED_STATE_CODES:
        errors.append("page catalog 的七类状态顺序不正确。")
    if _strings(document.get("viewport_ids")) != [
        "desktop-workspace",
        "narrow-review",
    ]:
        errors.append("page catalog 必须精确声明桌面和窄屏 viewport。")


def _validate_surface_contracts(
    surfaces: Mapping[str, dict[str, object]],
    known_requirement_ids: set[str],
    state_patterns: Mapping[str, object],
    errors: list[str],
) -> tuple[set[str], set[str]]:
    fixture_refs: set[str] = set()
    requirement_refs: list[str] = []
    for key, surface in surfaces.items():
        if surface.get("canonical_entry") != EXPECTED_CANONICAL_ENTRIES.get(key):
            errors.append(f"{key} canonical entry 与最终 IA 不一致。")
        if surface.get("current_availability") != EXPECTED_AVAILABILITY.get(key):
            errors.append(f"{key} 当前可用性不得冒充已上线状态。")
        current_entries = _strings(surface.get("current_entries"))
        if key != "AI" and not current_entries:
            errors.append(f"{key} 必须登记当前入口或过渡入口。")
        if key == "AI" and current_entries:
            errors.append("AI 是全局 action，不得登记页面入口。")
        if not surface.get("label") or not surface.get("fact_owner"):
            errors.append(f"{key} 缺少中文标签或事实 owner。")
        requirements = _strings(surface.get("requirement_ids"))
        requirement_refs.extend(requirements)
        if (
            not requirements
            or len(requirements) != len(set(requirements))
            or any(item not in known_requirement_ids for item in requirements)
        ):
            errors.append(f"{key} 包含重复或未知需求 ID。")
        implementation_stages = _strings(surface.get("implementation_stages"))
        if not implementation_stages:
            errors.append(f"{key} 必须登记主要实现阶段。")
        elif any(
            re.fullmatch(r"OS-P\d{2}", stage) is None for stage in implementation_stages
        ):
            errors.append(f"{key} 的 implementation_stages 必须使用 OS-Pxx 一级主阶段。")
        data_contract = _strings(surface.get("data_contract"))
        if len(data_contract) < 5 or len(data_contract) != len(set(data_contract)):
            errors.append(f"{key} 必须冻结至少五个不重复的页面数据契约字段。")

        responsive = _mapping(surface.get("responsive"))
        desktop = _mapping(responsive.get("desktop"))
        narrow = _mapping(responsive.get("narrow"))
        if (
            desktop.get("pattern") != "desktop-workspace"
            or narrow.get("pattern") != "narrow-review"
        ):
            errors.append(f"{key} 必须同时映射桌面与窄屏模式。")
        desktop_order = _strings(desktop.get("content_order"))
        narrow_order = _strings(narrow.get("content_order"))
        if (
            len(desktop_order) < 4
            or len(narrow_order) < 4
            or set(desktop_order) != set(narrow_order)
            or len(desktop_order) != len(set(desktop_order))
            or len(narrow_order) != len(set(narrow_order))
        ):
            errors.append(f"{key} 桌面/窄屏必须保留相同内容并只调整顺序。")
        if (
            not desktop.get("primary_action_placement")
            or not narrow.get("primary_action_placement")
            or not narrow.get("high_risk_behavior")
        ):
            errors.append(f"{key} 缺少响应式动作或高风险行为说明。")

        states = _objects(surface.get("states"))
        codes = [str(item.get("code", "")) for item in states]
        if codes != EXPECTED_STATE_CODES:
            errors.append(f"{key} 必须按统一顺序覆盖七类正式状态。")
        for state in states:
            code = str(state.get("code", ""))
            title = str(state.get("title", ""))
            if not title or not any(
                "\u4e00" <= character <= "\u9fff" for character in title
            ):
                errors.append(f"{key}.{code} 必须使用自然中文状态标题。")
            pattern = _mapping(state_patterns.get(code))
            requires_action = pattern.get("requires_primary_action") is True
            action = state.get("primary_action")
            if requires_action and not isinstance(action, dict):
                errors.append(f"{key}.{code} 必须提供真实主动作。")
            if not requires_action and action is not None:
                errors.append(f"{key}.{code} 加载态不得提供可执行主动作。")
            if isinstance(action, dict):
                if not all(action.get(field) for field in ("label", "target", "kind")):
                    errors.append(f"{key}.{code} 主动作缺少 label、target 或 kind。")
                target = str(action.get("target", ""))
                if not (target.startswith("/") or target.startswith("ai://")):
                    errors.append(f"{key}.{code} 主动作 target 不是稳定应用入口。")
            fixture_ref = state.get("fixture_ref")
            if code == "LOADING":
                if fixture_ref is not None:
                    errors.append(f"{key}.LOADING 不应伪造业务 fixture。")
            elif fixture_ref not in EXPECTED_FIXTURE_REFS:
                errors.append(f"{key}.{code} 缺少代表性 fixture 证据。")
            else:
                fixture_refs.add(str(fixture_ref))
            if not state.get("expected"):
                errors.append(f"{key}.{code} 缺少用户可验证预期。")
    if len(requirement_refs) != len(set(requirement_refs)):
        errors.append("各核心表面的需求引用必须互不重复，避免多页面拥有同一事实。")
    return fixture_refs, set(requirement_refs)


def _validate_component_contract(
    document: Mapping[str, object], errors: list[str]
) -> Mapping[str, object]:
    if (
        document.get("fixture_id") != "fixture-page-state-catalog-v1"
        or document.get("design_system") != "shadcn/ui"
        or document.get("repository_component_root") != "apps/web/src/components/ui"
    ):
        errors.append("组件契约必须绑定仓库 shadcn/ui 根目录。")
    allowed = set(_strings(document.get("allowed_components")))
    if not {
        "Alert",
        "Button",
        "Card",
        "Dialog",
        "EmptyState",
        "LoadingState",
        "Skeleton",
        "StatusPill",
        "Table",
    }.issubset(allowed):
        errors.append("组件契约缺少既有核心 shadcn/ui 组合。")
    patterns = _mapping(document.get("state_patterns"))
    if list(patterns) != EXPECTED_STATE_CODES:
        errors.append("组件状态模式必须精确覆盖七类状态并保持顺序。")
    for code, value in patterns.items():
        pattern = _mapping(value)
        required = set(_strings(pattern.get("required_components")))
        if not required or not required.issubset(allowed):
            errors.append(f"{code} 使用了未允许或空的组件集合。")
        if pattern.get("announcement") not in {"off", "polite", "assertive"}:
            errors.append(f"{code} 缺少有效可访问 announcement。")
        if not isinstance(pattern.get("requires_primary_action"), bool):
            errors.append(f"{code} 必须声明是否需要主动作。")
        if not pattern.get("semantic_rule"):
            errors.append(f"{code} 缺少状态语义规则。")
    responsive = _mapping(document.get("responsive_patterns"))
    if set(responsive) != {"desktop-workspace", "narrow-review"}:
        errors.append("响应式模式必须精确覆盖桌面和窄屏。")
    desktop = _mapping(responsive.get("desktop-workspace"))
    narrow = _mapping(responsive.get("narrow-review"))
    if _mapping(desktop.get("viewport")) != {"width": 1440, "height": 900}:
        errors.append("桌面验收 viewport 必须是 1440×900。")
    if _mapping(narrow.get("viewport")) != {"width": 390, "height": 844}:
        errors.append("窄屏验收 viewport 必须是 390×844。")
    if (
        desktop.get("interaction_scope") != "full_workflow"
        or narrow.get("interaction_scope") != "review_remind_low_risk_confirm"
        or narrow.get("table_behavior") != "summary_list_with_detail_link"
    ):
        errors.append("桌面/窄屏职责与表格降级契约不正确。")
    accessibility = _mapping(document.get("accessibility"))
    if (
        accessibility.get("minimum_touch_target_css_px") != 44
        or accessibility.get("keyboard_reachable") is not True
        or accessibility.get("visible_focus") is not True
        or accessibility.get("status_not_color_only") is not True
        or accessibility.get("dialog_focus_return") is not True
    ):
        errors.append("可访问性契约缺少触控、键盘、焦点或非颜色状态要求。")
    if (
        set(_strings(document.get("prohibited_patterns")))
        != EXPECTED_PROHIBITED_PATTERNS
    ):
        errors.append("禁止模式必须冻结窄屏证据、自动批准/订单和前端权威计算边界。")
    return patterns


def _validate_journeys(
    document: Mapping[str, object], surfaces: set[str], errors: list[str]
) -> tuple[set[str], int, int]:
    if document.get("fixture_id") != "fixture-page-state-catalog-v1":
        errors.append("journeys 必须声明 fixture-page-state-catalog-v1。")
    journeys = _objects(document.get("journeys"))
    ids = [str(item.get("id", "")) for item in journeys]
    if len(journeys) != 5 or len(ids) != len(set(ids)) or not all(ids):
        errors.append("必须精确提供五条唯一代表性旅程。")
    fixture_refs: set[str] = set()
    desktop_count = 0
    narrow_count = 0
    for journey in journeys:
        journey_id = str(journey.get("id", ""))
        refs = set(_strings(journey.get("fixture_refs")))
        fixture_refs.update(refs)
        if not refs or not refs.issubset(EXPECTED_FIXTURE_REFS):
            errors.append(f"{journey_id} 包含未知 fixture 引用。")
        desktop_steps = _objects(journey.get("desktop_steps"))
        narrow_steps = _objects(journey.get("narrow_steps"))
        desktop_count += len(desktop_steps)
        narrow_count += len(narrow_steps)
        if not desktop_steps or not narrow_steps:
            errors.append(f"{journey_id} 必须同时覆盖桌面与窄屏步骤。")
        for step in [*desktop_steps, *narrow_steps]:
            if (
                step.get("surface") not in surfaces
                or step.get("state") not in EXPECTED_STATE_CODES
                or not step.get("action")
            ):
                errors.append(f"{journey_id} 含未知表面、状态或空动作。")
        if not journey.get("completion"):
            errors.append(f"{journey_id} 缺少完成条件。")
    return fixture_refs, desktop_count, narrow_count


def _validate_expected(
    document: Mapping[str, object],
    *,
    surfaces: Mapping[str, dict[str, object]],
    requirement_refs: set[str],
    journey_document: Mapping[str, object],
    desktop_steps: int,
    narrow_steps: int,
    fixture_refs: set[str],
    component_document: Mapping[str, object],
    errors: list[str],
) -> None:
    if document.get("fixture_id") != "fixture-page-state-catalog-v1":
        errors.append("expected contract 必须声明 fixture-page-state-catalog-v1。")
    availability = Counter(
        str(item.get("current_availability")) for item in surfaces.values()
    )
    actual_counts = {
        "surfaces": len(surfaces),
        "states": sum(len(_objects(item.get("states"))) for item in surfaces.values()),
        "states_per_surface": 7,
        "viewports": len(_mapping(component_document.get("responsive_patterns"))),
        "requirement_refs": len(requirement_refs),
        "journeys": len(_objects(journey_document.get("journeys"))),
        "desktop_journey_steps": desktop_steps,
        "narrow_journey_steps": narrow_steps,
        "existing_surfaces": availability["EXISTING"],
        "planned_surfaces": availability["PLANNED"],
        "global_actions": availability["GLOBAL_ACTION"],
    }
    if dict(_mapping(document.get("expected_counts"))) != actual_counts:
        errors.append("expected_counts 与实际页面状态图谱不一致。")
    if _strings(document.get("surface_keys")) != EXPECTED_SURFACE_KEYS:
        errors.append("expected surface keys 与最终 IA 不一致。")
    if _strings(document.get("required_state_codes")) != EXPECTED_STATE_CODES:
        errors.append("expected state codes 不一致。")
    if _mapping(document.get("required_viewports")) != {
        "desktop-workspace": {"width": 1440, "height": 900},
        "narrow-review": {"width": 390, "height": 844},
    }:
        errors.append("expected viewports 不一致。")
    if set(_strings(document.get("required_fixture_refs"))) != EXPECTED_FIXTURE_REFS:
        errors.append("expected fixture refs 必须精确覆盖五类代表性 fixture。")
    if fixture_refs != EXPECTED_FIXTURE_REFS:
        errors.append("页面状态与旅程必须实际使用全部代表性 fixture。")
    if _mapping(document.get("responsive_invariants")) != {
        "same_facts_across_viewports": True,
        "same_state_across_viewports": True,
        "narrow_may_reorder_content": True,
        "narrow_may_hide_required_evidence": False,
        "narrow_may_auto_confirm_high_risk_action": False,
        "desktop_supports_full_workflow": True,
    }:
        errors.append("响应式不变量不得隐藏证据或放宽高风险确认。")
    if _mapping(document.get("product_boundaries")) != {
        "front_end_calculates_authoritative_financial_values": False,
        "task_status_overrides_business_status": False,
        "ai_candidate_is_business_fact": False,
        "decision_creates_broker_order": False,
        "unconfirmed_external_fact_updates_portfolio": False,
    }:
        errors.append("页面状态必须保持事实 owner、AI、Decision 和外部事实边界。")


def _known_requirement_ids(repo_root: Path, errors: list[str]) -> set[str]:
    requirement_path = repo_root / "docs/project/wealth-os-requirement-traceability.md"
    try:
        text = requirement_path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"无法读取需求追踪矩阵：{exc}。")
        return set()
    return set(REQUIREMENT_ID_PATTERN.findall(text))


def validate(fixture_root: Path) -> list[str]:
    """返回页面状态清单契约错误；空列表表示通过。"""

    errors: list[str] = []
    manifest = _load_json(fixture_root / "fixture-manifest.json", errors)
    if (
        manifest.get("fixture_id") != "fixture-page-state-catalog-v1"
        or manifest.get("synthetic") is not True
        or manifest.get("contains_personal_data") is not False
        or manifest.get("contains_real_investment_data") is not False
        or manifest.get("license") != "CC0-1.0"
        or manifest.get("target_contract_status") != "REFERENCE_PRODUCT_CONTRACT"
    ):
        errors.append("manifest 必须声明稳定 fixture、合成、脱敏、许可和参考契约。")
    _validate_files(fixture_root, manifest, errors)

    catalog = _load_json(fixture_root / "page-state-catalog.json", errors)
    components = _load_json(fixture_root / "component-contract.json", errors)
    journeys = _load_json(fixture_root / "journeys.json", errors)
    expected = _load_json(fixture_root / "expected-contract.json", errors)
    documents = [manifest, catalog, components, journeys, expected]
    forbidden = [
        item for document in documents for item in _find_forbidden_keys(document)
    ]
    if forbidden:
        errors.append(f"页面状态清单包含禁止字段：{'、'.join(sorted(forbidden))}。")

    _validate_catalog_header(catalog, errors)
    state_patterns = _validate_component_contract(components, errors)
    surfaces = _index_surfaces(catalog, errors)
    repo_root = Path(__file__).resolve().parents[1]
    known_requirements = _known_requirement_ids(repo_root, errors)
    state_fixture_refs, requirement_refs = _validate_surface_contracts(
        surfaces, known_requirements, state_patterns, errors
    )
    journey_fixture_refs, desktop_steps, narrow_steps = _validate_journeys(
        journeys, set(surfaces), errors
    )
    _validate_expected(
        expected,
        surfaces=surfaces,
        requirement_refs=requirement_refs,
        journey_document=journeys,
        desktop_steps=desktop_steps,
        narrow_steps=narrow_steps,
        fixture_refs=state_fixture_refs | journey_fixture_refs,
        component_document=components,
        errors=errors,
    )

    readme = (fixture_root / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "十一个一级入口与全局 AI 抽屉",
        "桌面 `1440×900` 与窄屏 `390×844`",
        "现在先看什么、下一步做什么、从哪里恢复",
        "窄屏不得通过隐藏关键证据来缩短流程",
        "本制品不新增生产页面",
        "Task 完成不等于业务批准",
        "CC0-1.0",
    ):
        if phrase not in readme:
            errors.append(f"README 缺少关键页面状态语义：{phrase}。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=(
            Path(__file__).resolve().parents[1]
            / "apps/web/src/test/fixtures/wealth-os/page-state-catalog"
        ),
    )
    args = parser.parse_args()
    errors = validate(args.fixture_root.resolve())
    if errors:
        print("WealthOS 核心页面状态清单校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS 核心页面状态清单校验通过：12 个表面、84 个状态及桌面/窄屏契约完整。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
