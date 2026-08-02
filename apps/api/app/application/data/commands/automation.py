"""AutomationPolicy 的确定性触发计算、重叠决策与原子 Run 创建。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol, runtime_checkable
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from app.application.data.commands.runs import (
    AutomationRunContext,
    RunCreator,
    RunRequest,
)
from app.application.data.commands.task_execution import (
    cancel_run_in_unit_of_work,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AutomationCatchupMode,
    AutomationFiring,
    AutomationFiringOutcome,
    AutomationOverlapPolicy,
    AutomationPolicy,
    AutomationPolicyKey,
    AutomationPolicyStatus,
    AutomationTrigger,
    AutomationTriggerType,
    ControlAuditAction,
    ControlAuditEvent,
    ControlAuditResourceType,
    DataRun,
    DataScope,
    PartitionKey,
    ReleaseChannel,
    RunState,
    TimeRange,
    TriggerOrigin,
    stable_hash,
)
from app.domain.data.configuration import freeze_non_secret_json

_MAX_CRON_SEARCH_MINUTES = 1_051_200
_MAX_SCHEDULE_OCCURRENCES = 525_601


class AutomationEvaluationError(RuntimeError):
    """Automation evaluator 的稳定应用错误基类。"""


class AutomationPolicyNotFoundError(AutomationEvaluationError):
    """请求的 AutomationPolicy revision 不存在。"""


class AutomationScheduleError(AutomationEvaluationError):
    """触发表达式、日历事件或调度游标无法形成下一次 firing。"""


class AutomationScopeResolutionError(AutomationEvaluationError):
    """scope_template 无法解析为有界 DataScope。"""


@dataclass(frozen=True, slots=True)
class AutomationOccurrence:
    scheduled_for: datetime
    trigger_reference: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.scheduled_for, datetime)
            or self.scheduled_for.tzinfo is None
            or self.scheduled_for.utcoffset() is None
        ):
            raise ValueError("AutomationOccurrence.scheduled_for 必须带明确时区。")
        object.__setattr__(
            self,
            "scheduled_for",
            self.scheduled_for.astimezone(UTC),
        )
        object.__setattr__(
            self,
            "trigger_reference",
            freeze_non_secret_json(
                self.trigger_reference,
                field="automation_occurrence.trigger_reference",
            ),
        )


@dataclass(frozen=True, slots=True)
class AssetReleaseSignal:
    data_asset_id: str
    release_channel: ReleaseChannel
    release_id: str
    generation: int
    published_at: datetime

    def __post_init__(self) -> None:
        for field_name in ("data_asset_id", "release_id"):
            value = getattr(self, field_name)
            try:
                UUID(value)
            except (TypeError, ValueError, AttributeError):
                raise ValueError(f"{field_name} 必须是规范 UUID。") from None
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("release_channel 必须是 ReleaseChannel。")
        if (
            isinstance(self.generation, bool)
            or not isinstance(self.generation, int)
            or self.generation < 1
        ):
            raise ValueError("generation 必须是正整数。")
        if (
            not isinstance(self.published_at, datetime)
            or self.published_at.tzinfo is None
            or self.published_at.utcoffset() is None
        ):
            raise ValueError("published_at 必须带明确时区。")
        object.__setattr__(self, "published_at", self.published_at.astimezone(UTC))

    def occurrence(self) -> AutomationOccurrence:
        return AutomationOccurrence(
            scheduled_for=self.published_at,
            trigger_reference={
                "upstream_data_asset_id": self.data_asset_id,
                "release_channel": self.release_channel.value,
                "release_id": self.release_id,
                "generation": self.generation,
            },
        )


@runtime_checkable
class MarketCalendarReader(Protocol):
    """只读取已发布交易日历；实现不得调用行情供应商或外部网络。"""

    def list_occurrences(
        self,
        policy: AutomationPolicy,
        *,
        scheduled_from: datetime,
        scheduled_through: datetime,
        limit: int,
    ) -> Sequence[AutomationOccurrence]: ...

    def next_occurrence(
        self,
        policy: AutomationPolicy,
        *,
        after: datetime,
    ) -> AutomationOccurrence | None: ...


@dataclass(frozen=True, slots=True)
class AutomationRunInputs:
    scope: DataScope
    input_refs: tuple[str, ...] = ()
    source_id: str | None = None
    execution_budget: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.scope, DataScope):
            raise TypeError("AutomationRunInputs.scope 必须是 DataScope。")
        object.__setattr__(self, "input_refs", tuple(self.input_refs))
        object.__setattr__(
            self,
            "execution_budget",
            freeze_non_secret_json(
                self.execution_budget,
                field="automation_run_inputs.execution_budget",
            ),
        )


@runtime_checkable
class AutomationScopeResolver(Protocol):
    """把版本化 scope_template 与 firing 上下文解析为有界 Run 输入。"""

    def resolve(
        self,
        policy: AutomationPolicy,
        occurrence: AutomationOccurrence,
        *,
        previous_fire_at: datetime | None,
    ) -> AutomationRunInputs: ...


class TemplateAutomationScopeResolver:
    """安全解释有限的 scope template，不执行表达式或任意代码。"""

    _ALLOWED_KEYS = frozenset(
        {
            "time_range",
            "partitions",
            "entity_ids",
            "input_refs",
            "source_id",
            "execution_budget",
        }
    )

    def resolve(
        self,
        policy: AutomationPolicy,
        occurrence: AutomationOccurrence,
        *,
        previous_fire_at: datetime | None,
    ) -> AutomationRunInputs:
        template = policy.scope_template
        unknown = set(template) - self._ALLOWED_KEYS
        if unknown:
            raise AutomationScopeResolutionError(
                "scope_template 包含未知字段：" + ", ".join(sorted(unknown)) + "。"
            )
        start, end = self._time_range(
            template.get("time_range"),
            policy=policy,
            occurrence=occurrence,
            previous_fire_at=previous_fire_at,
        )
        partitions_value = template.get("partitions", ())
        if not isinstance(partitions_value, (tuple, list)):
            raise AutomationScopeResolutionError("scope_template.partitions 必须是数组。")
        partitions: list[PartitionKey] = []
        for item in partitions_value:
            if not isinstance(item, Mapping):
                raise AutomationScopeResolutionError("每个 partition 必须是 object。")
            if not all(
                isinstance(key, str) and isinstance(value, str) for key, value in item.items()
            ):
                raise AutomationScopeResolutionError("partition 维度和值必须是字符串。")
            partitions.append(PartitionKey(item))
        entity_ids_value = template.get("entity_ids", ())
        input_refs_value = template.get("input_refs", ())
        if not isinstance(entity_ids_value, (tuple, list)) or not all(
            isinstance(item, str) for item in entity_ids_value
        ):
            raise AutomationScopeResolutionError("scope_template.entity_ids 必须是字符串数组。")
        if not isinstance(input_refs_value, (tuple, list)) or not all(
            isinstance(item, str) for item in input_refs_value
        ):
            raise AutomationScopeResolutionError("scope_template.input_refs 必须是字符串数组。")
        input_refs = list(input_refs_value)
        release_id = occurrence.trigger_reference.get("release_id")
        if isinstance(release_id, str):
            release_ref = f"asset_release:{release_id}"
            if release_ref not in input_refs:
                input_refs.append(release_ref)
        source_id = template.get("source_id")
        if source_id is not None and not isinstance(source_id, str):
            raise AutomationScopeResolutionError("scope_template.source_id 必须是字符串。")
        budget = template.get("execution_budget", {})
        if not isinstance(budget, Mapping):
            raise AutomationScopeResolutionError("execution_budget 必须是 object。")
        return AutomationRunInputs(
            scope=DataScope(
                time_range=TimeRange(start, end),
                partitions=tuple(partitions),
                entity_ids=tuple(entity_ids_value),
            ),
            input_refs=tuple(input_refs),
            source_id=source_id,
            execution_budget=budget,
        )

    def _time_range(
        self,
        value: object,
        *,
        policy: AutomationPolicy,
        occurrence: AutomationOccurrence,
        previous_fire_at: datetime | None,
    ) -> tuple[datetime, datetime]:
        if value is None:
            start = previous_fire_at or policy.last_fire_at or policy.created_at
            end = occurrence.scheduled_for
        else:
            if not isinstance(value, Mapping) or set(value) != {"start", "end"}:
                raise AutomationScopeResolutionError(
                    "scope_template.time_range 必须只声明 start 和 end。"
                )
            start = self._boundary(
                value["start"],
                policy=policy,
                occurrence=occurrence,
                previous_fire_at=previous_fire_at,
            )
            end = self._boundary(
                value["end"],
                policy=policy,
                occurrence=occurrence,
                previous_fire_at=previous_fire_at,
            )
        if start >= end:
            raise AutomationScopeResolutionError(
                "自动化 scope 必须满足 start < end；首次同刻 firing 应显式声明 time_range。"
            )
        return start, end

    @staticmethod
    def _boundary(
        value: object,
        *,
        policy: AutomationPolicy,
        occurrence: AutomationOccurrence,
        previous_fire_at: datetime | None,
    ) -> datetime:
        if value == "scheduled_for":
            return occurrence.scheduled_for
        if value == "previous_fire_at":
            previous = previous_fire_at or policy.last_fire_at
            if previous is None:
                raise AutomationScopeResolutionError("首次 firing 没有 previous_fire_at。")
            return previous
        if value == "last_fire_at_or_policy_created_at":
            return previous_fire_at or policy.last_fire_at or policy.created_at
        if value == "policy_created_at":
            return policy.created_at
        if not isinstance(value, str):
            raise AutomationScopeResolutionError("time_range 边界必须是保留字或 ISO 时间。")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise AutomationScopeResolutionError("time_range 包含无效 ISO 时间。") from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise AutomationScopeResolutionError("time_range ISO 时间必须包含时区。")
        return parsed.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class AutomationEvaluationResult:
    policy: AutomationPolicy
    firings: tuple[AutomationFiring, ...]
    runs: tuple[DataRun, ...]
    changed: bool
    concurrent_reuse: bool = False


@dataclass(frozen=True, slots=True)
class _PlannedOccurrence:
    occurrence: AutomationOccurrence
    create_run: bool
    reason_code: str
    details: Mapping[str, object]
    next_fire_at: datetime | None


class AutomationScheduleCalculator:
    """计算 UTC firing；cron 按本地时区匹配，正确跨越 DST。"""

    def __init__(self, market_calendar_reader: MarketCalendarReader | None = None) -> None:
        self._market_calendar_reader = market_calendar_reader

    def initial_fire_at(
        self,
        trigger: AutomationTrigger,
        *,
        after: datetime,
    ) -> datetime | None:
        after = _aware_utc(after, field_name="after")
        if trigger.trigger_type is AutomationTriggerType.ASSET_RELEASE:
            return None
        if trigger.trigger_type is AutomationTriggerType.ONCE:
            return _parse_iso(trigger.config["scheduled_at"], field_name="scheduled_at")
        if trigger.trigger_type is AutomationTriggerType.INTERVAL:
            return self._next_interval(trigger, after=after, inclusive=True)
        if trigger.trigger_type is AutomationTriggerType.CRON:
            return self._next_cron(trigger, after=after, inclusive=True)
        raise AutomationScheduleError(
            "market_calendar 的首次时间必须通过已发布日历和具体 policy 解析。"
        )

    def plan_due(
        self,
        policy: AutomationPolicy,
        *,
        observed_at: datetime,
    ) -> tuple[_PlannedOccurrence, ...]:
        observed_at = _aware_utc(observed_at, field_name="observed_at")
        if policy.trigger.trigger_type is AutomationTriggerType.ASSET_RELEASE:
            raise AutomationScheduleError("asset_release 必须由发布信号驱动。")
        if policy.next_fire_at is None or policy.next_fire_at > observed_at:
            return ()
        if policy.trigger.trigger_type is AutomationTriggerType.MARKET_CALENDAR:
            occurrences = self._market_occurrences(policy, observed_at=observed_at)
        else:
            occurrences = self._time_occurrences(policy, observed_at=observed_at)
        return self._apply_catchup(policy, occurrences, observed_at=observed_at)

    def next_after(
        self,
        policy: AutomationPolicy,
        occurrence: AutomationOccurrence,
    ) -> datetime | None:
        trigger_type = policy.trigger.trigger_type
        if trigger_type is AutomationTriggerType.ONCE:
            return None
        if trigger_type is AutomationTriggerType.INTERVAL:
            return self._next_interval(
                policy.trigger,
                after=occurrence.scheduled_for,
                inclusive=False,
            )
        if trigger_type is AutomationTriggerType.CRON:
            return self._next_cron(
                policy.trigger,
                after=occurrence.scheduled_for,
                inclusive=False,
            )
        if trigger_type is AutomationTriggerType.MARKET_CALENDAR:
            reader = self._require_market_reader()
            following = reader.next_occurrence(policy, after=occurrence.scheduled_for)
            return None if following is None else following.scheduled_for
        return None

    def _time_occurrences(
        self,
        policy: AutomationPolicy,
        *,
        observed_at: datetime,
    ) -> tuple[AutomationOccurrence, ...]:
        assert policy.next_fire_at is not None
        first = policy.next_fire_at.astimezone(UTC)
        if policy.catchup_policy.mode is AutomationCatchupMode.SKIP:
            latest = self._latest_at_or_before(policy, observed_at)
            return (AutomationOccurrence(latest),)
        cutoff = observed_at - timedelta(seconds=policy.catchup_policy.max_lookback_seconds)
        cursor = first
        if cursor < cutoff:
            cursor = self._first_at_or_after(policy, cutoff)
        occurrences: list[AutomationOccurrence] = []
        while cursor <= observed_at:
            occurrences.append(AutomationOccurrence(cursor))
            if len(occurrences) > _MAX_SCHEDULE_OCCURRENCES:
                raise AutomationScheduleError("单次评估的调度 occurrence 超过安全上限。")
            following = self.next_after(policy, occurrences[-1])
            if following is None:
                break
            cursor = following
        if occurrences:
            return tuple(occurrences)
        latest = self._latest_at_or_before(policy, observed_at)
        return (AutomationOccurrence(latest),)

    def _market_occurrences(
        self,
        policy: AutomationPolicy,
        *,
        observed_at: datetime,
    ) -> tuple[AutomationOccurrence, ...]:
        reader = self._require_market_reader()
        assert policy.next_fire_at is not None
        scheduled_from = policy.next_fire_at
        if policy.catchup_policy.mode is not AutomationCatchupMode.SKIP:
            scheduled_from = max(
                scheduled_from,
                observed_at - timedelta(seconds=policy.catchup_policy.max_lookback_seconds),
            )
        occurrences = tuple(
            reader.list_occurrences(
                policy,
                scheduled_from=scheduled_from,
                scheduled_through=observed_at,
                limit=_MAX_SCHEDULE_OCCURRENCES,
            )
        )
        if not occurrences:
            raise AutomationScheduleError(
                "到期 market_calendar policy 在已发布日历中找不到对应 session event。"
            )
        if tuple(sorted(occurrences, key=lambda item: item.scheduled_for)) != occurrences:
            raise AutomationScheduleError("MarketCalendarReader 必须按时间升序返回。")
        return occurrences

    def _apply_catchup(
        self,
        policy: AutomationPolicy,
        occurrences: tuple[AutomationOccurrence, ...],
        *,
        observed_at: datetime,
    ) -> tuple[_PlannedOccurrence, ...]:
        mode = policy.catchup_policy.mode
        original_due = policy.next_fire_at
        assert original_due is not None
        cutoff = observed_at - timedelta(seconds=policy.catchup_policy.max_lookback_seconds)
        if mode is AutomationCatchupMode.SKIP:
            selected = occurrences[-1:]
            reason = (
                "catchup_skip_older" if selected[0].scheduled_for > original_due else "on_schedule"
            )
        elif mode is AutomationCatchupMode.LATEST:
            selected = occurrences[-1:]
            reason = "catchup_latest" if selected[0].scheduled_for > original_due else "on_schedule"
        else:
            selected = occurrences[: policy.catchup_policy.max_catchup_runs]
            reason = "catchup_all" if len(occurrences) > 1 else "on_schedule"
        plans: list[_PlannedOccurrence] = []
        for occurrence in selected:
            stale = mode is not AutomationCatchupMode.SKIP and occurrence.scheduled_for < cutoff
            plans.append(
                _PlannedOccurrence(
                    occurrence=occurrence,
                    create_run=not stale,
                    reason_code="stale_outside_catchup_window" if stale else reason,
                    details={
                        "catchup_mode": mode.value,
                        "due_count": len(occurrences),
                        "selected_count": len(selected),
                        "older_occurrences_skipped": occurrence.scheduled_for > original_due,
                    },
                    next_fire_at=self.next_after(policy, occurrence),
                )
            )
        return tuple(plans)

    def _first_at_or_after(
        self,
        policy: AutomationPolicy,
        instant: datetime,
    ) -> datetime:
        trigger_type = policy.trigger.trigger_type
        if trigger_type is AutomationTriggerType.INTERVAL:
            return self._next_interval(policy.trigger, after=instant, inclusive=True)
        if trigger_type is AutomationTriggerType.CRON:
            return self._next_cron(policy.trigger, after=instant, inclusive=True)
        assert policy.next_fire_at is not None
        return policy.next_fire_at

    def _latest_at_or_before(
        self,
        policy: AutomationPolicy,
        instant: datetime,
    ) -> datetime:
        if policy.trigger.trigger_type is AutomationTriggerType.ONCE:
            assert policy.next_fire_at is not None
            return policy.next_fire_at
        if policy.trigger.trigger_type is AutomationTriggerType.INTERVAL:
            anchor = _parse_iso(policy.trigger.config["anchor_at"], field_name="anchor_at")
            seconds = _config_int(
                policy.trigger.config["interval_seconds"],
                field_name="interval_seconds",
            )
            if instant < anchor:
                raise AutomationScheduleError("interval 尚未到首个 anchor。")
            steps = int((instant - anchor).total_seconds()) // seconds
            return anchor + timedelta(seconds=steps * seconds)
        if policy.trigger.trigger_type is AutomationTriggerType.CRON:
            return self._previous_cron(policy.trigger, at_or_before=instant)
        assert policy.next_fire_at is not None
        return policy.next_fire_at

    @staticmethod
    def _next_interval(
        trigger: AutomationTrigger,
        *,
        after: datetime,
        inclusive: bool,
    ) -> datetime:
        anchor = _parse_iso(trigger.config["anchor_at"], field_name="anchor_at")
        seconds = _config_int(
            trigger.config["interval_seconds"],
            field_name="interval_seconds",
        )
        if after < anchor or (inclusive and after == anchor):
            return anchor
        elapsed = (after - anchor).total_seconds()
        steps = int(elapsed // seconds)
        candidate = anchor + timedelta(seconds=steps * seconds)
        if candidate < after or not inclusive:
            candidate += timedelta(seconds=seconds)
        return candidate

    def _next_cron(
        self,
        trigger: AutomationTrigger,
        *,
        after: datetime,
        inclusive: bool,
    ) -> datetime:
        cursor = after.astimezone(UTC).replace(second=0, microsecond=0)
        if cursor < after or not inclusive:
            cursor += timedelta(minutes=1)
        fields = _cron_fields(trigger)
        for _ in range(_MAX_CRON_SEARCH_MINUTES):
            if _cron_matches(fields, cursor):
                return cursor
            cursor += timedelta(minutes=1)
        raise AutomationScheduleError("两年搜索窗口内找不到下一次 cron firing。")

    def _previous_cron(
        self,
        trigger: AutomationTrigger,
        *,
        at_or_before: datetime,
    ) -> datetime:
        cursor = at_or_before.astimezone(UTC).replace(second=0, microsecond=0)
        fields = _cron_fields(trigger)
        for _ in range(_MAX_CRON_SEARCH_MINUTES):
            if _cron_matches(fields, cursor):
                return cursor
            cursor -= timedelta(minutes=1)
        raise AutomationScheduleError("两年搜索窗口内找不到上一次 cron firing。")

    def _require_market_reader(self) -> MarketCalendarReader:
        if self._market_calendar_reader is None:
            raise AutomationScheduleError("market_calendar trigger 缺少发布日历读取端口。")
        return self._market_calendar_reader


class AutomationPolicyEvaluator:
    """每个 policy revision 使用独立事务；CAS 与 firing key 共同解决竞争。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        market_calendar_reader: MarketCalendarReader | None = None,
        scope_resolver: AutomationScopeResolver | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))
        self._schedule = AutomationScheduleCalculator(market_calendar_reader)
        self._scope_resolver = scope_resolver or TemplateAutomationScopeResolver()
        self._run_creator = RunCreator(
            unit_of_work_factory,
            clock=self._clock,
            id_factory=self._id_factory,
        )

    def evaluate_due(
        self,
        *,
        observed_at: datetime | None = None,
        limit: int = 100,
    ) -> tuple[AutomationEvaluationResult, ...]:
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        with self._unit_of_work_factory() as unit_of_work:
            due = tuple(unit_of_work.automation_policies.list_due(due_at=now, limit=limit))
        return tuple(
            self.evaluate_revision(
                policy.policy_key,
                policy.revision,
                observed_at=now,
            )
            for policy in due
        )

    def evaluate_revision(
        self,
        policy_key: AutomationPolicyKey,
        revision: int,
        *,
        observed_at: datetime | None = None,
    ) -> AutomationEvaluationResult:
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            policy = unit_of_work.automation_policies.get_revision(policy_key, revision)
            if policy is None:
                raise AutomationPolicyNotFoundError("AutomationPolicy revision 不存在。")
            if policy.status is not AutomationPolicyStatus.ENABLED:
                return AutomationEvaluationResult(policy, (), (), changed=False)
            plans = self._schedule.plan_due(policy, observed_at=now)
        if not plans:
            return AutomationEvaluationResult(policy, (), (), changed=False)
        return self._evaluate_plans(policy_key, revision, plans=plans, observed_at=now)

    def trigger_now(
        self,
        policy_key: AutomationPolicyKey,
        revision: int,
        *,
        requested_by: str,
        idempotency_key: str,
        reason: str,
        observed_at: datetime | None = None,
    ) -> AutomationEvaluationResult:
        """立即执行已启用政策，但不推进正常调度的 last/next fire 游标。"""

        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        for field_name, value, maximum in (
            ("requested_by", requested_by, 160),
            ("idempotency_key", idempotency_key, 256),
            ("reason", reason, 500),
        ):
            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
                or len(value) > maximum
            ):
                raise ValueError(
                    f"{field_name} 必须非空、无首尾空白且不超过 {maximum} 字符。"
                )
        firing_key = (
            "manual:"
            + stable_hash(
                {
                    "policy_key": policy_key,
                    "revision": revision,
                    "idempotency_key": idempotency_key,
                }
            ).value
        )
        request_hash = stable_hash(
            {
                "policy_key": policy_key,
                "revision": revision,
                "idempotency_key": idempotency_key,
                "requested_by": requested_by,
                "reason": reason,
            }
        ).value
        occurrence = AutomationOccurrence(
            scheduled_for=now,
            trigger_reference={
                "manual": True,
                "requested_by": requested_by,
            },
        )
        try:
            with self._unit_of_work_factory() as unit_of_work:
                policy = unit_of_work.automation_policies.get_revision(policy_key, revision)
                if policy is None:
                    raise AutomationPolicyNotFoundError("AutomationPolicy revision 不存在。")
                existing = unit_of_work.automation_firings.get_by_key(
                    policy.id,
                    policy.revision,
                    firing_key,
                )
                if existing is not None:
                    if existing.details.get("request_hash") != request_hash:
                        raise AutomationEvaluationError(
                            "立即触发幂等键已被不同请求占用。"
                        )
                    return self._existing_result(
                        unit_of_work,
                        policy,
                        (existing,),
                        concurrent_reuse=True,
                    )
                if policy.status is not AutomationPolicyStatus.ENABLED:
                    raise AutomationEvaluationError("只有 enabled AutomationPolicy 可以立即触发。")
                plan = _PlannedOccurrence(
                    occurrence=occurrence,
                    create_run=True,
                    reason_code="manual_trigger",
                    details={
                        "trigger_mode": "manual",
                        "request_hash": request_hash,
                    },
                    next_fire_at=policy.next_fire_at,
                )
                active_runs = list(
                    unit_of_work.data_runs.list_active_for_automation(
                        policy.id,
                        policy.revision,
                    )
                )
                decision = self._overlap_decision(
                    unit_of_work,
                    policy=policy,
                    active_runs=active_runs,
                    occurred_at=now,
                )
                run: DataRun | None = None
                outcome = AutomationFiringOutcome.SKIPPED
                reason_code = "manual_trigger"
                details: dict[str, object] = {}
                if decision[0] == "create":
                    inputs = self._scope_resolver.resolve(
                        policy,
                        occurrence,
                        previous_fire_at=policy.last_fire_at,
                    )
                    created = self._run_creator.create_in_unit_of_work(
                        unit_of_work,
                        self._run_request(
                            unit_of_work,
                            policy,
                            occurrence=occurrence,
                            firing_key=firing_key,
                            inputs=inputs,
                            observed_at=now,
                            reason_code="manual_trigger",
                            requested_by=requested_by,
                            reason=reason,
                        ),
                    )
                    run = created.run
                    outcome = (
                        AutomationFiringOutcome.RUN_REUSED
                        if created.reused
                        else AutomationFiringOutcome.RUN_CREATED
                    )
                    details["cancelled_run_ids"] = decision[2]
                    if decision[1] is not None:
                        reason_code = decision[1]
                elif decision[0] == "coalesce":
                    run = decision[3]
                    outcome = AutomationFiringOutcome.COALESCED
                    reason_code = "overlap_coalesced"
                elif decision[0] == "blocked":
                    outcome = AutomationFiringOutcome.BLOCKED
                    reason_code = "overlap_not_cancellable"
                    details["blocking_run_ids"] = tuple(item.id for item in decision[4])
                else:
                    reason_code = "overlap_skipped"
                firing = self._firing(
                    policy,
                    plan=plan,
                    firing_key=firing_key,
                    observed_at=now,
                    outcome=outcome,
                    reason_code=reason_code,
                    run_id=None if run is None else run.id,
                    extra_details=details,
                )
                unit_of_work.automation_firings.append(firing)
                unit_of_work.control_audits.append(
                    ControlAuditEvent(
                        id=str(
                            uuid5(
                                NAMESPACE_URL,
                                f"automation-policy:{policy.id}:trigger:{firing_key}",
                            )
                        ),
                        resource_type=ControlAuditResourceType.AUTOMATION_POLICY,
                        resource_id=policy.policy_key.value,
                        action=ControlAuditAction.AUTOMATION_TRIGGERED,
                        actor=requested_by,
                        reason=reason,
                        changes={
                            "firing_id": firing.id,
                            "outcome": firing.outcome.value,
                            "run_id": firing.run_id,
                        },
                        occurred_at=now,
                    )
                )
                unit_of_work.commit()
                return AutomationEvaluationResult(
                    policy=policy,
                    firings=(firing,),
                    runs=() if run is None else (run,),
                    changed=True,
                )
        except DataConcurrencyError:
            return self._read_concurrent_winner(
                policy_key,
                revision,
                firing_keys=(firing_key,),
            )

    def evaluate_asset_release(
        self,
        signal: AssetReleaseSignal,
        *,
        observed_at: datetime | None = None,
        limit: int = 1000,
    ) -> tuple[AutomationEvaluationResult, ...]:
        if not isinstance(signal, AssetReleaseSignal):
            raise TypeError("signal 必须是 AssetReleaseSignal。")
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        if now < signal.published_at:
            raise ValueError("observed_at 不能早于 AssetRelease.published_at。")
        with self._unit_of_work_factory() as unit_of_work:
            candidates = unit_of_work.automation_policies.list_enabled_by_trigger(
                AutomationTriggerType.ASSET_RELEASE,
                limit=limit,
            )
        matched = tuple(
            policy
            for policy in candidates
            if policy.trigger.config["upstream_data_asset_id"] == signal.data_asset_id
            and policy.trigger.config["release_channel"] == signal.release_channel.value
        )
        plan = _PlannedOccurrence(
            occurrence=signal.occurrence(),
            create_run=True,
            reason_code="asset_release",
            details={"catchup_mode": "event"},
            next_fire_at=None,
        )
        return tuple(
            self._evaluate_plans(
                policy.policy_key,
                policy.revision,
                plans=(plan,),
                observed_at=now,
            )
            for policy in matched
        )

    def _evaluate_plans(
        self,
        policy_key: AutomationPolicyKey,
        revision: int,
        *,
        plans: tuple[_PlannedOccurrence, ...],
        observed_at: datetime,
    ) -> AutomationEvaluationResult:
        firing_keys = tuple(
            self._firing_key(policy_key, revision, plan.occurrence) for plan in plans
        )
        try:
            with self._unit_of_work_factory() as unit_of_work:
                policy = unit_of_work.automation_policies.get_revision(policy_key, revision)
                if policy is None:
                    raise AutomationPolicyNotFoundError("AutomationPolicy revision 不存在。")
                existing_firings = tuple(
                    unit_of_work.automation_firings.get_by_key(
                        policy.id,
                        policy.revision,
                        firing_key,
                    )
                    for firing_key in firing_keys
                )
                if all(item is not None for item in existing_firings):
                    return self._existing_result(
                        unit_of_work,
                        policy,
                        tuple(item for item in existing_firings if item is not None),
                        concurrent_reuse=True,
                    )
                if any(item is not None for item in existing_firings):
                    raise AutomationEvaluationError(
                        "同一批 evaluation 只存在部分 firing，事务证据不完整。"
                    )
                if policy.status is not AutomationPolicyStatus.ENABLED:
                    return AutomationEvaluationResult(policy, (), (), changed=False)
                result = self._apply_plans(
                    unit_of_work,
                    policy=policy,
                    plans=plans,
                    firing_keys=firing_keys,
                    observed_at=observed_at,
                )
                unit_of_work.commit()
                return result
        except DataConcurrencyError:
            return self._read_concurrent_winner(
                policy_key,
                revision,
                firing_keys=firing_keys,
            )

    def _apply_plans(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        policy: AutomationPolicy,
        plans: tuple[_PlannedOccurrence, ...],
        firing_keys: tuple[str, ...],
        observed_at: datetime,
    ) -> AutomationEvaluationResult:
        original_lock_version = policy.lock_version
        working = policy
        active_runs = list(
            unit_of_work.data_runs.list_active_for_automation(policy.id, policy.revision)
        )
        firings: list[AutomationFiring] = []
        associated_runs: list[DataRun] = []
        for plan, firing_key in zip(plans, firing_keys, strict=True):
            existing = unit_of_work.automation_firings.get_by_key(
                policy.id,
                policy.revision,
                firing_key,
            )
            if existing is not None:
                firings.append(existing)
                continue
            if plan.occurrence.scheduled_for < working.updated_at:
                firing = self._firing(
                    working,
                    plan=plan,
                    firing_key=firing_key,
                    observed_at=observed_at,
                    outcome=AutomationFiringOutcome.SKIPPED,
                    reason_code="event_precedes_policy_revision",
                    run_id=None,
                    extra_details={},
                )
                firings.append(firing)
                continue

            run_for_firing: DataRun | None = None
            outcome = AutomationFiringOutcome.SKIPPED
            reason_code = plan.reason_code
            extra_details: dict[str, object] = {}
            if plan.create_run:
                decision = self._overlap_decision(
                    unit_of_work,
                    policy=working,
                    active_runs=active_runs,
                    occurred_at=observed_at,
                )
                if decision[0] == "create":
                    run_inputs = self._scope_resolver.resolve(
                        working,
                        plan.occurrence,
                        previous_fire_at=working.last_fire_at,
                    )
                    run_result = self._run_creator.create_in_unit_of_work(
                        unit_of_work,
                        self._run_request(
                            unit_of_work,
                            working,
                            occurrence=plan.occurrence,
                            firing_key=firing_key,
                            inputs=run_inputs,
                            observed_at=observed_at,
                            reason_code=plan.reason_code,
                        ),
                    )
                    outcome = (
                        AutomationFiringOutcome.RUN_REUSED
                        if run_result.reused
                        else AutomationFiringOutcome.RUN_CREATED
                    )
                    if run_result.run not in active_runs:
                        active_runs.append(run_result.run)
                    run_for_firing = run_result.run
                    extra_details["cancelled_run_ids"] = decision[2]
                    if decision[1] is not None:
                        reason_code = decision[1]
                elif decision[0] == "coalesce":
                    outcome = AutomationFiringOutcome.COALESCED
                    reason_code = "overlap_coalesced"
                    coalesced_run = decision[3]
                    if coalesced_run is None:
                        raise AutomationEvaluationError("coalesce 决策缺少目标 Run。")
                    run_for_firing = coalesced_run
                elif decision[0] == "blocked":
                    outcome = AutomationFiringOutcome.BLOCKED
                    reason_code = "overlap_not_cancellable"
                    extra_details["blocking_run_ids"] = tuple(run.id for run in decision[4])
                else:
                    outcome = AutomationFiringOutcome.SKIPPED
                    reason_code = "overlap_skipped"

            firing = self._firing(
                working,
                plan=plan,
                firing_key=firing_key,
                observed_at=observed_at,
                outcome=outcome,
                reason_code=reason_code,
                run_id=None if run_for_firing is None else run_for_firing.id,
                extra_details=extra_details,
            )
            firings.append(firing)
            if run_for_firing is not None and run_for_firing not in associated_runs:
                associated_runs.append(run_for_firing)
            working = working.record_firing(
                fired_at=plan.occurrence.scheduled_for,
                next_fire_at=plan.next_fire_at,
            )

        if working != policy and not unit_of_work.automation_policies.update_runtime(
            working,
            expected_lock_version=original_lock_version,
        ):
            raise DataConcurrencyError("AutomationPolicy 调度游标已被其他 evaluator 推进。")
        for firing in firings:
            unit_of_work.automation_firings.append(firing)
        return AutomationEvaluationResult(
            policy=working,
            firings=tuple(firings),
            runs=tuple(associated_runs),
            changed=working != policy or bool(firings),
        )

    def _overlap_decision(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        policy: AutomationPolicy,
        active_runs: list[DataRun],
        occurred_at: datetime,
    ) -> tuple[
        str,
        str | None,
        tuple[str, ...],
        DataRun | None,
        tuple[DataRun, ...],
    ]:
        if len(active_runs) < policy.max_concurrent_runs:
            return ("create", None, (), None, ())
        if policy.overlap_policy is AutomationOverlapPolicy.QUEUE:
            return ("create", "overlap_queued", (), None, ())
        if policy.overlap_policy is AutomationOverlapPolicy.SKIP:
            return ("skip", None, (), None, ())
        if policy.overlap_policy is AutomationOverlapPolicy.COALESCE:
            return ("coalesce", None, (), active_runs[-1], ())
        non_cancellable = tuple(
            run
            for run in active_runs
            if not RunState(
                status=run.status,
                degraded=run.degraded,
                degradation_reasons=run.degradation_reasons,
            ).can_cancel
        )
        if non_cancellable:
            return ("blocked", None, (), None, non_cancellable)
        cancelled_ids: list[str] = []
        for run in tuple(active_runs):
            cancellation = cancel_run_in_unit_of_work(
                unit_of_work,
                run,
                occurred_at=occurred_at,
                requested_by=f"automation:{policy.policy_key.value}",
                reason="AutomationPolicy overlap_policy=cancel_previous。",
            )
            cancelled_ids.append(cancellation.run.id)
        active_runs.clear()
        return (
            "create",
            "overlap_cancelled_previous",
            tuple(cancelled_ids),
            None,
            (),
        )

    def _run_request(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        policy: AutomationPolicy,
        *,
        occurrence: AutomationOccurrence,
        firing_key: str,
        inputs: AutomationRunInputs,
        observed_at: datetime,
        reason_code: str,
        requested_by: str | None = None,
        reason: str | None = None,
    ) -> RunRequest:
        asset = unit_of_work.data_assets.get(policy.data_asset_id)
        if asset is None:
            raise AutomationEvaluationError("AutomationPolicy 引用的 DataAsset 不存在。")
        contract = unit_of_work.data_contracts.get_active(asset.asset_key)
        if contract is None or contract.id != policy.data_contract_id:
            raise AutomationEvaluationError("AutomationPolicy 的 active contract 已漂移。")
        source_policy = unit_of_work.source_selection_policies.get_active(contract.id)
        quality_policy = unit_of_work.quality_policy_versions.get_active(contract.id)
        if (
            source_policy is None
            or source_policy.id != policy.source_selection_policy_id
            or quality_policy is None
            or quality_policy.id != policy.quality_policy_version_id
        ):
            raise AutomationEvaluationError("AutomationPolicy 冻结的 active policy 已漂移。")
        return RunRequest(
            asset_key=asset.asset_key,
            contract_version=contract.version,
            source_selection_policy_version=source_policy.version,
            quality_policy_version=quality_policy.version,
            trigger_origin=TriggerOrigin.AUTOMATION,
            selection_mode=policy.selection_mode,
            run_target=policy.run_target,
            scope=inputs.scope,
            idempotency_key=firing_key,
            requested_by=requested_by or f"automation:{policy.policy_key.value}",
            source_id=inputs.source_id,
            frozen_input_refs=inputs.input_refs,
            automation=AutomationRunContext(
                policy_key=policy.policy_key,
                revision=policy.revision,
                firing_key=firing_key,
            ),
            trigger_context={
                "scheduled_for": occurrence.scheduled_for,
                "evaluated_at": observed_at,
                "trigger_type": policy.trigger.trigger_type.value,
                "trigger_reference": occurrence.trigger_reference,
                "reason_code": reason_code,
                "priority": policy.priority,
                "release_channel": (
                    None if policy.release_channel is None else policy.release_channel.value
                ),
            },
            execution_budget=inputs.execution_budget,
            reason=reason,
        )

    def _firing(
        self,
        policy: AutomationPolicy,
        *,
        plan: _PlannedOccurrence,
        firing_key: str,
        observed_at: datetime,
        outcome: AutomationFiringOutcome,
        reason_code: str,
        run_id: str | None,
        extra_details: Mapping[str, object],
    ) -> AutomationFiring:
        return AutomationFiring(
            id=self._id_factory(),
            automation_policy_id=policy.id,
            automation_policy_revision=policy.revision,
            policy_key=policy.policy_key,
            firing_key=firing_key,
            trigger_type=policy.trigger.trigger_type,
            scheduled_for=plan.occurrence.scheduled_for,
            evaluated_at=observed_at,
            outcome=outcome,
            reason_code=reason_code,
            run_id=run_id,
            trigger_reference=plan.occurrence.trigger_reference,
            details={
                **dict(plan.details),
                "overlap_policy": policy.overlap_policy.value,
                "max_concurrent_runs": policy.max_concurrent_runs,
                **dict(extra_details),
            },
            created_at=observed_at,
        )

    def _existing_result(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        policy: AutomationPolicy,
        firings: tuple[AutomationFiring, ...],
        *,
        concurrent_reuse: bool = False,
    ) -> AutomationEvaluationResult:
        runs = tuple(
            run
            for firing in firings
            if firing.run_id is not None
            if (run := unit_of_work.data_runs.get(firing.run_id)) is not None
        )
        return AutomationEvaluationResult(
            policy=policy,
            firings=firings,
            runs=runs,
            changed=False,
            concurrent_reuse=concurrent_reuse,
        )

    def _read_concurrent_winner(
        self,
        policy_key: AutomationPolicyKey,
        revision: int,
        *,
        firing_keys: tuple[str, ...],
    ) -> AutomationEvaluationResult:
        with self._unit_of_work_factory() as unit_of_work:
            policy = unit_of_work.automation_policies.get_revision(policy_key, revision)
            if policy is None:
                raise AutomationPolicyNotFoundError("AutomationPolicy revision 不存在。")
            firings = tuple(
                firing
                for key in firing_keys
                if (
                    firing := unit_of_work.automation_firings.get_by_key(
                        policy.id,
                        policy.revision,
                        key,
                    )
                )
                is not None
            )
            if len(firings) != len(firing_keys):
                raise DataConcurrencyError("Evaluator 竞争失败且未发现完整 firing 胜者。")
            return self._existing_result(
                unit_of_work,
                policy,
                firings,
                concurrent_reuse=True,
            )

    @staticmethod
    def _firing_key(
        policy_key: AutomationPolicyKey,
        revision: int,
        occurrence: AutomationOccurrence,
    ) -> str:
        digest = stable_hash(
            {
                "policy_key": policy_key,
                "revision": revision,
                "scheduled_for": occurrence.scheduled_for,
                "trigger_reference": occurrence.trigger_reference,
            }
        )
        return f"firing:{digest.value}"


def _aware_utc(value: datetime, *, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
    return value.astimezone(UTC)


def _parse_iso(value: object, *, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise AutomationScheduleError(f"{field_name} 必须是 ISO 时间字符串。")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise AutomationScheduleError(f"{field_name} 不是有效 ISO 时间。") from None
    return _aware_utc(parsed, field_name=field_name)


def _config_int(value: object, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise AutomationScheduleError(f"{field_name} 必须是整数。")
    return value


def _cron_values(token: str, *, minimum: int, maximum: int) -> frozenset[int]:
    values: set[int] = set()
    for part in token.split(","):
        step = 1
        base = part
        if "/" in part:
            base, step_text = part.split("/", 1)
            try:
                step = int(step_text)
            except ValueError:
                raise AutomationScheduleError("cron step 必须是整数。") from None
            if step < 1:
                raise AutomationScheduleError("cron step 必须是正整数。")
        if base == "*":
            start, end = minimum, maximum
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            try:
                start, end = int(start_text), int(end_text)
            except ValueError:
                raise AutomationScheduleError("cron range 必须使用整数。") from None
        else:
            try:
                start = end = int(base)
            except ValueError:
                raise AutomationScheduleError("cron field 必须使用整数、范围或通配符。") from None
        if start < minimum or end > maximum or start > end:
            raise AutomationScheduleError(f"cron field 必须在 {minimum} 到 {maximum} 范围内。")
        values.update(range(start, end + 1, step))
    return frozenset(values)


type _CronFields = tuple[
    frozenset[int],
    frozenset[int],
    frozenset[int],
    frozenset[int],
    frozenset[int],
    bool,
    bool,
    ZoneInfo,
]


def _cron_fields(trigger: AutomationTrigger) -> _CronFields:
    expression = trigger.config["expression"]
    timezone_name = trigger.config["timezone"]
    assert isinstance(expression, str)
    assert isinstance(timezone_name, str)
    minute_text, hour_text, day_text, month_text, weekday_text = expression.split()
    return (
        _cron_values(minute_text, minimum=0, maximum=59),
        _cron_values(hour_text, minimum=0, maximum=23),
        _cron_values(day_text, minimum=1, maximum=31),
        _cron_values(month_text, minimum=1, maximum=12),
        _cron_values(weekday_text, minimum=0, maximum=7),
        day_text == "*",
        weekday_text == "*",
        ZoneInfo(timezone_name),
    )


def _cron_matches(fields: _CronFields, instant: datetime) -> bool:
    minute, hour, day, month, weekday, any_day, any_weekday, timezone = fields
    local = instant.astimezone(timezone)
    cron_weekday = (local.weekday() + 1) % 7
    weekday_matches = cron_weekday in weekday or (cron_weekday == 0 and 7 in weekday)
    day_matches = local.day in day
    if not any_day and not any_weekday:
        calendar_day_matches = day_matches or weekday_matches
    else:
        calendar_day_matches = day_matches and weekday_matches
    return (
        local.minute in minute
        and local.hour in hour
        and local.month in month
        and calendar_day_matches
    )
