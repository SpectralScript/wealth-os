"""固定回测从策略申请到原生结果的追溯契约。"""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel

from app.domain.fixed_backtest import Digest, RealMarketSource
from app.domain.strategy_applications import DatasetInputVersion
from app.domain.strategy_versions import ParameterValue


class FrozenCodeRead(BaseModel):
    environment_hash: str
    execution_environment_id: str
    source_commit: str | None
    source_tree_sha256: str | None
    adapter_hash: str | None
    wealth_quant_version: str | None


class FrozenStrategyRead(BaseModel):
    id: UUID
    revision: int
    name: str
    version: str
    artifact_id: Digest
    implementation_hash: Digest
    snapshot_hash: Digest
    logical_time: AwareDatetime
    random_seed: int
    parameters: dict[str, ParameterValue]
    code: FrozenCodeRead


class FrozenDatasetComponentRead(BaseModel):
    kind: Literal["features", "labels", "universes"]
    name: str
    version_ids: tuple[Digest, ...]
    definition_hash: Digest | None
    content_hash: Digest


class FrozenDatasetRead(BaseModel):
    slot: str
    name: str
    dataset_id: Digest
    snapshot_id: Digest
    configuration_id: UUID
    configuration_hash: Digest
    as_of: AwareDatetime
    start: date
    end: date
    source_versions: list[Digest]
    input_versions: list[DatasetInputVersion]
    components: tuple[FrozenDatasetComponentRead, ...] | None


class FrozenMarketRead(BaseModel):
    policy: Literal["synthetic_sse_main_v1", "archived_sse_main_v1"]
    asset_id: str
    first_session: date
    last_session: date
    dataset_id: Digest
    price_version: Digest
    market_snapshot_hash: Digest
    archive: RealMarketSource | None
    session_rule_hash: Digest | None


class FrozenFeeRead(BaseModel):
    fee_code: str
    category: str
    fee_hash: Digest
    rate_bps: str | None
    minimum_amount: str | None


class FrozenExecutionRead(BaseModel):
    schema_version: str
    policy_hash: Digest
    scenario_hash: Digest
    rule_book_hash: Digest
    rules_known_at: AwareDatetime
    assumptions_hash: Digest
    maximum_volume_participation: str
    slippage_bps: str
    impact_coefficient_bps: str
    maximum_impact_bps: str
    fees: tuple[FrozenFeeRead, ...]
    additional_delay_sessions: int
    random_seed: int


class BacktestProvenanceRead(BaseModel):
    run_id: UUID
    source_run_id: UUID
    technical_run_id: Digest
    signal_id: Digest
    source_record_hash: Digest
    source_artifact_hash: Digest
    request_hash: Digest
    result_hash: Digest
    artifact_hash: Digest
    ledger_report_hash: Digest
    strategy: FrozenStrategyRead
    datasets: tuple[FrozenDatasetRead, ...]
    market: FrozenMarketRead
    execution: FrozenExecutionRead
    code: FrozenCodeRead
    validation_split: Literal["not_applicable"] = "not_applicable"
