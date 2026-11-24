"""投影公共因子定义，保留评估声明与实际数据就绪的区别。"""

from __future__ import annotations

import json
from typing import Any

from app.application.quant_gateway import (
    QuantFactorCatalog,
    QuantFactorDependency,
    QuantFactorDetail,
    QuantFactorSummary,
    QuantGatewayIncompatibleError,
    QuantSourceField,
)

MAX_FACTORS = 512


def list_definitions(workspace: Any, identity: str) -> QuantFactorCatalog:
    availability = workspace.factors.availability()
    if len(availability) > MAX_FACTORS:
        raise QuantGatewayIncompatibleError("公共因子目录超过当前轻量浏览范围。")
    items = tuple(
        _summary(getattr(workspace.factors, name).definition, reason)
        for name, reason in sorted(availability.items())
    )
    return QuantFactorCatalog(identity, items)


def describe_definition(workspace: Any, identity: str, name: str) -> QuantFactorDetail | None:
    availability = workspace.factors.availability()
    if name not in availability:
        return None
    definition = getattr(workspace.factors, name).definition
    schema = workspace.features.schema(name)
    fields = tuple(
        QuantSourceField(
            field.name,
            str(field.type),
            field.nullable,
            (field.metadata or {}).get(b"unit", b"").decode() or None,
        )
        for field in schema
    )
    if definition.output_column not in schema.names:
        raise QuantGatewayIncompatibleError("公共因子定义与输出字段不一致。")

    dependency_reason = None
    try:
        bindings = workspace.features.dependencies(name)
    except LookupError as error:
        dependency_reason = str(error)
        dependencies = tuple(
            QuantFactorDependency(item.column, (item.source_asset,), None, None)
            for item in definition.inputs
        )
    else:
        dependencies = tuple(
            QuantFactorDependency(
                item.column, item.sources, item.frequency, item.observation_lag_sessions
            )
            for item in bindings
        )
    hypothesis = definition.economic_hypothesis
    return QuantFactorDetail(
        source_identity=identity,
        factor=_summary(definition, availability[name]),
        version=definition.version,
        calculation_id=definition.calculation.calculation_id,
        parameters=json.loads(
            json.dumps(definition.calculation.parameters, default=dict, allow_nan=False)
        ),
        output_column=definition.output_column,
        fields=fields,
        dependencies=dependencies,
        dependency_reason=dependency_reason,
        evaluation_frequency="daily" if availability[name] is None else None,
        window_length=definition.window.length,
        window_unit=definition.window.unit.value,
        minimum_observations=definition.window.minimum_observations,
        window_end_lag=definition.window.end_lag,
        calendar_id=definition.window.calendar_id or definition.knowledge_time.calendar_id,
        knowledge_time_field=definition.knowledge_time.reference_time_field,
        eligibility_lag_sessions=definition.knowledge_time.eligibility_lag_sessions,
        adjustment=definition.adjustment.mode.value,
        hypothesis=hypothesis.summary if hypothesis else None,
        assumptions=hypothesis.assumptions if hypothesis else (),
        invalidation_conditions=hypothesis.invalidation_conditions if hypothesis else (),
    )


def _summary(definition: Any, reason: str | None) -> QuantFactorSummary:
    return QuantFactorSummary(
        name=definition.definition_id,
        description=definition.description,
        definition_hash=str(definition.definition_hash),
        availability_reason=reason,
    )
