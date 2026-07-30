"""DM-48 生产交易数据束与逐输入 Fitness 重验。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from app.application.data.fitness import (
    FitnessEvaluationRequest,
    FitnessEvaluator,
    ProductionDataGate,
)
from app.application.data_consumers.foundation import (
    ConsumerArtifact,
    ConsumerArtifactRepository,
    ConsumerDataError,
    ConsumerDataQueryPort,
    ConsumerDataRequest,
    FrozenConsumerDataset,
    evidence_map,
    load_required_inputs,
)
from app.domain.data import (
    DataScope,
    FitnessEvaluation,
    Purpose,
    ReleaseChannel,
    stable_hash,
)

_REQUIRED = (
    "trading_status",
    "daily_bars",
    "fx_rates",
    "corporate_actions",
    "market_rules",
)


class TradingDataConsumer:
    def __init__(
        self,
        *,
        query_port: ConsumerDataQueryPort,
        fitness_evaluator: FitnessEvaluator,
        production_gate: ProductionDataGate,
        artifacts: ConsumerArtifactRepository,
        id_factory: Callable[[], str],
        clock: Callable[[], datetime],
    ) -> None:
        self._query_port = query_port
        self._fitness_evaluator = fitness_evaluator
        self._production_gate = production_gate
        self._artifacts = artifacts
        self._id_factory = id_factory
        self._clock = clock

    def create_production_bundle(
        self,
        *,
        owner_id: str,
        decision_time: datetime,
        scope: DataScope,
        requests: Mapping[str, ConsumerDataRequest],
    ) -> ConsumerArtifact:
        loaded = load_required_inputs(
            requests=requests,
            required=_REQUIRED,
            port=self._query_port,
            purpose=Purpose.TRADING,
            decision_time=decision_time,
            channel=ReleaseChannel.PRODUCTION,
        )
        fitness: dict[str, Mapping[str, object]] = {}
        for name, dataset in loaded.items():
            actual_scope = dataset.request.scope
            if (
                actual_scope.time_range != scope.time_range
                or actual_scope.entity_ids != scope.entity_ids
            ):
                raise ConsumerDataError(f"交易输入 {name} 的查询范围不一致。")
            if dataset.request.decision_time != decision_time:
                raise ConsumerDataError(f"交易输入 {name} 的决策时钟不一致。")
            evaluation = self._fitness_evaluator.evaluate(
                FitnessEvaluationRequest(
                    asset_key=dataset.request.asset_key,
                    purpose=dataset.request.purpose,
                    required_scope=actual_scope,
                    decision_time=decision_time,
                    requested_semantics=dataset.request.semantics,
                    release_id=dataset.release.id,
                )
            )
            self._validate_fitness(dataset, evaluation)
            allowed = self._production_gate.require(evaluation)
            assert allowed.evaluation_hash is not None
            fitness[name] = {
                "evaluation_hash": allowed.evaluation_hash,
                "snapshot_id": allowed.snapshot_id,
                "release_id": allowed.release_id,
                "release_generation": allowed.release_generation,
                "manifest_hash": allowed.manifest_hash,
                "required_scope": allowed.required_scope,
                "decision_time": allowed.decision_time,
            }
        inputs = evidence_map(loaded)
        artifact = ConsumerArtifact(
            id=self._id_factory(),
            kind="production_trading_data_bundle",
            owner_id=owner_id,
            decision_time=decision_time,
            inputs=inputs,
            payload={
                "input_manifest_hash": stable_hash(inputs),
                "fitness_evidence": fitness,
                "fitness_hash": stable_hash(fitness),
                "release_policy": "production_only",
                "status_policy": "tradable_only",
            },
            created_at=self._clock().astimezone(UTC),
        )
        self._artifacts.append(artifact)
        return artifact

    @staticmethod
    def _validate_fitness(
        dataset: FrozenConsumerDataset,
        evaluation: FitnessEvaluation,
    ) -> None:
        if (
            evaluation.data_asset_id != dataset.snapshot.data_asset_id
            or evaluation.snapshot_id != dataset.snapshot.id
            or evaluation.release_id != dataset.release.id
            or evaluation.release_channel is not ReleaseChannel.PRODUCTION
            or evaluation.release_generation != dataset.release.generation
            or evaluation.manifest_hash != dataset.snapshot.manifest_hash
            or evaluation.required_scope != dataset.request.scope
            or evaluation.decision_time != dataset.request.decision_time
            or evaluation.requested_semantics != dataset.request.semantics
        ):
            raise ConsumerDataError(
                f"交易输入 {dataset.request.input_name} 的 FitnessEvaluation 与实际消费证据不一致。"
            )
