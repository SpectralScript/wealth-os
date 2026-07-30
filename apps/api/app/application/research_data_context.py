from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.infrastructure.data.models import DataAssetModel, QualityIssueModel
from app.schemas.research_data_context import ResearchDataContextRead

RESEARCH_CONTEXT_ASSET_KEYS = ("cn_macro_indicators", "cn_a_money_flow")


def build_research_data_context(
    db: Session,
    *,
    symbol: str | None = None,
    as_of: datetime | None = None,
) -> ResearchDataContextRead:
    """返回严格基于目标数据平台目录的研究上下文可用性。

    两类研究上下文尚未作为正式 DataAsset 迁入时，接口明确返回不可用，不再从
    旧通用 JSON 记录表读取或静默降级。
    """

    cutoff = ensure_china_timezone(as_of or now_china())
    normalized_symbol = normalized_optional_text(symbol)
    asset_ids = tuple(
        db.scalars(
            select(DataAssetModel.id).where(
                DataAssetModel.asset_key.in_(RESEARCH_CONTEXT_ASSET_KEYS),
                DataAssetModel.status == "active",
            )
        )
    )
    open_quality_issue_count = (
        int(
            db.scalar(
                select(func.count())
                .select_from(QualityIssueModel)
                .where(
                    QualityIssueModel.data_asset_id.in_(asset_ids),
                    QualityIssueModel.status == "open",
                )
            )
            or 0
        )
        if asset_ids
        else 0
    )
    findings = [
        "宏观指标与资金流尚未注册为目标数据平台的正式 DataAsset；"
        "为避免读取旧通用记录，本接口不会返回兼容数据。"
    ]
    if open_quality_issue_count:
        findings.append(
            f"研究上下文资产存在 {open_quality_issue_count} 个开放质量问题，"
            "研究判断前应在数据质量工作区核对。"
        )
    return ResearchDataContextRead(
        as_of=cutoff,
        symbol=normalized_symbol,
        macro_records=[],
        money_flow_records=[],
        open_quality_issue_count=open_quality_issue_count,
        findings=findings,
    )


def normalized_optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None
