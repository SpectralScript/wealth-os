"""生成 M6.5 旧实现与数据退役只读评估报告。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, cast

from jsonschema import ValidationError, validate  # type: ignore[import-untyped]

from app.application.quant_retirement import (
    QuantRetirementEvidence,
    QuantRetirementTarget,
    RetirementDisposition,
    RetirementTargetKind,
    assess_quant_retirement,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MANIFEST = (
    REPOSITORY_ROOT / "docs/project/wealth-quant-m6-5-retirement-manifest.json"
)
DEFAULT_SCHEMA = (
    REPOSITORY_ROOT
    / "docs/project/schemas/wealth-quant-retirement-manifest-v1.schema.json"
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan",))
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--json", action="store_true", help="输出完整 JSON 报告。")
    return parser


def build_retirement_plan(
    manifest_path: Path = DEFAULT_MANIFEST,
    schema_path: Path = DEFAULT_SCHEMA,
) -> dict[str, object]:
    manifest = _load_object(manifest_path)
    schema = _load_object(schema_path)
    validate(instance=manifest, schema=schema)

    assessments: list[dict[str, object]] = []
    for raw_target in cast(list[dict[str, Any]], manifest["targets"]):
        target = _target(raw_target)
        evidence = _evidence(raw_target["evidence"], target=target)
        assessment = assess_quant_retirement(target, evidence)
        assessments.append(
            {
                "target_id": assessment.target_id,
                "status": assessment.status,
                "cleanup_allowed": assessment.cleanup_allowed,
                "blockers": list(assessment.blockers),
                "assessment_hash": assessment.assessment_hash,
            }
        )

    blocked = sum(item["status"] == "blocked" for item in assessments)
    ready = sum(item["status"] == "ready" for item in assessments)
    retired = sum(item["status"] == "already_retired" for item in assessments)
    retained = sum(item["status"] == "retained" for item in assessments)
    if blocked:
        phase_status = "BLOCKED_PREREQUISITES"
    elif ready:
        phase_status = "READY_FOR_AUTHORIZED_CLEANUP"
    else:
        phase_status = "COMPLETE"
    return {
        "schema_version": "wealth-os.quant-retirement-plan/v1",
        "source_manifest": manifest_path.relative_to(REPOSITORY_ROOT).as_posix(),
        "phase_status": phase_status,
        "destructive_operations_available": False,
        "summary": {
            "target_count": len(assessments),
            "already_retired": retired,
            "retained": retained,
            "blocked": blocked,
            "ready": ready,
        },
        "assessments": assessments,
    }


def _load_object(path: Path) -> dict[str, Any]:
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} 顶层必须是对象。")
    return cast(dict[str, Any], value)


def _target(raw: dict[str, Any]) -> QuantRetirementTarget:
    return QuantRetirementTarget(
        target_id=str(raw["target_id"]),
        kind=cast(RetirementTargetKind, raw["kind"]),
        disposition=cast(RetirementDisposition, raw["disposition"]),
        locations=tuple(cast(list[str], raw["locations"])),
        capabilities=tuple(cast(list[str], raw["capabilities"])),
        requires_production_inventory=bool(raw["requires_production_inventory"]),
        requires_backup=bool(raw["requires_backup"]),
        requires_retention_approval=bool(raw["requires_retention_approval"]),
        preserve_migration_history=bool(raw["preserve_migration_history"]),
    )


def _evidence(raw_value: object, *, target: QuantRetirementTarget) -> QuantRetirementEvidence:
    raw = cast(dict[str, Any], raw_value)
    existing_locations = tuple(cast(list[str], raw["existing_locations"]))
    if target.kind in {"code", "migration_history"} or target.target_id == "WQM-CLEAN-LOCAL-001":
        existing_locations = tuple(
            location for location in target.locations if (REPOSITORY_ROOT / location).exists()
        )
    return QuantRetirementEvidence(
        m6_1_status=str(raw["m6_1_status"]),
        production_report_hash=cast(str | None, raw["production_report_hash"]),
        greenfield_decision_hash=cast(str | None, raw["greenfield_decision_hash"]),
        capability_modes=cast(dict[str, str], raw["capability_modes"]),
        shadow_assessment_hashes=cast(dict[str, str], raw["shadow_assessment_hashes"]),
        soak_completed=bool(raw["soak_completed"]),
        rollback_verified=bool(raw["rollback_verified"]),
        backup_verified=bool(raw["backup_verified"]),
        retention_approved=bool(raw["retention_approved"]),
        deletion_authorized=bool(raw["deletion_authorized"]),
        writers_stopped=bool(raw["writers_stopped"]),
        live_reader_count=int(raw["live_reader_count"]),
        live_writer_count=int(raw["live_writer_count"]),
        existing_locations=existing_locations,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = build_retirement_plan(args.manifest, args.schema)
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as exc:
        print(f"M6.5 退役评估失败：{exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        summary = cast(dict[str, int], report["summary"])
        print(
            "M6.5 退役评估："
            f"status={report['phase_status']} targets={summary['target_count']} "
            f"retired={summary['already_retired']} retained={summary['retained']} "
            f"blocked={summary['blocked']} ready={summary['ready']}"
        )
    return 0 if report["phase_status"] != "BLOCKED_PREREQUISITES" else 3


if __name__ == "__main__":
    raise SystemExit(main())
