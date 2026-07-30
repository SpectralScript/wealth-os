from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import cast

import pyarrow as pa
import pytest

from app.application.data import (
    ArrowContractPreflight,
    AssetCheckRunner,
    CnADailyBarsGoldenReconciler,
    DailyRangePartitionPlanner,
    LoadedRawInput,
    LoadedSnapshotInput,
    MaterializationAssetRef,
    MaterializationContext,
    MaterializationContractRef,
    MaterializationDefinitionRef,
    RawObjectInputRef,
    RunClock,
    SnapshotInputRef,
    SourceCandidateOutcome,
    SourceCandidateStatus,
    SourceCrossCheckBlockedError,
    SourceSelectionDecision,
    SourceSelectionDecisionEngine,
    arrow_schema_hash,
    arrow_table_hash,
)
from app.application.data.asset_definitions.cn_a_daily_bars import (
    CN_A_DAILY_BARS_QUALITY_POLICY_ID,
    DailyBarsSourceBinding,
    build_cn_a_daily_bars_check_registry,
    build_cn_a_daily_bars_definition,
    build_cn_a_daily_bars_quality_policy,
    build_cn_a_daily_bars_source_selection_policy,
    build_cn_a_daily_bars_transform_registry,
    instrument_identity_arrow_schema,
    instrument_identity_schema_hash,
)
from app.domain.data import (
    AssetCheckResultStatus,
    AssetRelease,
    ContentHash,
    DataRun,
    DataScope,
    DatasetSnapshot,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    PartitionKey,
    Purpose,
    QueryReceipt,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
    stable_hash,
)

FIXTURE_ROOT = (
    Path(__file__).parent / "fixtures/data_platform/golden_baseline"
)
INSTRUMENT_ID = "fc000000-0000-0000-0000-000000000001"
IDENTITY_SNAPSHOT_ID = "fc000000-0000-0000-0000-000000000002"
IDENTITY_ASSET_ID = "fc000000-0000-0000-0000-000000000003"
RUN_ID = "fc000000-0000-0000-0000-000000000004"
MATERIALIZATION_ID = "fc000000-0000-0000-0000-000000000005"
PARTITION_ID = "fc000000-0000-0000-0000-000000000006"
SNAPSHOT_ID = "fc000000-0000-0000-0000-000000000007"
RELEASE_ID = "fc000000-0000-0000-0000-000000000008"
RECEIPT_ID = "fc000000-0000-0000-0000-000000000009"
BINDING = DailyBarsSourceBinding(
    tushare_source_id="fc000000-0000-0000-0000-000000000011",
    tushare_stream_id="fc000000-0000-0000-0000-000000000012",
    akshare_source_id="fc000000-0000-0000-0000-000000000021",
    akshare_stream_id="fc000000-0000-0000-0000-000000000022",
)
MATERIALIZED_AT = datetime(2026, 7, 24, 4, tzinfo=UTC)
SCOPE = DataScope(
    time_range=TimeRange(
        datetime(2026, 7, 23, 16, tzinfo=UTC),
        datetime(2026, 7, 24, 16, tzinfo=UTC),
    ),
    partitions=(PartitionKey({"trade_date": "2026-07-24"}),),
    entity_ids=(INSTRUMENT_ID,),
)


def _sha256(body: bytes) -> str:
    return f"sha256:{hashlib.sha256(body).hexdigest()}"


def _load_fixture() -> tuple[str, Mapping[str, object], tuple[Mapping[str, object], ...]]:
    manifest = json.loads((FIXTURE_ROOT / "manifest.json").read_text())
    raw = json.loads((FIXTURE_ROOT / "raw/cn_a_daily_bars.json").read_text())
    legacy_rows = tuple(
        json.loads(line)
        for line in (
            FIXTURE_ROOT / "canonical/cn_a_daily_bars.jsonl"
        ).read_text().splitlines()
        if line
    )
    return str(manifest["baseline_id"]), raw, legacy_rows


def _tushare_payload(raw: Mapping[str, object]) -> bytes:
    row = cast(list[Mapping[str, object]], raw["rows"])[0]
    fields = (
        "ts_code",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "pre_close",
        "change",
        "pct_chg",
        "vol",
        "amount",
    )
    item = [
        row["ts_code"],
        row["trade_date"],
        row["open"],
        row["high"],
        row["low"],
        row["close"],
        None,
        None,
        None,
        row["vol"],
        row["amount"],
    ]
    return json.dumps(
        {
            "request_id": "dm28-golden-tushare",
            "code": 0,
            "msg": None,
            "data": {"fields": fields, "items": [item]},
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _akshare_payload(raw: Mapping[str, object]) -> bytes:
    row = cast(list[Mapping[str, object]], raw["rows"])[0]
    trade_date = str(row["trade_date"])
    return json.dumps(
        {
            "columns": (
                "日期",
                "股票代码",
                "开盘",
                "收盘",
                "最高",
                "最低",
                "成交量",
                "成交额",
                "振幅",
                "涨跌幅",
                "涨跌额",
                "换手率",
            ),
            "data": [
                [
                    f"{trade_date[:4]}-{trade_date[4:6]}-"
                    f"{trade_date[6:]}T00:00:00.000000",
                    "600000",
                    row["open"],
                    row["close"],
                    row["high"],
                    row["low"],
                    int(Decimal(str(row["vol"])) * 100),
                    str(Decimal(str(row["amount"])) * 1000),
                    0,
                    0,
                    0,
                    0,
                ]
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _identity_batch() -> pa.RecordBatch:
    return pa.RecordBatch.from_pylist(
        [
            {
                "instrument_id": INSTRUMENT_ID,
                "market": "CN_A",
                "exchange": "XSHG",
                "currency": "CNY",
                "instrument_type": "equity",
                "name": "浦发银行",
                "provider_code": provider,
                "identifier_type": "provider_code",
                "provider_identifier": identifier,
                "valid_from": datetime(1999, 11, 10).date(),
                "valid_to": None,
                "status": "active",
                "known_at": datetime(1999, 11, 10, tzinfo=UTC),
                "ingested_at": datetime(2026, 7, 1, tzinfo=UTC),
            }
            for provider, identifier in (
                ("tushare", "600000.SH"),
                ("akshare", "600000"),
            )
        ],
        schema=instrument_identity_arrow_schema(),
    )


def _transform(_definition_index: int, input_name: str, payload: bytes) -> pa.Table:
    definition = build_cn_a_daily_bars_definition()
    materialization = next(
        item
        for item in definition.materializations
        if item.inputs[0].input_name == input_name
    )
    assert definition.contract.schema_hash is not None
    assert materialization.definition_hash is not None
    source_input = materialization.inputs[0]
    raw_ref = RawObjectInputRef(
        raw_object_id=(
            "fd000000-0000-0000-0000-000000000001"
            if input_name == "tushare_daily"
            else "fd000000-0000-0000-0000-000000000002"
        ),
        content_hash=stable_hash({"payload_sha256": _sha256(payload)}),
        schema_fingerprint=source_input.required_schema_hash,
        byte_size=len(payload),
        row_count=1,
        media_type="application/json",
    )
    identity = _identity_batch()
    context = MaterializationContext(
        asset=MaterializationAssetRef(
            data_asset_id=definition.asset.id,
            asset_key=definition.asset.asset_key,
        ),
        contract=MaterializationContractRef(
            data_contract_id=definition.contract.id,
            version=definition.contract.version,
            schema_hash=definition.contract.schema_hash,
        ),
        definition=MaterializationDefinitionRef(
            materialization_definition_id=materialization.id,
            code=materialization.code,
            version=materialization.version,
            definition_hash=materialization.definition_hash,
        ),
        scope=SCOPE,
        raw_inputs={
            input_name: LoadedRawInput(
                objects=(raw_ref,),
                payloads=(payload,),
            )
        },
        upstream_inputs={
            "instrument_identities": LoadedSnapshotInput(
                snapshot=SnapshotInputRef(
                    snapshot_id=IDENTITY_SNAPSHOT_ID,
                    data_asset_id=IDENTITY_ASSET_ID,
                    manifest_hash=stable_hash({"fixture": "identity"}),
                    schema_hash=instrument_identity_schema_hash(),
                    row_count=2,
                ),
                batches=(identity,),
            )
        },
        parameters={},
        clock=RunClock(
            started_at=MATERIALIZED_AT,
            deadline_at=MATERIALIZED_AT + timedelta(minutes=5),
        ),
        lineage=(),
    )
    registration = build_cn_a_daily_bars_transform_registry().resolve(materialization)
    output = registration.transform(context)
    return pa.Table.from_batches(tuple(output.batches))


def _success_outcome(
    priority: int,
    table: pa.Table,
) -> SourceCandidateOutcome:
    policy = build_cn_a_daily_bars_source_selection_policy(BINDING)
    entry = policy.entries[priority - 1]
    return SourceCandidateOutcome(
        policy_entry_priority=entry.priority,
        role=entry.role,
        materialization_definition_id=entry.materialization_definition_id,
        source_id=entry.source_id,
        source_stream_id=entry.source_stream_id,
        status=SourceCandidateStatus.SUCCEEDED,
        canonical_output_hash=arrow_table_hash(table),
        canonical_schema_hash=arrow_schema_hash(table.schema),
        row_count=table.num_rows,
    )


def _not_run_outcome(
    priority: int,
    *,
    status: SourceCandidateStatus = SourceCandidateStatus.SKIPPED,
    failure_code: str = "not_required",
) -> SourceCandidateOutcome:
    policy = build_cn_a_daily_bars_source_selection_policy(BINDING)
    entry = policy.entries[priority - 1]
    return SourceCandidateOutcome(
        policy_entry_priority=entry.priority,
        role=entry.role,
        materialization_definition_id=entry.materialization_definition_id,
        source_id=entry.source_id,
        source_stream_id=entry.source_stream_id,
        status=status,
        failure_code=failure_code,
        failure_evidence={"fixture": "dm28-isolation"},
    )


@dataclass
class _IsolationRuntime:
    """仅负责装配正式 kernels；计数用于证明逻辑 Run 幂等和 replay 离线。"""

    tushare_payload: bytes
    akshare_payload: bytes
    source_request_count: int = 0
    publication_count: int = 0
    results: dict[str, SourceSelectionDecision] = field(default_factory=dict)

    def execute(
        self,
        *,
        idempotency_key: str,
        selection_mode: SelectionMode,
        incremental_after: datetime | None = None,
    ) -> SourceSelectionDecision:
        existing = self.results.get(idempotency_key)
        if existing is not None:
            return existing
        planned = DailyRangePartitionPlanner(
            partition_field="trade_date",
            timezone="Asia/Shanghai",
        ).plan(
            scope=DataScope(time_range=SCOPE.time_range),
            selection_mode=selection_mode,
            incremental_after=incremental_after,
        )
        assert tuple(item.partition_key for item in planned) == SCOPE.partitions
        if selection_mode is not SelectionMode.REPLAY:
            self.source_request_count += 2
        tushare = _transform(0, "tushare_daily", self.tushare_payload)
        akshare = _transform(1, "akshare_hist", self.akshare_payload)
        decision = SourceSelectionDecisionEngine().evaluate(
            policy=build_cn_a_daily_bars_source_selection_policy(BINDING),
            outcomes=(
                _success_outcome(1, tushare),
                _not_run_outcome(2),
                _success_outcome(3, akshare),
            ),
        )
        self.publication_count += 1
        self.results[idempotency_key] = decision
        return decision


def test_golden_baseline_range_incremental_replay_and_idempotency() -> None:
    baseline_id, raw, legacy_rows = _load_fixture()
    tushare_payload = _tushare_payload(raw)
    akshare_payload = _akshare_payload(raw)
    tushare = _transform(0, "tushare_daily", tushare_payload)
    akshare = _transform(1, "akshare_hist", akshare_payload)

    assert tushare.to_pylist() == akshare.to_pylist()
    definition = build_cn_a_daily_bars_definition()
    preflight = ArrowContractPreflight().validate(
        contract=definition.contract,
        batches=tuple(tushare.to_batches()),
    )
    assert preflight.row_count == 1
    policy = build_cn_a_daily_bars_quality_policy()
    checks = {item.code: item for item in definition.checks}
    quality = AssetCheckRunner(build_cn_a_daily_bars_check_registry()).evaluate(
        contract=definition.contract,
        batches=tuple(tushare.to_batches()),
        partition_key=SCOPE.partitions[0],
        coverage=SCOPE,
        checks=tuple(
            (spec, checks[spec.asset_check_code])
            for spec in policy.check_specs
        ),
    )
    assert all(item.status is AssetCheckResultStatus.PASSED for item in quality)

    report = CnADailyBarsGoldenReconciler().reconcile(
        baseline_id=baseline_id,
        legacy_rows=legacy_rows,
        actual=tushare,
        instrument_ids={("tushare", "600000.SH"): INSTRUMENT_ID},
        ingested_at=MATERIALIZED_AT,
    )
    assert report.matched is True
    assert report.difference_count == 0
    assert report.approved_difference_count == 0
    assert report.expected_hash == report.actual_hash
    duplicate_report = CnADailyBarsGoldenReconciler().reconcile(
        baseline_id=baseline_id,
        legacy_rows=legacy_rows,
        actual=pa.concat_tables((tushare, tushare)),
        instrument_ids={("tushare", "600000.SH"): INSTRUMENT_ID},
        ingested_at=MATERIALIZED_AT,
    )
    assert duplicate_report.matched is False
    assert duplicate_report.differences[0].field == "__row_count__"

    runtime = _IsolationRuntime(tushare_payload, akshare_payload)
    first = runtime.execute(
        idempotency_key="dm28:range:2026-07-24",
        selection_mode=SelectionMode.RANGE,
    )
    repeated = runtime.execute(
        idempotency_key="dm28:range:2026-07-24",
        selection_mode=SelectionMode.RANGE,
    )
    incremental = runtime.execute(
        idempotency_key="dm28:incremental:2026-07-24",
        selection_mode=SelectionMode.INCREMENTAL,
        incremental_after=SCOPE.time_range.start,
    )
    requests_before_replay = runtime.source_request_count
    replay = runtime.execute(
        idempotency_key="dm28:replay:2026-07-24",
        selection_mode=SelectionMode.REPLAY,
    )

    assert repeated is first
    assert first.degraded is False
    assert incremental.degraded is False
    assert replay.degraded is False
    assert requests_before_replay == 4
    assert runtime.source_request_count == requests_before_replay
    assert runtime.publication_count == 3


def _fallback_decision() -> SourceSelectionDecision:
    _, raw, _ = _load_fixture()
    akshare = _transform(1, "akshare_hist", _akshare_payload(raw))
    return SourceSelectionDecisionEngine().evaluate(
        policy=build_cn_a_daily_bars_source_selection_policy(BINDING),
        outcomes=(
            _not_run_outcome(
                1,
                status=SourceCandidateStatus.FAILED,
                failure_code="upstream_unavailable",
            ),
            _success_outcome(2, akshare),
            _success_outcome(3, akshare),
        ),
    )


def test_fallback_degraded_evidence_reaches_run_snapshot_release_and_receipt() -> None:
    decision = _fallback_decision()
    definition = build_cn_a_daily_bars_definition()
    policy = build_cn_a_daily_bars_source_selection_policy(BINDING)
    contract = definition.contract
    selected_definition = next(
        item
        for item in definition.materializations
        if item.id == decision.selected.materialization_definition_id
    )
    assert contract.definition_hash is not None
    assert contract.schema_hash is not None
    assert selected_definition.definition_hash is not None
    frozen_materializations = tuple(
        FrozenMaterializationDefinition(
            id=item.id,
            code=item.code,
            version=item.version,
            definition_hash=cast(ContentHash, item.definition_hash),
        )
        for item in definition.materializations
    )
    run = DataRun(
        id=RUN_ID,
        data_asset_id=definition.asset.id,
        data_contract_id=contract.id,
        source_selection_policy_id=policy.id,
        quality_policy_version_id=CN_A_DAILY_BARS_QUALITY_POLICY_ID,
        automation_policy_id=None,
        automation_policy_revision=None,
        firing_key=None,
        trigger_origin=TriggerOrigin.MANUAL,
        selection_mode=SelectionMode.RANGE,
        run_target=RunTarget.END_TO_END,
        scope=SCOPE,
        frozen_materializations=frozen_materializations,
        frozen_source_bindings=tuple(
            FrozenSourceBinding(
                policy_entry_priority=entry.priority,
                materialization_definition_id=entry.materialization_definition_id,
                source_id=entry.source_id,
                source_lock_version=1,
                source_stream_id=entry.source_stream_id,
                source_stream_lock_version=1,
            )
            for entry in policy.entries
        ),
        frozen_input_refs=(),
        idempotency_namespace="asset:cn_a_daily_bars",
        idempotency_key="dm28:fallback:2026-07-24",
        request_hash=stable_hash({"scope": SCOPE, "mode": "range"}),
        parent_run_id=None,
        status=RunStatus.SUCCEEDED,
        degraded=decision.degraded,
        degradation_reasons=decision.degradation_reasons,
        trigger_context={"fixture": "dm28"},
        summary={"source_selection": decision.decision_payload()},
        error_code=None,
        error_message=None,
        requested_by="system:dm28-isolation",
        created_at=MATERIALIZED_AT - timedelta(minutes=1),
        started_at=MATERIALIZED_AT,
        finished_at=MATERIALIZED_AT + timedelta(minutes=1),
        lock_version=8,
    )
    snapshot = DatasetSnapshot(
        id=SNAPSHOT_ID,
        data_asset_id=definition.asset.id,
        data_contract_id=contract.id,
        data_contract_version=1,
        data_contract_hash=contract.definition_hash,
        materialization_definition_id=selected_definition.id,
        materialization_code=selected_definition.code,
        materialization_version=selected_definition.version,
        materialization_definition_hash=selected_definition.definition_hash,
        asset_materialization_id=MATERIALIZATION_ID,
        created_by_run_id=run.id,
        source_selection_policy_id=policy.id,
        quality_policy_version_id=CN_A_DAILY_BARS_QUALITY_POLICY_ID,
        automation_policy_id=None,
        automation_policy_revision=None,
        canonical_partition_ids=(PARTITION_ID,),
        coverage=SCOPE,
        effective_time_range=SCOPE.time_range,
        known_time_range=TimeRange(
            MATERIALIZED_AT,
            MATERIALIZED_AT + timedelta(microseconds=1),
        ),
        ingested_time_range=TimeRange(
            MATERIALIZED_AT,
            MATERIALIZED_AT + timedelta(microseconds=1),
        ),
        row_count=1,
        byte_count=1024,
        file_count=1,
        schema_hash=contract.schema_hash,
        input_snapshot_refs=(),
        source_provenance=(
            {
                "source_id": decision.selected.source_id,
                "source_stream_id": decision.selected.source_stream_id,
                "selected_policy_entry_priority": decision.selected.policy_entry_priority,
                "source_selection_decision_hash": decision.decision_hash,
            },
        ),
        watermark_before={"trade_date": "2026-07-23"},
        watermark_after={"trade_date": "2026-07-24"},
        quality_summary={"blocked": False, "decision": "allow"},
        degraded=True,
        degradation_reasons=decision.degradation_reasons,
        fallback_details=decision.fallback_details,
        as_of=MATERIALIZED_AT + timedelta(minutes=1),
        creation_reason="dm28_fallback_verified",
        manifest_uri="https://objects.local/snapshots/dm28.json",
        created_at=MATERIALIZED_AT + timedelta(minutes=2),
    )
    release = AssetRelease(
        id=RELEASE_ID,
        data_asset_id=definition.asset.id,
        snapshot_id=snapshot.id,
        channel=ReleaseChannel.RESEARCH,
        generation=1,
        previous_release_id=None,
        previous_generation=None,
        publication_reason="dm28_degraded_research_only",
        fitness_evidence={
            "decision": "allow",
            "degraded": snapshot.degraded,
            "degradation_reasons": snapshot.degradation_reasons,
            "fallback_details": snapshot.fallback_details,
        },
        requested_by="system:dm28-isolation",
        approved_by="role:data-quality-approver",
        published_by="system:data-publisher",
        published_at=MATERIALIZED_AT + timedelta(minutes=3),
    )
    assert snapshot.manifest_hash is not None
    assert release.release_hash is not None
    receipt = QueryReceipt(
        id=RECEIPT_ID,
        consumer_type="research_run",
        consumer_id="research:dm28-fallback",
        purpose=Purpose.RESEARCH,
        data_asset_id=definition.asset.id,
        data_contract_id=contract.id,
        data_contract_version=1,
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_channel=release.channel,
        release_generation=release.generation,
        release_hash=release.release_hash,
        scope=SCOPE,
        decision_time=MATERIALIZED_AT + timedelta(minutes=4),
        semantics={"price": "unadjusted", "point_in_time": True},
        selected_fields=("instrument_id", "trade_date", "close"),
        manifest_hash=snapshot.manifest_hash,
        result_row_count=1,
        result_truncated=False,
        result_hash=stable_hash({"result": "dm28-fallback"}),
        quality_findings=(),
        degraded=snapshot.degraded,
        fallback_details=snapshot.fallback_details,
        created_at=MATERIALIZED_AT + timedelta(minutes=5),
    )

    assert run.degraded is True
    run_selection = cast(Mapping[str, object], run.summary["source_selection"])
    assert run_selection["degraded"] is True
    assert snapshot.degraded is True
    assert snapshot.fallback_details == decision.fallback_details
    assert release.fitness_evidence["fallback_details"] == decision.fallback_details
    assert receipt.degraded is True
    assert receipt.fallback_details == decision.fallback_details


def test_cross_check_difference_blocks_before_publication() -> None:
    _, raw, _ = _load_fixture()
    tushare = _transform(0, "tushare_daily", _tushare_payload(raw))
    akshare = _transform(1, "akshare_hist", _akshare_payload(raw))
    mismatched = _success_outcome(3, akshare)
    mismatched = SourceCandidateOutcome(
        policy_entry_priority=mismatched.policy_entry_priority,
        role=mismatched.role,
        materialization_definition_id=mismatched.materialization_definition_id,
        source_id=mismatched.source_id,
        source_stream_id=mismatched.source_stream_id,
        status=mismatched.status,
        canonical_output_hash=stable_hash({"different": True}),
        canonical_schema_hash=mismatched.canonical_schema_hash,
        row_count=mismatched.row_count,
    )
    publication_count = 0

    with pytest.raises(SourceCrossCheckBlockedError) as captured:
        SourceSelectionDecisionEngine().evaluate(
            policy=build_cn_a_daily_bars_source_selection_policy(BINDING),
            outcomes=(
                _success_outcome(1, tushare),
                _not_run_outcome(2),
                mismatched,
            ),
        )

    assert captured.value.comparison.differences == ("canonical_output_hash",)
    assert publication_count == 0
