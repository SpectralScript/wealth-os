"""Automation 与 Run 控制面的 HTTP 无关应用边界。"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.application.data.catalog_access import (
    CatalogPage,
    CatalogPageRequest,
    CatalogPrincipal,
)
from app.application.data.commands.automation import (
    AutomationEvaluationResult,
    AutomationPolicyEvaluator,
    AutomationScheduleCalculator,
    MarketCalendarReader,
)
from app.application.data.commands.runs import (
    RunCreator,
    RunRequest,
)
from app.application.data.commands.task_execution import (
    TaskExecutionCoordinator,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetKey,
    AutomationCatchupMode,
    AutomationCatchupPolicy,
    AutomationFiring,
    AutomationOverlapPolicy,
    AutomationPolicy,
    AutomationPolicyKey,
    AutomationPolicyStatus,
    AutomationTrigger,
    AutomationTriggerType,
    ControlAuditAction,
    ControlAuditEvent,
    ControlAuditResourceType,
    DataExecutionAttempt,
    DataRun,
    DataScope,
    DataTaskRun,
    PartitionKey,
    ReleaseChannel,
    RunPartition,
    RunState,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
    to_canonical_value,
    validate_automation_policy_references,
)

_VIEW_ROLES = frozenset({"viewer", "researcher", "operator", "trader", "admin"})
_RUN_CREATE_ROLES = frozenset({"researcher", "operator", "trader", "admin"})
_RUN_OPERATE_ROLES = frozenset({"operator", "trader", "admin"})
_AUTOMATION_WRITE_ROLES = frozenset({"operator", "admin"})


class DataOperationsError(RuntimeError):
    """Automation/Run 控制面的稳定应用错误基类。"""


class DataOperationsNotFoundError(DataOperationsError):
    """目标 AutomationPolicy、DataAsset 或 DataRun 不存在。"""


class DataOperationsValidationError(DataOperationsError):
    """请求字段、游标或字段组合无效。"""


class DataOperationsPermissionDeniedError(DataOperationsError):
    """当前主体没有执行目标动作的权限。"""


class DataOperationsStateError(DataOperationsError):
    """请求与 Automation/Run 当前状态不一致。"""


class DataOperationsConcurrencyError(DataOperationsError):
    """乐观锁或幂等身份发生冲突。"""


class DataOperationsServiceUnavailableError(DataOperationsError):
    """目标自动化依赖的本地运行时能力尚未配置。"""


@dataclass(frozen=True, slots=True)
class AutomationPolicyFilter:
    asset_key: str | None = None
    status: str | None = None
    trigger_type: str | None = None
    search: str | None = None


@dataclass(frozen=True, slots=True)
class DataRunFilter:
    asset_key: str | None = None
    status: str | None = None
    trigger_origin: str | None = None


@dataclass(frozen=True, slots=True)
class CreateAutomationPolicyRequest:
    policy_key: str
    asset_key: str
    name: str
    trigger_type: str
    trigger_config: Mapping[str, object]
    selection_mode: str
    run_target: str
    scope_template: Mapping[str, object]
    release_channel: str | None
    priority: int
    overlap_policy: str
    catchup_mode: str
    max_catchup_runs: int
    max_lookback_seconds: int
    max_concurrent_runs: int
    reason: str


@dataclass(frozen=True, slots=True)
class UpdateAutomationPolicyRequest:
    expected_lock_version: int
    reason: str
    status: str | None = None
    name: str | None = None
    trigger_type: str | None = None
    trigger_config: Mapping[str, object] | None = None
    selection_mode: str | None = None
    run_target: str | None = None
    scope_template: Mapping[str, object] | None = None
    release_channel: str | None = None
    release_channel_set: bool = False
    priority: int | None = None
    overlap_policy: str | None = None
    catchup_mode: str | None = None
    max_catchup_runs: int | None = None
    max_lookback_seconds: int | None = None
    max_concurrent_runs: int | None = None


@dataclass(frozen=True, slots=True)
class CreateManualRunRequest:
    selection_mode: str
    run_target: str
    scope_start: datetime
    scope_end: datetime
    partitions: tuple[Mapping[str, str], ...] = ()
    entity_ids: tuple[str, ...] = ()
    source_id: str | None = None
    frozen_input_refs: tuple[str, ...] = ()
    release_channel: str | None = None
    execution_budget: Mapping[str, object] | None = None
    reason: str = "手工创建数据运行。"


@dataclass(frozen=True, slots=True)
class RetryDataRunRequest:
    reason: str


@dataclass(frozen=True, slots=True)
class CancelDataRunRequest:
    reason: str


@dataclass(frozen=True, slots=True)
class TriggerAutomationPolicyRequest:
    reason: str


@dataclass(frozen=True, slots=True)
class ControlAuditRead:
    id: str
    action: str
    actor: str
    reason: str
    changes: Mapping[str, object]
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class AutomationFiringRead:
    id: str
    firing_key: str
    scheduled_for: datetime
    evaluated_at: datetime
    outcome: str
    reason_code: str
    run_id: str | None


@dataclass(frozen=True, slots=True)
class AutomationPolicyRead:
    id: str
    policy_key: str
    revision: int
    asset_key: str
    name: str
    status: str
    trigger_type: str
    trigger_config: Mapping[str, object]
    selection_mode: str
    run_target: str
    scope_template: Mapping[str, object]
    release_channel: str | None
    priority: int
    overlap_policy: str
    catchup_mode: str
    max_catchup_runs: int
    max_lookback_seconds: int
    max_concurrent_runs: int
    next_fire_at: datetime | None
    last_fire_at: datetime | None
    lock_version: int
    created_by: str
    created_at: datetime
    updated_at: datetime
    allowed_actions: tuple[str, ...]
    recent_firings: tuple[AutomationFiringRead, ...] = ()
    recent_audits: tuple[ControlAuditRead, ...] = ()


@dataclass(frozen=True, slots=True)
class ExecutionAttemptRead:
    id: str
    task_run_id: str
    attempt_number: int
    status: str
    queue_name: str
    worker_id: str
    lease_acquired_at: datetime
    lease_expires_at: datetime
    heartbeat_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    exit_code: int | None
    exit_reason: str | None
    error_code: str | None
    error_message: str | None
    resource_usage: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class DataTaskRunRead:
    id: str
    run_partition_id: str | None
    task_key: str
    task_kind: str
    sequence: int
    status: str
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    next_retry_at: datetime | None
    attempts: tuple[ExecutionAttemptRead, ...] = ()


@dataclass(frozen=True, slots=True)
class RunPartitionRead:
    id: str
    logical_partition_key: str
    partition_key: Mapping[str, str]
    status: str
    source_id: str | None
    source_stream_id: str | None
    attempt_count: int
    raw_count: int
    row_count: int
    byte_count: int
    error_code: str | None
    error_message: str | None


@dataclass(frozen=True, slots=True)
class DataRunRead:
    id: str
    asset_key: str
    trigger_origin: str
    selection_mode: str
    run_target: str
    status: str
    degraded: bool
    degradation_reasons: tuple[str, ...]
    scope: Mapping[str, object]
    parent_run_id: str | None
    automation_policy_id: str | None
    automation_policy_revision: int | None
    summary: Mapping[str, object]
    error_code: str | None
    error_message: str | None
    requested_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lock_version: int
    allowed_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DataRunDetailRead:
    run: DataRunRead
    tasks: tuple[DataTaskRunRead, ...]
    partitions: tuple[RunPartitionRead, ...]
    recent_audits: tuple[ControlAuditRead, ...]


@dataclass(frozen=True, slots=True)
class AcceptedDataRunRead:
    run: DataRunRead | None
    reused: bool
    firing: AutomationFiringRead | None = None


class DataOperationsService:
    """集中承载 Automation/Run 权限、状态机、审计、分页和 DTO。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        market_calendar_reader: MarketCalendarReader | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))
        self._market_calendar_reader = market_calendar_reader
        self._schedule = AutomationScheduleCalculator(market_calendar_reader)
        self._run_creator = RunCreator(
            unit_of_work_factory,
            clock=self._clock,
            id_factory=self._id_factory,
        )
        self._task_execution = TaskExecutionCoordinator(
            unit_of_work_factory,
            clock=self._clock,
            id_factory=self._id_factory,
        )
        self._automation_evaluator = AutomationPolicyEvaluator(
            unit_of_work_factory,
            market_calendar_reader=market_calendar_reader,
            clock=self._clock,
            id_factory=self._id_factory,
        )

    def list_automations(
        self,
        filters: AutomationPolicyFilter,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
    ) -> CatalogPage[AutomationPolicyRead]:
        self._require(principal, _VIEW_ROLES, "查看自动化政策")
        self._validate_automation_filters(filters)
        with self._unit_of_work_factory() as unit_of_work:
            policies = tuple(unit_of_work.automation_policies.list_latest())
            assets = {item.id: item for item in unit_of_work.data_assets.list_all()}
        search = None if filters.search is None else filters.search.strip().lower()
        if filters.search is not None and not search:
            raise DataOperationsValidationError("search 不能为空字符串。")
        reads = tuple(
            self._automation_read(policy, assets[policy.data_asset_id].asset_key.value, principal)
            for policy in policies
            if policy.data_asset_id in assets
            and (
                filters.asset_key is None
                or assets[policy.data_asset_id].asset_key.value == filters.asset_key
            )
            and (filters.status is None or policy.status.value == filters.status)
            and (
                filters.trigger_type is None
                or policy.trigger.trigger_type.value == filters.trigger_type
            )
            and (
                search is None
                or search in f"{policy.policy_key.value} {policy.name}".lower()
            )
        )
        return self._page_by_key(
            reads,
            page=page,
            resource="automations",
            filters=filters,
            key=lambda item: item.policy_key,
        )

    def get_automation(
        self,
        policy_key: str,
        principal: CatalogPrincipal,
    ) -> AutomationPolicyRead:
        self._require(principal, _VIEW_ROLES, "查看自动化政策")
        key = self._policy_key(policy_key)
        with self._unit_of_work_factory() as unit_of_work:
            revisions = tuple(unit_of_work.automation_policies.list_revisions(key))
            if not revisions:
                raise DataOperationsNotFoundError("AutomationPolicy 不存在。")
            policy = revisions[-1]
            asset = unit_of_work.data_assets.get(policy.data_asset_id)
            if asset is None:
                raise DataOperationsStateError("AutomationPolicy 引用的 DataAsset 不存在。")
            firings = tuple(
                unit_of_work.automation_firings.list_for_policy(
                    policy.id,
                    policy.revision,
                    limit=20,
                )
            )
            audits = tuple(
                unit_of_work.control_audits.list_for_resource(
                    ControlAuditResourceType.AUTOMATION_POLICY.value,
                    policy.policy_key.value,
                    limit=20,
                )
            )
        return replace(
            self._automation_read(policy, asset.asset_key.value, principal),
            recent_firings=tuple(self._firing_read(item) for item in firings),
            recent_audits=tuple(self._audit_read(item) for item in audits),
        )

    def create_automation(
        self,
        request: CreateAutomationPolicyRequest,
        principal: CatalogPrincipal,
    ) -> AutomationPolicyRead:
        self._require(principal, _AUTOMATION_WRITE_ROLES, "创建自动化政策")
        now = self._now()
        reason = self._reason(request.reason)
        key = self._policy_key(request.policy_key)
        try:
            with self._unit_of_work_factory() as unit_of_work:
                asset = unit_of_work.data_assets.get_by_key(self._asset_key(request.asset_key))
                if asset is None:
                    raise DataOperationsNotFoundError("DataAsset 不存在。")
                contract = unit_of_work.data_contracts.get_active(asset.asset_key)
                if contract is None:
                    raise DataOperationsStateError("DataAsset 没有 active DataContract。")
                source_policy = unit_of_work.source_selection_policies.get_active(contract.id)
                quality_policy = unit_of_work.quality_policy_versions.get_active(contract.id)
                if source_policy is None or quality_policy is None:
                    raise DataOperationsStateError("DataAsset 缺少 active 来源或质量政策。")
                revisions = tuple(unit_of_work.automation_policies.list_revisions(key))
                revision = 1 if not revisions else revisions[-1].revision + 1
                policy = AutomationPolicy(
                    id=self._id_factory(),
                    policy_key=key,
                    revision=revision,
                    data_asset_id=asset.id,
                    data_contract_id=contract.id,
                    source_selection_policy_id=source_policy.id,
                    quality_policy_version_id=quality_policy.id,
                    name=request.name,
                    status=AutomationPolicyStatus.DRAFT,
                    trigger=AutomationTrigger(
                        AutomationTriggerType(request.trigger_type),
                        request.trigger_config,
                    ),
                    selection_mode=SelectionMode(request.selection_mode),
                    run_target=RunTarget(request.run_target),
                    scope_template=request.scope_template,
                    release_channel=(
                        None
                        if request.release_channel is None
                        else ReleaseChannel(request.release_channel)
                    ),
                    priority=request.priority,
                    overlap_policy=AutomationOverlapPolicy(request.overlap_policy),
                    catchup_policy=AutomationCatchupPolicy(
                        mode=AutomationCatchupMode(request.catchup_mode),
                        max_catchup_runs=request.max_catchup_runs,
                        max_lookback_seconds=request.max_lookback_seconds,
                    ),
                    max_concurrent_runs=request.max_concurrent_runs,
                    created_by=principal.subject,
                    created_at=now,
                    updated_at=now,
                    next_fire_at=None,
                    last_fire_at=None,
                    lock_version=1,
                )
                unit_of_work.automation_policies.add_revision(policy)
                self._append_automation_audit(
                    unit_of_work,
                    policy,
                    action=ControlAuditAction.AUTOMATION_CREATED,
                    actor=principal.subject,
                    reason=reason,
                    changes={"revision": policy.revision, "status": policy.status.value},
                    occurred_at=now,
                )
                unit_of_work.commit()
                return self._automation_read(policy, asset.asset_key.value, principal)
        except DataConcurrencyError as exc:
            raise DataOperationsConcurrencyError(
                "AutomationPolicy revision 已被并发创建。"
            ) from exc
        except (TypeError, ValueError) as exc:
            raise DataOperationsValidationError(str(exc)) from exc

    def update_automation(
        self,
        policy_key: str,
        request: UpdateAutomationPolicyRequest,
        principal: CatalogPrincipal,
    ) -> AutomationPolicyRead:
        self._require(principal, _AUTOMATION_WRITE_ROLES, "修改自动化政策")
        key = self._policy_key(policy_key)
        reason = self._reason(request.reason)
        now = self._now()
        definition_fields = {
            "name": request.name,
            "trigger_type": request.trigger_type,
            "trigger_config": request.trigger_config,
            "selection_mode": request.selection_mode,
            "run_target": request.run_target,
            "scope_template": request.scope_template,
            "priority": request.priority,
            "overlap_policy": request.overlap_policy,
            "catchup_mode": request.catchup_mode,
            "max_catchup_runs": request.max_catchup_runs,
            "max_lookback_seconds": request.max_lookback_seconds,
            "max_concurrent_runs": request.max_concurrent_runs,
        }
        has_definition_change = request.release_channel_set or any(
            value is not None for value in definition_fields.values()
        )
        if request.status is not None and has_definition_change:
            raise DataOperationsValidationError("一次 PATCH 不能同时修改定义和生命周期状态。")
        if request.status is None and not has_definition_change:
            raise DataOperationsValidationError("PATCH 至少需要一个实际变更。")
        try:
            with self._unit_of_work_factory() as unit_of_work:
                revisions = tuple(unit_of_work.automation_policies.list_revisions(key))
                if not revisions:
                    raise DataOperationsNotFoundError("AutomationPolicy 不存在。")
                policy = revisions[-1]
                if policy.lock_version != request.expected_lock_version:
                    raise DataOperationsConcurrencyError("AutomationPolicy lock_version 已变化。")
                asset = unit_of_work.data_assets.get(policy.data_asset_id)
                if asset is None:
                    raise DataOperationsStateError("AutomationPolicy 引用的 DataAsset 不存在。")
                original = policy
                changes: Mapping[str, object]
                if has_definition_change:
                    if policy.status is not AutomationPolicyStatus.DRAFT:
                        raise DataOperationsStateError("只有 draft AutomationPolicy 可修改定义。")
                    trigger_type = (
                        policy.trigger.trigger_type
                        if request.trigger_type is None
                        else AutomationTriggerType(request.trigger_type)
                    )
                    trigger_config = (
                        policy.trigger.config
                        if request.trigger_config is None
                        else request.trigger_config
                    )
                    catchup = AutomationCatchupPolicy(
                        mode=(
                            policy.catchup_policy.mode
                            if request.catchup_mode is None
                            else AutomationCatchupMode(request.catchup_mode)
                        ),
                        max_catchup_runs=(
                            policy.catchup_policy.max_catchup_runs
                            if request.max_catchup_runs is None
                            else request.max_catchup_runs
                        ),
                        max_lookback_seconds=(
                            policy.catchup_policy.max_lookback_seconds
                            if request.max_lookback_seconds is None
                            else request.max_lookback_seconds
                        ),
                    )
                    policy = replace(
                        policy,
                        name=request.name or policy.name,
                        trigger=AutomationTrigger(trigger_type, trigger_config),
                        selection_mode=(
                            policy.selection_mode
                            if request.selection_mode is None
                            else SelectionMode(request.selection_mode)
                        ),
                        run_target=(
                            policy.run_target
                            if request.run_target is None
                            else RunTarget(request.run_target)
                        ),
                        scope_template=(
                            policy.scope_template
                            if request.scope_template is None
                            else request.scope_template
                        ),
                        release_channel=(
                            policy.release_channel
                            if not request.release_channel_set
                            else (
                                None
                                if request.release_channel is None
                                else ReleaseChannel(request.release_channel)
                            )
                        ),
                        priority=(
                            policy.priority if request.priority is None else request.priority
                        ),
                        overlap_policy=(
                            policy.overlap_policy
                            if request.overlap_policy is None
                            else AutomationOverlapPolicy(request.overlap_policy)
                        ),
                        catchup_policy=catchup,
                        max_concurrent_runs=(
                            policy.max_concurrent_runs
                            if request.max_concurrent_runs is None
                            else request.max_concurrent_runs
                        ),
                        updated_at=now,
                        lock_version=policy.lock_version + 1,
                        definition_hash=None,
                    )
                    if not unit_of_work.automation_policies.update_draft(
                        policy,
                        expected_lock_version=original.lock_version,
                    ):
                        raise DataOperationsConcurrencyError(
                            "AutomationPolicy draft 已被并发修改。"
                        )
                    action = ControlAuditAction.AUTOMATION_UPDATED
                    changes = {
                        "changed_fields": tuple(
                            sorted(
                                name
                                for name, value in definition_fields.items()
                                if value is not None
                            )
                        )
                        + (("release_channel",) if request.release_channel_set else ()),
                    }
                else:
                    assert request.status is not None
                    target = AutomationPolicyStatus(request.status)
                    next_fire_at = (
                        self._initial_fire_at(policy, after=now)
                        if target is AutomationPolicyStatus.ENABLED
                        else None
                    )
                    policy = policy.transition(
                        target,
                        occurred_at=now,
                        next_fire_at=next_fire_at,
                    )
                    if target is AutomationPolicyStatus.ENABLED:
                        contract = unit_of_work.data_contracts.get_active(asset.asset_key)
                        source_policy = unit_of_work.source_selection_policies.get_active(
                            policy.data_contract_id
                        )
                        quality_policy = unit_of_work.quality_policy_versions.get_active(
                            policy.data_contract_id
                        )
                        if (
                            contract is None
                            or source_policy is None
                            or quality_policy is None
                        ):
                            raise DataOperationsStateError(
                                "启用前无法解析 active 契约、来源或质量政策。"
                            )
                        validate_automation_policy_references(
                            policy,
                            asset=asset,
                            contract=contract,
                            source_selection_policy=source_policy,
                            quality_policy=quality_policy,
                        )
                    if not unit_of_work.automation_policies.update_runtime(
                        policy,
                        expected_lock_version=original.lock_version,
                    ):
                        raise DataOperationsConcurrencyError(
                            "AutomationPolicy 状态已被并发修改。"
                        )
                    action = ControlAuditAction.AUTOMATION_STATUS_CHANGED
                    changes = {
                        "from_status": original.status.value,
                        "to_status": policy.status.value,
                    }
                self._append_automation_audit(
                    unit_of_work,
                    policy,
                    action=action,
                    actor=principal.subject,
                    reason=reason,
                    changes=changes,
                    occurred_at=now,
                )
                unit_of_work.commit()
                return self._automation_read(policy, asset.asset_key.value, principal)
        except DataOperationsError:
            raise
        except DataConcurrencyError as exc:
            raise DataOperationsConcurrencyError("AutomationPolicy 更新发生并发冲突。") from exc
        except (TypeError, ValueError) as exc:
            raise DataOperationsStateError(str(exc)) from exc

    def trigger_automation(
        self,
        policy_key: str,
        request: TriggerAutomationPolicyRequest,
        principal: CatalogPrincipal,
        *,
        idempotency_key: str,
    ) -> AcceptedDataRunRead:
        self._require(principal, _AUTOMATION_WRITE_ROLES, "立即触发自动化政策")
        key = self._policy_key(policy_key)
        with self._unit_of_work_factory() as unit_of_work:
            revisions = tuple(unit_of_work.automation_policies.list_revisions(key))
            if not revisions:
                raise DataOperationsNotFoundError("AutomationPolicy 不存在。")
            revision = revisions[-1].revision
        result = self._automation_evaluator.trigger_now(
            key,
            revision,
            requested_by=principal.subject,
            idempotency_key=self._idempotency_key(idempotency_key),
            reason=self._reason(request.reason),
        )
        return self._accepted_automation_result(result, principal)

    def create_manual_run(
        self,
        asset_key: str,
        request: CreateManualRunRequest,
        principal: CatalogPrincipal,
        *,
        idempotency_key: str,
    ) -> AcceptedDataRunRead:
        self._require(principal, _RUN_CREATE_ROLES, "创建手工数据运行")
        key = self._asset_key(asset_key)
        with self._unit_of_work_factory() as unit_of_work:
            asset = unit_of_work.data_assets.get_by_key(key)
            if asset is None:
                raise DataOperationsNotFoundError("DataAsset 不存在。")
            contract = unit_of_work.data_contracts.get_active(key)
            if contract is None:
                raise DataOperationsStateError("DataAsset 没有 active DataContract。")
            source_policy = unit_of_work.source_selection_policies.get_active(contract.id)
            quality_policy = unit_of_work.quality_policy_versions.get_active(contract.id)
            if source_policy is None or quality_policy is None:
                raise DataOperationsStateError("DataAsset 缺少 active 来源或质量政策。")
        try:
            run_target = RunTarget(request.run_target)
            release_channel = (
                None
                if request.release_channel is None
                else ReleaseChannel(request.release_channel)
            )
            if (run_target in {RunTarget.END_TO_END, RunTarget.PUBLISH_EXISTING}) != (
                release_channel is not None
            ):
                raise DataOperationsValidationError(
                    "发布型 run_target 必须且仅能声明 release_channel。"
                )
            scope = DataScope(
                time_range=TimeRange(request.scope_start, request.scope_end),
                partitions=tuple(PartitionKey(item) for item in request.partitions),
                entity_ids=request.entity_ids,
            )
            result = self._run_creator.create(
                RunRequest(
                    asset_key=key,
                    contract_version=contract.version,
                    source_selection_policy_version=source_policy.version,
                    quality_policy_version=quality_policy.version,
                    trigger_origin=TriggerOrigin.MANUAL,
                    selection_mode=SelectionMode(request.selection_mode),
                    run_target=run_target,
                    scope=scope,
                    idempotency_key=self._idempotency_key(idempotency_key),
                    requested_by=principal.subject,
                    source_id=request.source_id,
                    frozen_input_refs=request.frozen_input_refs,
                    trigger_context={
                        "release_channel": (
                            None if release_channel is None else release_channel.value
                        )
                    },
                    execution_budget=request.execution_budget or {},
                    reason=self._reason(request.reason),
                )
            )
        except (TypeError, ValueError) as exc:
            raise DataOperationsValidationError(str(exc)) from exc
        return AcceptedDataRunRead(
            run=self._run_read(result.run, asset_key, principal),
            reused=result.reused,
        )

    def list_runs(
        self,
        filters: DataRunFilter,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
    ) -> CatalogPage[DataRunRead]:
        self._require(principal, _VIEW_ROLES, "查看数据运行")
        if filters.status is not None:
            try:
                RunStatus(filters.status)
            except ValueError:
                raise DataOperationsValidationError("status 不是有效 RunStatus。") from None
        if filters.trigger_origin is not None:
            try:
                TriggerOrigin(filters.trigger_origin)
            except ValueError:
                raise DataOperationsValidationError("trigger_origin 无效。") from None
        fingerprint = self._fingerprint(filters)
        before_created_at: datetime | None = None
        before_id: str | None = None
        if page.cursor is not None:
            after = self._decode_cursor(
                page.cursor,
                resource="runs",
                fingerprint=fingerprint,
            )
            try:
                time_value, before_id = after.rsplit("|", 1)
                before_created_at = datetime.fromisoformat(time_value)
            except ValueError:
                raise DataOperationsValidationError("run cursor 格式无效。") from None
        with self._unit_of_work_factory() as unit_of_work:
            asset = (
                None
                if filters.asset_key is None
                else unit_of_work.data_assets.get_by_key(self._asset_key(filters.asset_key))
            )
            if filters.asset_key is not None and asset is None:
                raise DataOperationsNotFoundError("筛选 DataAsset 不存在。")
            rows = tuple(
                unit_of_work.data_runs.list_page(
                    data_asset_id=None if asset is None else asset.id,
                    status=filters.status,
                    trigger_origin=filters.trigger_origin,
                    before_created_at=before_created_at,
                    before_id=before_id,
                    limit=page.limit + 1,
                )
            )
            total = unit_of_work.data_runs.count_filtered(
                data_asset_id=None if asset is None else asset.id,
                status=filters.status,
                trigger_origin=filters.trigger_origin,
            )
            assets = {item.id: item for item in unit_of_work.data_assets.list_all()}
        selected = rows[: page.limit]
        next_cursor = None
        if len(rows) > page.limit and selected:
            last = selected[-1]
            next_cursor = self._encode_cursor(
                resource="runs",
                fingerprint=fingerprint,
                after=f"{last.created_at.isoformat()}|{last.id}",
            )
        return CatalogPage(
            items=tuple(
                self._run_read(item, assets[item.data_asset_id].asset_key.value, principal)
                for item in selected
            ),
            total=total,
            next_cursor=next_cursor,
        )

    def get_run(
        self,
        run_id: str,
        principal: CatalogPrincipal,
    ) -> DataRunDetailRead:
        self._require(principal, _VIEW_ROLES, "查看数据运行")
        with self._unit_of_work_factory() as unit_of_work:
            run = unit_of_work.data_runs.get(run_id)
            if run is None:
                raise DataOperationsNotFoundError("DataRun 不存在。")
            asset = unit_of_work.data_assets.get(run.data_asset_id)
            if asset is None:
                raise DataOperationsStateError("DataRun 引用的 DataAsset 不存在。")
            tasks = tuple(unit_of_work.data_task_runs.list_for_run(run.id))
            attempts = tuple(unit_of_work.execution_attempts.list_for_run(run.id))
            partitions = tuple(unit_of_work.run_partitions.list_for_run(run.id))
            audits = tuple(
                unit_of_work.control_audits.list_for_resource(
                    ControlAuditResourceType.DATA_RUN.value,
                    run.id,
                    limit=20,
                )
            )
        attempts_by_task: dict[str, list[ExecutionAttemptRead]] = {}
        for attempt in attempts:
            attempts_by_task.setdefault(attempt.task_run_id, []).append(
                self._attempt_read(attempt)
            )
        return DataRunDetailRead(
            run=self._run_read(run, asset.asset_key.value, principal),
            tasks=tuple(
                self._task_read(task, tuple(attempts_by_task.get(task.id, ())))
                for task in tasks
            ),
            partitions=tuple(self._partition_read(item) for item in partitions),
            recent_audits=tuple(self._audit_read(item) for item in audits),
        )

    def cancel_run(
        self,
        run_id: str,
        request: CancelDataRunRequest,
        principal: CatalogPrincipal,
    ) -> DataRunDetailRead:
        with self._unit_of_work_factory() as unit_of_work:
            run = unit_of_work.data_runs.get(run_id)
            if run is None:
                raise DataOperationsNotFoundError("DataRun 不存在。")
        self._require_run_operator(principal, run, "取消数据运行")
        self._task_execution.cancel_run(
            run_id,
            requested_by=principal.subject,
            reason=self._reason(request.reason),
        )
        return self.get_run(run_id, principal)

    def retry_run(
        self,
        run_id: str,
        request: RetryDataRunRequest,
        principal: CatalogPrincipal,
        *,
        idempotency_key: str,
    ) -> AcceptedDataRunRead:
        with self._unit_of_work_factory() as unit_of_work:
            parent = unit_of_work.data_runs.get(run_id)
            if parent is None:
                raise DataOperationsNotFoundError("DataRun 不存在。")
            self._require_run_operator(principal, parent, "重跑数据运行")
            if not RunState(
                status=parent.status,
                degraded=parent.degraded,
                degradation_reasons=parent.degradation_reasons,
            ).can_rerun:
                raise DataOperationsStateError("当前 DataRun 状态不允许重跑。")
            asset = unit_of_work.data_assets.get(parent.data_asset_id)
            if asset is None:
                raise DataOperationsStateError("DataRun 引用的 DataAsset 不存在。")
            contract = unit_of_work.data_contracts.get_active(asset.asset_key)
            source_policy = (
                None
                if contract is None
                else unit_of_work.source_selection_policies.get_active(contract.id)
            )
            quality_policy = (
                None
                if contract is None
                else unit_of_work.quality_policy_versions.get_active(contract.id)
            )
            if (
                contract is None
                or contract.id != parent.data_contract_id
                or source_policy is None
                or source_policy.id != parent.source_selection_policy_id
                or quality_policy is None
                or quality_policy.id != parent.quality_policy_version_id
            ):
                raise DataOperationsStateError("原 Run 冻结版本已不是当前 active 控制面。")
        execution_budget = parent.trigger_context.get("execution_budget", {})
        if not isinstance(execution_budget, Mapping):
            raise DataOperationsStateError("原 Run 的 execution_budget 证据格式无效。")
        result = self._run_creator.create(
            RunRequest(
                asset_key=asset.asset_key,
                contract_version=contract.version,
                source_selection_policy_version=source_policy.version,
                quality_policy_version=quality_policy.version,
                trigger_origin=TriggerOrigin.MANUAL,
                selection_mode=parent.selection_mode,
                run_target=parent.run_target,
                scope=parent.scope,
                idempotency_key=self._idempotency_key(idempotency_key),
                requested_by=principal.subject,
                source_id=None,
                frozen_input_refs=parent.frozen_input_refs,
                parent_run_id=parent.id,
                trigger_context={
                    "release_channel": parent.trigger_context.get("release_channel"),
                    "retry_of": parent.id,
                },
                execution_budget=execution_budget,
                reason=self._reason(request.reason),
            )
        )
        return AcceptedDataRunRead(
            run=self._run_read(result.run, asset.asset_key.value, principal),
            reused=result.reused,
        )

    def _initial_fire_at(self, policy: AutomationPolicy, *, after: datetime) -> datetime | None:
        if policy.trigger.trigger_type is not AutomationTriggerType.MARKET_CALENDAR:
            return self._schedule.initial_fire_at(policy.trigger, after=after)
        if self._market_calendar_reader is None:
            raise DataOperationsServiceUnavailableError(
                "market_calendar 自动化缺少已发布日历读取端口。"
            )
        occurrence = self._market_calendar_reader.next_occurrence(policy, after=after)
        if occurrence is None:
            raise DataOperationsStateError("已发布交易日历中没有下一次触发事件。")
        return occurrence.scheduled_for

    @staticmethod
    def _automation_read(
        policy: AutomationPolicy,
        asset_key: str,
        principal: CatalogPrincipal,
    ) -> AutomationPolicyRead:
        actions = ["view"]
        if principal.roles & _AUTOMATION_WRITE_ROLES:
            if policy.status is AutomationPolicyStatus.DRAFT:
                actions.extend(("edit", "enable", "disable"))
            elif policy.status is AutomationPolicyStatus.ENABLED:
                actions.extend(("pause", "disable", "trigger"))
            elif policy.status is AutomationPolicyStatus.PAUSED:
                actions.extend(("enable", "disable"))
        return AutomationPolicyRead(
            id=policy.id,
            policy_key=policy.policy_key.value,
            revision=policy.revision,
            asset_key=asset_key,
            name=policy.name,
            status=policy.status.value,
            trigger_type=policy.trigger.trigger_type.value,
            trigger_config=_plain_mapping(policy.trigger.config),
            selection_mode=policy.selection_mode.value,
            run_target=policy.run_target.value,
            scope_template=_plain_mapping(policy.scope_template),
            release_channel=(
                None if policy.release_channel is None else policy.release_channel.value
            ),
            priority=policy.priority,
            overlap_policy=policy.overlap_policy.value,
            catchup_mode=policy.catchup_policy.mode.value,
            max_catchup_runs=policy.catchup_policy.max_catchup_runs,
            max_lookback_seconds=policy.catchup_policy.max_lookback_seconds,
            max_concurrent_runs=policy.max_concurrent_runs,
            next_fire_at=policy.next_fire_at,
            last_fire_at=policy.last_fire_at,
            lock_version=policy.lock_version,
            created_by=policy.created_by,
            created_at=policy.created_at,
            updated_at=policy.updated_at,
            allowed_actions=tuple(actions),
        )

    @staticmethod
    def _run_read(
        run: DataRun,
        asset_key: str,
        principal: CatalogPrincipal,
    ) -> DataRunRead:
        state = RunState(
            status=run.status,
            degraded=run.degraded,
            degradation_reasons=run.degradation_reasons,
        )
        actions = ["view"]
        owns_manual = (
            "researcher" in principal.roles
            and run.trigger_origin is TriggerOrigin.MANUAL
            and run.requested_by == principal.subject
        )
        can_operate = bool(principal.roles & _RUN_OPERATE_ROLES) or owns_manual
        if can_operate and state.can_cancel:
            actions.append("cancel")
        if can_operate and state.can_rerun:
            actions.append("retry")
        return DataRunRead(
            id=run.id,
            asset_key=asset_key,
            trigger_origin=run.trigger_origin.value,
            selection_mode=run.selection_mode.value,
            run_target=run.run_target.value,
            status=run.status.value,
            degraded=run.degraded,
            degradation_reasons=run.degradation_reasons,
            scope={
                "time_range": {
                    "start": run.scope.time_range.start,
                    "end": run.scope.time_range.end,
                },
                "partitions": tuple(
                    dict(item.dimensions) for item in run.scope.partitions
                ),
                "entity_ids": run.scope.entity_ids,
            },
            parent_run_id=run.parent_run_id,
            automation_policy_id=run.automation_policy_id,
            automation_policy_revision=run.automation_policy_revision,
            summary=_plain_mapping(run.summary),
            error_code=None if run.error_code is None else run.error_code.value,
            error_message=run.error_message,
            requested_by=run.requested_by,
            created_at=run.created_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            lock_version=run.lock_version,
            allowed_actions=tuple(actions),
        )

    @staticmethod
    def _attempt_read(attempt: DataExecutionAttempt) -> ExecutionAttemptRead:
        return ExecutionAttemptRead(
            id=attempt.id,
            task_run_id=attempt.task_run_id,
            attempt_number=attempt.attempt_number,
            status=attempt.status.value,
            queue_name=attempt.queue_name,
            worker_id=attempt.worker_id,
            lease_acquired_at=attempt.lease_acquired_at,
            lease_expires_at=attempt.lease_expires_at,
            heartbeat_at=attempt.heartbeat_at,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
            exit_code=attempt.exit_code,
            exit_reason=attempt.exit_reason,
            error_code=None if attempt.error_code is None else attempt.error_code.value,
            error_message=attempt.error_message,
            resource_usage=_plain_mapping(attempt.resource_usage),
        )

    @staticmethod
    def _task_read(
        task: DataTaskRun,
        attempts: tuple[ExecutionAttemptRead, ...],
    ) -> DataTaskRunRead:
        return DataTaskRunRead(
            id=task.id,
            run_partition_id=task.run_partition_id,
            task_key=task.task_key.value,
            task_kind=task.task_kind.value,
            sequence=task.sequence,
            status=task.status.value,
            error_code=None if task.error_code is None else task.error_code.value,
            error_message=task.error_message,
            created_at=task.created_at,
            started_at=task.started_at,
            finished_at=task.finished_at,
            next_retry_at=task.next_retry_at,
            attempts=attempts,
        )

    @staticmethod
    def _partition_read(partition: RunPartition) -> RunPartitionRead:
        return RunPartitionRead(
            id=partition.id,
            logical_partition_key=partition.logical_partition_key,
            partition_key=dict(partition.partition_key.dimensions),
            status=partition.status.value,
            source_id=partition.source_id,
            source_stream_id=partition.source_stream_id,
            attempt_count=partition.attempt_count,
            raw_count=partition.raw_count,
            row_count=partition.row_count,
            byte_count=partition.byte_count,
            error_code=(
                None if partition.error_code is None else partition.error_code.value
            ),
            error_message=partition.error_message,
        )

    @staticmethod
    def _firing_read(firing: AutomationFiring) -> AutomationFiringRead:
        return AutomationFiringRead(
            id=firing.id,
            firing_key=firing.firing_key,
            scheduled_for=firing.scheduled_for,
            evaluated_at=firing.evaluated_at,
            outcome=firing.outcome.value,
            reason_code=firing.reason_code,
            run_id=firing.run_id,
        )

    @staticmethod
    def _audit_read(event: ControlAuditEvent) -> ControlAuditRead:
        return ControlAuditRead(
            id=event.id,
            action=event.action.value,
            actor=event.actor,
            reason=event.reason,
            changes=_plain_mapping(event.changes),
            occurred_at=event.occurred_at,
        )

    def _accepted_automation_result(
        self,
        result: AutomationEvaluationResult,
        principal: CatalogPrincipal,
    ) -> AcceptedDataRunRead:
        firing = result.firings[0] if result.firings else None
        run = result.runs[0] if result.runs else None
        if run is None:
            return AcceptedDataRunRead(
                run=None,
                reused=not result.changed,
                firing=None if firing is None else self._firing_read(firing),
            )
        with self._unit_of_work_factory() as unit_of_work:
            asset = unit_of_work.data_assets.get(run.data_asset_id)
        if asset is None:
            raise DataOperationsStateError("立即触发产生的 Run 引用了不存在的 DataAsset。")
        return AcceptedDataRunRead(
            run=self._run_read(run, asset.asset_key.value, principal),
            reused=not result.changed or result.concurrent_reuse,
            firing=None if firing is None else self._firing_read(firing),
        )

    @staticmethod
    def _append_automation_audit(
        unit_of_work: DataPlatformUnitOfWork,
        policy: AutomationPolicy,
        *,
        action: ControlAuditAction,
        actor: str,
        reason: str,
        changes: Mapping[str, object],
        occurred_at: datetime,
    ) -> None:
        unit_of_work.control_audits.append(
            ControlAuditEvent(
                id=str(
                    uuid5(
                        NAMESPACE_URL,
                        f"automation-policy:{policy.id}:{action.value}:{policy.lock_version}",
                    )
                ),
                resource_type=ControlAuditResourceType.AUTOMATION_POLICY,
                resource_id=policy.policy_key.value,
                action=action,
                actor=actor,
                reason=reason,
                changes=changes,
                occurred_at=occurred_at,
            )
        )

    @staticmethod
    def _require(
        principal: CatalogPrincipal,
        roles: frozenset[str],
        action: str,
    ) -> None:
        if not principal.roles & roles:
            raise DataOperationsPermissionDeniedError(f"当前主体无权{action}。")

    def _require_run_operator(
        self,
        principal: CatalogPrincipal,
        run: DataRun,
        action: str,
    ) -> None:
        if principal.roles & _RUN_OPERATE_ROLES:
            return
        if (
            "researcher" in principal.roles
            and run.trigger_origin is TriggerOrigin.MANUAL
            and run.requested_by == principal.subject
        ):
            return
        raise DataOperationsPermissionDeniedError(f"当前主体无权{action}。")

    @staticmethod
    def _asset_key(value: str) -> AssetKey:
        try:
            return AssetKey(value)
        except (TypeError, ValueError) as exc:
            raise DataOperationsValidationError(str(exc)) from exc

    @staticmethod
    def _policy_key(value: str) -> AutomationPolicyKey:
        try:
            return AutomationPolicyKey(value)
        except (TypeError, ValueError) as exc:
            raise DataOperationsValidationError(str(exc)) from exc

    @staticmethod
    def _reason(value: str) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > 500:
            raise DataOperationsValidationError("reason 必须非空且不超过 500 字符。")
        if value != value.strip():
            raise DataOperationsValidationError("reason 不能包含首尾空白。")
        return value

    @staticmethod
    def _idempotency_key(value: str) -> str:
        if (
            not isinstance(value, str)
            or not value
            or value != value.strip()
            or len(value) > 256
        ):
            raise DataOperationsValidationError(
                "Idempotency-Key 必须非空、无首尾空白且不超过 256 字符。"
            )
        return value

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise DataOperationsStateError("DataOperationsService clock 必须返回带时区时间。")
        return value.astimezone(UTC)

    @staticmethod
    def _validate_automation_filters(filters: AutomationPolicyFilter) -> None:
        for value, enum_type, field in (
            (filters.status, AutomationPolicyStatus, "status"),
            (filters.trigger_type, AutomationTriggerType, "trigger_type"),
        ):
            if value is not None:
                try:
                    enum_type(value)
                except ValueError:
                    raise DataOperationsValidationError(f"{field} 无效。") from None

    @staticmethod
    def _fingerprint(value: AutomationPolicyFilter | DataRunFilter) -> str:
        payload = asdict(value)
        canonical = json.dumps(
            to_canonical_value(payload),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return hashlib.sha256(canonical).hexdigest()

    @staticmethod
    def _encode_cursor(*, resource: str, fingerprint: str, after: str) -> str:
        payload = json.dumps(
            {"v": 1, "resource": resource, "filter": fingerprint, "after": after},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return base64.urlsafe_b64encode(payload).decode().rstrip("=")

    @staticmethod
    def _decode_cursor(value: str, *, resource: str, fingerprint: str) -> str:
        try:
            padded = value + "=" * (-len(value) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode())
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            raise DataOperationsValidationError("cursor 格式无效。") from None
        if (
            not isinstance(payload, dict)
            or payload.get("v") != 1
            or payload.get("resource") != resource
            or payload.get("filter") != fingerprint
            or not isinstance(payload.get("after"), str)
        ):
            raise DataOperationsValidationError("cursor 与当前资源或筛选条件不匹配。")
        after = payload["after"]
        assert isinstance(after, str)
        return after

    def _page_by_key[T](
        self,
        items: tuple[T, ...],
        *,
        page: CatalogPageRequest,
        resource: str,
        filters: AutomationPolicyFilter | DataRunFilter,
        key: Callable[[T], str],
    ) -> CatalogPage[T]:
        ordered = tuple(sorted(items, key=key))
        fingerprint = self._fingerprint(filters)
        start = 0
        if page.cursor is not None:
            after = self._decode_cursor(
                page.cursor,
                resource=resource,
                fingerprint=fingerprint,
            )
            start = next(
                (index + 1 for index, item in enumerate(ordered) if key(item) == after),
                -1,
            )
            if start < 0:
                raise DataOperationsValidationError("cursor 指向的位置已不存在。")
        selected = ordered[start : start + page.limit]
        next_cursor = (
            self._encode_cursor(
                resource=resource,
                fingerprint=fingerprint,
                after=key(selected[-1]),
            )
            if selected and start + page.limit < len(ordered)
            else None
        )
        return CatalogPage(items=selected, total=len(ordered), next_cursor=next_cursor)


def _plain_mapping(value: Mapping[str, object]) -> Mapping[str, object]:
    converted = to_canonical_value(value)
    if not isinstance(converted, dict):
        raise DataOperationsStateError("控制面 JSON 映射无法序列化。")
    return converted
