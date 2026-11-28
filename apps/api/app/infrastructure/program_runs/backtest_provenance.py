"""从已授权的固定回测制品、策略申请和数据快照读取追溯信息。"""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionRecord
from app.application.quant_gateway import QuantGatewayError
from app.domain.backtest_provenance import (
    BacktestProvenanceRead,
    FrozenCodeRead,
    FrozenDatasetRead,
    FrozenExecutionRead,
    FrozenMarketRead,
    FrozenStrategyRead,
)
from app.domain.fixed_backtest import FixedBacktestInput
from app.domain.strategy_runs import StrategyRunInput
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.input_configuration import InputConfiguration


def _code(record: ExecutionRecord) -> FrozenCodeRead:
    environment = json.loads(record.environment_json)
    return FrozenCodeRead(
        environment_hash=record.run.environment_hash,
        execution_environment_id=environment["execution_environment_id"],
        source_commit=environment.get("source_commit"),
        source_tree_sha256=environment.get("source_tree_sha256"),
        adapter_hash=environment.get("adapter_hash"),
        wealth_quant_version=environment.get("wealth_quant_version"),
    )


def _datasets(
    db: Session, strategy: StrategyRunInput, *, owner: str
) -> tuple[FrozenDatasetRead, ...]:
    datasets = strategy.snapshot.datasets
    if not datasets:
        return ()
    configurations = {
        row.id: row
        for row in db.scalars(
            select(InputConfiguration).where(
                InputConfiguration.owner_subject == f"user:{owner}",
                InputConfiguration.id.in_(
                    [str(item.configuration_id) for item in datasets.values()]
                ),
            )
        )
    }
    gateway = get_quant_gateway()
    metadata: dict[tuple[str, str, bool], Any] = {}
    result = []
    for slot, item in sorted(datasets.items()):
        config = configurations.get(str(item.configuration_id))
        components = None
        if config is not None and config.configuration_hash == item.configuration_hash:
            expanded = (
                json.loads(config.snapshot_json)["selection"].get("observation_profile") is not None
            )
            key = (item.dataset_id, item.workspace_key, expanded)
            if key not in metadata:
                try:
                    metadata[key] = gateway.read_dataset(
                        item.dataset_id,
                        workspace_key=item.workspace_key,
                        include_rows=False,
                        expanded=expanded,
                    )
                except QuantGatewayError:
                    metadata[key] = {}
            details = metadata[key]
            if details.get("snapshot_id") == item.snapshot_id:
                components = details.get("research_components")
        result.append(
            FrozenDatasetRead.model_validate(
                {
                    **item.model_dump(exclude={"workspace_key"}),
                    "slot": slot,
                    "components": components,
                }
            )
        )
    return tuple(result)


def read_backtest_provenance(
    db: Session, record: ExecutionRecord, value: dict[str, Any]
) -> BacktestProvenanceRead:
    inputs = FixedBacktestInput.from_json(record.input_json)
    source = SqlExecutionRepository(db).owned(record.run.owner_ref, str(inputs.source_run_id))
    if source is None or record.result_reference is None:
        raise ValueError("原策略运行或回测结果引用缺失。")
    strategy = StrategyRunInput.from_json(source.input_json)
    snapshot = strategy.snapshot
    spec = value["spec"]
    params = spec["parameters"]
    market_reference = spec["data_reference"]
    policy = value["execution_policy"]
    scenario = policy["scenario"]
    rule_policy = policy["rule_policy"]
    rule_book = rule_policy["rule_book"]
    assumptions = rule_policy["assumptions"]
    archive = inputs.market
    return BacktestProvenanceRead(
        run_id=UUID(record.run.run_id),
        source_run_id=inputs.source_run_id,
        technical_run_id=inputs.technical_run_id,
        signal_id=inputs.setup.signal_id,
        source_record_hash=params["strategy_record_hash"],
        source_artifact_hash=params["source_artifact_hash"],
        request_hash=inputs.request_hash,
        result_hash=value["result_hash"],
        artifact_hash=str(record.result_reference["artifact_hash"]),
        ledger_report_hash=value["ledger_report"]["report_hash"],
        strategy=FrozenStrategyRead(
            id=strategy.plan.strategy_version_id,
            revision=strategy.plan.strategy_revision,
            name=inputs.strategy_name,
            version=inputs.strategy_version,
            artifact_id=snapshot.artifact_id,
            implementation_hash=snapshot.receipt.reference.implementation_hash,
            snapshot_hash=strategy.snapshot_hash,
            logical_time=snapshot.logical_time,
            random_seed=snapshot.policy.random_seed,
            parameters=snapshot.parameters,
            code=_code(source),
        ),
        datasets=_datasets(db, strategy, owner=record.run.owner_ref),
        market=FrozenMarketRead(
            policy=inputs.market_policy,
            asset_id=inputs.setup.asset_id,
            first_session=spec["start_date"],
            last_session=spec["end_date"],
            dataset_id=market_reference["dataset_id"],
            price_version=market_reference["version_id"],
            market_snapshot_hash=params["market_snapshot_hash"],
            archive=archive.source if archive is not None else None,
            session_rule_hash=archive.session_rule_hash if archive is not None else None,
        ),
        execution=FrozenExecutionRead(
            schema_version=policy["schema_version"],
            policy_hash=policy["policy_hash"],
            scenario_hash=scenario["scenario_hash"],
            rule_book_hash=rule_book["rule_book_hash"],
            rules_known_at=rule_policy["known_at"],
            assumptions_hash=assumptions["assumptions_hash"],
            maximum_volume_participation=assumptions["maximum_volume_participation"],
            slippage_bps=assumptions["slippage_bps"],
            impact_coefficient_bps=assumptions["impact_coefficient_bps"],
            maximum_impact_bps=assumptions["maximum_impact_bps"],
            fees=rule_book["fees"],
            additional_delay_sessions=scenario["additional_delay_sessions"],
            random_seed=spec["seed"],
        ),
        code=_code(record),
    )
