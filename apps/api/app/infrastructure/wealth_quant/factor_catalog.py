"""按受管来源能力投影公共因子目录。"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import TYPE_CHECKING

from app.application.quant_gateway import (
    QuantFactorCatalog,
    QuantFactorCatalogEntry,
    QuantFactorCategory,
    QuantFactorConsolidation,
    QuantFactorCoverage,
    QuantFactorDependency,
    QuantFactorDetail,
    QuantFactorMetadata,
    QuantFactorParameterOption,
    QuantFactorReference,
    QuantFactorSummary,
    QuantFactorWindowTemplate,
    QuantFactorWindowVariant,
    QuantGatewayIncompatibleError,
    QuantGatewayInputError,
    QuantSourceField,
)
from app.core.config import get_settings

if TYPE_CHECKING:
    from wealth_quant.features import (
        FactorCatalogConsolidation,
        FactorCategory,
        FactorCoverage,
        FactorWindowTemplate,
        PublicFactorCatalogEntry,
        PublicFactorInput,
    )


def list_definitions(identity: str) -> QuantFactorCatalog:
    from wealth_quant.features import (
        factor_catalog_consolidations,
        factor_categories,
        factor_identity,
        factor_research_category,
        public_factor_catalog,
        public_factor_entry,
    )
    from wealth_quant.features.catalog.atlas_cards import atlas_factor_cards

    consolidated = factor_catalog_consolidations()
    merges: dict[str, list[QuantFactorConsolidation]] = defaultdict(list)
    for previous, change in sorted(consolidated.items()):
        original = public_factor_entry(previous)
        if original is None:
            raise QuantGatewayIncompatibleError(f"归并的因子 {previous} 未登记公共定义。")
        merges[change.preferred].append(_consolidation(change, original))

    entries = tuple(
        QuantFactorCatalogEntry(
            _category(item.category),
            _summary(item) if item.definition is not None else None,
            _coverage(item.coverage),
            item.object_types,
            identity_data.factor_id,
            identity_data.window,
            identity_data.value_transform,
            identity_data.is_default,
            tuple(merges.get(item.coverage.field or "", ())),
        )
        for item in sorted(
            public_factor_catalog(), key=lambda item: (item.category.code, item.coverage.code)
        )
        for identity_data in (factor_identity(item),)
    )
    research_card_counts = Counter(
        research_category.code
        for card in atlas_factor_cards()
        if (research_category := factor_research_category(card.code)) is not None
    )
    return QuantFactorCatalog(
        source_identity=identity,
        categories=tuple(map(_category, factor_categories())),
        research_card_counts=dict(research_card_counts),
        entries=entries,
        window_templates=window_templates(),
    )


def _window_template(item: FactorWindowTemplate) -> QuantFactorWindowTemplate:
    return QuantFactorWindowTemplate(
        item.key,
        item.default_field,
        tuple(
            QuantFactorWindowVariant(v.value, v.label, v.field, v.code, v.name)
            for v in item.variants
        ),
    )


def window_templates() -> tuple[QuantFactorWindowTemplate, ...]:
    from wealth_quant.features import factor_window_templates

    return tuple(map(_window_template, factor_window_templates()))


def _coverage(item: FactorCoverage) -> QuantFactorCoverage:
    return QuantFactorCoverage(
        item.code, item.name, item.formula, item.status, item.field, item.note, item.usage_tags
    )


def _consolidation(
    item: FactorCatalogConsolidation, entry: PublicFactorCatalogEntry
) -> QuantFactorConsolidation:
    return QuantFactorConsolidation(
        item.previous, item.preferred, item.reason, _category(entry.category),
        entry.coverage.code, entry.coverage.name,
    )


def describe_definition(
    identity: str, name: str, *, window: str | None = None, value_transform: str | None = None
) -> QuantFactorDetail | None:
    from wealth_quant.features import factor_catalog_consolidations, public_factor_metadata
    from wealth_quant.workspace import factor_parameter_choices

    try:
        metadata = public_factor_metadata(name, window=window, value_transform=value_transform)
    except ValueError as error:
        if window is None and value_transform is None:
            raise
        raise QuantGatewayInputError(str(error)) from error
    if metadata is None:
        return None
    entry = metadata.entry
    definition = entry.definition
    if definition is None:
        return None
    summary = _summary(entry)
    merge = factor_catalog_consolidations().get(definition.definition_id)
    fields = tuple(
        QuantSourceField(
            field.name,
            str(field.type),
            field.nullable,
            (field.metadata or {}).get(b"unit", b"").decode() or None,
        )
        for field in entry.output_fields
    )
    output = next(field for field in entry.output_fields if field.name == definition.output_column)
    adjustment = definition.adjustment.mode.value
    if (
        adjustment == "not_applicable"
        and (output.metadata or {}).get(b"price_basis") == b"backward_adjusted_cumulative_factor"
    ):
        adjustment = "backward_adjusted"
    hypothesis = definition.economic_hypothesis
    template = metadata.window_template
    choices = factor_parameter_choices(definition.definition_id)
    return QuantFactorDetail(
        source_identity=identity,
        factor=summary,
        version=definition.version,
        calculation_id=definition.calculation.calculation_id,
        parameters=json.loads(
            json.dumps(definition.calculation.parameters, default=dict, allow_nan=False)
        ),
        output_column=definition.output_column,
        fields=fields,
        dependencies=tuple(map(_dependency, entry.standard_inputs)),
        window_length=definition.window.length,
        window_unit=definition.window.unit.value,
        minimum_observations=definition.window.minimum_observations,
        window_end_lag=definition.window.end_lag,
        calendar_id=definition.window.calendar_id or definition.knowledge_time.calendar_id,
        knowledge_time_field=definition.knowledge_time.reference_time_field,
        eligibility_lag_sessions=definition.knowledge_time.eligibility_lag_sessions,
        adjustment=adjustment,
        hypothesis=metadata.hypothesis,
        assumptions=hypothesis.assumptions if hypothesis else (),
        invalidation_conditions=hypothesis.invalidation_conditions if hypothesis else (),
        coverage=_coverage(entry.coverage),
        object_types=entry.object_types,
        etf_dependencies=tuple(map(_dependency, entry.etf_standard_inputs)),
        metadata=QuantFactorMetadata(
            factor_id=metadata.factor_id,
            description=metadata.description,
            roles=metadata.roles,
            expected_direction=metadata.expected_direction,
            candidate_horizons=metadata.candidate_horizons,
            sources=tuple(QuantFactorReference(item.title, item.url) for item in metadata.sources),
            research_status=metadata.research_status.value,
            output_frequency=metadata.output_frequency,
            native_frequency=metadata.native_frequency,
            observation_timing=metadata.observation_timing,
            availability_rule=(
                metadata.availability_rule.rule.value if metadata.availability_rule else None
            ),
            input_missing_policies=tuple(item.value for item in metadata.input_missing_policies),
            requires_history_start=metadata.requires_history_start,
            warmup_sessions=metadata.warmup_sessions,
            intermediate_factors=metadata.intermediate_factors,
        ),
        consolidation=_consolidation(merge, entry) if merge is not None else None,
        window_template=_window_template(template) if template is not None else None,
        parameter_options=tuple(
            QuantFactorParameterOption(item["definition_id"], item["label"])
            for item in choices["options"]
        ) if choices else (),
    )


def _dependency(item: PublicFactorInput) -> QuantFactorDependency:
    return QuantFactorDependency(
        item.column, item.sources, item.frequency, item.observation_lag_sessions
    )


def _summary(entry: PublicFactorCatalogEntry) -> QuantFactorSummary:
    from wealth_quant.features import tushare_factor_source_gap

    definition = entry.definition
    assert definition is not None
    name = definition.definition_id
    hypothesis = definition.economic_hypothesis
    return QuantFactorSummary(
        name=name,
        description=entry.coverage.formula,
        definition_hash=str(definition.definition_hash),
        availability_reason=tushare_factor_source_gap(
            entry, points=get_settings().tushare_factor_points, verified_statement_history=True,
        ),
        category=_category(entry.category),
        meaning=hypothesis.summary if hypothesis is not None else None,
    )


def _category(category: FactorCategory) -> QuantFactorCategory:
    return QuantFactorCategory(
        code=category.code,
        name=category.name,
        group_code=category.group_code,
        group_name=category.group_name,
        description=category.description,
    )
