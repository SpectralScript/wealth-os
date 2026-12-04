"""将库侧评估制品的紧凑证据登记到当前有权研究的账号。"""

import re
from datetime import UTC, date, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.source_control_contracts import CatalogPrincipal
from app.models.factor_lifecycle import FactorStudyEvidence

_HASH = re.compile(r"sha256:[0-9a-f]{64}")


def register_factor_study(
    db: Session,
    principal: CatalogPrincipal,
    result: dict[str, Any],
    *,
    workspace_key: str,
    allowed_versions: tuple[str, ...],
    definition_id: str,
    factor_id: str,
    definition_hash: str,
) -> dict[str, Any]:
    evaluation = result.get("evaluation")
    if not evaluation:
        return result
    private = evaluation.pop("lifecycle_evidence", None)
    artifact_id = evaluation.get("evaluation_id")
    if not private or not isinstance(artifact_id, str) or not _HASH.fullmatch(artifact_id):
        return result
    versions = private["standard_versions"]
    if (
        private["definition_hash"] != definition_hash
        or not versions
        or set(versions.values()) - set(allowed_versions)
    ):
        return result
    source = result["scope"]
    scope = {
        **{
            key: _date_value(source.get(key))
            for key in (
                "object_type",
                "start",
                "end",
                "horizon",
                "direction",
                "bucket_count",
                "group_kind",
                "group_known_at",
                "holdout_start",
                "market_environment",
                "statement_use",
            )
        },
        "factor_id": factor_id,
        "definition_id": definition_id,
        "definition_version": private["definition_version"],
        "definition_hash": private["definition_hash"],
        "symbols": sorted(source["symbols"]),
        "group_codes": sorted(source["group_codes"]),
        "standard_versions": dict(versions),
        "benchmark": private["benchmark"],
        "sample_dates": list(private["sample_dates"]),
        "sample_start": _date_value(evaluation.get("sample_start")),
        "sample_end": _date_value(evaluation.get("sample_end")),
    }
    coverage = evaluation.get("coverage") or {}
    payload = {
        "scope": scope,
        "metrics": {
            "rank_ic": evaluation.get("rank_ic"),
            "paired_count": evaluation["paired_count"],
            "ic_section_count": evaluation.get("ic_section_count", 0),
            "coverage_rate": coverage.get("coverage_rate"),
            "timing_status": coverage.get("timing_status"),
            "median": private["median"],
            "iqr": private["iqr"],
            "sample_count": private["sample_count"],
        },
        "cutoff": _date_value(evaluation.get("cutoff")),
    }
    key = str(uuid5(NAMESPACE_URL, f"wealth-os:factor-study:{principal.subject}:{artifact_id}"))
    if db.get(FactorStudyEvidence, key) is None:
        try:
            with db.begin_nested():
                db.add(
                    FactorStudyEvidence(
                        id=key,
                        owner_subject=principal.subject,
                        definition_id=definition_id,
                        evaluation_id=artifact_id,
                        workspace_key=workspace_key,
                        payload=payload,
                        created_at=datetime.now(UTC),
                    )
                )
        except IntegrityError:
            if db.get(FactorStudyEvidence, key) is None:
                raise
    result["lifecycle_study_id"] = key
    return result


def _date_value(value: object) -> object:
    return value.isoformat() if isinstance(value, (date, datetime)) else value
