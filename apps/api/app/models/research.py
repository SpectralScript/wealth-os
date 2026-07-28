from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


class ResearchRun(Base):
    __tablename__ = "research_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_run_id: Mapped[str] = mapped_column(
        ForeignKey("job_runs.id", ondelete="RESTRICT"),
        unique=True,
        index=True,
        nullable=False,
    )
    owner_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    run_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="pending",
    )
    review_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    quality_status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="unknown",
    )
    quality_findings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    quality_policy_version: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="personal-medium-low-frequency-v1",
    )
    quality_policy_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    engine: Mapped[str] = mapped_column(String(80), nullable=False)
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    universe: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    data_items: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_snapshot_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_snapshots.id", ondelete="RESTRICT"),
        index=True,
    )
    dataset_release_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_releases.id", ondelete="RESTRICT"),
    )
    dataset_read_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="legacy_hot_projection",
    )
    dataset_query_summary: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    environment_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )
    artifacts: Mapped[list[RunArtifact]] = relationship(
        back_populates="research_run",
        cascade="all, delete-orphan",
        order_by="RunArtifact.kind",
        lazy="selectin",
    )
    factor_model_releases: Mapped[list[FactorModelRelease]] = relationship(
        back_populates="research_run",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class RunArtifact(Base):
    __tablename__ = "run_artifacts"
    __table_args__ = (
        UniqueConstraint(
            "research_run_id",
            "kind",
            name="uq_run_artifacts_run_kind",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    research_run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False)
    bucket: Mapped[str] = mapped_column(String(160), nullable=False)
    object_key: Mapped[str] = mapped_column(String(600), unique=True, nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    content_encoding: Mapped[str | None] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int | None] = mapped_column(Integer)
    artifact_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON,
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )

    research_run: Mapped[ResearchRun] = relationship(back_populates="artifacts")
    factor_model_releases: Mapped[list[FactorModelRelease]] = relationship(
        back_populates="artifact",
        lazy="selectin",
    )


class FactorModelRelease(Base):
    __tablename__ = "factor_model_releases"
    __table_args__ = (
        UniqueConstraint(
            "research_run_id",
            "as_of",
            name="uq_factor_model_releases_run_as_of",
        ),
        UniqueConstraint(
            "owner_user_id",
            "source_hash",
            name="uq_factor_model_releases_owner_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    owner_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    research_run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    artifact_id: Mapped[str] = mapped_column(
        ForeignKey("run_artifacts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    model_code: Mapped[str] = mapped_column(
        String(80),
        unique=True,
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="published",
    )
    as_of: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    known_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    normalization: Mapped[str] = mapped_column(String(40), nullable=False)
    factor_definitions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    history_start: Mapped[date] = mapped_column(Date, nullable=False)
    exposure_date_count: Mapped[int] = mapped_column(Integer, nullable=False)
    universe_size: Mapped[int] = mapped_column(Integer, nullable=False)
    factor_risk_status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="insufficient",
    )
    factor_return_model_version: Mapped[str | None] = mapped_column(String(80))
    factor_covariance_model_version: Mapped[str | None] = mapped_column(String(80))
    factor_return_observation_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    factor_returns: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    annualized_expected_returns: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    annualized_factor_volatility: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    factor_covariance: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    factor_correlation: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    regression_weight_scheme: Mapped[str | None] = mapped_column(String(120))
    categorical_control_statuses: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    categorical_control_schemes: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    industry_control_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="insufficient",
    )
    industry_classification_scheme: Mapped[str | None] = mapped_column(String(80))
    specific_risk_model_version: Mapped[str | None] = mapped_column(String(80))
    specific_risk_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="insufficient",
    )
    annualized_specific_volatility: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    specific_risk_observation_counts: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    factor_risk_findings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    source_hash: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )

    research_run: Mapped[ResearchRun] = relationship(back_populates="factor_model_releases")
    artifact: Mapped[RunArtifact] = relationship(back_populates="factor_model_releases")
