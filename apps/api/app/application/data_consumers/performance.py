"""DM-47B 日度绩效与归因的不可变历史输入。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from app.application.data_consumers.foundation import (
    ConsumerArtifact,
    ConsumerArtifactRepository,
    ConsumerDataQueryPort,
    ConsumerDataRequest,
    evidence_map,
    load_required_inputs,
)
from app.domain.data import Purpose, ReleaseChannel, stable_hash

_REQUIRED = ("daily_bars", "fx_rates", "corporate_actions", "benchmark")


class PerformanceDataConsumer:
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

    def create_daily_attribution(
        self,
        *,
        owner_id: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        ledger_snapshot_hash: object,
    ) -> ConsumerArtifact:
        loaded = load_required_inputs(
            requests=requests,
            required=_REQUIRED,
            port=self._query_port,
            purpose=Purpose.PERFORMANCE,
            decision_time=decision_time,
            channel=ReleaseChannel.PRODUCTION,
        )
        inputs = evidence_map(loaded)
        artifact = ConsumerArtifact(
            id=self._id_factory(),
            kind="performance_attribution",
            owner_id=owner_id,
            decision_time=decision_time,
            inputs=inputs,
            payload={
                "ledger_snapshot_hash": ledger_snapshot_hash,
                "input_manifest_hash": stable_hash(inputs),
                "valuation_mode": "raw_close_plus_corporate_action_ledger",
                "historical_rebuild_selector": "fixed_snapshot_and_release",
            },
            created_at=self._clock().astimezone(UTC),
        )
        self._artifacts.append(artifact)
        return artifact
