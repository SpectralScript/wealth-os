"""S03 因子原值、公共覆盖和固定来源核验。"""

from dataclasses import asdict, replace
from datetime import timedelta
from unittest.mock import Mock

import pytest
from wealth_quant import WorkspaceConfig, open_workspace
from wealth_quant.data import DataVersionId
from wealth_quant.datasets import ReadinessPolicy
from wealth_quant.workspace.data import WorkspaceData
from wealth_quant.workspace.raw import WorkspaceRawData

from app.application.fixed_data import FixedDataCorruptionError
from app.application.input_configuration import InputConfigurations
from app.application.quant_gateway import (
    QuantDatasetInspectionRequest,
    QuantFactorValuesRequest,
    QuantGatewayArtifactError,
)
from app.application.source_control_contracts import CatalogPrincipal, CatalogValidationError
from app.domain.dataset_readiness import freeze_policy
from app.domain.execution_identity import canonical
from app.infrastructure.wealth_quant import WealthQuantGateway
from tests.fixed_market_fixtures import FIRST, KNOWN, LAST, SYMBOLS, WORKSPACE_KEY
from tests.fixed_market_fixtures import fixed_store as fixed_store


def test固定值按样本日保留空值和可知时间且覆盖原样转发(fixed_store, monkeypatch):
    root, selected, bindings = fixed_store
    gateway = WealthQuantGateway(runtime_root=root)
    name = "book_to_price"
    definitions = gateway.describe_input_definitions()
    definition = next(item for item in definitions.items if item.name == name)
    versions = {item["data_name"]: DataVersionId(item["version_id"]) for item in bindings}
    policy = dict(definitions.readiness_policies["standard"])
    with open_workspace(WorkspaceConfig(root=selected, data_versions=versions)) as workspace:
        dataset = workspace.datasets.create(
            "values_preview",
            symbols=SYMBOLS,
            start=FIRST,
            end=LAST,
            universe="explicit",
            features=(name,),
            as_of=KNOWN,
        ).select(end=FIRST + timedelta(days=3))
        feature = dataset.read(f"features.{name}")
        assert feature.schema.field(name).metadata[b"unit"] == b"ratio"
        raw = feature.to_pylist()
        aligned = dataset.table(include_excluded=True).to_pylist()
        expected_quality = dataset.readiness(ReadinessPolicy(**policy))
    forbidden = Mock(side_effect=AssertionError("只读展示不触发数据准备或发布"))
    monkeypatch.setattr(WorkspaceRawData, "prepare", forbidden)
    monkeypatch.setattr(WorkspaceRawData, "capture", forbidden)
    monkeypatch.setattr(WorkspaceData, "publish_raw_plan", forbidden)
    monkeypatch.setattr(WorkspaceData, "publish_snapshot_group", forbidden)
    snapshot_policy = freeze_policy("standard", policy)
    inspection = QuantDatasetInspectionRequest(
        str(dataset.dataset_id), WORKSPACE_KEY, canonical(snapshot_policy)
    )
    request = QuantFactorValuesRequest(inspection, name, definition.definition_hash)
    result = gateway.read_factor_values(request)
    assert result["dataset_id"] == str(dataset.dataset_id)
    assert result["snapshot_id"] == str(dataset.manifest.snapshot_id)
    assert result["policy"] == snapshot_policy
    assert result["source_identity"] == definitions.source_identity
    assert result["unit"] == "ratio"
    assert result["coverage"] == [
        {**asdict(check), "coverage": check.coverage} for check in expected_quality.checks
    ]
    assert not result["dataset_ready"]
    rows = result["rows"]
    assert len(rows) == 6 and any(row["value"] is None for row in rows)
    assert any(row["value"] is not None for row in rows)
    public_features = {(row["sample_date"], row["entity_id"]): row for row in raw}
    for row, public in zip(
        rows,
        sorted(aligned, key=lambda item: (item["sample_date"], item["entity_id"])),
        strict=True,
    ):
        feature = public_features[public["sample_date"], public["entity_id"]]
        assert row == {
            "sample_date": public["sample_date"].isoformat(),
            "entity_id": public["entity_id"],
            "value": public[name],
            "feature_status": feature["feature_status"],
            "feature_known_at": feature["known_at"].isoformat(),
            "dataset_eligible": public["eligible"],
            "exclusion_reasons": public["exclusion_reasons"],
        }
    with pytest.raises(QuantGatewayArtifactError, match="因子定义"):
        gateway.read_factor_values(replace(request, definition_hash="sha256:" + "b" * 64))
    from wealth_quant import features

    current = features.public_factor_metadata

    def revised(identifier, **kwargs):
        metadata = current(identifier, **kwargs)
        if identifier != name:
            return metadata
        definition = metadata.entry.definition
        updated = replace(
            definition, version=definition.version + 1, supersedes=definition.definition_hash
        )
        return replace(metadata, entry=replace(metadata.entry, definition=updated))

    monkeypatch.setattr(features, "public_factor_metadata", revised)
    assert gateway.describe_factor(name).factor.definition_hash != result["definition_hash"]
    assert gateway.read_factor_values(request) == result
    forbidden.assert_not_called()


def test回读复用本人配置授权并拒绝替换来源(monkeypatch):
    principal = CatalogPrincipal("user:viewer", frozenset({"viewer"}))
    policy = freeze_policy(
        "standard",
        {
            "minimum_coverage": 0.95,
            "minimum_eligible_samples_per_year": 1,
            "require_complete_history": False,
        },
    )
    scope = {
        "start": "2026-09-15",
        "end": "2026-09-17",
        "symbols": list(SYMBOLS),
        "features": ["book_to_price"],
        "labels": [],
        "required_history_mode": "current_restated",
    }
    versions = [{"data_name": "daily_prices", "version_id": "original"}]
    frozen = {
        "id": "own",
        "configuration_hash": "fixed",
        "dataset_id": "dataset",
        "dataset_workspace_key": WORKSPACE_KEY,
        "snapshot": {
            "contract": "wealth-os.input-configuration/v3",
            "readiness_policy": policy,
            "source_identity": "source",
            "selection": scope,
            "history_mode": "current_restated",
            "definitions": [
                {"kind": "features", "name": "book_to_price", "definition_hash": "known"}
            ],
            "input_bindings": versions,
        },
    }
    gateway = Mock()
    gateway.read_factor_values.return_value = {
        **scope,
        "dataset_id": "dataset",
        "source_identity": "source",
        "policy": policy,
        "factor": "book_to_price",
        "definition_hash": "known",
        "history_mode": "current_restated",
        "standard_inputs": versions,
    }
    service = InputConfigurations(Mock(), gateway)
    get = Mock(return_value=frozen)
    monkeypatch.setattr(service, "get", get)
    output = service.factor_values(principal, "own", "book_to_price")
    get.assert_called_once_with(principal, "own", include_dataset=False, historical_values=True)
    assert (
        output["configuration_hash"] == "fixed" and output["policy_hash"] == policy["policy_hash"]
    )
    gateway.read_factor_values.reset_mock()
    with pytest.raises(CatalogValidationError, match="未包含"):
        service.factor_values(principal, "own", "total_return_1d")
    gateway.read_factor_values.assert_not_called()
    gateway.read_factor_values.return_value["standard_inputs"] = [
        {"data_name": "daily_prices", "version_id": "changed"}
    ]
    with pytest.raises(FixedDataCorruptionError, match="来源"):
        service.factor_values(principal, "own", "book_to_price")
