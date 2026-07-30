"""DM-47A 风险消费者的冻结输入与 RiskSnapshot 证据。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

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
from app.domain.data import Purpose, ReleaseChannel, stable_hash

_REQUIRED = (
    "daily_bars",
    "adjustment_factors",
    "corporate_actions",
    "fx_rates",
    "derived_features",
)


class RiskDataConsumer:
    def __init__(
        self,
        *,
        query_port: ConsumerDataQueryPort,
        artifacts: ConsumerArtifactRepository,
        id_factory: Callable[[], str],
        clock: Callable[[], datetime],
    ) -> None:
        self._query_port = query_port
        self._artifacts = artifacts
        self._id_factory = id_factory
        self._clock = clock

    def create_snapshot(
        self,
        *,
        owner_id: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        portfolio_hash: object,
    ) -> ConsumerArtifact:
        loaded = load_required_inputs(
            requests=requests,
            required=_REQUIRED,
            port=self._query_port,
            purpose=Purpose.RISK,
            decision_time=decision_time,
            channel=ReleaseChannel.PRODUCTION,
        )
        self._same_scope_and_clock(loaded)
        inputs = evidence_map(loaded)
        artifact = ConsumerArtifact(
            id=self._id_factory(),
            kind="risk_snapshot",
            owner_id=owner_id,
            decision_time=decision_time,
            inputs=inputs,
            payload={
                "portfolio_hash": portfolio_hash,
                "input_manifest_hash": stable_hash(inputs),
                "price_mode": "raw_plus_corporate_action_ledger",
                "fx_direction": "base_to_quote",
                "factor_input": "frozen_derived_features",
            },
            created_at=self._clock().astimezone(UTC),
        )
        self._artifacts.append(artifact)
        return artifact

    @staticmethod
    def _same_scope_and_clock(
        loaded: Mapping[str, FrozenConsumerDataset],
    ) -> None:
        datasets = tuple(loaded.values())
        business_scopes = {
            (
                item.receipt.scope.time_range,
                item.receipt.scope.entity_ids,
            )
            for item in datasets
        }
        clocks = {item.receipt.decision_time for item in datasets}
        if len(business_scopes) != 1 or len(clocks) != 1:
            raise ConsumerDataError("RiskSnapshot 输入范围或决策时钟不一致。")
