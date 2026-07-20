from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts import ObjectStorage, build_object_storage
from app.core.config import Settings
from app.models import ResearchRun, RunArtifact
from app.services.auth import write_audit
from app.services.run_artifacts import encode_artifact

MAX_EXTERNAL_FACTOR_RECORDS = 2_000_000


class ExternalFactorArtifactError(ValueError):
    """外部因子结果不能安全附加到待复核研究运行。"""


def attach_external_factor_artifact(
    db: Session,
    *,
    research_run: ResearchRun,
    owner_user_id: str,
    payload: dict[str, Any],
    settings: Settings,
    storage: ObjectStorage | None = None,
) -> RunArtifact:
    if research_run.owner_user_id != owner_user_id:
        raise ExternalFactorArtifactError("未找到该研究运行。")
    if research_run.status != "completed":
        raise ExternalFactorArtifactError("只有已完成的研究运行可以附加外部因子制品。")
    if research_run.review_status != "pending":
        raise ExternalFactorArtifactError("外部因子制品必须在研究批准前导入。")
    if (
        payload.get("schema_version") != 1
        or payload.get("contract") != "wealthquant.factor-exposures.v1"
        or payload.get("normalization") != "zscore"
    ):
        raise ExternalFactorArtifactError("外部因子制品契约或标准化口径无效。")
    converter = payload.get("converter")
    if not isinstance(converter, dict) or not converter.get("version"):
        raise ExternalFactorArtifactError("外部因子制品缺少受审转换器版本。")
    records = payload.get("records")
    if not isinstance(records, list) or not records:
        raise ExternalFactorArtifactError("外部因子制品没有载荷记录。")
    if len(records) > MAX_EXTERNAL_FACTOR_RECORDS:
        raise ExternalFactorArtifactError(
            f"单个外部因子制品最多包含 {MAX_EXTERNAL_FACTOR_RECORDS} 条记录。"
        )
    encoded = encode_artifact(payload)
    encoded_sha256 = hashlib.sha256(encoded).hexdigest()
    existing = db.scalar(
        select(RunArtifact).where(
            RunArtifact.research_run_id == research_run.id,
            RunArtifact.kind == "factor_exposures",
        )
    )
    if existing is not None:
        if existing.sha256 == encoded_sha256:
            return existing
        raise ExternalFactorArtifactError(
            "研究运行已有不同因子制品；请创建新的研究运行，不能覆盖复核证据。"
        )
    object_storage = storage or build_object_storage(settings)
    object_key = (
        f"research/{research_run.owner_user_id}/{research_run.job_run_id}/factor_exposures.json.gz"
    )
    stored = object_storage.put_bytes(
        object_key=object_key,
        content=encoded,
        media_type="application/json",
        content_encoding="gzip",
    )
    factor_codes = sorted(
        {
            str(values["factor_code"])
            for item in records
            if isinstance(item, dict)
            and isinstance((values := item.get("values")), dict)
            and values.get("factor_code")
        }
    )
    as_of_dates = sorted(
        {
            str(item["trade_date"])
            for item in records
            if isinstance(item, dict) and item.get("trade_date")
        }
    )
    artifact = RunArtifact(
        research_run=research_run,
        kind="factor_exposures",
        storage_backend=stored.backend,
        bucket=stored.bucket,
        object_key=stored.object_key,
        media_type="application/json",
        content_encoding="gzip",
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        row_count=len(records),
        artifact_metadata={
            "contract": "wealthquant.factor-exposures.v1",
            "normalization": "zscore",
            "factor_codes": factor_codes,
            "first_as_of": as_of_dates[0] if as_of_dates else None,
            "last_as_of": as_of_dates[-1] if as_of_dates else None,
            "external_converter": converter,
        },
    )
    db.add(artifact)
    findings = [
        finding
        for finding in research_run.quality_findings
        if not (
            isinstance(finding, dict)
            and finding.get("code") == "external_factor_artifact_requires_review"
        )
    ]
    findings.append(
        {
            "code": "external_factor_artifact_requires_review",
            "severity": "warning",
            "message": (
                "研究运行附加了外部 Qlib/表格化因子制品；批准前需人工核对"
                "列映射、公式、永久身份、收益标签和转换参数。"
            ),
            "artifact_sha256": stored.sha256,
            "converter": converter,
        }
    )
    research_run.quality_findings = findings
    if research_run.quality_status == "ready":
        research_run.quality_status = "review"
    db.flush()
    write_audit(
        db,
        action="research.external_factor_artifact_import",
        entity_type="run_artifact",
        entity_id=artifact.id,
        user_id=owner_user_id,
        message="外部因子结果已转换并附加到待复核研究运行。",
        details={
            "research_run_id": research_run.id,
            "artifact_sha256": stored.sha256,
            "row_count": len(records),
            "factor_codes": factor_codes,
            "converter": converter,
        },
    )
    db.flush()
    return artifact
