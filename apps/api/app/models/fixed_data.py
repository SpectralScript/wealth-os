"""平台只保存精确 DataVersion 的授权引用，技术事实由 WealthQuant 持有。"""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import now_china
from app.db.base import Base


class FixedDataAccessReference(Base):
    __tablename__ = "fixed_data_access_references"
    __table_args__ = (
        UniqueConstraint(
            "owner_subject", "item_code", "version_id", "workspace_key", name="uq_fixed_data_access"
        ),
        Index("ix_fixed_data_item_id", "item_code", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    item_code: Mapped[str] = mapped_column(String(100), nullable=False)
    version_id: Mapped[str] = mapped_column(String(71), nullable=False)
    workspace_key: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", server_default=""
    )
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    preparation_run_id: Mapped[str | None] = mapped_column(String(36))
    input_versions_json: Mapped[str | None] = mapped_column(Text)
    owner_subject: Mapped[str] = mapped_column(String(100), nullable=False)
    shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_china)
