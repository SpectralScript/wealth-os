"""RunRequest 的确定性解析与 transactional outbox 原子创建。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetKey,
    AssetStatus,
    AutomationPolicy,
    AutomationPolicyKey,
    AutomationPolicyStatus,
    ContentHash,
    ContractVersion,
    ControlAuditAction,
    ControlAuditEvent,
    ControlAuditResourceType,
    DataOutboxEvent,
    DataRun,
    DataScope,
    DataTaskKind,
    DataTaskRun,
    DefinitionStatus,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    OutboxAggregateType,
    OutboxEventStatus,
    OutboxEventType,
    RunState,
    RunStatus,
    RunTarget,
    SelectionMode,
    SourceSelectionRole,
    TaskKey,
    TaskStatus,
    TriggerOrigin,
    stable_hash,
)
from app.domain.data.configuration import freeze_non_secret_json


class RunCreationError(RuntimeError):
    """Run 创建失败的稳定应用错误基类。"""


class RunRequestValidationError(RunCreationError):
    """RunRequest 不完整或字段组合不合法。"""


class RunResolutionError(RunCreationError):
    """请求引用的目录版本、政策或来源不可运行。"""


class RunIdempotencyConflictError(RunCreationError):
    """相同幂等身份已被不同请求占用。"""


@dataclass(frozen=True, slots=True)
class AutomationRunContext:
    policy_key: AutomationPolicyKey
    revision: int
    firing_key: str

    def __post_init__(self) -> None:
        if not isinstance(self.policy_key, AutomationPolicyKey):
            raise TypeError("policy_key 必须是 AutomationPolicyKey。")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int):
            raise TypeError("automation revision 必须是整数。")
        if self.revision < 1:
            raise ValueError("automation revision 必须是正整数。")
        if (
            not isinstance(self.firing_key, str)
            or not self.firing_key
            or self.firing_key != self.firing_key.strip()
            or len(self.firing_key) > 256
        ):
            raise ValueError("firing_key 必须非空、无首尾空白且不超过 256 字符。")


@dataclass(frozen=True, slots=True)
class RunRequest:
    """调用方声明意图；所有可变目录引用都由服务端在事务内解析并冻结。"""

    asset_key: AssetKey
    contract_version: ContractVersion
    source_selection_policy_version: int
    quality_policy_version: int
    trigger_origin: TriggerOrigin
    selection_mode: SelectionMode
    run_target: RunTarget
    scope: DataScope
    idempotency_key: str
    requested_by: str
    source_id: str | None = None
    frozen_input_refs: tuple[str, ...] = ()
    parent_run_id: str | None = None
    automation: AutomationRunContext | None = None
    trigger_context: Mapping[str, object] = field(default_factory=dict)
    execution_budget: Mapping[str, object] = field(default_factory=dict)
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("asset_key 必须是 AssetKey。")
        if not isinstance(self.contract_version, ContractVersion):
            raise TypeError("contract_version 必须是 ContractVersion。")
        for name in ("source_selection_policy_version", "quality_policy_version"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} 必须是正整数。")
        if not isinstance(self.trigger_origin, TriggerOrigin):
            raise TypeError("trigger_origin 必须是 TriggerOrigin。")
        if not isinstance(self.selection_mode, SelectionMode):
            raise TypeError("selection_mode 必须是 SelectionMode。")
        if not isinstance(self.run_target, RunTarget):
            raise TypeError("run_target 必须是 RunTarget。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        if self.trigger_origin is TriggerOrigin.MANUAL and self.automation is not None:
            raise ValueError("手工 RunRequest 不能携带 automation context。")
        if self.trigger_origin is TriggerOrigin.AUTOMATION and self.automation is None:
            raise ValueError("自动 RunRequest 必须携带 automation context。")
        for name, value, maximum in (
            ("idempotency_key", self.idempotency_key, 256),
            ("requested_by", self.requested_by, 160),
        ):
            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
                or len(value) > maximum
            ):
                raise ValueError(f"{name} 必须非空、无首尾空白且不超过 {maximum} 字符。")
        if self.reason is not None and (
            not self.reason or self.reason != self.reason.strip() or len(self.reason) > 500
        ):
            raise ValueError("reason 必须非空、无首尾空白且不超过 500 字符。")
        if self.source_id is not None:
            try:
                UUID(self.source_id)
            except (TypeError, ValueError, AttributeError):
                raise ValueError("source_id 必须为空或规范 UUID。") from None
        allowed_budget_keys = {
            "max_partitions",
            "max_requests",
            "max_rows",
            "max_bytes",
            "timeout_seconds",
        }
        unknown_budget_keys = set(self.execution_budget) - allowed_budget_keys
        if unknown_budget_keys:
            raise ValueError(
                "execution_budget 包含未知字段：" + ", ".join(sorted(unknown_budget_keys)) + "。"
            )
        for name, value in self.execution_budget.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"execution_budget.{name} 必须是正整数。")
        object.__setattr__(self, "frozen_input_refs", tuple(self.frozen_input_refs))
        object.__setattr__(
            self,
            "trigger_context",
            freeze_non_secret_json(self.trigger_context, field="run_request.trigger_context"),
        )
        object.__setattr__(
            self,
            "execution_budget",
            freeze_non_secret_json(self.execution_budget, field="run_request.execution_budget"),
        )

    def canonical_payload(self) -> Mapping[str, object]:
        automation: Mapping[str, object] | None = None
        if self.automation is not None:
            automation = {
                "policy_key": self.automation.policy_key,
                "revision": self.automation.revision,
                "firing_key": self.automation.firing_key,
            }
        return {
            "asset_key": self.asset_key,
            "contract_version": self.contract_version,
            "source_selection_policy_version": self.source_selection_policy_version,
            "quality_policy_version": self.quality_policy_version,
            "trigger_origin": self.trigger_origin,
            "selection_mode": self.selection_mode,
            "run_target": self.run_target,
            "scope": self.scope,
            "source_id": self.source_id,
            "frozen_input_refs": self.frozen_input_refs,
            "parent_run_id": self.parent_run_id,
            "automation": automation,
            "trigger_context": self.trigger_context,
            "execution_budget": self.execution_budget,
            "reason": self.reason,
            "requested_by": self.requested_by,
        }


@dataclass(frozen=True, slots=True)
class CreateRunResult:
    run: DataRun
    initial_task: DataTaskRun
    outbox_event: DataOutboxEvent
    reused: bool


class RunCreator:
    """只解析控制面数据并写库；创建路径永不调用 Connector 或外部网络。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))

    def create(self, request: RunRequest) -> CreateRunResult:
        if not isinstance(request, RunRequest):
            raise TypeError("request 必须是 RunRequest。")
        namespace = self._idempotency_namespace(request)
        request_hash = stable_hash(request.canonical_payload())
        try:
            with self._unit_of_work_factory() as unit_of_work:
                result = self.create_in_unit_of_work(
                    unit_of_work,
                    request,
                )
                unit_of_work.commit()
                return result
        except DataConcurrencyError:
            return self._read_concurrent_winner(
                namespace=namespace,
                idempotency_key=request.idempotency_key,
                request_hash=request_hash,
            )

    def create_in_unit_of_work(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        request: RunRequest,
    ) -> CreateRunResult:
        """在调用方事务内创建 Run；用于 Scheduler 等复合控制面命令。"""

        if not isinstance(request, RunRequest):
            raise TypeError("request 必须是 RunRequest。")
        namespace = self._idempotency_namespace(request)
        request_hash = stable_hash(request.canonical_payload())
        existing = unit_of_work.data_runs.get_by_idempotency(
            namespace,
            request.idempotency_key,
        )
        if existing is not None:
            return self._existing_result(
                unit_of_work,
                existing,
                request_hash=request_hash,
            )
        return self._create_new(
            unit_of_work,
            request=request,
            namespace=namespace,
            request_hash=request_hash,
        )

    def _create_new(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        request: RunRequest,
        namespace: str,
        request_hash: ContentHash,
    ) -> CreateRunResult:
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise RunRequestValidationError("RunCreator clock 必须返回带明确时区的时间。")
        asset = unit_of_work.data_assets.get_by_key(request.asset_key)
        if asset is None or asset.status is not AssetStatus.ACTIVE:
            raise RunResolutionError("目标 DataAsset 不存在或不是 active。")
        contract = unit_of_work.data_contracts.get_revision(
            request.asset_key,
            request.contract_version,
        )
        if (
            contract is None
            or contract.data_asset_id != asset.id
            or contract.status is not DefinitionStatus.ACTIVE
        ):
            raise RunResolutionError("目标 DataContract 版本不存在、归属错误或不是 active。")
        materializations = tuple(
            unit_of_work.materialization_definitions.list_active_for_contract(contract.id)
        )
        if not materializations:
            raise RunResolutionError("目标契约没有 active MaterializationDefinition。")
        source_policy = unit_of_work.source_selection_policies.get_revision(
            contract.id,
            request.source_selection_policy_version,
        )
        if (
            source_policy is None
            or source_policy.status is not DefinitionStatus.ACTIVE
            or source_policy.data_asset_id != asset.id
            or source_policy.data_contract_id != contract.id
        ):
            raise RunResolutionError("SourceSelectionPolicy 版本不存在或不是 active。")
        quality_policy = unit_of_work.quality_policy_versions.get_revision(
            contract.id,
            request.quality_policy_version,
        )
        if quality_policy is None or quality_policy.status is not DefinitionStatus.ACTIVE:
            raise RunResolutionError("QualityPolicyVersion 不存在或不是 active。")
        automation = self._resolve_automation(
            unit_of_work,
            request=request,
            asset_id=asset.id,
            contract_id=contract.id,
            source_policy_id=source_policy.id,
            quality_policy_id=quality_policy.id,
        )
        parent = (
            unit_of_work.data_runs.get(request.parent_run_id)
            if request.parent_run_id is not None
            else None
        )
        if request.parent_run_id is not None and (
            parent is None
            or parent.data_asset_id != asset.id
            or not RunState(
                status=parent.status,
                degraded=parent.degraded,
                degradation_reasons=parent.degradation_reasons,
            ).can_rerun
        ):
            raise RunResolutionError("parent_run_id 不存在、不属于目标资产或不允许重跑。")

        definition_by_id = {item.id: item for item in materializations}
        bindings: list[FrozenSourceBinding] = []
        selected_entries = [
            entry
            for entry in source_policy.entries
            if entry.enabled and (request.source_id is None or entry.source_id == request.source_id)
        ]
        if not any(entry.role is SourceSelectionRole.PRIMARY for entry in selected_entries):
            raise RunResolutionError("来源限定后没有 enabled primary 候选。")
        for entry in selected_entries:
            if entry.materialization_definition_id not in definition_by_id:
                raise RunResolutionError("来源政策引用了非 active 的物化定义。")
            source = unit_of_work.sources.get(entry.source_id)
            if source is None or not source.enabled:
                raise RunResolutionError("来源政策引用的 Source 不存在或已禁用。")
            stream = None
            if entry.source_stream_id is not None:
                stream = unit_of_work.source_streams.get(entry.source_stream_id)
                if stream is None or stream.source_id != source.id or not stream.enabled:
                    raise RunResolutionError(
                        "来源政策引用的 SourceStream 不存在、归属错误或已禁用。"
                    )
            bindings.append(
                FrozenSourceBinding(
                    policy_entry_priority=entry.priority,
                    materialization_definition_id=entry.materialization_definition_id,
                    source_id=source.id,
                    source_lock_version=source.lock_version,
                    source_stream_id=None if stream is None else stream.id,
                    source_stream_lock_version=(None if stream is None else stream.lock_version),
                )
            )

        run_id = self._id_factory()
        task_id = self._id_factory()
        event_id = self._id_factory()
        trigger_context = {
            **dict(request.trigger_context),
            "execution_budget": request.execution_budget,
            "reason": request.reason,
        }
        run = DataRun(
            id=run_id,
            data_asset_id=asset.id,
            data_contract_id=contract.id,
            source_selection_policy_id=source_policy.id,
            quality_policy_version_id=quality_policy.id,
            automation_policy_id=None if automation is None else automation.id,
            automation_policy_revision=(None if automation is None else automation.revision),
            firing_key=(None if request.automation is None else request.automation.firing_key),
            trigger_origin=request.trigger_origin,
            selection_mode=request.selection_mode,
            run_target=request.run_target,
            scope=request.scope,
            frozen_materializations=tuple(
                FrozenMaterializationDefinition(
                    id=item.id,
                    code=item.code,
                    version=item.version,
                    definition_hash=cast(ContentHash, item.definition_hash),
                )
                for item in materializations
            ),
            frozen_source_bindings=tuple(bindings),
            frozen_input_refs=request.frozen_input_refs,
            idempotency_namespace=namespace,
            idempotency_key=request.idempotency_key,
            request_hash=request_hash,
            parent_run_id=request.parent_run_id,
            status=RunStatus.QUEUED,
            degraded=False,
            degradation_reasons=(),
            trigger_context=trigger_context,
            summary={},
            error_code=None,
            error_message=None,
            requested_by=request.requested_by,
            created_at=now,
            started_at=None,
            finished_at=None,
            lock_version=1,
        )
        task = DataTaskRun(
            id=task_id,
            run_id=run.id,
            run_partition_id=None,
            task_key=TaskKey("plan_partitions"),
            task_kind=DataTaskKind.PLAN_PARTITIONS,
            sequence=1,
            idempotency_key=f"run:{run.id}:plan_partitions",
            dependency_keys=(),
            input_refs=request.frozen_input_refs,
            output_refs=(),
            checkpoint=None,
            status=TaskStatus.READY,
            error_code=None,
            error_message=None,
            created_at=now,
            started_at=None,
            finished_at=None,
            next_retry_at=None,
            lock_version=1,
        )
        event = DataOutboxEvent(
            id=event_id,
            aggregate_type=OutboxAggregateType.DATA_RUN,
            aggregate_id=run.id,
            event_type=OutboxEventType.DATA_RUN_QUEUED,
            event_version=1,
            payload={
                "run_id": run.id,
                "data_asset_id": run.data_asset_id,
                "request_hash": str(run.request_hash),
                "scope_hash": str(run.scope_hash),
                "initial_task_ids": [task.id],
            },
            payload_hash=None,
            status=OutboxEventStatus.PENDING,
            available_at=now,
            claimed_by=None,
            claim_expires_at=None,
            published_at=None,
            attempt_count=0,
            last_error_code=None,
            created_at=now,
            lock_version=1,
        )
        unit_of_work.data_runs.add(run)
        unit_of_work.flush()
        unit_of_work.data_task_runs.add_many((task,))
        unit_of_work.outbox_events.append(event)
        unit_of_work.control_audits.append(
            ControlAuditEvent(
                id=str(uuid5(NAMESPACE_URL, f"data-run:{run.id}:created")),
                resource_type=ControlAuditResourceType.DATA_RUN,
                resource_id=run.id,
                action=(
                    ControlAuditAction.RUN_RETRIED
                    if run.parent_run_id is not None
                    else ControlAuditAction.RUN_CREATED
                ),
                actor=request.requested_by,
                reason=request.reason or "创建数据运行。",
                changes={
                    "asset_id": run.data_asset_id,
                    "parent_run_id": run.parent_run_id,
                    "request_hash": run.request_hash.value,
                    "trigger_origin": run.trigger_origin.value,
                },
                occurred_at=now,
            )
        )
        return CreateRunResult(run=run, initial_task=task, outbox_event=event, reused=False)

    def _resolve_automation(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        request: RunRequest,
        asset_id: str,
        contract_id: str,
        source_policy_id: str,
        quality_policy_id: str,
    ) -> AutomationPolicy | None:
        if request.automation is None:
            return None
        policy = unit_of_work.automation_policies.get_revision(
            request.automation.policy_key,
            request.automation.revision,
        )
        if (
            policy is None
            or policy.status is not AutomationPolicyStatus.ENABLED
            or policy.data_asset_id != asset_id
            or policy.data_contract_id != contract_id
            or policy.source_selection_policy_id != source_policy_id
            or policy.quality_policy_version_id != quality_policy_id
            or policy.selection_mode is not request.selection_mode
            or policy.run_target is not request.run_target
        ):
            raise RunResolutionError("AutomationPolicy revision 不存在、未启用或上下文不匹配。")
        return policy

    def _existing_result(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        run: DataRun,
        *,
        request_hash: ContentHash,
    ) -> CreateRunResult:
        if run.request_hash != request_hash:
            raise RunIdempotencyConflictError("幂等键已被不同 RunRequest 占用。")
        tasks = tuple(unit_of_work.data_task_runs.list_for_run(run.id))
        event = unit_of_work.outbox_events.get_for_aggregate(
            run.id,
            OutboxEventType.DATA_RUN_QUEUED.value,
            1,
        )
        if len(tasks) != 1 or event is None:
            raise RunCreationError("既有 Run 缺少唯一初始 TaskRun 或 queued outbox 证据。")
        return CreateRunResult(
            run=run,
            initial_task=tasks[0],
            outbox_event=event,
            reused=True,
        )

    def _read_concurrent_winner(
        self,
        *,
        namespace: str,
        idempotency_key: str,
        request_hash: ContentHash,
    ) -> CreateRunResult:
        with self._unit_of_work_factory() as unit_of_work:
            run = unit_of_work.data_runs.get_by_idempotency(namespace, idempotency_key)
            if run is None:
                raise DataConcurrencyError("Run 创建事务冲突且未发现幂等胜者。")
            return self._existing_result(
                unit_of_work,
                run,
                request_hash=request_hash,
            )

    @staticmethod
    def _idempotency_namespace(request: RunRequest) -> str:
        if request.automation is None:
            return f"manual:{request.requested_by}:{request.asset_key.value}"
        return f"automation:{request.automation.policy_key.value}:{request.automation.revision}"
