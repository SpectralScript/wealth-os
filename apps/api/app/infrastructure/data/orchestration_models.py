"""自动化政策与编排运行事实的隔离 SQLAlchemy 模型。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy.orm.state import InstanceState

from app.domain.data import (
    AutomationPolicyKey,
    ContentHash,
    PartitionKey,
    TaskKey,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase


class AutomationPolicyRevisionMutationError(ValueError):
    """试图改写已启用的自动化政策 revision。"""


class ImmutableAutomationFiringError(ValueError):
    """试图改写自动化 firing 决策事实。"""


class DataRunMutationError(ValueError):
    """试图改写 Run 冻结上下文或绕过运行状态机。"""


class DataRunSourceBindingMutationError(ValueError):
    """试图改写 Run 创建时冻结的来源配置版本。"""


class DataOutboxEventMutationError(ValueError):
    """试图改写 outbox 事件身份或绕过投递状态机。"""


class RunPartitionMutationError(ValueError):
    """试图改写分区选择、倒退 checkpoint 或重开终态。"""


class DataTaskRunMutationError(ValueError):
    """试图创建第二个任务终态或绕过 TaskRun 状态机。"""


class DataExecutionAttemptMutationError(ValueError):
    """试图改写 ExecutionAttempt 历史或绕过 lease 状态机。"""


def _new_id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _freeze_json(value: object, *, field_name: str) -> None:
    freeze_non_secret_json({"value": value}, field=field_name)


class AutomationPolicyModel(DataPlatformBase):
    __tablename__ = "data_automation_policies"
    __table_args__ = (
        UniqueConstraint("policy_key", "revision"),
        UniqueConstraint(
            "id",
            "revision",
            "data_asset_id",
            "data_contract_id",
            "source_selection_policy_id",
            "quality_policy_version_id",
        ),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_data_automation_policies_contract_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.id",
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_data_automation_policies_source_policy_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.id",
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_data_automation_policies_quality_policy_contract",
            ondelete="RESTRICT",
        ),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint(
            "status IN ('draft', 'enabled', 'paused', 'disabled')",
            name="status",
        ),
        CheckConstraint(
            "trigger_type IN ('once', 'cron', 'interval', 'market_calendar', 'asset_release')",
            name="trigger_type",
        ),
        CheckConstraint(
            "selection_mode IN ('incremental', 'range', 'partitions', 'replay')",
            name="selection_mode",
        ),
        CheckConstraint(
            "run_target IN ('end_to_end', 'extract_only', 'materialize_only', "
            "'check_only', 'publish_existing')",
            name="run_target",
        ),
        CheckConstraint(
            "(run_target IN ('end_to_end', 'publish_existing') "
            "AND release_channel IN ('research', 'production')) "
            "OR (run_target NOT IN ('end_to_end', 'publish_existing') "
            "AND release_channel IS NULL)",
            name="release_channel_target",
        ),
        CheckConstraint("priority BETWEEN -100 AND 100", name="priority_range"),
        CheckConstraint(
            "overlap_policy IN ('skip', 'queue', 'coalesce', 'cancel_previous')",
            name="overlap_policy",
        ),
        CheckConstraint(
            "max_concurrent_runs BETWEEN 1 AND 32",
            name="max_concurrent_runs_range",
        ),
        CheckConstraint(
            "overlap_policy <> 'skip' OR max_concurrent_runs = 1",
            name="skip_single_concurrency",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        CheckConstraint("updated_at >= created_at", name="updated_time_order"),
        CheckConstraint(
            "(status = 'enabled' AND trigger_type = 'asset_release' "
            "AND next_fire_at IS NULL) "
            "OR (status = 'enabled' AND trigger_type <> 'asset_release' "
            "AND next_fire_at IS NOT NULL) "
            "OR (status <> 'enabled' AND next_fire_at IS NULL)",
            name="next_fire_state",
        ),
        CheckConstraint(
            "next_fire_at IS NULL OR last_fire_at IS NULL OR next_fire_at > last_fire_at",
            name="fire_time_order",
        ),
        Index(
            "uq_data_automation_policies_operational_key",
            "policy_key",
            unique=True,
            postgresql_where=text("status IN ('enabled', 'paused')"),
            sqlite_where=text("status IN ('enabled', 'paused')"),
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=_new_id,
    )
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_key: Mapped[str] = mapped_column(String(128), nullable=False)
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_selection_policy_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )
    quality_policy_version_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
        index=True,
    )
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False)
    trigger_config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    selection_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    run_target: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_template: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    release_channel: Mapped[str | None] = mapped_column(String(24))
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    overlap_policy: Mapped[str] = mapped_column(String(24), nullable=False)
    catchup_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    max_concurrent_runs: Mapped[int] = mapped_column(Integer, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )
    next_fire_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    last_fire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    @validates("policy_key")
    def _validate_policy_key(self, _key: str, value: str) -> str:
        AutomationPolicyKey(value)
        return value

    @validates("definition_hash")
    def _validate_definition_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("trigger_config", "scope_template", "catchup_policy")
    def _validate_policy_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"automation_policy.{key}")
        return value


class AutomationFiringModel(DataPlatformBase):
    """自动化触发、重叠与 catch-up 决策的不可变审计事实。"""

    __tablename__ = "automation_firings"
    __table_args__ = (
        UniqueConstraint(
            "automation_policy_id",
            "automation_policy_revision",
            "firing_key",
            name="uq_automation_firings_policy_firing_key",
        ),
        ForeignKeyConstraint(
            ["automation_policy_id", "automation_policy_revision"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.id",
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.revision",
            ],
            name="fk_automation_firings_policy_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["run_id"],
            [f"{DATA_PLATFORM_SCHEMA}.data_runs.id"],
            name="fk_automation_firings_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "trigger_type IN ('once', 'cron', 'interval', 'market_calendar', 'asset_release')",
            name="trigger_type",
        ),
        CheckConstraint(
            "outcome IN ('run_created', 'run_reused', 'skipped', 'coalesced', 'blocked')",
            name="outcome",
        ),
        CheckConstraint(
            "(outcome IN ('run_created', 'run_reused', 'coalesced') "
            "AND run_id IS NOT NULL) "
            "OR (outcome IN ('skipped', 'blocked') AND run_id IS NULL)",
            name="outcome_run",
        ),
        CheckConstraint("evaluated_at >= scheduled_for", name="evaluation_time"),
        CheckConstraint("created_at = evaluated_at", name="created_time"),
        Index(
            "ix_automation_firings_policy_evaluated",
            "automation_policy_id",
            "automation_policy_revision",
            "evaluated_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    automation_policy_id: Mapped[str] = mapped_column(String(36), nullable=False)
    automation_policy_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_key: Mapped[str] = mapped_column(String(128), nullable=False)
    firing_key: Mapped[str] = mapped_column(String(256), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(96), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    trigger_reference: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    details: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates("trigger_reference", "details")
    def _validate_firing_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"automation_firing.{key}")
        return value


class DataRunModel(DataPlatformBase):
    __tablename__ = "data_runs"
    __table_args__ = (
        UniqueConstraint("id", "data_asset_id"),
        UniqueConstraint(
            "id",
            "data_contract_id",
            "source_selection_policy_id",
        ),
        UniqueConstraint(
            "id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
        ),
        UniqueConstraint("idempotency_namespace", "idempotency_key"),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_data_runs_contract_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.id",
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_data_runs_source_policy_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.id",
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_data_runs_quality_policy_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "automation_policy_id",
                "automation_policy_revision",
                "data_asset_id",
                "data_contract_id",
                "source_selection_policy_id",
                "quality_policy_version_id",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.id",
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.revision",
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.data_contract_id",
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.source_selection_policy_id",
                f"{DATA_PLATFORM_SCHEMA}.data_automation_policies.quality_policy_version_id",
            ],
            name="fk_data_runs_automation_context",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["parent_run_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.data_asset_id",
            ],
            name="fk_data_runs_parent_asset",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "trigger_origin IN ('manual', 'automation')",
            name="trigger_origin",
        ),
        CheckConstraint(
            "(trigger_origin = 'manual' AND automation_policy_id IS NULL "
            "AND automation_policy_revision IS NULL AND firing_key IS NULL) "
            "OR (trigger_origin = 'automation' AND automation_policy_id IS NOT NULL "
            "AND automation_policy_revision IS NOT NULL AND firing_key IS NOT NULL)",
            name="automation_context",
        ),
        CheckConstraint(
            "selection_mode IN ('incremental', 'range', 'partitions', 'replay')",
            name="selection_mode",
        ),
        CheckConstraint(
            "run_target IN ('end_to_end', 'extract_only', 'materialize_only', "
            "'check_only', 'publish_existing')",
            name="run_target",
        ),
        CheckConstraint(
            "status IN ('queued', 'planning', 'waiting_quota', 'running', "
            "'validating', 'publishing', 'succeeded', 'failed', 'cancelled', "
            "'quality_blocked')",
            name="status",
        ),
        CheckConstraint(
            "(degraded = false AND json_array_length(degradation_reasons) = 0) "
            "OR (degraded = true AND status = 'succeeded' "
            "AND json_array_length(degradation_reasons) > 0)",
            name="degraded_evidence",
        ),
        CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL "
            "AND error_code NOT IN ('cancelled', 'quality_blocked')) "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status = 'quality_blocked' AND error_code = 'quality_blocked') "
            "OR (status NOT IN ('failed', 'cancelled', 'quality_blocked') "
            "AND error_code IS NULL AND error_message IS NULL)",
            name="error_status",
        ),
        CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'quality_blocked') "
            "AND finished_at IS NOT NULL) "
            "OR (status NOT IN ('succeeded', 'failed', 'cancelled', 'quality_blocked') "
            "AND finished_at IS NULL)",
            name="finished_status",
        ),
        CheckConstraint(
            "status NOT IN ('planning', 'waiting_quota', 'running', 'validating', "
            "'publishing') OR started_at IS NOT NULL",
            name="started_status",
        ),
        CheckConstraint(
            "parent_run_id IS NULL OR parent_run_id <> id",
            name="parent_not_self",
        ),
        CheckConstraint(
            "json_array_length(frozen_materializations) > 0",
            name="frozen_materializations_non_empty",
        ),
        CheckConstraint(
            "(selection_mode <> 'replay' "
            "AND run_target NOT IN "
            "('materialize_only', 'check_only', 'publish_existing')) "
            "OR json_array_length(frozen_input_refs) > 0",
            name="frozen_inputs_required",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        Index("ix_data_runs_asset_created", "data_asset_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_selection_policy_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )
    quality_policy_version_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )
    automation_policy_id: Mapped[str | None] = mapped_column(String(36))
    automation_policy_revision: Mapped[int | None] = mapped_column(Integer)
    firing_key: Mapped[str | None] = mapped_column(String(256))
    trigger_origin: Mapped[str] = mapped_column(String(24), nullable=False)
    selection_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    run_target: Mapped[str] = mapped_column(String(32), nullable=False)
    scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    scope_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    frozen_materializations: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        nullable=False,
    )
    frozen_input_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    idempotency_namespace: Mapped[str] = mapped_column(String(256), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    parent_run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="queued",
        server_default=text("'queued'"),
        index=True,
    )
    degraded: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    degradation_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    trigger_context: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    summary: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(String(4000))
    requested_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    partitions: Mapped[list[RunPartitionModel]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tasks: Mapped[list[DataTaskRunModel]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="partition,tasks",
    )
    source_bindings: Mapped[list[DataRunSourceBindingModel]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DataRunSourceBindingModel.policy_entry_priority",
    )

    @validates("scope", "trigger_context", "summary")
    def _validate_object_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"data_run.{key}")
        return value

    @validates("frozen_materializations", "frozen_input_refs", "degradation_reasons")
    def _validate_array_json(self, key: str, value: list[object]) -> list[object]:
        _freeze_json(value, field_name=f"data_run.{key}")
        return value

    @validates("scope_hash", "request_hash")
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value


class DataRunSourceBindingModel(DataPlatformBase):
    """Run 创建时解析出的 Source/SourceStream 乐观锁版本快照。"""

    __tablename__ = "data_run_source_bindings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "data_contract_id", "source_selection_policy_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.data_contract_id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.source_selection_policy_id",
            ],
            name="fk_data_run_source_bindings_run_context",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["source_selection_policy_id", "policy_entry_priority"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policy_entries."
                "source_selection_policy_id",
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policy_entries.priority",
            ],
            name="fk_data_run_source_bindings_policy_entry",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_data_run_source_bindings_definition",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_data_run_source_bindings_stream",
            ondelete="RESTRICT",
        ),
        CheckConstraint("policy_entry_priority >= 1", name="priority_positive"),
        CheckConstraint("source_lock_version >= 1", name="source_lock_version_positive"),
        CheckConstraint(
            "(source_stream_id IS NULL AND source_stream_lock_version IS NULL) "
            "OR (source_stream_id IS NOT NULL AND source_stream_lock_version >= 1)",
            name="stream_version_context",
        ),
    )

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    policy_entry_priority: Mapped[int] = mapped_column(Integer, primary_key=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_selection_policy_id: Mapped[str] = mapped_column(String(36), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )
    source_id: Mapped[str] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.data_sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_lock_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_stream_id: Mapped[str | None] = mapped_column(String(36), index=True)
    source_stream_lock_version: Mapped[int | None] = mapped_column(Integer)

    run: Mapped[DataRunModel] = relationship(back_populates="source_bindings")


class DataOutboxEventModel(DataPlatformBase):
    """数据平台 transactional outbox；业务载荷不可变，投递状态可 CAS 推进。"""

    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint(
            "aggregate_type",
            "aggregate_id",
            "event_type",
            "event_version",
            name="uq_outbox_events_aggregate_event_version",
        ),
        CheckConstraint("aggregate_type IN ('data_run')", name="aggregate_type"),
        CheckConstraint("event_type IN ('data_run.queued')", name="event_type"),
        CheckConstraint(
            "status IN ('pending', 'publishing', 'published', 'dead_letter')",
            name="status",
        ),
        CheckConstraint("event_version >= 1", name="event_version_positive"),
        CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        CheckConstraint(
            "(status = 'publishing' AND claimed_by IS NOT NULL "
            "AND claim_expires_at IS NOT NULL AND published_at IS NULL) "
            "OR (status <> 'publishing' AND claimed_by IS NULL "
            "AND claim_expires_at IS NULL)",
            name="claim_status",
        ),
        CheckConstraint(
            "(status = 'published' AND published_at IS NOT NULL "
            "AND last_error_code IS NULL) "
            "OR (status <> 'published' AND published_at IS NULL)",
            name="published_status",
        ),
        CheckConstraint(
            "status <> 'dead_letter' OR last_error_code IS NOT NULL",
            name="dead_letter_error",
        ),
        Index("ix_outbox_events_available", "status", "available_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    aggregate_type: Mapped[str] = mapped_column(String(32), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.data_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(96), nullable=False)
    event_version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    claimed_by: Mapped[str | None] = mapped_column(String(160))
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    last_error_code: Mapped[str | None] = mapped_column(String(96))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    @validates("payload")
    def _validate_payload(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="outbox_event.payload")
        return value

    @validates("payload_hash")
    def _validate_payload_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value


class RunPartitionModel(DataPlatformBase):
    __tablename__ = "run_partitions"
    __table_args__ = (
        UniqueConstraint("id", "run_id"),
        UniqueConstraint("run_id", "partition_key_hash"),
        ForeignKeyConstraint(
            ["run_id", "data_contract_id", "source_selection_policy_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.data_contract_id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.source_selection_policy_id",
            ],
            name="fk_run_partitions_run_context",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["source_selection_policy_id", "selected_policy_entry_priority"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policy_entries."
                "source_selection_policy_id",
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policy_entries.priority",
            ],
            name="fk_run_partitions_selected_policy_entry",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["selected_materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_run_partitions_definition_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_run_partitions_source_stream",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'cancelled', "
            "'skipped', 'quality_blocked')",
            name="status",
        ),
        CheckConstraint(
            "(selected_policy_entry_priority IS NULL "
            "AND selected_materialization_definition_id IS NULL AND source_id IS NULL) "
            "OR (selected_policy_entry_priority IS NOT NULL "
            "AND selected_materialization_definition_id IS NOT NULL "
            "AND source_id IS NOT NULL)",
            name="selection_context",
        ),
        CheckConstraint(
            "source_stream_id IS NULL OR source_id IS NOT NULL",
            name="stream_requires_source",
        ),
        CheckConstraint(
            "status NOT IN ('running', 'succeeded', 'quality_blocked') "
            "OR selected_policy_entry_priority IS NOT NULL",
            name="executed_selection",
        ),
        CheckConstraint(
            "(checkpoint_version = 0 AND checkpoint_hash IS NULL "
            "AND checkpoint_committed_at IS NULL) "
            "OR (checkpoint_version >= 1 AND checkpoint_hash IS NOT NULL "
            "AND checkpoint_committed_at IS NOT NULL)",
            name="checkpoint_evidence",
        ),
        CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
        CheckConstraint("raw_count >= 0", name="raw_count_non_negative"),
        CheckConstraint("row_count >= 0", name="row_count_non_negative"),
        CheckConstraint("byte_count >= 0", name="byte_count_non_negative"),
        CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL "
            "AND error_code NOT IN ('cancelled', 'quality_blocked')) "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status = 'quality_blocked' AND error_code = 'quality_blocked') "
            "OR (status IN ('pending', 'running', 'succeeded', 'skipped') "
            "AND error_code IS NULL)",
            name="error_status",
        ),
        CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'skipped', "
            "'quality_blocked') AND finished_at IS NOT NULL) "
            "OR (status IN ('pending', 'running') AND finished_at IS NULL)",
            name="finished_status",
        ),
        CheckConstraint(
            "status <> 'running' OR started_at IS NOT NULL",
            name="started_status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_selection_policy_id: Mapped[str] = mapped_column(String(36), nullable=False)
    logical_partition_key: Mapped[str] = mapped_column(String(2000), nullable=False)
    partition_key: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    partition_key_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    scope_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )
    selected_policy_entry_priority: Mapped[int | None] = mapped_column(Integer)
    selected_materialization_definition_id: Mapped[str | None] = mapped_column(
        String(36),
        index=True,
    )
    source_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_sources.id",
            ondelete="RESTRICT",
        ),
        index=True,
    )
    source_stream_id: Mapped[str | None] = mapped_column(String(36), index=True)
    checkpoint: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    checkpoint_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    checkpoint_hash: Mapped[str | None] = mapped_column(String(71))
    checkpoint_committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    raw_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    row_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    byte_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(String(4000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    run: Mapped[DataRunModel] = relationship(back_populates="partitions")
    tasks: Mapped[list[DataTaskRunModel]] = relationship(
        back_populates="partition",
        passive_deletes=True,
        overlaps="run,tasks",
    )

    @validates("partition_key")
    def _validate_partition_key(
        self,
        _key: str,
        value: dict[str, str],
    ) -> dict[str, str]:
        PartitionKey(value)
        return value

    @validates("scope", "checkpoint")
    def _validate_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"run_partition.{key}")
        return value

    @validates("partition_key_hash", "scope_hash", "checkpoint_hash")
    def _validate_hash(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            ContentHash(value)
        return value


class DataTaskRunModel(DataPlatformBase):
    __tablename__ = "data_task_runs"
    __table_args__ = (
        UniqueConstraint("run_id", "task_key"),
        UniqueConstraint("run_id", "sequence"),
        UniqueConstraint("run_id", "idempotency_key"),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_data_task_runs_partition_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint(
            "task_kind IN ('resolve_contract', 'resolve_source_selection', "
            "'plan_partitions', 'acquire_quota', 'extract_raw', 'commit_raw', "
            "'transform', 'run_asset_checks', 'commit_canonical', "
            "'assemble_snapshot', 'publish_asset_release', 'rebuild_projection', "
            "'advance_watermark')",
            name="task_kind",
        ),
        CheckConstraint(
            "status IN ('pending', 'ready', 'running', 'waiting_retry', "
            "'succeeded', 'failed', 'cancelled', 'skipped')",
            name="status",
        ),
        CheckConstraint(
            "(checkpoint_version = 0 AND checkpoint_hash IS NULL "
            "AND checkpoint_committed_at IS NULL) "
            "OR (checkpoint_version >= 1 AND checkpoint_hash IS NOT NULL "
            "AND checkpoint_committed_at IS NOT NULL)",
            name="checkpoint_evidence",
        ),
        CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL "
            "AND error_code <> 'cancelled') "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status NOT IN ('failed', 'cancelled') "
            "AND error_code IS NULL AND error_message IS NULL)",
            name="error_status",
        ),
        CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'skipped') "
            "AND finished_at IS NOT NULL) "
            "OR (status NOT IN ('succeeded', 'failed', 'cancelled', 'skipped') "
            "AND finished_at IS NULL)",
            name="finished_status",
        ),
        CheckConstraint(
            "status NOT IN ('running', 'waiting_retry') OR started_at IS NOT NULL",
            name="started_status",
        ),
        CheckConstraint(
            "(status = 'waiting_retry' AND next_retry_at IS NOT NULL) "
            "OR (status <> 'waiting_retry' AND next_retry_at IS NULL)",
            name="retry_status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        Index(
            "ix_data_task_runs_claimable",
            "status",
            "created_at",
            "run_id",
            "sequence",
        ),
        Index(
            "ix_data_task_runs_retry_due",
            "status",
            "next_retry_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    run_partition_id: Mapped[str | None] = mapped_column(String(36), index=True)
    task_key: Mapped[str] = mapped_column(String(160), nullable=False)
    task_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False)
    dependency_keys: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    input_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    output_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    checkpoint: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    checkpoint_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    checkpoint_hash: Mapped[str | None] = mapped_column(String(71))
    checkpoint_committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(String(4000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    run: Mapped[DataRunModel] = relationship(
        back_populates="tasks",
        overlaps="partition,tasks",
    )
    partition: Mapped[RunPartitionModel | None] = relationship(
        back_populates="tasks",
        overlaps="run,tasks",
    )
    attempts: Mapped[list[DataExecutionAttemptModel]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DataExecutionAttemptModel.attempt_number",
    )

    @validates("task_key")
    def _validate_task_key(self, _key: str, value: str) -> str:
        TaskKey(value)
        return value

    @validates("dependency_keys")
    def _validate_dependency_keys(self, _key: str, value: list[str]) -> list[str]:
        keys = [TaskKey(item) for item in value]
        if len(keys) != len(set(keys)):
            raise ValueError("dependency_keys 不能重复。")
        return value

    @validates("input_refs", "output_refs")
    def _validate_refs(self, key: str, value: list[str]) -> list[str]:
        _freeze_json(value, field_name=f"data_task_run.{key}")
        return value

    @validates("checkpoint")
    def _validate_checkpoint(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="data_task_run.checkpoint")
        return value

    @validates("checkpoint_hash")
    def _validate_checkpoint_hash(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            ContentHash(value)
        return value


class DataExecutionAttemptModel(DataPlatformBase):
    __tablename__ = "data_execution_attempts"
    __table_args__ = (
        UniqueConstraint("task_run_id", "attempt_number"),
        CheckConstraint("attempt_number >= 1", name="attempt_number_positive"),
        CheckConstraint(
            "status IN ('claimed', 'running', 'succeeded', 'failed', 'cancelled', "
            "'timed_out', 'lease_expired')",
            name="status",
        ),
        CheckConstraint(
            "lease_expires_at > lease_acquired_at",
            name="lease_time_order",
        ),
        CheckConstraint(
            "heartbeat_at >= lease_acquired_at",
            name="heartbeat_time_order",
        ),
        CheckConstraint(
            "heartbeat_at <= lease_expires_at",
            name="heartbeat_before_expiry",
        ),
        CheckConstraint(
            "started_at IS NULL OR started_at >= lease_acquired_at",
            name="started_time_order",
        ),
        CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'timed_out', "
            "'lease_expired') AND finished_at IS NOT NULL) "
            "OR (status IN ('claimed', 'running') AND finished_at IS NULL)",
            name="finished_status",
        ),
        CheckConstraint(
            "status <> 'running' OR started_at IS NOT NULL",
            name="started_status",
        ),
        CheckConstraint(
            "(status = 'succeeded' AND exit_code = 0 AND error_code IS NULL) "
            "OR (status IN ('failed', 'timed_out', 'lease_expired') "
            "AND error_code IS NOT NULL) "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status IN ('claimed', 'running') AND exit_code IS NULL "
            "AND exit_reason IS NULL AND error_code IS NULL AND error_message IS NULL)",
            name="exit_status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        Index(
            "uq_data_execution_attempts_active_task",
            "task_run_id",
            unique=True,
            postgresql_where=text("status IN ('claimed', 'running')"),
            sqlite_where=text("status IN ('claimed', 'running')"),
        ),
        Index(
            "ix_data_execution_attempts_expired",
            "status",
            "lease_expires_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    task_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_task_runs.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="claimed",
        server_default=text("'claimed'"),
        index=True,
    )
    queue_name: Mapped[str] = mapped_column(String(160), nullable=False)
    worker_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    lease_token_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    lease_acquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    lease_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    exit_code: Mapped[int | None] = mapped_column(Integer)
    exit_reason: Mapped[str | None] = mapped_column(String(1000))
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(String(4000))
    resource_usage: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    task: Mapped[DataTaskRunModel] = relationship(back_populates="attempts")

    @validates("lease_token_hash")
    def _validate_lease_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("resource_usage")
    def _validate_resource_usage(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="execution_attempt.resource_usage")
        return value


_RUN_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "queued": frozenset({"planning", "failed", "cancelled"}),
    "planning": frozenset({"waiting_quota", "running", "failed", "cancelled"}),
    "waiting_quota": frozenset({"running", "failed", "cancelled"}),
    "running": frozenset({"validating", "failed", "cancelled"}),
    "validating": frozenset({"publishing", "quality_blocked", "failed", "cancelled"}),
    "publishing": frozenset({"succeeded", "failed", "cancelled"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
    "quality_blocked": frozenset(),
}

_TASK_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "pending": frozenset({"ready", "cancelled", "skipped"}),
    "ready": frozenset({"running", "cancelled", "skipped"}),
    "running": frozenset({"waiting_retry", "succeeded", "failed", "cancelled"}),
    "waiting_retry": frozenset({"ready", "failed", "cancelled"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
    "skipped": frozenset(),
}

_ATTEMPT_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "claimed": frozenset({"running", "cancelled", "lease_expired"}),
    "running": frozenset({"succeeded", "failed", "cancelled", "timed_out", "lease_expired"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
    "timed_out": frozenset(),
    "lease_expired": frozenset(),
}

_PARTITION_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "pending": frozenset({"running", "failed", "cancelled", "skipped"}),
    "running": frozenset({"succeeded", "failed", "cancelled", "quality_blocked"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
    "skipped": frozenset(),
    "quality_blocked": frozenset(),
}


def _changed_columns(target: object) -> set[str]:
    state = cast(InstanceState[object], inspect(target))
    return {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }


def _stored_status(
    connection: Connection,
    model: type[DataRunModel]
    | type[RunPartitionModel]
    | type[DataTaskRunModel]
    | type[DataExecutionAttemptModel],
    model_id: str,
) -> str:
    return connection.execute(select(model.status).where(model.id == model_id)).scalar_one()


@event.listens_for(AutomationPolicyModel, "before_update")
def _protect_automation_policy_update(
    _mapper: object,
    connection: Connection,
    target: AutomationPolicyModel,
) -> None:
    changed = _changed_columns(target)
    if not changed:
        return
    frozen_identity = {
        "id",
        "revision",
        "policy_key",
        "data_asset_id",
        "data_contract_id",
        "source_selection_policy_id",
        "quality_policy_version_id",
        "created_by",
        "created_at",
    }
    if changed & frozen_identity:
        raise AutomationPolicyRevisionMutationError(
            "AutomationPolicy revision 的身份、契约和创建证据不可修改。"
        )
    old_status = connection.execute(
        select(AutomationPolicyModel.status).where(
            AutomationPolicyModel.id == target.id,
            AutomationPolicyModel.revision == target.revision,
        )
    ).scalar_one()
    new_status = target.status
    if old_status == "draft" and new_status == "draft":
        return
    runtime_fields = {
        "status",
        "next_fire_at",
        "last_fire_at",
        "updated_at",
        "lock_version",
    }
    if changed - runtime_fields:
        raise AutomationPolicyRevisionMutationError(
            "AutomationPolicy 启用后配置冻结；修改必须创建新 revision。"
        )
    transitions = {
        "draft": {"enabled", "disabled"},
        "enabled": {"enabled", "paused", "disabled"},
        "paused": {"enabled", "disabled"},
        "disabled": set(),
    }
    if new_status not in transitions[old_status]:
        raise AutomationPolicyRevisionMutationError(
            f"AutomationPolicy 不允许从 {old_status} 转移到 {new_status}。"
        )


@event.listens_for(AutomationPolicyModel, "before_delete")
def _protect_automation_policy_delete(
    _mapper: object,
    _connection: object,
    target: AutomationPolicyModel,
) -> None:
    if target.status != "draft":
        raise AutomationPolicyRevisionMutationError(
            "已启用或归档的 AutomationPolicy revision 不可删除。"
        )


@event.listens_for(AutomationFiringModel, "before_update")
@event.listens_for(AutomationFiringModel, "before_delete")
def _protect_automation_firing_mutation(
    _mapper: object,
    _connection: object,
    _target: AutomationFiringModel,
) -> None:
    raise ImmutableAutomationFiringError("AutomationFiring 是不可变决策事实。")


@event.listens_for(DataRunModel, "before_update")
def _protect_data_run_update(
    _mapper: object,
    connection: Connection,
    target: DataRunModel,
) -> None:
    changed = _changed_columns(target)
    if not changed:
        return
    immutable = {
        "id",
        "data_asset_id",
        "data_contract_id",
        "source_selection_policy_id",
        "quality_policy_version_id",
        "automation_policy_id",
        "automation_policy_revision",
        "firing_key",
        "trigger_origin",
        "selection_mode",
        "run_target",
        "scope",
        "scope_hash",
        "frozen_materializations",
        "frozen_input_refs",
        "idempotency_namespace",
        "idempotency_key",
        "request_hash",
        "parent_run_id",
        "trigger_context",
        "requested_by",
        "created_at",
    }
    if changed & immutable:
        raise DataRunMutationError("DataRun 的定义、输入、范围、触发和幂等证据不可修改。")
    old_status = _stored_status(connection, DataRunModel, target.id)
    if not _RUN_TRANSITIONS[old_status]:
        raise DataRunMutationError("终态 DataRun 不可重开或改写。")
    if target.status == old_status:
        allowed = {"summary", "lock_version"}
    else:
        if target.status not in _RUN_TRANSITIONS[old_status]:
            raise DataRunMutationError(f"DataRun 不允许从 {old_status} 转移到 {target.status}。")
        allowed = {
            "status",
            "degraded",
            "degradation_reasons",
            "summary",
            "error_code",
            "error_message",
            "started_at",
            "finished_at",
            "lock_version",
        }
    if changed - allowed:
        raise DataRunMutationError("DataRun 状态更新包含未授权字段。")


@event.listens_for(DataRunModel, "before_delete")
def _protect_data_run_delete(
    _mapper: object,
    _connection: object,
    _target: DataRunModel,
) -> None:
    raise DataRunMutationError("DataRun 是审计事实，不可删除。")


@event.listens_for(DataRunSourceBindingModel, "before_update")
@event.listens_for(DataRunSourceBindingModel, "before_delete")
def _protect_data_run_source_binding_mutation(
    _mapper: object,
    _connection: object,
    _target: DataRunSourceBindingModel,
) -> None:
    raise DataRunSourceBindingMutationError("Run 来源版本快照不可更新或删除。")


@event.listens_for(DataOutboxEventModel, "before_update")
def _protect_outbox_event_update(
    _mapper: object,
    connection: Connection,
    target: DataOutboxEventModel,
) -> None:
    changed = _changed_columns(target)
    immutable = {
        "id",
        "aggregate_type",
        "aggregate_id",
        "event_type",
        "event_version",
        "payload",
        "payload_hash",
        "created_at",
    }
    if changed & immutable:
        raise DataOutboxEventMutationError("outbox 的业务身份、载荷和创建证据不可修改。")
    old_status = connection.execute(
        select(DataOutboxEventModel.status).where(DataOutboxEventModel.id == target.id)
    ).scalar_one()
    transitions = {
        "pending": {"publishing"},
        "publishing": {"pending", "published", "dead_letter"},
        "published": set(),
        "dead_letter": set(),
    }
    if target.status != old_status and target.status not in transitions[old_status]:
        raise DataOutboxEventMutationError(f"outbox 不允许从 {old_status} 转移到 {target.status}。")
    if target.status == old_status and changed - {"available_at", "lock_version"}:
        raise DataOutboxEventMutationError("outbox 未转移状态时只能延后可用时间。")


@event.listens_for(DataOutboxEventModel, "before_delete")
def _protect_outbox_event_delete(
    _mapper: object,
    _connection: object,
    _target: DataOutboxEventModel,
) -> None:
    raise DataOutboxEventMutationError("outbox 事件不可删除。")


def _validate_checkpoint_change(
    *,
    connection: Connection,
    changed: set[str],
    target: RunPartitionModel | DataTaskRunModel,
    old_status: str,
) -> None:
    checkpoint_fields = {
        "checkpoint",
        "checkpoint_version",
        "checkpoint_hash",
        "checkpoint_committed_at",
    }
    if not changed & checkpoint_fields:
        return
    if old_status != "running":
        raise ValueError("只有 running 状态可以推进 checkpoint。")
    if isinstance(target, RunPartitionModel):
        stored = connection.execute(
            select(
                RunPartitionModel.checkpoint_version,
                RunPartitionModel.checkpoint_hash,
                RunPartitionModel.checkpoint_committed_at,
            ).where(RunPartitionModel.id == target.id)
        ).one()
    else:
        stored = connection.execute(
            select(
                DataTaskRunModel.checkpoint_version,
                DataTaskRunModel.checkpoint_hash,
                DataTaskRunModel.checkpoint_committed_at,
            ).where(DataTaskRunModel.id == target.id)
        ).one()
    old_version, old_hash, old_committed_at = stored
    if target.checkpoint_version != old_version + 1:
        raise ValueError("checkpoint_version 必须严格加一。")
    if target.checkpoint.get("version") != target.checkpoint_version:
        raise ValueError("checkpoint JSON version 必须与 checkpoint_version 一致。")
    evidence_refs = target.checkpoint.get("committed_evidence_refs")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        raise ValueError("checkpoint 必须保存非空 committed_evidence_refs。")
    previous_hash = target.checkpoint.get("previous_checkpoint_hash")
    if old_version == 0:
        if previous_hash is not None:
            raise ValueError("首个 checkpoint 不能声明 previous_checkpoint_hash。")
    elif previous_hash != old_hash:
        raise ValueError("checkpoint previous hash 与前一提交不一致。")
    if target.checkpoint_hash is None or target.checkpoint_committed_at is None:
        raise ValueError("checkpoint 必须保存 hash 和 committed_at。")
    if old_committed_at is not None and target.checkpoint_committed_at < old_committed_at:
        raise ValueError("checkpoint_committed_at 不能倒退。")


@event.listens_for(RunPartitionModel, "before_update")
def _protect_run_partition_update(
    _mapper: object,
    connection: Connection,
    target: RunPartitionModel,
) -> None:
    changed = _changed_columns(target)
    if not changed:
        return
    immutable = {
        "id",
        "run_id",
        "data_contract_id",
        "source_selection_policy_id",
        "logical_partition_key",
        "partition_key",
        "partition_key_hash",
        "scope",
        "scope_hash",
        "created_at",
    }
    if changed & immutable:
        raise RunPartitionMutationError("RunPartition 的 Run、范围和逻辑分区身份不可修改。")
    old_status = _stored_status(connection, RunPartitionModel, target.id)
    if not _PARTITION_TRANSITIONS[old_status]:
        raise RunPartitionMutationError("终态 RunPartition 不可重开或改写。")
    _validate_checkpoint_change(
        connection=connection,
        changed=changed,
        target=target,
        old_status=old_status,
    )
    selection_fields = {
        "selected_policy_entry_priority",
        "selected_materialization_definition_id",
        "source_id",
        "source_stream_id",
    }
    if changed & selection_fields and old_status != "pending":
        raise RunPartitionMutationError("来源选择只能在 pending 分区首次冻结。")
    if target.status != old_status and target.status not in _PARTITION_TRANSITIONS[old_status]:
        raise RunPartitionMutationError(
            f"RunPartition 不允许从 {old_status} 转移到 {target.status}。"
        )


@event.listens_for(RunPartitionModel, "before_delete")
def _protect_run_partition_delete(
    _mapper: object,
    _connection: object,
    _target: RunPartitionModel,
) -> None:
    raise RunPartitionMutationError("RunPartition 是运行事实，不可删除。")


@event.listens_for(DataTaskRunModel, "before_update")
def _protect_data_task_run_update(
    _mapper: object,
    connection: Connection,
    target: DataTaskRunModel,
) -> None:
    changed = _changed_columns(target)
    if not changed:
        return
    immutable = {
        "id",
        "run_id",
        "run_partition_id",
        "task_key",
        "task_kind",
        "sequence",
        "idempotency_key",
        "dependency_keys",
        "input_refs",
        "created_at",
    }
    if changed & immutable:
        raise DataTaskRunMutationError("TaskRun 的逻辑身份、依赖、输入和幂等键不可修改。")
    old_status = _stored_status(connection, DataTaskRunModel, target.id)
    if not _TASK_TRANSITIONS[old_status]:
        raise DataTaskRunMutationError("终态 TaskRun 不可重开或改写。")
    _validate_checkpoint_change(
        connection=connection,
        changed=changed,
        target=target,
        old_status=old_status,
    )
    if target.status != old_status and target.status not in _TASK_TRANSITIONS[old_status]:
        raise DataTaskRunMutationError(f"TaskRun 不允许从 {old_status} 转移到 {target.status}。")


@event.listens_for(DataTaskRunModel, "before_delete")
def _protect_data_task_run_delete(
    _mapper: object,
    _connection: object,
    _target: DataTaskRunModel,
) -> None:
    raise DataTaskRunMutationError("TaskRun 是运行事实，不可删除。")


@event.listens_for(DataExecutionAttemptModel, "before_update")
def _protect_execution_attempt_update(
    _mapper: object,
    connection: Connection,
    target: DataExecutionAttemptModel,
) -> None:
    changed = _changed_columns(target)
    if not changed:
        return
    immutable = {
        "id",
        "task_run_id",
        "attempt_number",
        "queue_name",
        "worker_id",
        "lease_token_hash",
        "lease_acquired_at",
        "created_at",
    }
    if changed & immutable:
        raise DataExecutionAttemptMutationError(
            "ExecutionAttempt 的任务、编号、Worker 和领取证据不可修改。"
        )
    old_status = _stored_status(connection, DataExecutionAttemptModel, target.id)
    if not _ATTEMPT_TRANSITIONS[old_status]:
        raise DataExecutionAttemptMutationError("终态 ExecutionAttempt 不可重开或改写。")
    state = cast(InstanceState[object], inspect(target))
    heartbeat_changed = state.attrs.heartbeat_at.history.has_changes()
    lease_changed = state.attrs.lease_expires_at.history.has_changes()
    if heartbeat_changed != lease_changed:
        raise DataExecutionAttemptMutationError("heartbeat 与 lease 到期时间必须原子推进。")
    if heartbeat_changed:
        previous_heartbeat, previous_expiry = connection.execute(
            select(
                DataExecutionAttemptModel.heartbeat_at,
                DataExecutionAttemptModel.lease_expires_at,
            ).where(DataExecutionAttemptModel.id == target.id)
        ).one()
        if target.heartbeat_at <= previous_heartbeat or target.heartbeat_at >= previous_expiry:
            raise DataExecutionAttemptMutationError(
                "heartbeat 必须严格前进，且已到期 lease 不可续租。"
            )
        if target.lease_expires_at <= previous_expiry:
            raise DataExecutionAttemptMutationError("续租后的 lease_expires_at 必须严格前进。")
    if (
        target.status == "lease_expired"
        and target.finished_at is not None
        and target.finished_at < target.lease_expires_at
    ):
        raise DataExecutionAttemptMutationError("lease 尚未到期，不能提前标记过期。")
    if target.status == old_status:
        if old_status not in {"claimed", "running"} or changed - {
            "lease_expires_at",
            "heartbeat_at",
            "resource_usage",
            "lock_version",
        }:
            raise DataExecutionAttemptMutationError("只有 active Attempt 可以 heartbeat。")
    elif target.status not in _ATTEMPT_TRANSITIONS[old_status]:
        raise DataExecutionAttemptMutationError(
            f"ExecutionAttempt 不允许从 {old_status} 转移到 {target.status}。"
        )


@event.listens_for(DataExecutionAttemptModel, "before_delete")
def _protect_execution_attempt_delete(
    _mapper: object,
    _connection: object,
    _target: DataExecutionAttemptModel,
) -> None:
    raise DataExecutionAttemptMutationError("ExecutionAttempt 是追加事实，不可删除。")
