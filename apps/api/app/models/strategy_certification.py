"""一份固定策略制品的预注册方案与不可覆盖的验证回执。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyCertification(Base):
    __tablename__ = "strategy_certifications"

    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id"), primary_key=True
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    registration: Mapped[dict[str, Any]] = mapped_column(JSON)
    windows: Mapped[dict[str, Any]] = mapped_column(JSON)
    prior_holdout_access: Mapped[bool]
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finding_hash: Mapped[str | None] = mapped_column(String(71))
    finding: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    packet: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
