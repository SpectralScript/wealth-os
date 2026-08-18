from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from app.application.data.asset_definitions import (
    build_cn_a_universe_asset_definition,
)
from app.application.data.investment_dataset_pipeline import (
    BuildInvestmentDatasetCommand,
    InvestmentDatasetBuildBlockedError,
    InvestmentDatasetBuilder,
    InvestmentDatasetIdempotencyConflictError,
    MaterializeDatasetComponentCommand,
    cn_a_investment_dataset_blueprint,
)
from app.domain.data import (
    AssetKey,
    ContentHash,
    DataScope,
    DatasetComponentEvidence,
    InvestmentDatasetBlueprint,
    InvestmentDatasetBuild,
    MaterializationInputKind,
    PointInTimeContext,
    ReleaseChannel,
    TimeRange,
)

NOW = datetime(2026, 8, 13, 10, tzinfo=UTC)
BUILD_ID = "10000000-0000-0000-0000-000000000001"
HASH = ContentHash("sha256:" + "a" * 64)


def _scope() -> DataScope:
    return DataScope(time_range=TimeRange(NOW - timedelta(days=30), NOW))


def _command(
    *,
    blueprint: InvestmentDatasetBlueprint | None = None,
) -> BuildInvestmentDatasetCommand:
    return BuildInvestmentDatasetCommand(
        build_id=BUILD_ID,
        blueprint=blueprint or cn_a_investment_dataset_blueprint(),
        temporal_context=PointInTimeContext(as_of=NOW, decision_time=NOW),
        scope=_scope(),
        release_channel=ReleaseChannel.RESEARCH,
        requested_by="user:r01-developer",
    )


def _evidence(command: MaterializeDatasetComponentCommand) -> DatasetComponentEvidence:
    suffix = len(command.component.name)
    return DatasetComponentEvidence(
        component_name=command.component.name,
        asset_key=command.component.asset_key,
        snapshot_id=f"20000000-0000-0000-0000-{suffix:012d}",
        release_id=f"30000000-0000-0000-0000-{suffix:012d}",
        receipt_id=f"40000000-0000-0000-0000-{suffix:012d}",
        manifest_hash=HASH,
        release_hash=HASH,
        receipt_hash=HASH,
        result_hash=HASH,
        row_count=10,
        decision_time=command.temporal_context.decision_time,
        release_channel=command.release_channel,
        quality_passed=True,
        degraded=False,
    )


def test_point_in_time_context_blocks_future_or_late_facts() -> None:
    context = PointInTimeContext(as_of=NOW, decision_time=NOW + timedelta(hours=1))

    assert context.includes(
        effective_at=NOW,
        known_at=NOW + timedelta(minutes=30),
        ingested_at=NOW + timedelta(minutes=45),
    )
    assert not context.includes(
        effective_at=NOW + timedelta(days=1),
        known_at=NOW,
        ingested_at=NOW,
    )
    assert not context.includes(
        effective_at=NOW,
        known_at=NOW + timedelta(hours=2),
        ingested_at=NOW,
    )


def test_cn_a_blueprint_freezes_expected_vertical_slice() -> None:
    blueprint = cn_a_investment_dataset_blueprint()

    assert tuple(component.name for component in blueprint.components) == (
        "adjustment_factors",
        "daily_bars",
        "financial_facts",
        "instrument_identities",
        "trading_status",
        "features",
        "universe",
        "dataset",
    )
    assert blueprint.universe_component == "universe"
    assert blueprint.feature_components == ("features",)
    assert blueprint.dataset_component == "dataset"
    assert blueprint.components[-1].asset_key == AssetKey("cn_a_investment_dataset")
    assert blueprint.definition_hash is not None


def test_cn_a_universe_definition_only_reads_frozen_historical_snapshots() -> None:
    definition = build_cn_a_universe_asset_definition()
    materialization = definition.materializations[0]

    assert definition.asset.asset_key == AssetKey("cn_a_universe")
    assert definition.asset.data_layer.value == "derived"
    assert definition.asset.asset_subtype == "universe"
    assert definition.contract.primary_key == ("session_date", "ts_code")
    assert definition.contract.partition_spec == {
        "fields": ("session_date",),
        "max_dimensions": 1,
        "transform": "month",
    }
    assert definition.contract.normalization_semantics[
        "current_instrument_list_access"
    ] == "forbidden"
    assert tuple(item.input_name for item in materialization.inputs) == (
        "daily_bars",
        "instrument_identities",
        "trading_status",
    )
    assert tuple(item.upstream_asset_key for item in materialization.inputs) == (
        AssetKey("cn_a_daily_bars"),
        AssetKey("cn_a_instruments"),
        AssetKey("cn_a_trading_status"),
    )
    assert all(
        item.input_kind is MaterializationInputKind.ASSET_SNAPSHOT
        for item in materialization.inputs
    )
    assert all(
        item.selection_policy == {
            "manifest_hash_required": True,
            "mode": "immutable_input",
            "temporal_alignment": "same_decision_time",
        }
        for item in materialization.inputs
    )
    assert materialization.default_parameters == {
        "liquidity_lookback_sessions": 60,
        "minimum_liquidity_observations": 40,
        "minimum_listing_sessions": 60,
        "require_tradable": True,
        "target_member_count": 1500,
    }
    assert {check.code.value for check in definition.checks} == {
        "cn_a_universe_non_empty",
        "cn_a_universe_required",
        "cn_a_universe_unique",
    }
    assert definition.definition_hash is not None


def test_cn_a_universe_definition_matches_blueprint_dependencies() -> None:
    blueprint = cn_a_investment_dataset_blueprint()
    universe_component = next(
        component for component in blueprint.components if component.name == "universe"
    )
    component_assets = {
        component.name: component.asset_key for component in blueprint.components
    }
    definition = build_cn_a_universe_asset_definition()

    assert definition.asset.asset_key == universe_component.asset_key
    assert set(definition.upstream_asset_keys) == {
        component_assets[name] for name in universe_component.depends_on
    }


@dataclass
class _BuildRepository:
    values: dict[str, InvestmentDatasetBuild]

    def get(self, build_id: str) -> InvestmentDatasetBuild | None:
        return self.values.get(build_id)

    def append(self, build: InvestmentDatasetBuild) -> None:
        self.values[build.id] = build


class _Materializer:
    def __init__(self, *, blocked_component: str | None = None) -> None:
        self.blocked_component = blocked_component
        self.commands: list[MaterializeDatasetComponentCommand] = []

    def materialize(
        self,
        command: MaterializeDatasetComponentCommand,
    ) -> DatasetComponentEvidence:
        self.commands.append(command)
        evidence = _evidence(command)
        if command.component.name == self.blocked_component:
            return DatasetComponentEvidence(
                component_name=evidence.component_name,
                asset_key=evidence.asset_key,
                snapshot_id=evidence.snapshot_id,
                release_id=evidence.release_id,
                receipt_id=evidence.receipt_id,
                manifest_hash=evidence.manifest_hash,
                release_hash=evidence.release_hash,
                receipt_hash=evidence.receipt_hash,
                result_hash=evidence.result_hash,
                row_count=evidence.row_count,
                decision_time=evidence.decision_time,
                release_channel=evidence.release_channel,
                quality_passed=False,
                degraded=False,
            )
        return evidence


def test_builder_closes_all_evidence_and_replays_idempotently() -> None:
    repository = _BuildRepository({})
    materializer = _Materializer()
    builder = InvestmentDatasetBuilder(
        materializer=materializer,
        builds=repository,
        clock=lambda: NOW + timedelta(hours=2),
    )
    command = _command()

    result = builder.build(command)
    replay = builder.build(command)

    assert replay is result
    assert len(materializer.commands) == len(command.blueprint.components)
    assert tuple(item.component_name for item in result.components) == tuple(
        item.name for item in command.blueprint.components
    )
    assert result.build_hash is not None
    assert repository.values == {BUILD_ID: result}


def test_builder_fails_closed_without_persisting_partial_result() -> None:
    repository = _BuildRepository({})
    materializer = _Materializer(blocked_component="financial_facts")
    builder = InvestmentDatasetBuilder(
        materializer=materializer,
        builds=repository,
        clock=lambda: NOW + timedelta(hours=2),
    )

    with pytest.raises(
        InvestmentDatasetBuildBlockedError,
        match="financial_facts.*质量门未通过",
    ):
        builder.build(_command())

    assert repository.values == {}
    assert materializer.commands[-1].component.name == "financial_facts"


def test_builder_rejects_build_id_reuse_for_changed_request() -> None:
    repository = _BuildRepository({})
    builder = InvestmentDatasetBuilder(
        materializer=_Materializer(),
        builds=repository,
        clock=lambda: NOW + timedelta(hours=2),
    )
    builder.build(_command())
    changed = cn_a_investment_dataset_blueprint()
    changed = InvestmentDatasetBlueprint(
        key=changed.key,
        version=2,
        components=changed.components,
        universe_component=changed.universe_component,
        feature_components=changed.feature_components,
        dataset_component=changed.dataset_component,
    )

    with pytest.raises(InvestmentDatasetIdempotencyConflictError):
        builder.build(_command(blueprint=changed))
