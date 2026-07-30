from __future__ import annotations

import ast
import hashlib
import json
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pytest

from app.application.data.materialization_runner import (
    LoadedSnapshotInput,
    MaterializationAssetRef,
    MaterializationContext,
    MaterializationContractRef,
    MaterializationDefinitionError,
    MaterializationDefinitionRef,
    MaterializationDeterminismError,
    MaterializationExecutionMode,
    MaterializationExecutionRequest,
    MaterializationInputError,
    MaterializationLineageRef,
    MaterializationOutput,
    MaterializationParameterError,
    MaterializationRegistryError,
    MaterializationResourceExceeded,
    MaterializationRunner,
    MaterializationTransformError,
    RawInputBinding,
    RawObjectInputRef,
    RegisteredTransform,
    RunClock,
    SnapshotInputBinding,
    SnapshotInputRef,
    TransformRegistry,
)
from app.domain.data import (
    AssetKey,
    CapabilityCode,
    ContentHash,
    ContractVersion,
    DataScope,
    DefinitionCode,
    DefinitionStatus,
    MaterializationDefinition,
    MaterializationInput,
    MaterializationInputKind,
    MaterializationJoinRole,
    MaterializationKind,
    MaterializationResourcePolicy,
    PartitionPlannerRegistryKey,
    TimeRange,
    TransformRegistryKey,
    stable_hash,
)
from app.infrastructure.data import (
    AKSHARE_HIST_SCHEMA_HASH,
    TUSHARE_DAILY_SCHEMA_HASH,
)

API_ROOT = Path(__file__).resolve().parents[1]
TUSHARE_FIXTURE = (
    API_ROOT / "tests/fixtures/data_platform/tushare/daily/page_1.json"
)
AKSHARE_FIXTURE = (
    API_ROOT
    / "tests/fixtures/data_platform/akshare/stock_zh_a_hist/complete.json"
)
RUNNER_MODULE = (
    API_ROOT / "app/application/data/materialization_runner.py"
)
NOW = datetime(2026, 7, 29, 20, tzinfo=UTC)
ASSET_ID = "f1000000-0000-0000-0000-000000000001"
CONTRACT_ID = "f2000000-0000-0000-0000-000000000001"
DEFINITION_ID = "f3000000-0000-0000-0000-000000000001"
EXECUTION_ID = "f4000000-0000-0000-0000-000000000001"
RAW_OBJECT_ID = "f5000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "f6000000-0000-0000-0000-000000000001"
UPSTREAM_ASSET_ID = "f7000000-0000-0000-0000-000000000001"
OUTPUT_SCHEMA_HASH = stable_hash({"contract": "cn_a_daily_bars", "version": 1})
CODE_HASH = stable_hash({"transform": "fixture_daily_bars", "version": 1})
SNAPSHOT_SCHEMA_HASH = stable_hash({"contract": "upstream_fixture", "version": 1})
DAILY_BAR_SCHEMA = pa.schema(
    [
        pa.field("symbol", pa.string(), nullable=False),
        pa.field("trade_date", pa.date32(), nullable=False),
        pa.field("open", pa.float64(), nullable=False),
        pa.field("high", pa.float64(), nullable=False),
        pa.field("low", pa.float64(), nullable=False),
        pa.field("close", pa.float64(), nullable=False),
        pa.field("volume", pa.float64(), nullable=False),
    ]
)


def content_hash(value: bytes) -> ContentHash:
    return ContentHash(f"sha256:{hashlib.sha256(value).hexdigest()}")


def source_input(
    *,
    schema_hash: ContentHash = TUSHARE_DAILY_SCHEMA_HASH,
) -> MaterializationInput:
    return MaterializationInput(
        input_name="daily_raw",
        sequence=1,
        input_kind=MaterializationInputKind.SOURCE_STREAM,
        stream_capability_code=CapabilityCode("equity_daily_bar"),
        upstream_asset_key=None,
        required=True,
        join_role=MaterializationJoinRole.PRIMARY,
        request_mapping={},
        selection_policy={},
        required_schema_hash=schema_hash,
        allow_empty=False,
        completeness_rule={"mode": "complete"},
    )


def snapshot_input() -> MaterializationInput:
    return MaterializationInput(
        input_name="upstream_daily",
        sequence=1,
        input_kind=MaterializationInputKind.ASSET_SNAPSHOT,
        stream_capability_code=None,
        upstream_asset_key=AssetKey("upstream_daily_bars"),
        required=True,
        join_role=MaterializationJoinRole.PRIMARY,
        request_mapping={},
        selection_policy={},
        required_schema_hash=SNAPSHOT_SCHEMA_HASH,
        allow_empty=False,
        completeness_rule={"mode": "manifest"},
    )


def definition(
    *,
    transform_ref: str = "fixture_daily_bars",
    input_definition: MaterializationInput | None = None,
    status: DefinitionStatus = DefinitionStatus.ACTIVE,
    max_rows: int = 10_000,
    max_output_bytes: int = 1_000_000,
    timeout_seconds: int = 30,
    deterministic: bool = True,
) -> MaterializationDefinition:
    selected_input = input_definition or source_input()
    materialization_kind = (
        MaterializationKind.TRANSFORMATION
        if selected_input.input_kind is MaterializationInputKind.ASSET_SNAPSHOT
        else MaterializationKind.INGESTION
    )
    return MaterializationDefinition(
        id=DEFINITION_ID,
        data_contract_id=CONTRACT_ID,
        code=DefinitionCode("fixture_daily_bars"),
        version=1,
        status=status,
        materialization_kind=materialization_kind,
        transform_ref=TransformRegistryKey(transform_ref),
        transform_version=1,
        code_hash=CODE_HASH,
        parameter_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "price_scale": {
                    "type": "number",
                    "minimum": 0.1,
                    "maximum": 10,
                }
            },
            "required": ["price_scale"],
        },
        default_parameters={"price_scale": 1.0},
        output_schema_hash=OUTPUT_SCHEMA_HASH,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=64,
            timeout_seconds=timeout_seconds,
            max_rows=max_rows,
            max_output_bytes=max_output_bytes,
        ),
        partition_planner_ref=PartitionPlannerRegistryKey("daily_range"),
        asset_check_codes=(),
        deterministic=deterministic,
        inputs=(selected_input,),
        created_by="test:materialization_runner",
        created_at=NOW,
        activated_at=(
            NOW
            if status
            in {
                DefinitionStatus.ACTIVE,
                DefinitionStatus.DEPRECATED,
                DefinitionStatus.RETIRED,
            }
            else None
        ),
    )


class StaticDefinitionResolver:
    def __init__(self, selected: MaterializationDefinition | None) -> None:
        self.selected = selected
        self.requested_ids: list[str] = []

    def get(self, definition_id: str) -> MaterializationDefinition | None:
        self.requested_ids.append(definition_id)
        if self.selected is not None and self.selected.id == definition_id:
            return self.selected
        return None


class StaticInputLoader:
    def __init__(
        self,
        *,
        raw: dict[str, bytes] | None = None,
        snapshots: dict[str, tuple[pa.RecordBatch, ...]] | None = None,
    ) -> None:
        self.raw = raw or {}
        self.snapshots = snapshots or {}
        self.raw_reads: list[str] = []
        self.snapshot_reads: list[str] = []

    def read_raw_object(self, ref: RawObjectInputRef) -> Iterable[bytes]:
        self.raw_reads.append(ref.raw_object_id)
        body = self.raw[ref.raw_object_id]
        midpoint = len(body) // 2
        return (body[:midpoint], body[midpoint:])

    def read_snapshot(self, ref: SnapshotInputRef) -> Iterable[pa.RecordBatch]:
        self.snapshot_reads.append(ref.snapshot_id)
        return self.snapshots[ref.snapshot_id]


def run_scope() -> DataScope:
    return DataScope(
        TimeRange(
            datetime(2026, 7, 27, tzinfo=UTC),
            datetime(2026, 7, 29, tzinfo=UTC),
        ),
        entity_ids=("600000",),
    )


def raw_ref(
    body: bytes,
    *,
    schema_hash: ContentHash = TUSHARE_DAILY_SCHEMA_HASH,
    row_count: int = 2,
) -> RawObjectInputRef:
    return RawObjectInputRef(
        raw_object_id=RAW_OBJECT_ID,
        content_hash=content_hash(body),
        schema_fingerprint=schema_hash,
        byte_size=len(body),
        row_count=row_count,
        media_type="application/json",
    )


def request_for(
    selected_definition: MaterializationDefinition,
    *,
    raw: RawInputBinding | None = None,
    snapshot: SnapshotInputBinding | None = None,
    overrides: dict[str, object] | None = None,
    mode: MaterializationExecutionMode = MaterializationExecutionMode.PRODUCTION,
    verify_determinism: bool = False,
) -> MaterializationExecutionRequest:
    assert selected_definition.definition_hash is not None
    return MaterializationExecutionRequest(
        execution_id=EXECUTION_ID,
        asset=MaterializationAssetRef(
            data_asset_id=ASSET_ID,
            asset_key=AssetKey("cn_a_daily_bars"),
        ),
        contract=MaterializationContractRef(
            data_contract_id=CONTRACT_ID,
            version=ContractVersion(1),
            schema_hash=OUTPUT_SCHEMA_HASH,
        ),
        definition=MaterializationDefinitionRef(
            materialization_definition_id=selected_definition.id,
            code=selected_definition.code,
            version=selected_definition.version,
            definition_hash=selected_definition.definition_hash,
        ),
        scope=run_scope(),
        clock=RunClock(NOW, NOW + timedelta(seconds=30)),
        raw_inputs=() if raw is None else (raw,),
        upstream_inputs=() if snapshot is None else (snapshot,),
        parameter_overrides=overrides or {},
        mode=mode,
        verify_determinism=verify_determinism,
    )


def registry_for(
    transform: object,
    *,
    transform_ref: str = "fixture_daily_bars",
    code_hash: ContentHash = CODE_HASH,
) -> TransformRegistry:
    registry = TransformRegistry()
    registry.register(
        RegisteredTransform(
            ref=TransformRegistryKey(transform_ref),
            version=1,
            code_hash=code_hash,
            transform=transform,  # type: ignore[arg-type]
        )
    )
    registry.seal()
    return registry


def output_for(
    context: MaterializationContext,
    batch: pa.RecordBatch,
) -> MaterializationOutput:
    return MaterializationOutput(
        batches=(batch,),
        coverage=context.scope,
        lineage=context.lineage,
        metrics={"source_rows": batch.num_rows},
    )


def tushare_transform(context: MaterializationContext) -> MaterializationOutput:
    payload = context.raw_inputs["daily_raw"].payloads[0]
    document = json.loads(payload)
    fields = document["data"]["fields"]
    rows = [dict(zip(fields, row, strict=True)) for row in document["data"]["items"]]
    scale_value = context.parameters["price_scale"]
    assert isinstance(scale_value, (int, float)) and not isinstance(scale_value, bool)
    scale = float(scale_value)
    batch = pa.RecordBatch.from_arrays(
        [
            pa.array([row["ts_code"] for row in rows], type=pa.string()),
            pa.array(
                [
                    datetime.strptime(row["trade_date"], "%Y%m%d").date()
                    for row in rows
                ],
                type=pa.date32(),
            ),
            pa.array([float(row["open"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["high"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["low"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["close"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["vol"]) for row in rows], type=pa.float64()),
        ],
        schema=DAILY_BAR_SCHEMA,
    )
    return output_for(context, batch)


def akshare_transform(context: MaterializationContext) -> MaterializationOutput:
    payload = context.raw_inputs["daily_raw"].payloads[0]
    document = json.loads(payload)
    rows = [
        dict(zip(document["columns"], row, strict=True))
        for row in document["data"]
    ]
    scale_value = context.parameters["price_scale"]
    assert isinstance(scale_value, (int, float)) and not isinstance(scale_value, bool)
    scale = float(scale_value)
    batch = pa.RecordBatch.from_arrays(
        [
            pa.array([row["股票代码"] for row in rows], type=pa.string()),
            pa.array(
                [date.fromisoformat(row["日期"][:10]) for row in rows],
                type=pa.date32(),
            ),
            pa.array([float(row["开盘"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["最高"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["最低"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["收盘"]) * scale for row in rows], type=pa.float64()),
            pa.array([float(row["成交量"]) for row in rows], type=pa.float64()),
        ],
        schema=DAILY_BAR_SCHEMA,
    )
    return output_for(context, batch)


@pytest.mark.parametrize(
    ("fixture", "schema_hash", "transform", "transform_ref"),
    [
        (
            TUSHARE_FIXTURE,
            TUSHARE_DAILY_SCHEMA_HASH,
            tushare_transform,
            "tushare_daily_bars",
        ),
        (
            AKSHARE_FIXTURE,
            AKSHARE_HIST_SCHEMA_HASH,
            akshare_transform,
            "akshare_daily_bars",
        ),
    ],
)
def test_source_specific_transforms_share_arrow_contract_and_are_deterministic(
    fixture: Path,
    schema_hash: ContentHash,
    transform: object,
    transform_ref: str,
) -> None:
    body = fixture.read_bytes()
    selected = definition(
        transform_ref=transform_ref,
        input_definition=source_input(schema_hash=schema_hash),
    )
    loader = StaticInputLoader(raw={RAW_OBJECT_ID: body})
    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=loader,
        transforms=registry_for(transform, transform_ref=transform_ref),
    )

    result = runner.execute(
        request_for(
            selected,
            raw=RawInputBinding(
                input_name="daily_raw",
                objects=(raw_ref(body, schema_hash=schema_hash),),
            ),
            overrides={"price_scale": 2.0},
            verify_determinism=True,
        )
    )

    assert result.batches[0].schema == DAILY_BAR_SCHEMA
    assert result.metrics.output_row_count == 2
    assert result.metrics.input_object_count == 1
    assert result.metrics.input_bytes == len(body)
    assert result.metrics.deterministic_expected is True
    assert result.metrics.determinism_verified is True
    assert result.metrics.output_hash.value.startswith("sha256:")
    assert result.metrics.arrow_schema_hash.value.startswith("sha256:")
    assert loader.raw_reads == [RAW_OBJECT_ID]


def test_registry_must_be_explicit_unique_sealed_and_match_frozen_code() -> None:
    registry = TransformRegistry()
    registration = RegisteredTransform(
        ref=TransformRegistryKey("fixture_daily_bars"),
        version=1,
        code_hash=CODE_HASH,
        transform=tushare_transform,
    )
    registry.register(registration)
    with pytest.raises(MaterializationRegistryError, match="重复注册"):
        registry.register(registration)

    selected = definition()
    with pytest.raises(MaterializationRegistryError, match="先封存"):
        registry.resolve(selected)
    registry.seal()
    assert registry.resolve(selected) == registration
    with pytest.raises(MaterializationRegistryError, match="已封存"):
        registry.register(registration)

    mismatched = registry_for(
        tushare_transform,
        code_hash=stable_hash({"different": "code"}),
    )
    with pytest.raises(MaterializationRegistryError, match="version/code_hash"):
        mismatched.resolve(selected)


def test_runner_rejects_definition_drift_and_testing_production_execution() -> None:
    selected = definition()
    body = TUSHARE_FIXTURE.read_bytes()
    loader = StaticInputLoader(raw={RAW_OBJECT_ID: body})
    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=loader,
        transforms=registry_for(tushare_transform),
    )
    drifted_request = replace(
        request_for(
            selected,
            raw=RawInputBinding("daily_raw", (raw_ref(body),)),
        ),
        definition=replace(
            request_for(selected).definition,
            definition_hash=stable_hash({"drifted": True}),
        ),
    )
    with pytest.raises(MaterializationDefinitionError, match="冻结引用"):
        runner.execute(drifted_request)
    assert loader.raw_reads == []

    testing = definition(status=DefinitionStatus.TESTING)
    testing_runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(testing),
        inputs=loader,
        transforms=registry_for(tushare_transform),
    )
    with pytest.raises(MaterializationDefinitionError, match="testing 只能 dry-run"):
        testing_runner.execute(
            request_for(
                testing,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            )
        )


def test_parameters_are_closed_validated_and_secret_free_before_input_read() -> None:
    selected = definition()
    body = TUSHARE_FIXTURE.read_bytes()
    loader = StaticInputLoader(raw={RAW_OBJECT_ID: body})
    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=loader,
        transforms=registry_for(tushare_transform),
    )
    with pytest.raises(MaterializationParameterError, match="不符合 schema"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
                overrides={"unknown": 1},
            )
        )
    assert loader.raw_reads == []

    with pytest.raises(ValueError, match="敏感字段"):
        request_for(
            selected,
            raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            overrides={"access_token": "never-store"},
        )


def test_raw_object_binding_is_exact_and_hash_verified_before_transform() -> None:
    selected = definition()
    body = TUSHARE_FIXTURE.read_bytes()
    tampered = body + b" "
    loader = StaticInputLoader(raw={RAW_OBJECT_ID: tampered})
    called = False

    def transform(context: MaterializationContext) -> MaterializationOutput:
        nonlocal called
        called = True
        return tushare_transform(context)

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=loader,
        transforms=registry_for(transform),
    )
    with pytest.raises(MaterializationInputError, match="content_hash 已漂移"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            )
        )
    assert called is False

    with pytest.raises(MaterializationInputError, match="缺少 required"):
        runner.execute(request_for(selected))


def test_snapshot_input_is_loaded_only_by_frozen_snapshot_reference() -> None:
    selected = definition(input_definition=snapshot_input())
    batch = pa.RecordBatch.from_arrays(
        [pa.array(["600000"]), pa.array([10.2])],
        names=["symbol", "close"],
    )
    snapshot = SnapshotInputRef(
        snapshot_id=SNAPSHOT_ID,
        data_asset_id=UPSTREAM_ASSET_ID,
        manifest_hash=stable_hash({"snapshot": 1}),
        schema_hash=SNAPSHOT_SCHEMA_HASH,
        row_count=1,
    )
    loader = StaticInputLoader(snapshots={SNAPSHOT_ID: (batch,)})

    def transform(context: MaterializationContext) -> MaterializationOutput:
        loaded: LoadedSnapshotInput = context.upstream_inputs["upstream_daily"]
        return MaterializationOutput(
            batches=loaded.batches,
            coverage=context.scope,
            lineage=context.lineage,
            metrics={"source_rows": 1},
        )

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=loader,
        transforms=registry_for(transform),
    )
    result = runner.execute(
        request_for(
            selected,
            snapshot=SnapshotInputBinding("upstream_daily", snapshot),
            verify_determinism=True,
        )
    )

    assert result.metrics.input_row_count == 1
    assert result.lineage == (
        MaterializationLineageRef(
            input_name="upstream_daily",
            kind=result.lineage[0].kind,
            object_id=SNAPSHOT_ID,
            content_hash=snapshot.manifest_hash,
        ),
    )
    assert loader.snapshot_reads == [SNAPSHOT_ID]


@pytest.mark.parametrize(
    ("max_rows", "max_output_bytes", "message"),
    [
        (1, 1_000_000, "max_rows"),
        (10_000, 1, "max_output_bytes"),
    ],
)
def test_arrow_output_resource_limits_fail_closed(
    max_rows: int,
    max_output_bytes: int,
    message: str,
) -> None:
    selected = definition(
        max_rows=max_rows,
        max_output_bytes=max_output_bytes,
    )
    body = TUSHARE_FIXTURE.read_bytes()
    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=StaticInputLoader(raw={RAW_OBJECT_ID: body}),
        transforms=registry_for(tushare_transform),
    )
    with pytest.raises(MaterializationResourceExceeded, match=message):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            )
        )


def test_frozen_input_memory_limit_is_enforced_before_transform() -> None:
    selected = definition()
    body = b"x" * (64 * 1024 * 1024 + 1)
    called = False

    def transform(context: MaterializationContext) -> MaterializationOutput:
        nonlocal called
        called = True
        return output_for(
            context,
            pa.RecordBatch.from_arrays([pa.array([1])], names=["value"]),
        )

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=StaticInputLoader(raw={RAW_OBJECT_ID: body}),
        transforms=registry_for(transform),
    )
    with pytest.raises(MaterializationResourceExceeded, match="memory_mb"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body, row_count=1),)),
            )
        )
    assert called is False


def test_timeout_is_checked_during_input_and_batch_boundaries() -> None:
    selected = definition(timeout_seconds=1)
    body = TUSHARE_FIXTURE.read_bytes()
    ticks = iter((0.0, 0.0, 0.0, 0.0, 0.5, 1.1, 1.1))

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=StaticInputLoader(raw={RAW_OBJECT_ID: body}),
        transforms=registry_for(tushare_transform),
        monotonic=lambda: next(ticks),
    )
    with pytest.raises(MaterializationResourceExceeded, match="timeout_seconds"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            )
        )


def test_invalid_batches_lineage_and_schema_are_isolated() -> None:
    selected = definition()
    body = TUSHARE_FIXTURE.read_bytes()

    def invalid_output(context: MaterializationContext) -> MaterializationOutput:
        first = pa.RecordBatch.from_arrays([pa.array([1])], names=["value"])
        second = pa.RecordBatch.from_arrays([pa.array(["1"])], names=["value"])
        return MaterializationOutput(
            batches=(first, second),
            coverage=context.scope,
            lineage=context.lineage,
            metrics={},
        )

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=StaticInputLoader(raw={RAW_OBJECT_ID: body}),
        transforms=registry_for(invalid_output),
    )
    with pytest.raises(MaterializationTransformError, match="schema 必须完全一致"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            )
        )

    def missing_lineage(context: MaterializationContext) -> MaterializationOutput:
        return MaterializationOutput(
            batches=(pa.RecordBatch.from_arrays([pa.array([1])], names=["value"]),),
            coverage=context.scope,
            lineage=(),
            metrics={},
        )

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=StaticInputLoader(raw={RAW_OBJECT_ID: body}),
        transforms=registry_for(missing_lineage),
    )
    with pytest.raises(MaterializationTransformError, match="lineage"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
            )
        )


def test_determinism_probe_detects_changed_arrow_output() -> None:
    selected = definition()
    body = TUSHARE_FIXTURE.read_bytes()
    call_count = 0

    def changing_transform(context: MaterializationContext) -> MaterializationOutput:
        nonlocal call_count
        call_count += 1
        batch = pa.RecordBatch.from_arrays(
            [pa.array([call_count])],
            names=["value"],
        )
        return output_for(context, batch)

    runner = MaterializationRunner(
        definitions=StaticDefinitionResolver(selected),
        inputs=StaticInputLoader(raw={RAW_OBJECT_ID: body}),
        transforms=registry_for(changing_transform),
    )
    with pytest.raises(MaterializationDeterminismError, match="两次 transform 输出不一致"):
        runner.execute(
            request_for(
                selected,
                raw=RawInputBinding("daily_raw", (raw_ref(body),)),
                verify_determinism=True,
            )
        )


def test_runner_has_no_asset_switch_or_forbidden_execution_dependencies() -> None:
    source = RUNNER_MODULE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden_imports = (
        "sqlalchemy",
        "app.infrastructure.data.connectors",
        "app.application.data.commands.raw_ingestion",
        "app.infrastructure.data.repositories",
    )
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    imported.update(
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    )

    assert not any(
        module == forbidden or module.startswith(f"{forbidden}.")
        for module in imported
        for forbidden in forbidden_imports
    )
    assert "asset_key ==" not in source
    assert "release_head" not in source
    assert "Session(" not in source
    assert "SourceConnector" not in source
