"""受控执行 MaterializationDefinition 的 Arrow batch runner。"""

from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol, cast
from uuid import UUID

import pyarrow as pa
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import ValidationError  # type: ignore[import-untyped]

from app.domain.data.canonical import ContentHash, stable_hash, to_canonical_value
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import (
    AssetKey,
    ContractVersion,
    DefinitionCode,
    TransformRegistryKey,
)
from app.domain.data.materializations import (
    MaterializationDefinition,
    MaterializationInput,
    MaterializationInputKind,
)
from app.domain.data.scope import DataScope
from app.domain.data.state_machines import DefinitionStatus

_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_PUBLISHED_STATUSES = frozenset(
    {
        DefinitionStatus.ACTIVE,
        DefinitionStatus.DEPRECATED,
        DefinitionStatus.RETIRED,
    }
)


class MaterializationRunnerError(RuntimeError):
    """Materialization runner 的安全、可分类基类异常。"""


class MaterializationDefinitionError(MaterializationRunnerError):
    """冻结 definition 无法被当前执行使用。"""


class MaterializationInputError(MaterializationRunnerError):
    """冻结输入缺失、漂移或损坏。"""


class MaterializationParameterError(MaterializationRunnerError):
    """执行参数不符合 definition 的关闭 schema。"""


class MaterializationRegistryError(MaterializationRunnerError):
    """受控 transform registry 配置无效。"""


class MaterializationResourceExceeded(MaterializationRunnerError):
    """执行超过 definition 声明的资源上限。"""


class MaterializationTransformError(MaterializationRunnerError):
    """transform 抛出异常或返回非法输出。"""


class MaterializationDeterminismError(MaterializationRunnerError):
    """相同冻结上下文重复执行得到不同结果。"""


class MaterializationExecutionMode(StrEnum):
    PRODUCTION = "production"
    DRY_RUN = "dry_run"


class MaterializationFindingSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class MaterializationLineageKind(StrEnum):
    RAW_OBJECT = "raw_object"
    SNAPSHOT = "snapshot"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (AttributeError, ValueError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_aware_datetime(value: datetime, *, field_name: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须带明确时区。")


def _validate_code(value: str, *, field_name: str, max_length: int = 128) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= max_length
        or _CODE_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 {max_length} 的小写 snake_case。")


def _hash_bytes(value: bytes) -> ContentHash:
    return ContentHash(f"sha256:{hashlib.sha256(value).hexdigest()}")


@dataclass(frozen=True, slots=True)
class MaterializationAssetRef:
    data_asset_id: str
    asset_key: AssetKey

    def __post_init__(self) -> None:
        _validate_uuid(self.data_asset_id, field_name="asset.data_asset_id")
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("asset.asset_key 必须是 AssetKey。")


@dataclass(frozen=True, slots=True)
class MaterializationContractRef:
    data_contract_id: str
    version: ContractVersion
    schema_hash: ContentHash

    def __post_init__(self) -> None:
        _validate_uuid(self.data_contract_id, field_name="contract.data_contract_id")
        if not isinstance(self.version, ContractVersion):
            raise TypeError("contract.version 必须是 ContractVersion。")
        if not isinstance(self.schema_hash, ContentHash):
            raise TypeError("contract.schema_hash 必须是 ContentHash。")


@dataclass(frozen=True, slots=True)
class MaterializationDefinitionRef:
    materialization_definition_id: str
    code: DefinitionCode
    version: int
    definition_hash: ContentHash

    def __post_init__(self) -> None:
        _validate_uuid(
            self.materialization_definition_id,
            field_name="definition.materialization_definition_id",
        )
        if not isinstance(self.code, DefinitionCode):
            raise TypeError("definition.code 必须是 DefinitionCode。")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError("definition.version 必须是正整数。")
        if not isinstance(self.definition_hash, ContentHash):
            raise TypeError("definition.definition_hash 必须是 ContentHash。")


@dataclass(frozen=True, slots=True)
class RunClock:
    started_at: datetime
    deadline_at: datetime

    def __post_init__(self) -> None:
        _validate_aware_datetime(self.started_at, field_name="clock.started_at")
        _validate_aware_datetime(self.deadline_at, field_name="clock.deadline_at")
        if self.deadline_at <= self.started_at:
            raise ValueError("clock.deadline_at 必须晚于 started_at。")


@dataclass(frozen=True, slots=True)
class RawObjectInputRef:
    raw_object_id: str
    content_hash: ContentHash
    schema_fingerprint: ContentHash
    byte_size: int
    row_count: int
    media_type: str
    content_encoding: str | None = None

    def __post_init__(self) -> None:
        _validate_uuid(self.raw_object_id, field_name="raw_object.raw_object_id")
        if not isinstance(self.content_hash, ContentHash):
            raise TypeError("raw_object.content_hash 必须是 ContentHash。")
        if not isinstance(self.schema_fingerprint, ContentHash):
            raise TypeError("raw_object.schema_fingerprint 必须是 ContentHash。")
        for field_name in ("byte_size", "row_count"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"raw_object.{field_name} 必须是非负整数。")
        if not isinstance(self.media_type, str) or not self.media_type.strip():
            raise ValueError("raw_object.media_type 不能为空。")
        if self.content_encoding is not None and (
            not isinstance(self.content_encoding, str) or not self.content_encoding.strip()
        ):
            raise ValueError("raw_object.content_encoding 必须为空或非空字符串。")


@dataclass(frozen=True, slots=True)
class SnapshotInputRef:
    snapshot_id: str
    data_asset_id: str
    manifest_hash: ContentHash
    schema_hash: ContentHash
    row_count: int

    def __post_init__(self) -> None:
        _validate_uuid(self.snapshot_id, field_name="snapshot.snapshot_id")
        _validate_uuid(self.data_asset_id, field_name="snapshot.data_asset_id")
        if not isinstance(self.manifest_hash, ContentHash):
            raise TypeError("snapshot.manifest_hash 必须是 ContentHash。")
        if not isinstance(self.schema_hash, ContentHash):
            raise TypeError("snapshot.schema_hash 必须是 ContentHash。")
        if (
            isinstance(self.row_count, bool)
            or not isinstance(self.row_count, int)
            or self.row_count < 0
        ):
            raise ValueError("snapshot.row_count 必须是非负整数。")


@dataclass(frozen=True, slots=True)
class RawInputBinding:
    input_name: str
    objects: tuple[RawObjectInputRef, ...]

    def __post_init__(self) -> None:
        _validate_code(self.input_name, field_name="raw_input.input_name", max_length=96)
        objects = tuple(self.objects)
        if any(not isinstance(item, RawObjectInputRef) for item in objects):
            raise TypeError("raw_input.objects 只能包含 RawObjectInputRef。")
        if len({item.raw_object_id for item in objects}) != len(objects):
            raise ValueError("raw_input.objects 不能重复引用同一个 RawObject。")
        object.__setattr__(self, "objects", objects)


@dataclass(frozen=True, slots=True)
class SnapshotInputBinding:
    input_name: str
    snapshot: SnapshotInputRef

    def __post_init__(self) -> None:
        _validate_code(self.input_name, field_name="snapshot_input.input_name", max_length=96)
        if not isinstance(self.snapshot, SnapshotInputRef):
            raise TypeError("snapshot_input.snapshot 必须是 SnapshotInputRef。")


@dataclass(frozen=True, slots=True)
class LoadedRawInput:
    objects: tuple[RawObjectInputRef, ...]
    payloads: tuple[bytes, ...] = field(repr=False)

    def __post_init__(self) -> None:
        objects = tuple(self.objects)
        payloads = tuple(self.payloads)
        if len(objects) != len(payloads):
            raise ValueError("LoadedRawInput 的 objects 与 payloads 数量必须一致。")
        if any(not isinstance(item, bytes) for item in payloads):
            raise TypeError("LoadedRawInput.payloads 只能包含 bytes。")
        object.__setattr__(self, "objects", objects)
        object.__setattr__(self, "payloads", payloads)


@dataclass(frozen=True, slots=True)
class LoadedSnapshotInput:
    snapshot: SnapshotInputRef
    batches: tuple[pa.RecordBatch, ...] = field(repr=False)

    def __post_init__(self) -> None:
        batches = tuple(self.batches)
        if any(not isinstance(item, pa.RecordBatch) for item in batches):
            raise TypeError("LoadedSnapshotInput.batches 只能包含 pyarrow.RecordBatch。")
        object.__setattr__(self, "batches", batches)


@dataclass(frozen=True, order=True, slots=True)
class MaterializationLineageRef:
    input_name: str
    kind: MaterializationLineageKind
    object_id: str
    content_hash: ContentHash

    def __post_init__(self) -> None:
        _validate_code(self.input_name, field_name="lineage.input_name", max_length=96)
        if not isinstance(self.kind, MaterializationLineageKind):
            raise TypeError("lineage.kind 必须是 MaterializationLineageKind。")
        _validate_uuid(self.object_id, field_name="lineage.object_id")
        if not isinstance(self.content_hash, ContentHash):
            raise TypeError("lineage.content_hash 必须是 ContentHash。")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "input_name": self.input_name,
            "kind": self.kind.value,
            "object_id": self.object_id,
            "content_hash": self.content_hash,
        }


@dataclass(frozen=True, slots=True)
class MaterializationFinding:
    code: str
    severity: MaterializationFindingSeverity
    message: str
    details: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validate_code(self.code, field_name="finding.code", max_length=96)
        if not isinstance(self.severity, MaterializationFindingSeverity):
            raise TypeError("finding.severity 必须是 MaterializationFindingSeverity。")
        if not isinstance(self.message, str) or not 1 <= len(self.message) <= 500:
            raise ValueError("finding.message 长度必须在 1 到 500 之间。")
        details = freeze_non_secret_json(self.details, field="finding.details")
        object.__setattr__(self, "details", details)

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "code": self.code,
            "severity": self.severity.value,
            "message": self.message,
            "details": self.details,
        }


@dataclass(frozen=True, slots=True)
class MaterializationContext:
    asset: MaterializationAssetRef
    contract: MaterializationContractRef
    definition: MaterializationDefinitionRef
    scope: DataScope
    raw_inputs: Mapping[str, LoadedRawInput]
    upstream_inputs: Mapping[str, LoadedSnapshotInput]
    parameters: Mapping[str, object]
    clock: RunClock
    lineage: tuple[MaterializationLineageRef, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.scope, DataScope):
            raise TypeError("context.scope 必须是 DataScope。")
        object.__setattr__(self, "raw_inputs", MappingProxyType(dict(self.raw_inputs)))
        object.__setattr__(
            self,
            "upstream_inputs",
            MappingProxyType(dict(self.upstream_inputs)),
        )
        object.__setattr__(
            self,
            "parameters",
            freeze_non_secret_json(self.parameters, field="context.parameters"),
        )
        lineage = tuple(self.lineage)
        if any(not isinstance(item, MaterializationLineageRef) for item in lineage):
            raise TypeError("context.lineage 只能包含 MaterializationLineageRef。")
        object.__setattr__(self, "lineage", lineage)


@dataclass(frozen=True, slots=True)
class MaterializationOutput:
    batches: Iterable[pa.RecordBatch] = field(repr=False)
    coverage: DataScope
    lineage: tuple[MaterializationLineageRef, ...]
    metrics: Mapping[str, int | float | str]
    findings: tuple[MaterializationFinding, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.coverage, DataScope):
            raise TypeError("output.coverage 必须是 DataScope。")
        lineage = tuple(self.lineage)
        if any(not isinstance(item, MaterializationLineageRef) for item in lineage):
            raise TypeError("output.lineage 只能包含 MaterializationLineageRef。")
        metrics = freeze_non_secret_json(self.metrics, field="output.metrics")
        for key, value in metrics.items():
            _validate_code(key, field_name="output.metrics key", max_length=96)
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                raise TypeError("output.metrics 的值只能是 int、float 或 str。")
        findings = tuple(self.findings)
        if any(not isinstance(item, MaterializationFinding) for item in findings):
            raise TypeError("output.findings 只能包含 MaterializationFinding。")
        object.__setattr__(self, "lineage", lineage)
        object.__setattr__(self, "metrics", metrics)
        object.__setattr__(self, "findings", findings)


class MaterializationTransform(Protocol):
    def __call__(self, context: MaterializationContext) -> MaterializationOutput: ...


@dataclass(frozen=True, slots=True)
class RegisteredTransform:
    ref: TransformRegistryKey
    version: int
    code_hash: ContentHash
    transform: MaterializationTransform = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.ref, TransformRegistryKey):
            raise TypeError("registered_transform.ref 必须是 TransformRegistryKey。")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError("registered_transform.version 必须是正整数。")
        if not isinstance(self.code_hash, ContentHash):
            raise TypeError("registered_transform.code_hash 必须是 ContentHash。")
        if not callable(self.transform):
            raise TypeError("registered_transform.transform 必须可调用。")


class TransformRegistry:
    """只接受部署时代码注册、封存后才能用于执行。"""

    def __init__(self) -> None:
        self._registrations: dict[TransformRegistryKey, RegisteredTransform] = {}
        self._sealed = False

    def register(self, registration: RegisteredTransform) -> None:
        if self._sealed:
            raise MaterializationRegistryError("transform registry 已封存，不能继续注册。")
        if registration.ref in self._registrations:
            raise MaterializationRegistryError(
                f"transform_ref {registration.ref.value} 重复注册。"
            )
        self._registrations[registration.ref] = registration

    def seal(self) -> None:
        if not self._registrations:
            raise MaterializationRegistryError("空 transform registry 不能封存。")
        self._sealed = True

    def resolve(self, definition: MaterializationDefinition) -> RegisteredTransform:
        if not self._sealed:
            raise MaterializationRegistryError("transform registry 必须先封存再执行。")
        registration = self._registrations.get(definition.transform_ref)
        if registration is None:
            raise MaterializationRegistryError(
                f"transform_ref {definition.transform_ref.value} 未注册。"
            )
        if (
            registration.version != definition.transform_version
            or registration.code_hash != definition.code_hash
        ):
            raise MaterializationRegistryError(
                "已注册 transform 的 version/code_hash 与冻结 definition 不一致。"
            )
        return registration

    @property
    def registrations(self) -> tuple[RegisteredTransform, ...]:
        if not self._sealed:
            raise MaterializationRegistryError("transform registry 必须先封存再读取。")
        return tuple(
            self._registrations[key]
            for key in sorted(self._registrations, key=lambda item: item.value)
        )


class MaterializationDefinitionResolver(Protocol):
    def get(self, definition_id: str) -> MaterializationDefinition | None: ...


class MaterializationInputLoader(Protocol):
    """仅按显式不可变引用加载输入，不解析 release head。"""

    def read_raw_object(self, ref: RawObjectInputRef) -> Iterable[bytes]: ...

    def read_snapshot(self, ref: SnapshotInputRef) -> Iterable[pa.RecordBatch]: ...


@dataclass(frozen=True, slots=True)
class MaterializationExecutionRequest:
    execution_id: str
    asset: MaterializationAssetRef
    contract: MaterializationContractRef
    definition: MaterializationDefinitionRef
    scope: DataScope
    clock: RunClock
    raw_inputs: tuple[RawInputBinding, ...] = ()
    upstream_inputs: tuple[SnapshotInputBinding, ...] = ()
    parameter_overrides: Mapping[str, object] = field(default_factory=dict)
    mode: MaterializationExecutionMode = MaterializationExecutionMode.PRODUCTION
    verify_determinism: bool = False

    def __post_init__(self) -> None:
        _validate_uuid(self.execution_id, field_name="execution_id")
        if not isinstance(self.mode, MaterializationExecutionMode):
            raise TypeError("execution.mode 必须是 MaterializationExecutionMode。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("execution.scope 必须是 DataScope。")
        raw_inputs = tuple(self.raw_inputs)
        upstream_inputs = tuple(self.upstream_inputs)
        if any(not isinstance(item, RawInputBinding) for item in raw_inputs):
            raise TypeError("execution.raw_inputs 只能包含 RawInputBinding。")
        if any(not isinstance(item, SnapshotInputBinding) for item in upstream_inputs):
            raise TypeError("execution.upstream_inputs 只能包含 SnapshotInputBinding。")
        names = [item.input_name for item in raw_inputs]
        names.extend(item.input_name for item in upstream_inputs)
        if len(names) != len(set(names)):
            raise ValueError("execution 输入名称不能重复。")
        overrides = freeze_non_secret_json(
            self.parameter_overrides,
            field="execution.parameter_overrides",
        )
        if not isinstance(self.verify_determinism, bool):
            raise TypeError("verify_determinism 必须是 bool。")
        object.__setattr__(self, "raw_inputs", raw_inputs)
        object.__setattr__(self, "upstream_inputs", upstream_inputs)
        object.__setattr__(self, "parameter_overrides", overrides)


@dataclass(frozen=True, slots=True)
class MaterializationExecutionMetrics:
    elapsed_ms: int
    input_object_count: int
    input_row_count: int
    input_bytes: int
    output_batch_count: int
    output_row_count: int
    output_bytes: int
    retained_output_bytes: int
    arrow_schema_hash: ContentHash
    output_hash: ContentHash
    parameters_hash: ContentHash
    deterministic_expected: bool
    determinism_verified: bool


@dataclass(frozen=True, slots=True)
class MaterializationExecutionResult:
    execution_id: str
    definition: MaterializationDefinitionRef
    batches: tuple[pa.RecordBatch, ...] = field(repr=False)
    coverage: DataScope
    lineage: tuple[MaterializationLineageRef, ...]
    transform_metrics: Mapping[str, int | float | str]
    findings: tuple[MaterializationFinding, ...]
    metrics: MaterializationExecutionMetrics


@dataclass(frozen=True, slots=True)
class _LoadedInputs:
    raw: Mapping[str, LoadedRawInput]
    upstream: Mapping[str, LoadedSnapshotInput]
    lineage: tuple[MaterializationLineageRef, ...]
    object_count: int
    row_count: int
    resident_bytes: int


@dataclass(frozen=True, slots=True)
class _ExecutionPass:
    batches: tuple[pa.RecordBatch, ...]
    coverage: DataScope
    lineage: tuple[MaterializationLineageRef, ...]
    transform_metrics: Mapping[str, int | float | str]
    findings: tuple[MaterializationFinding, ...]
    row_count: int
    output_bytes: int
    retained_output_bytes: int
    arrow_schema_hash: ContentHash
    output_hash: ContentHash
    fingerprint: ContentHash


class MaterializationRunner:
    def __init__(
        self,
        *,
        definitions: MaterializationDefinitionResolver,
        inputs: MaterializationInputLoader,
        transforms: TransformRegistry,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._definitions = definitions
        self._inputs = inputs
        self._transforms = transforms
        self._monotonic = monotonic

    def execute(
        self,
        request: MaterializationExecutionRequest,
    ) -> MaterializationExecutionResult:
        started = self._monotonic()
        definition = self._resolve_definition(request)
        registration = self._transforms.resolve(definition)
        parameters = self._resolve_parameters(definition, request.parameter_overrides)
        self._check_deadline(definition, request, started)
        loaded = self._load_inputs(definition, request, started)
        context = MaterializationContext(
            asset=request.asset,
            contract=request.contract,
            definition=request.definition,
            scope=request.scope,
            raw_inputs=loaded.raw,
            upstream_inputs=loaded.upstream,
            parameters=parameters,
            clock=request.clock,
            lineage=loaded.lineage,
        )
        first = self._execute_once(
            registration.transform,
            context,
            definition,
            request,
            started,
            resident_input_bytes=loaded.resident_bytes,
            resident_baseline_bytes=0,
            retain_batches=True,
        )
        determinism_verified = False
        if request.verify_determinism:
            if not definition.deterministic:
                raise MaterializationDefinitionError(
                    "非 deterministic definition 不能请求确定性复验。"
                )
            second = self._execute_once(
                registration.transform,
                context,
                definition,
                request,
                started,
                resident_input_bytes=loaded.resident_bytes,
                resident_baseline_bytes=first.retained_output_bytes,
                retain_batches=False,
            )
            if first.fingerprint != second.fingerprint:
                raise MaterializationDeterminismError(
                    "相同冻结输入、参数与时钟的两次 transform 输出不一致。"
                )
            determinism_verified = True
        elapsed_ms = max(0, round((self._monotonic() - started) * 1_000))
        self._check_deadline(definition, request, started)
        return MaterializationExecutionResult(
            execution_id=request.execution_id,
            definition=request.definition,
            batches=first.batches,
            coverage=first.coverage,
            lineage=first.lineage,
            transform_metrics=first.transform_metrics,
            findings=first.findings,
            metrics=MaterializationExecutionMetrics(
                elapsed_ms=elapsed_ms,
                input_object_count=loaded.object_count,
                input_row_count=loaded.row_count,
                input_bytes=loaded.resident_bytes,
                output_batch_count=len(first.batches),
                output_row_count=first.row_count,
                output_bytes=first.output_bytes,
                retained_output_bytes=first.retained_output_bytes,
                arrow_schema_hash=first.arrow_schema_hash,
                output_hash=first.output_hash,
                parameters_hash=stable_hash(parameters),
                deterministic_expected=definition.deterministic,
                determinism_verified=determinism_verified,
            ),
        )

    def _resolve_definition(
        self,
        request: MaterializationExecutionRequest,
    ) -> MaterializationDefinition:
        definition = self._definitions.get(
            request.definition.materialization_definition_id
        )
        if definition is None:
            raise MaterializationDefinitionError("冻结 MaterializationDefinition 不存在。")
        if (
            definition.id != request.definition.materialization_definition_id
            or definition.code != request.definition.code
            or definition.version != request.definition.version
            or definition.definition_hash != request.definition.definition_hash
        ):
            raise MaterializationDefinitionError(
                "MaterializationDefinition 与 Run 冻结引用不一致。"
            )
        if (
            definition.data_contract_id != request.contract.data_contract_id
            or definition.output_schema_hash != request.contract.schema_hash
        ):
            raise MaterializationDefinitionError(
                "MaterializationDefinition 与冻结 DataContract 不一致。"
            )
        if request.mode is MaterializationExecutionMode.PRODUCTION:
            if definition.status not in _PUBLISHED_STATUSES:
                raise MaterializationDefinitionError(
                    "正式执行只接受已发布 definition；testing 只能 dry-run。"
                )
        elif definition.status not in {*_PUBLISHED_STATUSES, DefinitionStatus.TESTING}:
            raise MaterializationDefinitionError(
                "dry-run 只接受 testing 或已发布 definition。"
            )
        return definition

    def _resolve_parameters(
        self,
        definition: MaterializationDefinition,
        overrides: Mapping[str, object],
    ) -> Mapping[str, object]:
        parameters = dict(definition.default_parameters)
        parameters.update(overrides)
        frozen = freeze_non_secret_json(parameters, field="materialization.parameters")
        validation_value = to_canonical_value(frozen)
        try:
            Draft202012Validator(definition.parameter_schema).validate(validation_value)
        except ValidationError as error:
            path = ".".join(str(item) for item in error.absolute_path)
            location = f"（{path}）" if path else ""
            raise MaterializationParameterError(
                f"materialization 参数不符合 schema{location}：{error.message}"
            ) from None
        return frozen

    def _load_inputs(
        self,
        definition: MaterializationDefinition,
        request: MaterializationExecutionRequest,
        started: float,
    ) -> _LoadedInputs:
        raw_bindings = {item.input_name: item for item in request.raw_inputs}
        snapshot_bindings = {
            item.input_name: item for item in request.upstream_inputs
        }
        declared_names = {item.input_name for item in definition.inputs}
        provided_names = {*raw_bindings, *snapshot_bindings}
        unknown = provided_names - declared_names
        if unknown:
            raise MaterializationInputError(
                f"执行包含 definition 未声明输入：{', '.join(sorted(unknown))}。"
            )

        raw: dict[str, LoadedRawInput] = {}
        upstream: dict[str, LoadedSnapshotInput] = {}
        lineage: list[MaterializationLineageRef] = []
        object_count = 0
        row_count = 0
        resident_bytes = 0
        memory_limit = definition.resource_policy.memory_mb * 1024 * 1024

        for declared in definition.inputs:
            self._check_deadline(definition, request, started)
            if declared.input_kind is MaterializationInputKind.SOURCE_STREAM:
                raw_binding = raw_bindings.get(declared.input_name)
                if raw_binding is None:
                    self._validate_missing_input(declared)
                    continue
                if declared.input_name in snapshot_bindings:
                    raise MaterializationInputError("同一输入不能同时绑定 raw 与 snapshot。")
                self._validate_raw_binding(declared, raw_binding)
                payloads: list[bytes] = []
                for ref in raw_binding.objects:
                    digest = hashlib.sha256()
                    chunks: list[bytes] = []
                    loaded_bytes = 0
                    try:
                        stream = self._inputs.read_raw_object(ref)
                        for chunk in stream:
                            self._check_deadline(definition, request, started)
                            if not isinstance(chunk, bytes):
                                raise MaterializationInputError(
                                    "RawObject loader 必须返回 bytes chunk。"
                                )
                            chunks.append(chunk)
                            digest.update(chunk)
                            loaded_bytes += len(chunk)
                            self._check_memory(
                                resident_bytes + loaded_bytes,
                                memory_limit,
                            )
                    except MaterializationRunnerError:
                        raise
                    except Exception:
                        raise MaterializationInputError(
                            f"RawObject {ref.raw_object_id} 加载失败。"
                        ) from None
                    payload = b"".join(chunks)
                    actual_hash = ContentHash(f"sha256:{digest.hexdigest()}")
                    if loaded_bytes != ref.byte_size or actual_hash != ref.content_hash:
                        raise MaterializationInputError(
                            f"RawObject {ref.raw_object_id} 的大小或 content_hash 已漂移。"
                        )
                    payloads.append(payload)
                    resident_bytes += loaded_bytes
                    object_count += 1
                    row_count += ref.row_count
                    lineage.append(
                        MaterializationLineageRef(
                            input_name=declared.input_name,
                            kind=MaterializationLineageKind.RAW_OBJECT,
                            object_id=ref.raw_object_id,
                            content_hash=ref.content_hash,
                        )
                    )
                raw[declared.input_name] = LoadedRawInput(
                    objects=raw_binding.objects,
                    payloads=tuple(payloads),
                )
            else:
                snapshot_binding = snapshot_bindings.get(declared.input_name)
                if snapshot_binding is None:
                    self._validate_missing_input(declared)
                    continue
                if declared.input_name in raw_bindings:
                    raise MaterializationInputError("同一输入不能同时绑定 raw 与 snapshot。")
                self._validate_snapshot_binding(declared, snapshot_binding)
                batches: list[pa.RecordBatch] = []
                loaded_rows = 0
                try:
                    stream = self._inputs.read_snapshot(snapshot_binding.snapshot)
                    for batch in stream:
                        self._check_deadline(definition, request, started)
                        if not isinstance(batch, pa.RecordBatch):
                            raise MaterializationInputError(
                                "Snapshot loader 必须返回 pyarrow.RecordBatch。"
                            )
                        resident_bytes += batch.nbytes
                        self._check_memory(resident_bytes, memory_limit)
                        loaded_rows += batch.num_rows
                        batches.append(batch)
                except MaterializationRunnerError:
                    raise
                except Exception:
                    raise MaterializationInputError(
                        f"Snapshot {snapshot_binding.snapshot.snapshot_id} 加载失败。"
                    ) from None
                if loaded_rows != snapshot_binding.snapshot.row_count:
                    raise MaterializationInputError(
                        f"Snapshot {snapshot_binding.snapshot.snapshot_id} 的 row_count 已漂移。"
                    )
                upstream[declared.input_name] = LoadedSnapshotInput(
                    snapshot=snapshot_binding.snapshot,
                    batches=tuple(batches),
                )
                object_count += 1
                row_count += loaded_rows
                lineage.append(
                    MaterializationLineageRef(
                        input_name=declared.input_name,
                        kind=MaterializationLineageKind.SNAPSHOT,
                        object_id=snapshot_binding.snapshot.snapshot_id,
                        content_hash=snapshot_binding.snapshot.manifest_hash,
                    )
                )

        return _LoadedInputs(
            raw=MappingProxyType(raw),
            upstream=MappingProxyType(upstream),
            lineage=tuple(lineage),
            object_count=object_count,
            row_count=row_count,
            resident_bytes=resident_bytes,
        )

    @staticmethod
    def _validate_missing_input(declared: MaterializationInput) -> None:
        if declared.required:
            raise MaterializationInputError(
                f"缺少 required 输入 {declared.input_name}。"
            )

    @staticmethod
    def _validate_raw_binding(
        declared: MaterializationInput,
        binding: RawInputBinding,
    ) -> None:
        if not binding.objects and not declared.allow_empty:
            raise MaterializationInputError(
                f"输入 {declared.input_name} 不允许空 RawObject 集合。"
            )
        for ref in binding.objects:
            if ref.schema_fingerprint != declared.required_schema_hash:
                raise MaterializationInputError(
                    f"输入 {declared.input_name} 的 raw schema_fingerprint 不匹配。"
                )
        if (
            not declared.allow_empty
            and binding.objects
            and sum(item.row_count for item in binding.objects) == 0
        ):
            raise MaterializationInputError(
                f"输入 {declared.input_name} 不允许零行 RawObject。"
            )

    @staticmethod
    def _validate_snapshot_binding(
        declared: MaterializationInput,
        binding: SnapshotInputBinding,
    ) -> None:
        if binding.snapshot.schema_hash != declared.required_schema_hash:
            raise MaterializationInputError(
                f"输入 {declared.input_name} 的 snapshot schema_hash 不匹配。"
            )
        if binding.snapshot.row_count == 0 and not declared.allow_empty:
            raise MaterializationInputError(
                f"输入 {declared.input_name} 不允许零行 Snapshot。"
            )

    def _execute_once(
        self,
        transform: MaterializationTransform,
        context: MaterializationContext,
        definition: MaterializationDefinition,
        request: MaterializationExecutionRequest,
        started: float,
        *,
        resident_input_bytes: int,
        resident_baseline_bytes: int,
        retain_batches: bool,
    ) -> _ExecutionPass:
        self._check_deadline(definition, request, started)
        try:
            output = transform(context)
        except MaterializationRunnerError:
            raise
        except Exception:
            raise MaterializationTransformError("transform 执行失败。") from None
        if not isinstance(output, MaterializationOutput):
            raise MaterializationTransformError(
                "transform 必须返回 MaterializationOutput。"
            )
        if output.coverage != request.scope:
            raise MaterializationTransformError(
                "transform coverage 必须与 Run 冻结 scope 完全一致。"
            )
        if output.lineage != context.lineage:
            raise MaterializationTransformError(
                "transform lineage 必须完整且按冻结输入顺序返回。"
            )

        batches: list[pa.RecordBatch] = []
        first_schema: pa.Schema | None = None
        schema_bytes = b""
        digest = hashlib.sha256()
        output_bytes = 0
        retained_output_bytes = 0
        row_count = 0
        memory_limit = definition.resource_policy.memory_mb * 1024 * 1024
        try:
            for batch in output.batches:
                self._check_deadline(definition, request, started)
                if not isinstance(batch, pa.RecordBatch):
                    raise MaterializationTransformError(
                        "transform batches 只能包含 pyarrow.RecordBatch。"
                    )
                if first_schema is None:
                    first_schema = batch.schema
                    schema_bytes = cast(bytes, batch.schema.serialize().to_pybytes())
                    digest.update(schema_bytes)
                    output_bytes += len(schema_bytes)
                elif batch.schema != first_schema:
                    raise MaterializationTransformError(
                        "同一次 transform 的 Arrow batch schema 必须完全一致。"
                    )
                serialized = cast(bytes, batch.serialize().to_pybytes())
                digest.update(serialized)
                output_bytes += len(serialized)
                row_count += batch.num_rows
                if output_bytes > definition.resource_policy.max_output_bytes:
                    raise MaterializationResourceExceeded(
                        "transform 输出超过 max_output_bytes。"
                    )
                if row_count > definition.resource_policy.max_rows:
                    raise MaterializationResourceExceeded(
                        "transform 输出超过 max_rows。"
                    )
                current_resident = (
                    resident_input_bytes
                    + resident_baseline_bytes
                    + retained_output_bytes
                    + batch.nbytes
                )
                self._check_memory(current_resident, memory_limit)
                if retain_batches:
                    batches.append(batch)
                    retained_output_bytes += batch.nbytes
        except MaterializationRunnerError:
            raise
        except Exception:
            raise MaterializationTransformError(
                "transform batches 迭代失败。"
            ) from None
        if first_schema is None:
            raise MaterializationTransformError(
                "transform 至少应返回一个可表达 schema 的 Arrow batch。"
            )

        arrow_schema_hash = _hash_bytes(schema_bytes)
        output_hash = ContentHash(f"sha256:{digest.hexdigest()}")
        fingerprint = stable_hash(
            {
                "output_hash": output_hash,
                "coverage": output.coverage,
                "lineage": output.lineage,
                "metrics": output.metrics,
                "findings": output.findings,
            }
        )
        return _ExecutionPass(
            batches=tuple(batches),
            coverage=output.coverage,
            lineage=output.lineage,
            transform_metrics=output.metrics,
            findings=output.findings,
            row_count=row_count,
            output_bytes=output_bytes,
            retained_output_bytes=retained_output_bytes,
            arrow_schema_hash=arrow_schema_hash,
            output_hash=output_hash,
            fingerprint=fingerprint,
        )

    def _check_deadline(
        self,
        definition: MaterializationDefinition,
        request: MaterializationExecutionRequest,
        started: float,
    ) -> None:
        elapsed = self._monotonic() - started
        configured_wall_seconds = (
            request.clock.deadline_at - request.clock.started_at
        ).total_seconds()
        effective_timeout = min(
            float(definition.resource_policy.timeout_seconds),
            configured_wall_seconds,
        )
        if elapsed > effective_timeout:
            raise MaterializationResourceExceeded("materialization 执行超过 timeout_seconds。")

    @staticmethod
    def _check_memory(current_bytes: int, memory_limit: int) -> None:
        if current_bytes > memory_limit:
            raise MaterializationResourceExceeded(
                "materialization 可计量驻留数据超过 memory_mb。"
            )
