"""按策略版本保存人工实证复核的历史。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyEvidenceReview(Base):
    __tablename__ = "strategy_evidence_reviews"
    __table_args__ = (
        CheckConstraint("revision > 0", name="ck_strategy_evidence_revision_positive"),
    )

    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    artifact_id: Mapped[str] = mapped_column(String(71))
    project_title: Mapped[str] = mapped_column(String(160))
    assessment: Mapped[dict[str, Any]] = mapped_column(JSON)
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
