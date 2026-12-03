"""投影公共因子定义，保留评估声明与实际数据就绪的区别。"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from app.application.quant_gateway import (
    QuantFactorCatalog,
    QuantFactorCatalogEntry,
    QuantFactorCategory,
    QuantFactorConsolidation,
    QuantFactorCoverage,
    QuantFactorDependency,
    QuantFactorDetail,
    QuantFactorSummary,
    QuantGatewayIncompatibleError,
    QuantSourceField,
)

if TYPE_CHECKING:
    from wealth_quant.features import (
        FactorCatalogConsolidation,
        FactorCategory,
        FactorCoverage,
        PublicFactorCatalogEntry,
    )


def list_definitions(workspace: Any, identity: str) -> QuantFactorCatalog:
    from wealth_quant.features import (
        factor_catalog_consolidations,
        factor_categories,
        factor_research_category,
        public_factor_catalog,
        public_factor_entry,
        quality_factors,
        valuation_factors,
    )
    from wealth_quant.features.catalog.atlas_cards import atlas_factor_cards

    availability = workspace.factors.availability()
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
            _summary(item, availability) if item.definition is not None else None,
            _coverage(item.coverage),
            tuple(merges.get(item.coverage.field or "", ())),
        )
        for item in sorted(
            public_factor_catalog(), key=lambda item: (item.category.code, item.coverage.code)
        )
    )
    research_card_counts = Counter(
        research_category.code
        for card in atlas_factor_cards()
        if (research_category := factor_research_category(card.code)) is not None
    )
    items = {
        row.definition.name: row.definition for row in entries
        if row.definition is not None and row.definition.name in availability
    }
    return QuantFactorCatalog(
        identity,
        tuple(items[name] for name in sorted(items)),
        tuple(map(_category, factor_categories())),
        dict(research_card_counts),
        tuple(_coverage(item) for item in valuation_factors() if item.field not in consolidated),
        tuple(_coverage(item) for item in quality_factors() if item.field not in consolidated),
        entries,
    )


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


def describe_definition(workspace: Any, identity: str, name: str) -> QuantFactorDetail | None:
    from wealth_quant.features import factor_catalog_consolidations, public_factor_entry

    entry = public_factor_entry(name)
    if entry is None or entry.definition is None:
        return None
    definition = entry.definition
    summary = _summary(entry, workspace.factors.availability())
    merge = factor_catalog_consolidations().get(name)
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
    dependencies = tuple(
        QuantFactorDependency(
            item.column, item.sources, item.frequency, item.observation_lag_sessions
        )
        for item in entry.standard_inputs
    )
    hypothesis = definition.economic_hypothesis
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
        dependencies=dependencies,
        dependency_reason=None,
        evaluation_frequency="daily" if summary.availability_reason is None else None,
        window_length=definition.window.length,
        window_unit=definition.window.unit.value,
        minimum_observations=definition.window.minimum_observations,
        window_end_lag=definition.window.end_lag,
        calendar_id=definition.window.calendar_id or definition.knowledge_time.calendar_id,
        knowledge_time_field=definition.knowledge_time.reference_time_field,
        eligibility_lag_sessions=definition.knowledge_time.eligibility_lag_sessions,
        adjustment=adjustment,
        hypothesis=hypothesis.summary if hypothesis else None,
        assumptions=hypothesis.assumptions if hypothesis else (),
        invalidation_conditions=hypothesis.invalidation_conditions if hypothesis else (),
        coverage=_coverage(entry.coverage),
        consolidation=_consolidation(merge, entry) if merge is not None else None,
    )


def _summary(
    entry: PublicFactorCatalogEntry, availability: Mapping[str, str | None]
) -> QuantFactorSummary:
    definition = entry.definition
    assert definition is not None
    name = definition.definition_id
    if name not in availability and entry.fixed_evaluation_reason is None:
        raise QuantGatewayIncompatibleError(f"公共因子 {name} 缺少自动评估声明。")
    hypothesis = definition.economic_hypothesis
    return QuantFactorSummary(
        name=name,
        description=entry.coverage.formula,
        definition_hash=str(definition.definition_hash),
        availability_reason=availability.get(name, entry.fixed_evaluation_reason),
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
