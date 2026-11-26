"""宿主拥有的不可变输入配置；不保存量化 Dataset 或分区正文。"""

from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import now_china
from app.db.base import Base


class InputConfiguration(Base):
    __tablename__ = "input_configurations"
    __table_args__ = (
        UniqueConstraint("owner_subject", "configuration_hash", name="uq_input_config_owner_hash"),
        Index("ix_input_config_owner_id", "owner_subject", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_subject: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    configuration_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_china)


class InputDatasetBinding(Base):
    """已完成作业的宿主引用；技术 Dataset 和正文仍由 WealthQuant 保存。"""

    __tablename__ = "input_dataset_bindings"

    configuration_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(71), nullable=False)
    workspace_key: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_china)
