from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.portfolio import Portfolio


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class BrokerConnection(Base):
    __tablename__ = "broker_connections"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "broker_type",
            "environment",
            name="uq_broker_connections_user_type_env",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    capabilities: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="broker_connections")
    credentials: Mapped[list[BrokerCredential]] = relationship(
        back_populates="connection",
        cascade="all, delete-orphan",
    )


class BrokerCredential(Base):
    __tablename__ = "broker_credentials"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "key_name",
            name="uq_broker_credentials_connection_key",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    connection_id: Mapped[str] = mapped_column(
        ForeignKey("broker_connections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    key_name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    encrypted_secret_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    secret_hint: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    connection: Mapped[BrokerConnection] = relationship(back_populates="credentials")


class BrokerSafetySwitch(Base):
    __tablename__ = "broker_safety_switches"
    __table_args__ = (
        UniqueConstraint(
            "scope_type",
            "scope_id",
            "broker_type",
            "environment",
            "switch_code",
            name="uq_broker_safety_switch_scope",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str | None] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
    )
    scope_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    scope_id: Mapped[str] = mapped_column(String(120), default="global", nullable=False)
    broker_type: Mapped[str] = mapped_column(String(40), default="*", nullable=False)
    environment: Mapped[str] = mapped_column(String(40), default="*", nullable=False)
    switch_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio | None] = relationship(back_populates="broker_safety_switches")
