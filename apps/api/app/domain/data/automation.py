"""版本化自动化政策及其调度运行态。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.data.assets import AssetStatus, DataAsset, DataContract
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AutomationPolicyKey
from app.domain.data.orchestration import RunTarget, SelectionMode
from app.domain.data.quality import QualityPolicyVersion
from app.domain.data.scope import ReleaseChannel
from app.domain.data.source_selection import SourceSelectionPolicy
from app.domain.data.state_machines import DefinitionStatus

_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_CRON_TOKEN_PATTERN = re.compile(r"[0-9*/,-]+")
_FIRING_KEY_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
_REASON_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


class AutomationPolicyStatus(StrEnum):
    DRAFT = "draft"
    ENABLED = "enabled"
    PAUSED = "paused"
    DISABLED = "disabled"


class AutomationTriggerType(StrEnum):
    ONCE = "once"
    CRON = "cron"
    INTERVAL = "interval"
    MARKET_CALENDAR = "market_calendar"
    ASSET_RELEASE = "asset_release"


class AutomationOverlapPolicy(StrEnum):
    SKIP = "skip"
    QUEUE = "queue"
    COALESCE = "coalesce"
    CANCEL_PREVIOUS = "cancel_previous"


class AutomationCatchupMode(StrEnum):
    SKIP = "skip"
    LATEST = "latest"
    ALL = "all"


class AutomationFiringOutcome(StrEnum):
    RUN_CREATED = "run_created"
    RUN_REUSED = "run_reused"
    SKIPPED = "skipped"
    COALESCED = "coalesced"
    BLOCKED = "blocked"


_AUTOMATION_TRANSITIONS: Mapping[
    AutomationPolicyStatus,
    frozenset[AutomationPolicyStatus],
] = MappingProxyType(
    {
        AutomationPolicyStatus.DRAFT: frozenset(
            {AutomationPolicyStatus.ENABLED, AutomationPolicyStatus.DISABLED}
        ),
        AutomationPolicyStatus.ENABLED: frozenset(
            {AutomationPolicyStatus.PAUSED, AutomationPolicyStatus.DISABLED}
        ),
        AutomationPolicyStatus.PAUSED: frozenset(
            {AutomationPolicyStatus.ENABLED, AutomationPolicyStatus.DISABLED}
        ),
        AutomationPolicyStatus.DISABLED: frozenset(),
    }
)


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_revision(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field_name} 必须在 1 到 2147483647 之间。")


def _validate_aware_datetime(value: datetime | None, *, field_name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须为空或带明确时区。")


def _validate_actor_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


def _parse_aware_iso(value: object, *, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是带时区的 ISO 8601 字符串。")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field_name} 必须是有效 ISO 8601 时间。") from None
    _validate_aware_datetime(parsed, field_name=field_name)
    return parsed


def _validate_cron_field(
    token: str,
    *,
    minimum: int,
    maximum: int,
) -> None:
    for part in token.split(","):
        if not part:
            raise ValueError("cron field 不能包含空白列表项。")
        base, separator, step_text = part.partition("/")
        if separator:
            if "/" in step_text or not step_text.isdigit() or int(step_text) < 1:
                raise ValueError("cron step 必须是正整数。")
        if base == "*":
            continue
        start_text, range_separator, end_text = base.partition("-")
        if not start_text.isdigit() or (
            range_separator and (not end_text.isdigit() or "-" in end_text)
        ):
            raise ValueError("cron field 必须使用整数、范围或通配符。")
        start = int(start_text)
        end = int(end_text) if range_separator else start
        if start < minimum or end > maximum or start > end:
            raise ValueError(f"cron field 必须在 {minimum} 到 {maximum} 范围内。")


@dataclass(frozen=True, slots=True)
class AutomationTrigger:
    trigger_type: AutomationTriggerType
    config: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.trigger_type, AutomationTriggerType):
            raise TypeError("automation_trigger.trigger_type 必须是 AutomationTriggerType。")
        config = freeze_non_secret_json(
            self.config,
            field="automation_trigger.config",
        )
        keys = set(config)
        if self.trigger_type is AutomationTriggerType.ONCE:
            if keys != {"scheduled_at"}:
                raise ValueError("once trigger 只能声明 scheduled_at。")
            _parse_aware_iso(config["scheduled_at"], field_name="scheduled_at")
        elif self.trigger_type is AutomationTriggerType.CRON:
            if keys != {"expression", "timezone"}:
                raise ValueError("cron trigger 必须声明 expression 和 timezone。")
            expression = config["expression"]
            timezone = config["timezone"]
            if not isinstance(expression, str) or len(expression.split()) != 5:
                raise ValueError("cron expression 必须使用五段标准表达式。")
            tokens = expression.split()
            if any(_CRON_TOKEN_PATTERN.fullmatch(token) is None for token in tokens):
                raise ValueError("cron expression 包含不受支持的 token。")
            for token, minimum, maximum in zip(
                tokens,
                (0, 0, 1, 1, 0),
                (59, 23, 31, 12, 7),
                strict=True,
            ):
                _validate_cron_field(token, minimum=minimum, maximum=maximum)
            if not isinstance(timezone, str):
                raise TypeError("cron timezone 必须是字符串。")
            try:
                ZoneInfo(timezone)
            except ZoneInfoNotFoundError:
                raise ValueError(f"cron timezone 不是有效 IANA 时区：{timezone}。") from None
        elif self.trigger_type is AutomationTriggerType.INTERVAL:
            if keys != {"interval_seconds", "anchor_at"}:
                raise ValueError("interval trigger 必须声明 interval_seconds 和 anchor_at。")
            interval = config["interval_seconds"]
            if (
                isinstance(interval, bool)
                or not isinstance(interval, int)
                or not 60 <= interval <= 31_536_000
            ):
                raise ValueError("interval_seconds 必须在 60 到 31536000 之间。")
            _parse_aware_iso(config["anchor_at"], field_name="anchor_at")
        elif self.trigger_type is AutomationTriggerType.MARKET_CALENDAR:
            if keys != {
                "calendar_asset_id",
                "release_channel",
                "session_event",
                "offset_seconds",
            }:
                raise ValueError("market_calendar trigger 必须声明日历资产、通道、事件和偏移。")
            calendar_asset_id = config["calendar_asset_id"]
            if not isinstance(calendar_asset_id, str):
                raise TypeError("calendar_asset_id 必须是字符串。")
            _validate_uuid(calendar_asset_id, field_name="calendar_asset_id")
            channel = config["release_channel"]
            if not isinstance(channel, str):
                raise TypeError("release_channel 必须是字符串。")
            ReleaseChannel(channel)
            if config["session_event"] not in {"open", "close"}:
                raise ValueError("session_event 只能是 open 或 close。")
            offset = config["offset_seconds"]
            if (
                isinstance(offset, bool)
                or not isinstance(offset, int)
                or not -86_400 <= offset <= 86_400
            ):
                raise ValueError("offset_seconds 必须在 -86400 到 86400 之间。")
        else:
            if keys != {"upstream_data_asset_id", "release_channel"}:
                raise ValueError(
                    "asset_release trigger 必须声明 upstream_data_asset_id 和 release_channel。"
                )
            upstream_id = config["upstream_data_asset_id"]
            if not isinstance(upstream_id, str):
                raise TypeError("upstream_data_asset_id 必须是字符串。")
            _validate_uuid(upstream_id, field_name="upstream_data_asset_id")
            channel = config["release_channel"]
            if not isinstance(channel, str):
                raise TypeError("release_channel 必须是字符串。")
            ReleaseChannel(channel)
        object.__setattr__(self, "config", config)

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "trigger_type": self.trigger_type,
                "config": self.config,
            }
        )


@dataclass(frozen=True, slots=True)
class AutomationCatchupPolicy:
    mode: AutomationCatchupMode
    max_catchup_runs: int
    max_lookback_seconds: int

    def __post_init__(self) -> None:
        if not isinstance(self.mode, AutomationCatchupMode):
            raise TypeError("catchup_policy.mode 必须是 AutomationCatchupMode。")
        for field_name, upper_bound in (
            ("max_catchup_runs", 1000),
            ("max_lookback_seconds", 31_536_000),
        ):
            value = getattr(self, field_name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= upper_bound
            ):
                raise ValueError(f"{field_name} 必须在 0 到 {upper_bound} 之间。")
        if self.mode is AutomationCatchupMode.SKIP:
            if self.max_catchup_runs != 0 or self.max_lookback_seconds != 0:
                raise ValueError("skip catchup 不得保存补跑数量或回看窗口。")
        elif self.max_catchup_runs < 1 or self.max_lookback_seconds < 1:
            raise ValueError("latest/all catchup 必须声明有界补跑数量和回看窗口。")
        if self.mode is AutomationCatchupMode.LATEST and self.max_catchup_runs != 1:
            raise ValueError("latest catchup 的 max_catchup_runs 必须为 1。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "mode": self.mode,
                "max_catchup_runs": self.max_catchup_runs,
                "max_lookback_seconds": self.max_lookback_seconds,
            }
        )


@dataclass(frozen=True, slots=True)
class AutomationPolicy:
    """配置内容按 revision 冻结，调度状态使用乐观锁推进。"""

    id: str
    policy_key: AutomationPolicyKey
    revision: int
    data_asset_id: str
    data_contract_id: str
    source_selection_policy_id: str
    quality_policy_version_id: str
    name: str
    status: AutomationPolicyStatus
    trigger: AutomationTrigger
    selection_mode: SelectionMode
    run_target: RunTarget
    scope_template: Mapping[str, object]
    release_channel: ReleaseChannel | None
    priority: int
    overlap_policy: AutomationOverlapPolicy
    catchup_policy: AutomationCatchupPolicy
    max_concurrent_runs: int
    created_by: str
    created_at: datetime
    updated_at: datetime
    next_fire_at: datetime | None
    last_fire_at: datetime | None
    lock_version: int
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="automation_policy.id")
        if not isinstance(self.policy_key, AutomationPolicyKey):
            raise TypeError("policy_key 必须是 AutomationPolicyKey。")
        _validate_revision(self.revision, field_name="automation_policy.revision")
        for field_name in (
            "data_asset_id",
            "data_contract_id",
            "source_selection_policy_id",
            "quality_policy_version_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=field_name)
        if (
            not isinstance(self.name, str)
            or not self.name
            or self.name != self.name.strip()
            or len(self.name) > 160
        ):
            raise ValueError("automation_policy.name 必须非空、无首尾空白且不超过 160 字符。")
        if not isinstance(self.status, AutomationPolicyStatus):
            raise TypeError("automation_policy.status 必须是 AutomationPolicyStatus。")
        if not isinstance(self.trigger, AutomationTrigger):
            raise TypeError("automation_policy.trigger 必须是 AutomationTrigger。")
        if not isinstance(self.selection_mode, SelectionMode):
            raise TypeError("selection_mode 必须是 SelectionMode。")
        if not isinstance(self.run_target, RunTarget):
            raise TypeError("run_target 必须是 RunTarget。")
        if self.release_channel is not None and not isinstance(
            self.release_channel,
            ReleaseChannel,
        ):
            raise TypeError("release_channel 必须为空或 ReleaseChannel。")
        if self.run_target in {RunTarget.END_TO_END, RunTarget.PUBLISH_EXISTING}:
            if self.release_channel is None:
                raise ValueError("end_to_end/publish_existing 自动化必须声明 release_channel。")
        elif self.release_channel is not None:
            raise ValueError("非发布型自动化不能声明 release_channel。")
        if (
            isinstance(self.priority, bool)
            or not isinstance(self.priority, int)
            or not -100 <= self.priority <= 100
        ):
            raise ValueError("priority 必须在 -100 到 100 之间。")
        if not isinstance(self.overlap_policy, AutomationOverlapPolicy):
            raise TypeError("overlap_policy 必须是 AutomationOverlapPolicy。")
        if not isinstance(self.catchup_policy, AutomationCatchupPolicy):
            raise TypeError("catchup_policy 必须是 AutomationCatchupPolicy。")
        if (
            isinstance(self.max_concurrent_runs, bool)
            or not isinstance(self.max_concurrent_runs, int)
            or not 1 <= self.max_concurrent_runs <= 32
        ):
            raise ValueError("max_concurrent_runs 必须在 1 到 32 之间。")
        if self.overlap_policy is AutomationOverlapPolicy.SKIP and self.max_concurrent_runs != 1:
            raise ValueError("overlap_policy=skip 时 max_concurrent_runs 必须为 1。")
        _validate_actor_ref(self.created_by, field_name="automation_policy.created_by")
        for field_name in ("created_at", "updated_at", "next_fire_at", "last_fire_at"):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.created_at is None or self.updated_at is None:
            raise ValueError("AutomationPolicy 必须保存 created_at 和 updated_at。")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at 不能早于 created_at。")
        if (
            isinstance(self.lock_version, bool)
            or not isinstance(self.lock_version, int)
            or self.lock_version < 1
        ):
            raise ValueError("lock_version 必须是正整数。")
        event_driven = self.trigger.trigger_type is AutomationTriggerType.ASSET_RELEASE
        if self.status is AutomationPolicyStatus.ENABLED:
            if event_driven != (self.next_fire_at is None):
                raise ValueError(
                    "enabled 时间型自动化必须有 next_fire_at，asset_release 自动化必须为空。"
                )
        elif self.next_fire_at is not None:
            raise ValueError("draft/paused/disabled 自动化的 next_fire_at 必须为空。")
        if (
            self.last_fire_at is not None
            and self.next_fire_at is not None
            and self.next_fire_at <= self.last_fire_at
        ):
            raise ValueError("next_fire_at 必须晚于 last_fire_at。")
        scope_template = freeze_non_secret_json(
            self.scope_template,
            field="automation_policy.scope_template",
        )
        if self.selection_mode is SelectionMode.RANGE and "time_range" not in scope_template:
            raise ValueError("range 自动化的 scope_template 必须声明 time_range。")
        if self.selection_mode is SelectionMode.PARTITIONS and not scope_template.get("partitions"):
            raise ValueError("partitions 自动化的 scope_template 必须声明 partitions。")
        if self.selection_mode is SelectionMode.REPLAY and not scope_template.get("input_refs"):
            raise ValueError("replay 自动化的 scope_template 必须冻结 input_refs。")
        object.__setattr__(self, "scope_template", scope_template)
        expected_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_hash:
            raise ValueError("definition_hash 与 canonical AutomationPolicy 不一致。")
        object.__setattr__(self, "definition_hash", expected_hash)

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "policy_key": self.policy_key,
                "revision": self.revision,
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "source_selection_policy_id": self.source_selection_policy_id,
                "quality_policy_version_id": self.quality_policy_version_id,
                "name": self.name,
                "trigger": self.trigger,
                "selection_mode": self.selection_mode,
                "run_target": self.run_target,
                "scope_template": self.scope_template,
                "release_channel": self.release_channel,
                "priority": self.priority,
                "overlap_policy": self.overlap_policy,
                "catchup_policy": self.catchup_policy,
                "max_concurrent_runs": self.max_concurrent_runs,
            }
        )

    def transition(
        self,
        target: AutomationPolicyStatus,
        *,
        occurred_at: datetime,
        next_fire_at: datetime | None = None,
    ) -> AutomationPolicy:
        if not isinstance(target, AutomationPolicyStatus):
            raise TypeError("automation policy target 必须是 AutomationPolicyStatus。")
        if target not in _AUTOMATION_TRANSITIONS[self.status]:
            raise ValueError(
                f"AutomationPolicy 不允许从 {self.status.value} 转移到 {target.value}。"
            )
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        if occurred_at < self.updated_at:
            raise ValueError("AutomationPolicy 状态时间不能早于当前 updated_at。")
        return replace(
            self,
            status=target,
            next_fire_at=next_fire_at if target is AutomationPolicyStatus.ENABLED else None,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def record_firing(
        self,
        *,
        fired_at: datetime,
        next_fire_at: datetime | None,
    ) -> AutomationPolicy:
        if self.status is not AutomationPolicyStatus.ENABLED:
            raise ValueError("只有 enabled AutomationPolicy 可以记录 firing。")
        _validate_aware_datetime(fired_at, field_name="fired_at")
        if fired_at < self.updated_at:
            raise ValueError("fired_at 不能早于当前 AutomationPolicy.updated_at。")
        if self.last_fire_at is not None:
            event_driven = self.trigger.trigger_type is AutomationTriggerType.ASSET_RELEASE
            invalid_order = (
                fired_at < self.last_fire_at if event_driven else fired_at <= self.last_fire_at
            )
            if invalid_order:
                raise ValueError("时间型 firing 必须严格递增；事件型 firing 不得早于上一事件。")
        if self.next_fire_at is not None and fired_at < self.next_fire_at:
            raise ValueError("时间型 AutomationPolicy 不能提前 firing。")
        is_once = self.trigger.trigger_type is AutomationTriggerType.ONCE
        if is_once and next_fire_at is not None:
            raise ValueError("once AutomationPolicy 触发后不能声明下一次触发时间。")
        if (
            not is_once
            and self.trigger.trigger_type is not AutomationTriggerType.ASSET_RELEASE
            and next_fire_at is None
        ):
            raise ValueError("周期型 AutomationPolicy 触发后必须声明下一次触发时间。")
        return replace(
            self,
            status=(AutomationPolicyStatus.DISABLED if is_once else AutomationPolicyStatus.ENABLED),
            last_fire_at=fired_at,
            next_fire_at=next_fire_at,
            updated_at=fired_at,
            lock_version=self.lock_version + 1,
        )


@dataclass(frozen=True, slots=True)
class AutomationFiring:
    """一次确定性 firing 的不可变决策事实，包括未创建 Run 的结果。"""

    id: str
    automation_policy_id: str
    automation_policy_revision: int
    policy_key: AutomationPolicyKey
    firing_key: str
    trigger_type: AutomationTriggerType
    scheduled_for: datetime
    evaluated_at: datetime
    outcome: AutomationFiringOutcome
    reason_code: str
    run_id: str | None
    trigger_reference: Mapping[str, object]
    details: Mapping[str, object]
    created_at: datetime

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="automation_firing.id")
        _validate_uuid(
            self.automation_policy_id,
            field_name="automation_firing.automation_policy_id",
        )
        _validate_revision(
            self.automation_policy_revision,
            field_name="automation_firing.automation_policy_revision",
        )
        if not isinstance(self.policy_key, AutomationPolicyKey):
            raise TypeError("automation_firing.policy_key 必须是 AutomationPolicyKey。")
        if (
            not isinstance(self.firing_key, str)
            or not 1 <= len(self.firing_key) <= 256
            or _FIRING_KEY_PATTERN.fullmatch(self.firing_key) is None
        ):
            raise ValueError("automation_firing.firing_key 格式无效或超过 256 字符。")
        if not isinstance(self.trigger_type, AutomationTriggerType):
            raise TypeError("automation_firing.trigger_type 必须是 AutomationTriggerType。")
        for field_name in ("scheduled_for", "evaluated_at", "created_at"):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.evaluated_at < self.scheduled_for:
            raise ValueError("automation_firing.evaluated_at 不能早于 scheduled_for。")
        if self.created_at != self.evaluated_at:
            raise ValueError("automation_firing.created_at 必须等于 evaluated_at。")
        if not isinstance(self.outcome, AutomationFiringOutcome):
            raise TypeError("automation_firing.outcome 必须是 AutomationFiringOutcome。")
        if (
            not isinstance(self.reason_code, str)
            or len(self.reason_code) > 96
            or _REASON_CODE_PATTERN.fullmatch(self.reason_code) is None
        ):
            raise ValueError("automation_firing.reason_code 必须是小写 snake_case。")
        outcomes_with_run = {
            AutomationFiringOutcome.RUN_CREATED,
            AutomationFiringOutcome.RUN_REUSED,
            AutomationFiringOutcome.COALESCED,
        }
        if (self.outcome in outcomes_with_run) != (self.run_id is not None):
            raise ValueError("automation_firing outcome 与 run_id 上下文不一致。")
        if self.run_id is not None:
            _validate_uuid(self.run_id, field_name="automation_firing.run_id")
        object.__setattr__(
            self,
            "trigger_reference",
            freeze_non_secret_json(
                self.trigger_reference,
                field="automation_firing.trigger_reference",
            ),
        )
        object.__setattr__(
            self,
            "details",
            freeze_non_secret_json(
                self.details,
                field="automation_firing.details",
            ),
        )

    def to_log_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "automation_firing_id": self.id,
                "automation_policy_id": self.automation_policy_id,
                "automation_policy_revision": self.automation_policy_revision,
                "firing_key": self.firing_key,
                "outcome": self.outcome.value,
                "reason_code": self.reason_code,
                "run_id": self.run_id,
            }
        )


def validate_automation_policy_references(
    policy: AutomationPolicy,
    *,
    asset: DataAsset,
    contract: DataContract,
    source_selection_policy: SourceSelectionPolicy,
    quality_policy: QualityPolicyVersion,
) -> None:
    """启用前证明自动化冻结的是同一资产契约下的 active 政策版本。"""

    if policy.data_asset_id != asset.id:
        raise ValueError("AutomationPolicy 引用了不同的 DataAsset。")
    if policy.data_contract_id != contract.id or contract.data_asset_id != asset.id:
        raise ValueError("AutomationPolicy 的 DataContract 不属于目标 DataAsset。")
    if (
        policy.source_selection_policy_id != source_selection_policy.id
        or source_selection_policy.data_contract_id != contract.id
    ):
        raise ValueError("AutomationPolicy 的 SourceSelectionPolicy 不属于目标契约。")
    if (
        policy.quality_policy_version_id != quality_policy.id
        or quality_policy.data_contract_id != contract.id
    ):
        raise ValueError("AutomationPolicy 的 QualityPolicyVersion 不属于目标契约。")
    if policy.status in {
        AutomationPolicyStatus.ENABLED,
        AutomationPolicyStatus.PAUSED,
    }:
        if asset.status is not AssetStatus.ACTIVE:
            raise ValueError("可运行 AutomationPolicy 只能绑定 active DataAsset。")
        if contract.status is not DefinitionStatus.ACTIVE:
            raise ValueError("可运行 AutomationPolicy 只能绑定 active DataContract。")
        if source_selection_policy.status is not DefinitionStatus.ACTIVE:
            raise ValueError("可运行 AutomationPolicy 必须冻结 active 来源政策。")
        if quality_policy.status is not DefinitionStatus.ACTIVE:
            raise ValueError("可运行 AutomationPolicy 必须冻结 active 质量政策。")
        if contract.default_quality_policy_version_id != quality_policy.id:
            raise ValueError("AutomationPolicy 必须使用 DataContract 的默认质量政策。")
