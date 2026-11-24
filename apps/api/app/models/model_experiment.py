"""宿主的固定模型实验申请。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ModelExperiment(Base):
    __tablename__ = "model_experiments"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "snapshot_hash", name="uq_model_experiment_owner_hash"),
        Index("ix_model_experiment_owner_id", "owner_user_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    configuration_id: Mapped[str] = mapped_column(ForeignKey("input_configurations.id"))
    name: Mapped[str] = mapped_column(String(100))
    snapshot_hash: Mapped[str] = mapped_column(String(71))
    snapshot_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
