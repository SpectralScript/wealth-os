"""DM-19 分区规划、配额预留、安全 checkpoint 与发布后 watermark。"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.application.data.fixed_partition_planning import (
    MAX_FIXED_PARTITION_DIMENSIONS,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    CommittedCheckpoint,
    DataExecutionAttempt,
    DataRun,
    DataScope,
    DataWatermark,
    DefinitionStatus,
    ExecutionAttemptStatus,
    PartitionKey,
    PartitionPlannerRegistryKey,
    QuotaCircuitStatus,
    QuotaEstimate,
    QuotaLedgerEventType,
    ReleaseChannel,
    RunPartition,
    RunPartitionStatus,
    RunStatus,
    SelectionMode,
    SourceQuotaAccount,
    SourceQuotaLedgerEntry,
    SourceQuotaPolicy,
    SourceReplicaPartitionGranularity,
    SourceSelectionPolicyEntry,
    SourceSelectionRole,
    TaskStatus,
    TimeRange,
    WatermarkPosition,
    stable_hash,
)

_MAX_PARTITIONS_PER_PLAN = 1_000
_QUOTA_BUDGET_KEYS = frozenset(
    {
        "max_requests_per_run",
        "estimated_requests_per_partition",
        "estimated_rows_per_partition",
        "estimated_bytes_per_partition",
        "max_partitions_per_run",
    }
)
_EXECUTION_BUDGET_KEYS = frozenset(
    {"max_partitions", "max_requests", "max_rows", "max_bytes", "timeout_seconds"}
)
_PARTITION_FIELD_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


class PartitionPlanningError(RuntimeError):
    """分区规划、配额或运行冻结事实不一致。"""


class PartitionPlanningNotFoundError(PartitionPlanningError):
    """规划所需的 Run 或冻结控制面事实不存在。"""


class PartitionPlanningStateError(PartitionPlanningError):
    """Run 当前状态不允许规划或配额重试。"""


class PartitionPlanningConcurrencyError(PartitionPlanningError):
    """规划期间配置或 CAS 状态发生并发变化。"""


class PartitionPlanningBudgetError(PartitionPlanningError):
    """请求范围超过用户或政策冻结的硬预算。"""


class SafeCheckpointError(RuntimeError):
    """checkpoint 未满足租约、证据或单调提交条件。"""


class WatermarkAdvanceError(RuntimeError):
    """发布证据不足或 watermark 上下文不一致。"""


@dataclass(frozen=True, slots=True)
class PlannedPartition:
    partition_key: PartitionKey
    scope: DataScope


def _validate_planner_partition_key(key: PartitionKey) -> None:
    if len(key.dimensions) > MAX_FIXED_PARTITION_DIMENSIONS:
        raise PartitionPlanningError(
            "数据分区不能超过 "
            f"{MAX_FIXED_PARTITION_DIMENSIONS} 维，当前为 {len(key.dimensions)} 维。"
        )


@runtime_checkable
class PartitionPlanner(Protocol):
    """受控 registry 内的纯函数规划器。"""

    def plan(
        self,
        *,
        scope: DataScope,
        selection_mode: SelectionMode,
        incremental_after: datetime | None,
    ) -> Sequence[PlannedPartition]: ...


class DailyRangePartitionPlanner:
    """把请求对齐为完整本地自然日，并与显式维度做笛卡尔组合。"""

    def __init__(
        self,
        *,
        partition_field: str = "date",
        timezone: str = "UTC",
    ) -> None:
        if (
            not isinstance(partition_field, str)
            or len(partition_field) > 96
            or _PARTITION_FIELD_PATTERN.fullmatch(partition_field) is None
        ):
            raise ValueError("partition_field 必须是长度不超过 96 的小写 snake_case。")
        self._partition_field = partition_field
        try:
            self._timezone = ZoneInfo(timezone)
        except (TypeError, ZoneInfoNotFoundError):
            raise ValueError("timezone 必须是有效 IANA 时区。") from None

    def plan(
        self,
        *,
        scope: DataScope,
        selection_mode: SelectionMode,
        incremental_after: datetime | None,
    ) -> Sequence[PlannedPartition]:
        if selection_mode is SelectionMode.PARTITIONS:
            if not scope.partitions:
                raise PartitionPlanningError("partitions 模式必须显式声明 partition keys。")
            for key in scope.partitions:
                _validate_planner_partition_key(key)
            return tuple(
                PlannedPartition(
                    partition_key=key,
                    scope=DataScope(
                        time_range=scope.time_range,
                        partitions=(key,),
                        entity_ids=scope.entity_ids,
                    ),
                )
                for key in scope.partitions
            )

        start = scope.time_range.start
        if selection_mode is SelectionMode.INCREMENTAL and incremental_after is not None:
            start = max(start, incremental_after)
        if start >= scope.time_range.end:
            return ()

        bases = scope.partitions or (None,)
        partitions: list[PlannedPartition] = []
        local_start = start.astimezone(self._timezone)
        cursor = datetime.combine(
            local_start.date(),
            time.min,
            tzinfo=self._timezone,
        ).astimezone(UTC)
        while cursor < scope.time_range.end:
            local_cursor = cursor.astimezone(self._timezone)
            next_midnight = datetime.combine(
                local_cursor.date() + timedelta(days=1),
                time.min,
                tzinfo=self._timezone,
            ).astimezone(UTC)
            end = next_midnight
            for base in bases:
                dimensions = {} if base is None else dict(base.dimensions)
                if self._partition_field in dimensions:
                    raise PartitionPlanningError(
                        "daily range planner 不接受已包含目标日期字段的基础 partition。"
                    )
                dimensions[self._partition_field] = local_cursor.date().isoformat()
                key = PartitionKey(dimensions)
                _validate_planner_partition_key(key)
                partitions.append(
                    PlannedPartition(
                        partition_key=key,
                        scope=DataScope(
                            time_range=TimeRange(cursor, end),
                            partitions=(key,),
                            entity_ids=scope.entity_ids,
                        ),
                    )
                )
                if len(partitions) > _MAX_PARTITIONS_PER_PLAN:
                    raise PartitionPlanningBudgetError(
                        f"单次规划最多 {_MAX_PARTITIONS_PER_PLAN} 个分区。"
                    )
            cursor = end
        return tuple(partitions)


class CalendarRangePartitionPlanner:
    """把请求对齐为完整本地自然日、月或年，用于列式存储日期桶。"""

    def __init__(
        self,
        *,
        partition_field: str,
        granularity: SourceReplicaPartitionGranularity,
        timezone: str = "UTC",
    ) -> None:
        if (
            not isinstance(partition_field, str)
            or len(partition_field) > 96
            or _PARTITION_FIELD_PATTERN.fullmatch(partition_field) is None
        ):
            raise ValueError("partition_field 必须是长度不超过 96 的小写 snake_case。")
        if granularity not in {
            SourceReplicaPartitionGranularity.DAY,
            SourceReplicaPartitionGranularity.MONTH,
            SourceReplicaPartitionGranularity.YEAR,
        }:
            raise ValueError("CalendarRangePartitionPlanner 只支持 day/month/year。")
        self._partition_field = partition_field
        self._granularity = granularity
        try:
            self._timezone = ZoneInfo(timezone)
        except (TypeError, ZoneInfoNotFoundError):
            raise ValueError("timezone 必须是有效 IANA 时区。") from None

    def plan(
        self,
        *,
        scope: DataScope,
        selection_mode: SelectionMode,
        incremental_after: datetime | None,
    ) -> Sequence[PlannedPartition]:
        if selection_mode is SelectionMode.PARTITIONS:
            if not scope.partitions:
                raise PartitionPlanningError("partitions 模式必须显式声明 partition keys。")
            for key in scope.partitions:
                _validate_planner_partition_key(key)
            return tuple(
                PlannedPartition(
                    partition_key=key,
                    scope=DataScope(
                        time_range=scope.time_range,
                        partitions=(key,),
                        entity_ids=scope.entity_ids,
                    ),
                )
                for key in scope.partitions
            )

        start = scope.time_range.start
        if selection_mode is SelectionMode.INCREMENTAL and incremental_after is not None:
            start = max(start, incremental_after)
        if start >= scope.time_range.end:
            return ()

        bases = scope.partitions or (None,)
        partitions: list[PlannedPartition] = []
        cursor = self._floor_boundary(start.astimezone(self._timezone)).astimezone(UTC)
        while cursor < scope.time_range.end:
            local_cursor = cursor.astimezone(self._timezone)
            boundary = self._next_boundary(local_cursor).astimezone(UTC)
            end = boundary
            for base in bases:
                dimensions = {} if base is None else dict(base.dimensions)
                if self._partition_field in dimensions:
                    raise PartitionPlanningError(
                        "calendar range planner 不接受已包含目标日期字段的基础 partition。"
                    )
                dimensions[self._partition_field] = self._partition_value(local_cursor)
                key = PartitionKey(dimensions)
                _validate_planner_partition_key(key)
                partitions.append(
                    PlannedPartition(
                        partition_key=key,
                        scope=DataScope(
                            time_range=TimeRange(cursor, end),
                            partitions=(key,),
                            entity_ids=scope.entity_ids,
                        ),
                    )
                )
                if len(partitions) > _MAX_PARTITIONS_PER_PLAN:
                    raise PartitionPlanningBudgetError(
                        f"单次规划最多 {_MAX_PARTITIONS_PER_PLAN} 个分区。"
                    )
            cursor = end
        return tuple(partitions)

    def _partition_value(self, value: datetime) -> str:
        if self._granularity is SourceReplicaPartitionGranularity.DAY:
            return value.date().isoformat()
        if self._granularity is SourceReplicaPartitionGranularity.MONTH:
            return value.strftime("%Y-%m")
        return value.strftime("%Y")

    def _floor_boundary(self, value: datetime) -> datetime:
        if self._granularity is SourceReplicaPartitionGranularity.DAY:
            return datetime.combine(value.date(), time.min, self._timezone)
        if self._granularity is SourceReplicaPartitionGranularity.MONTH:
            return datetime(value.year, value.month, 1, tzinfo=self._timezone)
        return datetime(value.year, 1, 1, tzinfo=self._timezone)

    def _next_boundary(self, value: datetime) -> datetime:
        if self._granularity is SourceReplicaPartitionGranularity.DAY:
            return datetime.combine(value.date() + timedelta(days=1), time.min, self._timezone)
        if self._granularity is SourceReplicaPartitionGranularity.MONTH:
            year = value.year + (1 if value.month == 12 else 0)
            month = 1 if value.month == 12 else value.month + 1
            return datetime(year, month, 1, tzinfo=self._timezone)
        return datetime(value.year + 1, 1, 1, tzinfo=self._timezone)


class SingleScopePartitionPlanner:
    """把小型 Snapshot 或小序列保持为一个逻辑分区，避免制造碎文件。"""

    def __init__(self, *, partition_field: str = "scope") -> None:
        if (
            not isinstance(partition_field, str)
            or len(partition_field) > 96
            or _PARTITION_FIELD_PATTERN.fullmatch(partition_field) is None
        ):
            raise ValueError("partition_field 必须是长度不超过 96 的小写 snake_case。")
        self._partition_field = partition_field

    def plan(
        self,
        *,
        scope: DataScope,
        selection_mode: SelectionMode,
        incremental_after: datetime | None,
    ) -> Sequence[PlannedPartition]:
        if selection_mode is SelectionMode.PARTITIONS:
            if not scope.partitions:
                raise PartitionPlanningError("partitions 模式必须显式声明 partition keys。")
            for key in scope.partitions:
                _validate_planner_partition_key(key)
            return tuple(
                PlannedPartition(
                    partition_key=key,
                    scope=DataScope(
                        time_range=scope.time_range,
                        partitions=(key,),
                        entity_ids=scope.entity_ids,
                    ),
                )
                for key in scope.partitions
            )
        start = scope.time_range.start
        if selection_mode is SelectionMode.INCREMENTAL and incremental_after is not None:
            start = max(start, incremental_after)
        if start >= scope.time_range.end:
            return ()
        planned_range = TimeRange(
            datetime(1900, 1, 1, tzinfo=UTC),
            datetime(2200, 1, 1, tzinfo=UTC),
        )
        bases = scope.partitions or (None,)
        result: list[PlannedPartition] = []
        for base in bases:
            dimensions = {} if base is None else dict(base.dimensions)
            if self._partition_field in dimensions:
                raise PartitionPlanningError(
                    "single scope planner 不接受已包含目标字段的基础 partition。"
                )
            dimensions[self._partition_field] = "all"
            key = PartitionKey(dimensions)
            _validate_planner_partition_key(key)
            result.append(
                PlannedPartition(
                    partition_key=key,
                    scope=DataScope(
                        time_range=planned_range,
                        partitions=(key,),
                        entity_ids=scope.entity_ids,
                    ),
                )
            )
        return tuple(result)


class PartitionPlannerRegistry:
    """显式注册 planner 实例，不接受动态 import path。"""

    def __init__(self, planners: Mapping[str, PartitionPlanner]) -> None:
        values = dict(planners)
        if not values:
            raise ValueError("PartitionPlannerRegistry 不能为空。")
        for key, planner in values.items():
            PartitionPlannerRegistryKey(key)
            if not isinstance(planner, PartitionPlanner):
                raise TypeError(f"planner {key!r} 未实现 PartitionPlanner。")
        self._planners = MappingProxyType(values)

    @classmethod
    def defaults(cls) -> PartitionPlannerRegistry:
        return cls(
            {
                "daily_range_planner": DailyRangePartitionPlanner(),
                "trade_date_daily_range_planner": DailyRangePartitionPlanner(
                    partition_field="trade_date",
                    timezone="Asia/Shanghai",
                ),
                "valid_from_daily_range_planner": DailyRangePartitionPlanner(
                    partition_field="valid_from",
                    timezone="UTC",
                ),
                "effective_date_daily_range_planner": DailyRangePartitionPlanner(
                    partition_field="effective_date",
                    timezone="Asia/Shanghai",
                ),
                "session_date_daily_range_planner": DailyRangePartitionPlanner(
                    partition_field="session_date",
                    timezone="Asia/Shanghai",
                ),
                "single_scope_planner": SingleScopePartitionPlanner(),
            }
        )

    def resolve(self, key: PartitionPlannerRegistryKey) -> PartitionPlanner:
        planner = self._planners.get(key.value)
        if planner is None:
            raise PartitionPlanningError(f"未注册 partition planner：{key.value}。")
        return planner


@dataclass(frozen=True, slots=True)
class PartitionPlanningResult:
    run: DataRun
    partitions: tuple[RunPartition, ...]
    quota_events: tuple[SourceQuotaLedgerEntry, ...]
    reused: bool
    waiting_quota: bool


class RunPartitionPlanner:
    """把冻结 Run 解析为幂等分区，并在同一事务内预留硬配额。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        registry: PartitionPlannerRegistry | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._registry = registry or PartitionPlannerRegistry.defaults()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))

    def plan(
        self,
        run_id: str,
        *,
        observed_at: datetime | None = None,
    ) -> PartitionPlanningResult:
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            run = unit_of_work.data_runs.get(run_id)
            if run is None:
                raise PartitionPlanningNotFoundError("DataRun 不存在。")
            existing = tuple(unit_of_work.run_partitions.list_for_run(run.id))
            if run.status is RunStatus.RUNNING and existing:
                return PartitionPlanningResult(
                    run=run,
                    partitions=existing,
                    quota_events=tuple(unit_of_work.source_quota_ledger.list_for_run(run.id)),
                    reused=True,
                    waiting_quota=False,
                )
            if run.status not in {
                RunStatus.QUEUED,
                RunStatus.PLANNING,
                RunStatus.WAITING_QUOTA,
            }:
                raise PartitionPlanningStateError(f"Run 状态 {run.status.value} 不允许分区规划。")
            if run.status is RunStatus.QUEUED:
                run = self._transition_run(
                    unit_of_work,
                    run,
                    RunStatus.PLANNING,
                    observed_at=now,
                    summary=run.summary,
                )

            policy = unit_of_work.source_selection_policies.get(run.source_selection_policy_id)
            if (
                policy is None
                or policy.data_asset_id != run.data_asset_id
                or policy.data_contract_id != run.data_contract_id
                or policy.status is not DefinitionStatus.ACTIVE
            ):
                raise PartitionPlanningNotFoundError(
                    "Run 冻结的 active SourceSelectionPolicy 不存在或上下文不一致。"
                )

            planner_keys: set[PartitionPlannerRegistryKey] = set()
            for frozen in run.frozen_materializations:
                definition = unit_of_work.materialization_definitions.get(frozen.id)
                if (
                    definition is None
                    or definition.definition_hash != frozen.definition_hash
                    or definition.status is not DefinitionStatus.ACTIVE
                ):
                    raise PartitionPlanningConcurrencyError(
                        "Run 冻结的 MaterializationDefinition 已漂移或不可用。"
                    )
                planner_keys.add(definition.partition_planner_ref)
            if len(planner_keys) != 1:
                raise PartitionPlanningError(
                    "一个 Run 的物化定义必须冻结同一个 partition planner。"
                )
            planner = self._registry.resolve(next(iter(planner_keys)))
            incremental_after = self._incremental_after(unit_of_work, run)
            planned = tuple(
                planner.plan(
                    scope=run.scope,
                    selection_mode=run.selection_mode,
                    incremental_after=incremental_after,
                )
            )
            self._enforce_plan_budget(run, policy.quota_budget, planned)

            if existing:
                expected_keys = tuple(str(item.partition_key) for item in planned)
                actual_keys = tuple(item.logical_partition_key for item in existing)
                if expected_keys != actual_keys:
                    raise PartitionPlanningConcurrencyError(
                        "已持久化分区与当前冻结规划结果不一致。"
                    )
                for partition in existing:
                    self._validate_existing_partition(
                        unit_of_work,
                        run=run,
                        partition=partition,
                    )
                partitions = existing
            else:
                partitions = tuple(
                    self._build_partition(
                        unit_of_work,
                        run=run,
                        policy_entries=policy.entries,
                        planned=item,
                        observed_at=now,
                    )
                    for item in planned
                )
                unit_of_work.run_partitions.add_many(partitions)
                unit_of_work.flush()

            quota_events, waiting = self._reserve_quota(
                unit_of_work,
                run=run,
                partitions=partitions,
                quota_budget=policy.quota_budget,
                observed_at=now,
            )
            target = RunStatus.WAITING_QUOTA if waiting else RunStatus.RUNNING
            if run.status is not target:
                run = self._transition_run(
                    unit_of_work,
                    run,
                    target,
                    observed_at=now,
                    summary={
                        "planned_partition_count": len(partitions),
                        "quota_status": "waiting" if waiting else "reserved",
                    },
                )
            unit_of_work.commit()
            return PartitionPlanningResult(
                run=run,
                partitions=partitions,
                quota_events=quota_events,
                reused=bool(existing),
                waiting_quota=waiting,
            )

    def _incremental_after(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        run: DataRun,
    ) -> datetime | None:
        if run.selection_mode is not SelectionMode.INCREMENTAL:
            return None
        logical_scope_hash = stable_hash({"entity_ids": run.scope.entity_ids})
        definition_ids = {item.id for item in run.frozen_materializations}
        positions = [
            watermark.effective_through
            for watermark in unit_of_work.data_watermarks.list_for_asset(
                run.data_asset_id,
                _run_release_channel(run),
            )
            if watermark.data_contract_id == run.data_contract_id
            and watermark.materialization_definition_id in definition_ids
            and watermark.logical_scope_hash == logical_scope_hash
        ]
        return max(positions, default=None)

    def _build_partition(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        policy_entries: Sequence[SourceSelectionPolicyEntry],
        planned: PlannedPartition,
        observed_at: datetime,
    ) -> RunPartition:
        dimensions = dict(planned.partition_key.dimensions)
        candidates = [
            entry
            for entry in policy_entries
            if entry.enabled
            and entry.role is SourceSelectionRole.PRIMARY
            and all(
                dimensions.get(name) in allowed
                for name, allowed in entry.coverage_filter.dimensions.items()
            )
        ]
        if len(candidates) != 1:
            raise PartitionPlanningError(
                f"分区 {planned.partition_key} 必须且只能命中一个 enabled primary。"
            )
        entry = candidates[0]
        binding = next(
            (
                item
                for item in run.frozen_source_bindings
                if item.policy_entry_priority == entry.priority
            ),
            None,
        )
        if binding is None or (
            binding.materialization_definition_id != entry.materialization_definition_id
            or binding.source_id != entry.source_id
            or binding.source_stream_id != entry.source_stream_id
        ):
            raise PartitionPlanningConcurrencyError("来源选择与 Run 冻结绑定不一致。")
        source = unit_of_work.sources.get(binding.source_id)
        if source is None or source.lock_version != binding.source_lock_version:
            raise PartitionPlanningConcurrencyError("Source 配置版本已漂移，必须创建新 Run。")
        if binding.source_stream_id is None:
            raise PartitionPlanningError("分区规划要求 primary 候选绑定 SourceStream。")
        stream = unit_of_work.source_streams.get(binding.source_stream_id)
        if (
            stream is None
            or not stream.enabled
            or stream.source_id != source.id
            or stream.lock_version != binding.source_stream_lock_version
        ):
            raise PartitionPlanningConcurrencyError("SourceStream 配置版本已漂移，必须创建新 Run。")
        return RunPartition(
            id=self._id_factory(),
            run_id=run.id,
            data_contract_id=run.data_contract_id,
            source_selection_policy_id=run.source_selection_policy_id,
            logical_partition_key=str(planned.partition_key),
            partition_key=planned.partition_key,
            scope=planned.scope,
            status=RunPartitionStatus.PENDING,
            selected_policy_entry_priority=entry.priority,
            selected_materialization_definition_id=entry.materialization_definition_id,
            source_id=source.id,
            source_stream_id=stream.id,
            checkpoint=None,
            attempt_count=0,
            raw_count=0,
            row_count=0,
            byte_count=0,
            error_code=None,
            error_message=None,
            created_at=observed_at,
            started_at=None,
            finished_at=None,
            lock_version=1,
        )

    @staticmethod
    def _validate_existing_partition(
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        partition: RunPartition,
    ) -> None:
        binding = next(
            (
                item
                for item in run.frozen_source_bindings
                if item.policy_entry_priority == partition.selected_policy_entry_priority
            ),
            None,
        )
        if (
            binding is None
            or binding.source_id != partition.source_id
            or binding.source_stream_id != partition.source_stream_id
            or binding.materialization_definition_id
            != partition.selected_materialization_definition_id
        ):
            raise PartitionPlanningConcurrencyError("已持久化分区与 Run 冻结来源绑定不一致。")
        source = unit_of_work.sources.get(binding.source_id)
        stream = (
            None
            if binding.source_stream_id is None
            else unit_of_work.source_streams.get(binding.source_stream_id)
        )
        if (
            source is None
            or source.lock_version != binding.source_lock_version
            or stream is None
            or stream.lock_version != binding.source_stream_lock_version
            or not stream.enabled
        ):
            raise PartitionPlanningConcurrencyError(
                "Source/SourceStream 配置版本已漂移，必须创建新 Run。"
            )

    def _reserve_quota(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        partitions: Sequence[RunPartition],
        quota_budget: Mapping[str, object],
        observed_at: datetime,
    ) -> tuple[tuple[SourceQuotaLedgerEntry, ...], bool]:
        grouped: dict[tuple[str, str], list[RunPartition]] = defaultdict(list)
        for partition in partitions:
            assert partition.source_id is not None
            assert partition.source_stream_id is not None
            grouped[(partition.source_id, partition.source_stream_id)].append(partition)

        prior_events = tuple(unit_of_work.source_quota_ledger.list_for_run(run.id))
        events: list[SourceQuotaLedgerEntry] = []
        waiting = False
        for source_id, stream_id in sorted(grouped):
            source = unit_of_work.sources.get(source_id)
            stream = unit_of_work.source_streams.get(stream_id)
            if source is None or stream is None:
                raise PartitionPlanningNotFoundError("配额账户对应 Source/Stream 不存在。")
            policy = SourceQuotaPolicy.from_mappings(
                source.quota_policy,
                stream.rate_limit_override,
            )
            estimate = _estimate_for_partitions(
                len(grouped[(source_id, stream_id)]),
                quota_budget,
            )
            minute_start, minute_end, day_start, day_end = _quota_windows(observed_at)
            account = unit_of_work.source_quota_accounts.get_for_stream(
                source_id,
                stream_id,
            )
            if account is None:
                assert policy.policy_hash is not None
                account = SourceQuotaAccount(
                    id=self._id_factory(),
                    source_id=source_id,
                    source_stream_id=stream_id,
                    policy_hash=policy.policy_hash,
                    max_requests_per_minute=policy.max_requests_per_minute,
                    max_requests_per_day=policy.max_requests_per_day,
                    max_rows_per_day=policy.max_rows_per_day,
                    max_bytes_per_day=policy.max_bytes_per_day,
                    max_concurrent_requests=policy.max_concurrent_requests,
                    minute_window_start=minute_start,
                    minute_window_end=minute_end,
                    minute_requests_used=0,
                    minute_requests_reserved=0,
                    day_window_start=day_start,
                    day_window_end=day_end,
                    day_requests_used=0,
                    day_requests_reserved=0,
                    day_rows_used=0,
                    day_rows_reserved=0,
                    day_bytes_used=0,
                    day_bytes_reserved=0,
                    concurrent_requests=0,
                    provider_remaining_requests=None,
                    provider_reset_at=None,
                    backoff_until=None,
                    circuit_status=QuotaCircuitStatus.CLOSED,
                    updated_at=observed_at,
                    lock_version=1,
                )
                unit_of_work.source_quota_accounts.add(account)
                unit_of_work.flush()
            else:
                needs_refresh = (
                    account.policy_hash != policy.policy_hash
                    or not account.minute_window_start <= observed_at < account.minute_window_end
                    or not account.day_window_start <= observed_at < account.day_window_end
                )
                if needs_refresh:
                    refreshed = account.refresh(
                        policy,
                        observed_at=observed_at,
                        minute_window_start=minute_start,
                        minute_window_end=minute_end,
                        day_window_start=day_start,
                        day_window_end=day_end,
                    )
                    if not unit_of_work.source_quota_accounts.update(
                        refreshed,
                        expected_lock_version=account.lock_version,
                    ):
                        raise DataConcurrencyError("刷新 SourceQuotaAccount 时发生并发冲突。")
                    account = refreshed

            prior_reserved = next(
                (
                    event
                    for event in prior_events
                    if event.quota_account_id == account.id
                    and event.minute_window_start == account.minute_window_start
                    and event.day_window_start == account.day_window_start
                    and event.event_type is QuotaLedgerEventType.RESERVED
                ),
                None,
            )
            if prior_reserved is not None:
                events.append(prior_reserved)
                continue
            idempotency_key = (
                f"run:{run.id}:quota:{account.id}:"
                f"{minute_start.strftime('%Y%m%dT%H%MZ')}:"
                f"{day_start.strftime('%Y%m%d')}:v{account.lock_version}"
            )
            existing = unit_of_work.source_quota_ledger.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                events.append(existing)
                waiting = waiting or existing.event_type is QuotaLedgerEventType.REJECTED
                continue

            availability = account.availability(estimate, observed_at=observed_at)
            event_type = (
                QuotaLedgerEventType.RESERVED
                if availability.allowed
                else QuotaLedgerEventType.REJECTED
            )
            event = SourceQuotaLedgerEntry(
                id=self._id_factory(),
                quota_account_id=account.id,
                source_id=source_id,
                source_stream_id=stream_id,
                run_id=run.id,
                run_partition_id=None,
                event_type=event_type,
                idempotency_key=idempotency_key,
                estimate=estimate,
                minute_window_start=account.minute_window_start,
                day_window_start=account.day_window_start,
                reason_code=availability.reason_code,
                retry_at=availability.retry_at,
                provider_evidence={
                    "account_lock_version": account.lock_version,
                    "provider_remaining_requests": account.provider_remaining_requests,
                    "provider_reset_at": account.provider_reset_at,
                },
                occurred_at=observed_at,
            )
            if availability.allowed:
                reserved = account.reserve(estimate, observed_at=observed_at)
                if not unit_of_work.source_quota_accounts.update(
                    reserved,
                    expected_lock_version=account.lock_version,
                ):
                    raise DataConcurrencyError("预留 SourceQuotaAccount 时发生并发冲突。")
            else:
                waiting = True
            unit_of_work.source_quota_ledger.append(event)
            events.append(event)
        return tuple(events), waiting

    @staticmethod
    def _enforce_plan_budget(
        run: DataRun,
        quota_budget: Mapping[str, object],
        planned: Sequence[PlannedPartition],
    ) -> None:
        unknown = set(quota_budget) - _QUOTA_BUDGET_KEYS
        if unknown:
            raise PartitionPlanningBudgetError(
                "quota_budget 包含未知字段：" + ", ".join(sorted(unknown)) + "。"
            )
        execution_budget = run.trigger_context.get("execution_budget", {})
        if not isinstance(execution_budget, Mapping):
            raise PartitionPlanningBudgetError("冻结 execution_budget 必须是 object。")
        unknown_execution = set(execution_budget) - _EXECUTION_BUDGET_KEYS
        if unknown_execution:
            raise PartitionPlanningBudgetError(
                "execution_budget 包含未知字段：" + ", ".join(sorted(unknown_execution)) + "。"
            )
        count = len(planned)
        limits = (
            quota_budget.get("max_partitions_per_run"),
            execution_budget.get("max_partitions"),
            _MAX_PARTITIONS_PER_PLAN,
        )
        for limit in limits:
            if limit is not None and count > _positive_int(limit, field_name="partition limit"):
                raise PartitionPlanningBudgetError(
                    f"规划产生 {count} 个分区，超过冻结上限 {limit}。"
                )
        estimate = _estimate_for_partitions(count, quota_budget)
        for name, actual in (
            ("max_requests", estimate.request_count),
            ("max_rows", estimate.row_count),
            ("max_bytes", estimate.byte_count),
        ):
            limit = execution_budget.get(name)
            if limit is not None and actual > _positive_int(
                limit,
                field_name=f"execution_budget.{name}",
            ):
                raise PartitionPlanningBudgetError(f"规划 {name}={actual} 超过冻结上限 {limit}。")
        request_limit = quota_budget.get("max_requests_per_run")
        if request_limit is not None and estimate.request_count > _positive_int(
            request_limit,
            field_name="quota_budget.max_requests_per_run",
        ):
            raise PartitionPlanningBudgetError(
                "规划请求量超过 SourceSelectionPolicy 的每 Run 上限。"
            )

    @staticmethod
    def _transition_run(
        unit_of_work: DataPlatformUnitOfWork,
        run: DataRun,
        target: RunStatus,
        *,
        observed_at: datetime,
        summary: Mapping[str, object],
    ) -> DataRun:
        updated = run.transition(
            target,
            occurred_at=observed_at,
            summary=summary,
        )
        if not unit_of_work.data_runs.update_state(
            updated,
            expected_lock_version=run.lock_version,
        ):
            raise DataConcurrencyError("推进 DataRun 状态时发生并发冲突。")
        return updated


@dataclass(frozen=True, slots=True)
class CommitCheckpointRequest:
    task_run_id: str
    run_partition_id: str
    attempt_id: str
    lease_token: str
    cursor: Mapping[str, object]
    committed_evidence_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CommitCheckpointResult:
    checkpoint: CommittedCheckpoint
    reused: bool


class SafeCheckpointCommitter:
    """在同一事务中校验租约和持久证据，并同步推进 Task/Partition。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))

    def commit(
        self,
        request: CommitCheckpointRequest,
        *,
        observed_at: datetime | None = None,
    ) -> CommitCheckpointResult:
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            task = unit_of_work.data_task_runs.get(request.task_run_id)
            partition = unit_of_work.run_partitions.get(request.run_partition_id)
            attempt = unit_of_work.execution_attempts.get(request.attempt_id)
            if task is None or partition is None or attempt is None:
                raise SafeCheckpointError("Task、RunPartition 或 ExecutionAttempt 不存在。")
            if (
                task.run_partition_id != partition.id
                or task.run_id != partition.run_id
                or attempt.task_run_id != task.id
            ):
                raise SafeCheckpointError("checkpoint 请求上下文不一致。")
            _verify_live_attempt(attempt, request.lease_token, observed_at=now)
            if task.status is not TaskStatus.RUNNING:
                raise SafeCheckpointError("只有 running TaskRun 可以提交 checkpoint。")
            if partition.status is not RunPartitionStatus.RUNNING:
                raise SafeCheckpointError("只有 running RunPartition 可以提交 checkpoint。")
            _verify_durable_evidence(
                unit_of_work,
                task_run_id=task.id,
                refs=request.committed_evidence_refs,
            )
            if task.checkpoint != partition.checkpoint:
                raise SafeCheckpointError("Task 与 RunPartition checkpoint 投影不一致。")
            previous = task.checkpoint
            candidate = CommittedCheckpoint(
                version=1 if previous is None else previous.version + 1,
                cursor=request.cursor,
                committed_evidence_refs=request.committed_evidence_refs,
                committed_at=now,
                previous_checkpoint_hash=(None if previous is None else previous.checkpoint_hash),
            )
            if previous is not None and (
                previous.cursor == candidate.cursor
                and previous.committed_evidence_refs == candidate.committed_evidence_refs
            ):
                return CommitCheckpointResult(previous, reused=True)
            updated_task = task.advance_checkpoint(candidate)
            updated_partition = partition.advance_checkpoint(candidate)
            if not unit_of_work.data_task_runs.update_state(
                updated_task,
                expected_lock_version=task.lock_version,
            ) or not unit_of_work.run_partitions.update(
                updated_partition,
                expected_lock_version=partition.lock_version,
            ):
                raise DataConcurrencyError("提交 checkpoint 时发生并发冲突。")
            unit_of_work.commit()
            return CommitCheckpointResult(candidate, reused=False)


@dataclass(frozen=True, slots=True)
class WatermarkAdvanceResult:
    watermarks: tuple[DataWatermark, ...]
    advanced_count: int
    skipped_regression_count: int
    reused_count: int


class PublishedWatermarkAdvancer:
    """只接受已持久化 Release/Snapshot 证据；replay 永不改写 watermark。"""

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

    def advance(
        self,
        *,
        run_id: str,
        release_id: str,
        observed_at: datetime | None = None,
    ) -> WatermarkAdvanceResult:
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            run = unit_of_work.data_runs.get(run_id)
            release = unit_of_work.asset_releases.get(release_id)
            if run is None or release is None:
                raise WatermarkAdvanceError("DataRun 或 AssetRelease 不存在。")
            snapshot = unit_of_work.dataset_snapshots.get(release.snapshot_id)
            if snapshot is None:
                raise WatermarkAdvanceError("AssetRelease 引用的 DatasetSnapshot 不存在。")
            if (
                release.data_asset_id != run.data_asset_id
                or snapshot.data_asset_id != run.data_asset_id
                or snapshot.data_contract_id != run.data_contract_id
                or snapshot.created_by_run_id != run.id
                or snapshot.id != release.snapshot_id
            ):
                raise WatermarkAdvanceError("Release、Snapshot 与 Run 上下文不一致。")
            if now < release.published_at:
                raise WatermarkAdvanceError("watermark 观察时间不能早于 Release 发布时间。")
            if run.selection_mode is SelectionMode.REPLAY:
                return WatermarkAdvanceResult((), 0, 0, 0)

            positions = _parse_watermark_positions(snapshot.watermark_after)
            logical_scope = {"entity_ids": run.scope.entity_ids}
            logical_scope_hash = stable_hash(logical_scope)
            results: list[DataWatermark] = []
            advanced = 0
            skipped = 0
            reused = 0
            for position in positions:
                partition_hash = stable_hash(position.partition_key)
                current = unit_of_work.data_watermarks.get(
                    run.data_asset_id,
                    run.data_contract_id,
                    snapshot.materialization_definition_id,
                    logical_scope_hash,
                    partition_hash,
                    release.channel,
                )
                if current is not None and (
                    position.effective_through < current.effective_through
                    or position.known_through < current.known_through
                ):
                    skipped += 1
                    results.append(current)
                    continue
                if current is not None and current.release_id == release.id:
                    reused += 1
                    results.append(current)
                    continue
                if current is None:
                    watermark = DataWatermark(
                        id=self._id_factory(),
                        data_asset_id=run.data_asset_id,
                        data_contract_id=run.data_contract_id,
                        materialization_definition_id=snapshot.materialization_definition_id,
                        logical_scope=logical_scope,
                        partition_key=position.partition_key,
                        release_channel=release.channel,
                        effective_through=position.effective_through,
                        known_through=position.known_through,
                        snapshot_id=snapshot.id,
                        release_id=release.id,
                        updated_by_run_id=run.id,
                        updated_at=now,
                        lock_version=1,
                    )
                    unit_of_work.data_watermarks.add(watermark)
                else:
                    watermark = current.advance(
                        position,
                        snapshot_id=snapshot.id,
                        release_id=release.id,
                        updated_by_run_id=run.id,
                        updated_at=max(now, current.updated_at + timedelta(microseconds=1)),
                    )
                    if not unit_of_work.data_watermarks.update(
                        watermark,
                        expected_lock_version=current.lock_version,
                    ):
                        raise DataConcurrencyError("推进 watermark 时发生并发冲突。")
                results.append(watermark)
                advanced += 1
            unit_of_work.commit()
            return WatermarkAdvanceResult(
                tuple(results),
                advanced,
                skipped,
                reused,
            )


def _estimate_for_partitions(
    count: int,
    quota_budget: Mapping[str, object],
) -> QuotaEstimate:
    requests = _positive_int(
        quota_budget.get("estimated_requests_per_partition", 1),
        field_name="estimated_requests_per_partition",
    )
    rows = _non_negative_int(
        quota_budget.get("estimated_rows_per_partition", 0),
        field_name="estimated_rows_per_partition",
    )
    bytes_ = _non_negative_int(
        quota_budget.get("estimated_bytes_per_partition", 0),
        field_name="estimated_bytes_per_partition",
    )
    return QuotaEstimate(
        request_count=max(1, count * requests),
        row_count=count * rows,
        byte_count=count * bytes_,
        concurrency_units=1,
    )


def _quota_windows(
    observed_at: datetime,
) -> tuple[datetime, datetime, datetime, datetime]:
    minute_start = observed_at.replace(second=0, microsecond=0)
    day_start = observed_at.replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        minute_start,
        minute_start + timedelta(minutes=1),
        day_start,
        day_start + timedelta(days=1),
    )


def _run_release_channel(run: DataRun) -> ReleaseChannel:
    raw = run.trigger_context.get("release_channel", ReleaseChannel.PRODUCTION.value)
    if not isinstance(raw, str):
        raise PartitionPlanningError("trigger_context.release_channel 无效。")
    try:
        return ReleaseChannel(raw)
    except (TypeError, ValueError):
        raise PartitionPlanningError("trigger_context.release_channel 无效。") from None


def _verify_live_attempt(
    attempt: DataExecutionAttempt,
    lease_token: str,
    *,
    observed_at: datetime,
) -> None:
    if attempt.status is not ExecutionAttemptStatus.RUNNING:
        raise SafeCheckpointError("只有 running ExecutionAttempt 可以提交 checkpoint。")
    if observed_at >= attempt.lease_expires_at:
        raise SafeCheckpointError("ExecutionAttempt lease 已过期。")
    if not isinstance(lease_token, str) or not lease_token:
        raise SafeCheckpointError("lease token 无效。")
    supplied = "sha256:" + hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(supplied, attempt.lease_token_hash.value):
        raise SafeCheckpointError("lease token 无效。")


def _verify_durable_evidence(
    unit_of_work: DataPlatformUnitOfWork,
    *,
    task_run_id: str,
    refs: tuple[str, ...],
) -> None:
    if not refs:
        raise SafeCheckpointError("checkpoint 必须引用至少一个持久化证据。")
    for ref in refs:
        kind, separator, object_id = ref.partition(":")
        if not separator:
            raise SafeCheckpointError(f"无效 checkpoint evidence ref：{ref}。")
        if kind == "raw_object":
            if unit_of_work.raw_objects.get(object_id) is None:
                raise SafeCheckpointError(f"RawObject 证据不存在：{ref}。")
        elif kind == "extraction_event":
            event = unit_of_work.extraction_events.get(object_id)
            if event is None or event.task_run_id != task_run_id:
                raise SafeCheckpointError(f"ExtractionEvent 证据不存在或不属于任务：{ref}。")
        else:
            raise SafeCheckpointError(f"不支持的 checkpoint evidence 类型：{kind}。")


def _parse_watermark_positions(payload: Mapping[str, object]) -> tuple[WatermarkPosition, ...]:
    if set(payload) != {"version", "positions"} or payload.get("version") != 1:
        raise WatermarkAdvanceError("snapshot.watermark_after 必须使用 version=1 与 positions。")
    raw_positions = payload.get("positions")
    if (
        not isinstance(raw_positions, tuple)
        or not raw_positions
        or len(raw_positions) > _MAX_PARTITIONS_PER_PLAN
    ):
        raise WatermarkAdvanceError("watermark positions 必须是 1..1000 条 tuple。")
    positions: list[WatermarkPosition] = []
    for raw in raw_positions:
        if not isinstance(raw, Mapping) or set(raw) != {
            "partition_key",
            "effective_through",
            "known_through",
        }:
            raise WatermarkAdvanceError("watermark position 字段不完整或包含未知字段。")
        partition_key = raw["partition_key"]
        if not isinstance(partition_key, Mapping) or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in partition_key.items()
        ):
            raise WatermarkAdvanceError("watermark partition_key 必须是字符串 object。")
        positions.append(
            WatermarkPosition(
                partition_key=PartitionKey(partition_key),
                effective_through=_parse_datetime(
                    raw["effective_through"],
                    field_name="effective_through",
                ),
                known_through=_parse_datetime(
                    raw["known_through"],
                    field_name="known_through",
                ),
            )
        )
    if len({item.partition_key for item in positions}) != len(positions):
        raise WatermarkAdvanceError("watermark positions 不能重复 partition_key。")
    return tuple(sorted(positions, key=lambda item: str(item.partition_key)))


def _parse_datetime(value: object, *, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise WatermarkAdvanceError(f"{field_name} 必须是 ISO-8601 字符串。")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise WatermarkAdvanceError(f"{field_name} 不是有效 ISO-8601。") from None
    return _aware_utc(parsed, field_name=field_name)


def _aware_utc(value: datetime, *, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
    return value.astimezone(UTC)


def _positive_int(value: object, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PartitionPlanningBudgetError(f"{field_name} 必须是正整数。")
    return value


def _non_negative_int(value: object, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PartitionPlanningBudgetError(f"{field_name} 必须是非负整数。")
    return value
