"""受控 AssetCheck evaluator、通用检查器与用途质量门禁。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

import pyarrow as pa
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import ValidationError  # type: ignore[import-untyped]

from app.domain.data.assets import DataContract
from app.domain.data.canonical import to_canonical_value
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetCheckEvaluatorRef
from app.domain.data.quality import (
    AssetCheckDefinition,
    AssetCheckResultStatus,
    QualityFinding,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
    QualitySeverity,
)
from app.domain.data.scope import DataScope, PartitionKey, ReleaseChannel

_SEVERITY_RANK = {
    QualitySeverity.INFO: 0,
    QualitySeverity.WARNING: 1,
    QualitySeverity.ERROR: 2,
    QualitySeverity.CRITICAL: 3,
}


class AssetCheckRunnerError(RuntimeError):
    pass


class AssetCheckRegistryError(AssetCheckRunnerError):
    pass


class AssetCheckConfigurationError(AssetCheckRunnerError):
    pass


@dataclass(frozen=True, slots=True)
class AssetCheckViolation:
    code: str
    message: str
    location: Mapping[str, object]
    observed_value: object = None
    expected_value: object = None


@dataclass(frozen=True, slots=True)
class AssetCheckEvaluation:
    metrics: Mapping[str, object]
    violations: tuple[AssetCheckViolation, ...] = ()
    evidence: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        metrics = freeze_non_secret_json(self.metrics, field="asset_check.metrics")
        evidence = freeze_non_secret_json(self.evidence, field="asset_check.evidence")
        violations = tuple(self.violations)
        if any(not isinstance(item, AssetCheckViolation) for item in violations):
            raise TypeError("violations 只能包含 AssetCheckViolation。")
        object.__setattr__(self, "metrics", metrics)
        object.__setattr__(self, "evidence", evidence)
        object.__setattr__(self, "violations", violations)


@dataclass(frozen=True, slots=True)
class AssetCheckContext:
    contract: DataContract
    batches: tuple[pa.RecordBatch, ...] = field(repr=False)
    partition_key: PartitionKey
    coverage: DataScope
    parameters: Mapping[str, object]


class AssetCheckEvaluator(Protocol):
    def __call__(self, context: AssetCheckContext) -> AssetCheckEvaluation: ...


@dataclass(frozen=True, slots=True)
class RegisteredAssetCheckEvaluator:
    ref: AssetCheckEvaluatorRef
    evaluator: AssetCheckEvaluator = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.ref, AssetCheckEvaluatorRef):
            raise TypeError("evaluator ref 必须是 AssetCheckEvaluatorRef。")
        if not callable(self.evaluator):
            raise TypeError("evaluator 必须可调用。")


class AssetCheckEvaluatorRegistry:
    def __init__(self) -> None:
        self._registrations: dict[
            AssetCheckEvaluatorRef,
            RegisteredAssetCheckEvaluator,
        ] = {}
        self._sealed = False

    def register(self, registration: RegisteredAssetCheckEvaluator) -> None:
        if self._sealed:
            raise AssetCheckRegistryError("AssetCheck evaluator registry 已封存。")
        if registration.ref in self._registrations:
            raise AssetCheckRegistryError(
                f"evaluator_ref {registration.ref.value} 重复注册。"
            )
        self._registrations[registration.ref] = registration

    def seal(self) -> None:
        if not self._registrations:
            raise AssetCheckRegistryError("空 evaluator registry 不能封存。")
        self._sealed = True

    def resolve(self, definition: AssetCheckDefinition) -> AssetCheckEvaluator:
        if not self._sealed:
            raise AssetCheckRegistryError("evaluator registry 必须先封存。")
        registration = self._registrations.get(definition.evaluator_ref)
        if registration is None:
            raise AssetCheckRegistryError(
                f"evaluator_ref {definition.evaluator_ref.value} 未注册。"
            )
        return registration.evaluator

    @property
    def registrations(self) -> tuple[RegisteredAssetCheckEvaluator, ...]:
        if not self._sealed:
            raise AssetCheckRegistryError("evaluator registry 必须先封存。")
        return tuple(
            self._registrations[key]
            for key in sorted(self._registrations, key=lambda item: item.value)
        )


@dataclass(frozen=True, slots=True)
class EvaluatedAssetCheck:
    definition: AssetCheckDefinition
    spec: QualityPolicyCheckSpec
    status: AssetCheckResultStatus
    severity: QualitySeverity
    metrics: Mapping[str, object]
    findings: tuple[QualityFinding, ...]
    result_message: str | None
    evidence: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class QualityGateDecision:
    blocked: bool
    summary: Mapping[str, object]


def _configured_severity(
    definition: AssetCheckDefinition,
    spec: QualityPolicyCheckSpec,
) -> QualitySeverity:
    return spec.severity_override or definition.default_severity


class AssetCheckRunner:
    def __init__(self, registry: AssetCheckEvaluatorRegistry) -> None:
        self._registry = registry

    def evaluate(
        self,
        *,
        contract: DataContract,
        batches: tuple[pa.RecordBatch, ...],
        partition_key: PartitionKey,
        coverage: DataScope,
        checks: tuple[
            tuple[QualityPolicyCheckSpec, AssetCheckDefinition],
            ...,
        ],
    ) -> tuple[EvaluatedAssetCheck, ...]:
        results: list[EvaluatedAssetCheck] = []
        for spec, definition in checks:
            severity = _configured_severity(definition, spec)
            context = AssetCheckContext(
                contract=contract,
                batches=batches,
                partition_key=partition_key,
                coverage=coverage,
                parameters=definition.parameters,
            )
            try:
                evaluation = self._registry.resolve(definition)(context)
                if not isinstance(evaluation, AssetCheckEvaluation):
                    raise TypeError("evaluator 必须返回 AssetCheckEvaluation。")
                self._validate_evidence(definition, evaluation.evidence)
                findings = tuple(
                    QualityFinding(
                        code=violation.code,
                        severity=severity,
                        message=violation.message,
                        location=violation.location,
                        observed_value=violation.observed_value,
                        expected_value=violation.expected_value,
                    )
                    for violation in evaluation.violations
                )
                results.append(
                    EvaluatedAssetCheck(
                        definition=definition,
                        spec=spec,
                        status=(
                            AssetCheckResultStatus.FAILED
                            if findings
                            else AssetCheckResultStatus.PASSED
                        ),
                        severity=severity if findings else QualitySeverity.INFO,
                        metrics=evaluation.metrics,
                        findings=findings,
                        result_message=None,
                        evidence=evaluation.evidence,
                    )
                )
            except AssetCheckRegistryError:
                raise
            except Exception:
                results.append(
                    EvaluatedAssetCheck(
                        definition=definition,
                        spec=spec,
                        status=AssetCheckResultStatus.ERROR,
                        severity=(
                            severity
                            if _SEVERITY_RANK[severity]
                            >= _SEVERITY_RANK[QualitySeverity.ERROR]
                            else QualitySeverity.ERROR
                        ),
                        metrics={},
                        findings=(),
                        result_message="AssetCheck evaluator 执行失败。",
                        evidence={},
                    )
                )
        return tuple(results)

    @staticmethod
    def _validate_evidence(
        definition: AssetCheckDefinition,
        evidence: Mapping[str, object],
    ) -> None:
        if not definition.evidence_schema:
            return
        try:
            Draft202012Validator(definition.evidence_schema).validate(
                to_canonical_value(evidence)
            )
        except ValidationError as error:
            raise AssetCheckConfigurationError(
                f"检查 {definition.code.value} 的 evidence 不符合 schema：{error.message}"
            ) from None


class QualityGateEvaluator:
    def evaluate(
        self,
        *,
        policy: QualityPolicyVersion,
        channel: ReleaseChannel,
        row_count: int,
        results: tuple[EvaluatedAssetCheck, ...],
    ) -> QualityGateDecision:
        gate = (
            policy.production_gate
            if channel is ReleaseChannel.PRODUCTION
            else policy.research_gate
        )
        warning_count = sum(
            1
            for result in results
            for finding in result.findings
            if finding.severity is QualitySeverity.WARNING
        )
        error_count = sum(
            1
            for result in results
            for finding in result.findings
            if finding.severity
            in {QualitySeverity.ERROR, QualitySeverity.CRITICAL}
        )
        operational_error_count = sum(
            result.status is AssetCheckResultStatus.ERROR for result in results
        )
        error_count += operational_error_count
        critical_count = sum(
            1
            for result in results
            for finding in result.findings
            if finding.severity is QualitySeverity.CRITICAL
        )
        denominator = max(row_count, 1)
        warning_ratio = warning_count / denominator
        error_ratio = error_count / denominator
        completed_dimensions = {
            result.definition.quality_dimension
            for result in results
            if result.status
            in {AssetCheckResultStatus.PASSED, AssetCheckResultStatus.FAILED}
        }
        phase_dimensions = {
            result.definition.quality_dimension for result in results
        }
        required_in_phase = set(gate.required_dimensions) & phase_dimensions
        missing_dimensions = required_in_phase - completed_dimensions
        required_errors = tuple(
            result.definition.code.value
            for result in results
            if result.spec.required
            and result.status
            in {AssetCheckResultStatus.ERROR, AssetCheckResultStatus.SKIPPED}
        )
        blockers: list[str] = []
        if warning_count > gate.max_warning_count:
            blockers.append("warning_count")
        if warning_ratio > gate.max_warning_ratio:
            blockers.append("warning_ratio")
        if error_count > gate.max_error_count:
            blockers.append("error_count")
        if error_ratio > gate.max_error_ratio:
            blockers.append("error_ratio")
        if gate.block_on_critical and critical_count:
            blockers.append("critical")
        if missing_dimensions:
            blockers.append("required_dimensions")
        if required_errors:
            blockers.append("required_check_error")
        summary = freeze_non_secret_json(
            {
                "channel": channel.value,
                "blocked": bool(blockers),
                "blockers": sorted(set(blockers)),
                "warning_count": warning_count,
                "warning_ratio": warning_ratio,
                "error_count": error_count,
                "error_ratio": error_ratio,
                "critical_count": critical_count,
                "required_check_errors": list(required_errors),
                "completed_dimensions": sorted(
                    item.value for item in completed_dimensions
                ),
                "pending_required_dimensions": sorted(
                    item.value
                    for item in set(gate.required_dimensions) - phase_dimensions
                ),
            },
            field="quality_gate.summary",
        )
        return QualityGateDecision(blocked=bool(blockers), summary=summary)


def _table(context: AssetCheckContext) -> pa.Table:
    return pa.Table.from_batches(context.batches)


def _parameter_int(
    parameters: Mapping[str, object],
    name: str,
    *,
    required: bool,
) -> int | None:
    value = parameters.get(name)
    if value is None and not required:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AssetCheckConfigurationError(f"{name} 必须是非负整数。")
    return value


def row_count_evaluator(context: AssetCheckContext) -> AssetCheckEvaluation:
    row_count = sum(batch.num_rows for batch in context.batches)
    minimum = _parameter_int(context.parameters, "min_rows", required=False)
    maximum = _parameter_int(context.parameters, "max_rows", required=False)
    if minimum is None and maximum is None:
        raise AssetCheckConfigurationError("row_count 至少声明 min_rows 或 max_rows。")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise AssetCheckConfigurationError("min_rows 不能大于 max_rows。")
    violations: list[AssetCheckViolation] = []
    if minimum is not None and row_count < minimum:
        violations.append(
            AssetCheckViolation(
                code="row_count_below_minimum",
                message="分区行数低于检查下限。",
                location={"partition": str(context.partition_key)},
                observed_value=row_count,
                expected_value={"minimum": minimum},
            )
        )
    if maximum is not None and row_count > maximum:
        violations.append(
            AssetCheckViolation(
                code="row_count_above_maximum",
                message="分区行数超过检查上限。",
                location={"partition": str(context.partition_key)},
                observed_value=row_count,
                expected_value={"maximum": maximum},
            )
        )
    return AssetCheckEvaluation(
        metrics={"row_count": row_count},
        violations=tuple(violations),
        evidence={"row_count": row_count},
    )


def _parameter_fields(
    context: AssetCheckContext,
    *,
    fallback: tuple[str, ...],
) -> tuple[str, ...]:
    raw_fields = context.parameters.get("fields")
    if raw_fields is None:
        fields = fallback
    elif isinstance(raw_fields, (list, tuple)) and all(
        isinstance(item, str) for item in raw_fields
    ):
        fields = tuple(raw_fields)
    else:
        raise AssetCheckConfigurationError("fields 必须是字符串数组。")
    if not fields or len(fields) != len(set(fields)):
        raise AssetCheckConfigurationError("fields 必须非空且不能重复。")
    schema_names = set(context.batches[0].schema.names)
    unknown = set(fields) - schema_names
    if unknown:
        raise AssetCheckConfigurationError(
            f"fields 引用了未知字段：{', '.join(sorted(unknown))}。"
        )
    return fields


def not_null_evaluator(context: AssetCheckContext) -> AssetCheckEvaluation:
    non_nullable = tuple(
        field.name for field in context.batches[0].schema if not field.nullable
    )
    fields = _parameter_fields(context, fallback=non_nullable)
    table = _table(context)
    null_counts = {name: table[name].null_count for name in fields}
    violations = tuple(
        AssetCheckViolation(
            code="unexpected_null",
            message="字段包含检查不允许的 null。",
            location={"field": name},
            observed_value=count,
            expected_value=0,
        )
        for name, count in null_counts.items()
        if count
    )
    return AssetCheckEvaluation(
        metrics={
            "checked_field_count": len(fields),
            "null_count": sum(null_counts.values()),
        },
        violations=violations,
        evidence={"null_counts": null_counts},
    )


def unique_key_evaluator(context: AssetCheckContext) -> AssetCheckEvaluation:
    fields = _parameter_fields(context, fallback=context.contract.primary_key)
    table = _table(context)
    columns = [table[name].to_pylist() for name in fields]
    keys = list(zip(*columns, strict=True))
    duplicate_count = len(keys) - len(set(keys))
    violations = (
        (
            AssetCheckViolation(
                code="duplicate_key",
                message="分区存在重复业务键。",
                location={"fields": list(fields)},
                observed_value=duplicate_count,
                expected_value=0,
            ),
        )
        if duplicate_count
        else ()
    )
    return AssetCheckEvaluation(
        metrics={
            "row_count": len(keys),
            "distinct_key_count": len(set(keys)),
            "duplicate_count": duplicate_count,
        },
        violations=violations,
        evidence={"fields": list(fields), "duplicate_count": duplicate_count},
    )


def numeric_range_evaluator(context: AssetCheckContext) -> AssetCheckEvaluation:
    field_name = context.parameters.get("field")
    minimum = context.parameters.get("minimum")
    maximum = context.parameters.get("maximum")
    if not isinstance(field_name, str):
        raise AssetCheckConfigurationError("numeric_range.field 必须是字符串。")
    if field_name not in context.batches[0].schema.names:
        raise AssetCheckConfigurationError("numeric_range.field 不存在。")
    if minimum is None and maximum is None:
        raise AssetCheckConfigurationError("numeric_range 至少声明 minimum 或 maximum。")
    if minimum is not None and (
        isinstance(minimum, bool) or not isinstance(minimum, (int, float))
    ):
        raise AssetCheckConfigurationError("numeric_range.minimum 必须是数值。")
    if maximum is not None and (
        isinstance(maximum, bool) or not isinstance(maximum, (int, float))
    ):
        raise AssetCheckConfigurationError("numeric_range.maximum 必须是数值。")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise AssetCheckConfigurationError("minimum 不能大于 maximum。")
    values = _table(context)[field_name].to_pylist()
    below = sum(
        value is not None and minimum is not None and value < minimum
        for value in values
    )
    above = sum(
        value is not None and maximum is not None and value > maximum
        for value in values
    )
    invalid_count = below + above
    violations = (
        (
            AssetCheckViolation(
                code="numeric_value_out_of_range",
                message="数值字段存在超出允许范围的记录。",
                location={"field": field_name},
                observed_value={"below": below, "above": above},
                expected_value={"minimum": minimum, "maximum": maximum},
            ),
        )
        if invalid_count
        else ()
    )
    return AssetCheckEvaluation(
        metrics={
            "checked_row_count": len(values),
            "below_count": below,
            "above_count": above,
        },
        violations=violations,
        evidence={"field": field_name, "minimum": minimum, "maximum": maximum},
    )


def build_default_asset_check_registry() -> AssetCheckEvaluatorRegistry:
    registry = AssetCheckEvaluatorRegistry()
    for ref, evaluator in (
        ("row_count", row_count_evaluator),
        ("not_null", not_null_evaluator),
        ("unique_key", unique_key_evaluator),
        ("numeric_range", numeric_range_evaluator),
    ):
        registry.register(
            RegisteredAssetCheckEvaluator(
                ref=AssetCheckEvaluatorRef(ref),
                evaluator=evaluator,
            )
        )
    registry.seal()
    return registry
