"""DM-46A 正式研究、参数扫描与 Qlib 的冻结数据消费者。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

import pyarrow.compute as pc

from app.application.data_consumers.foundation import (
    ConsumerArtifact,
    ConsumerArtifactRepository,
    ConsumerDataError,
    ConsumerDataQueryPort,
    ConsumerDataRequest,
    evidence_map,
    load_required_inputs,
)
from app.domain.data import ContentHash, Purpose, ReleaseChannel, stable_hash

_REQUIRED = ("features", "labels")


class ResearchDataConsumer:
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

    def create_research_run(
        self,
        *,
        owner_id: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        code_hash: ContentHash,
        parameters: Mapping[str, object],
    ) -> ConsumerArtifact:
        return self._create(
            kind="research_run_data_manifest",
            owner_id=owner_id,
            decision_time=decision_time,
            requests=requests,
            code_hash=code_hash,
            parameters=parameters,
            extra={"engine": "python_research"},
        )

    def create_parameter_scan(
        self,
        *,
        owner_id: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        code_hash: ContentHash,
        parameter_grid: Mapping[str, object],
    ) -> ConsumerArtifact:
        return self._create(
            kind="parameter_scan_data_manifest",
            owner_id=owner_id,
            decision_time=decision_time,
            requests=requests,
            code_hash=code_hash,
            parameters=parameter_grid,
            extra={"engine": "parameter_scan"},
        )

    def create_qlib_workflow(
        self,
        *,
        owner_id: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        code_hash: ContentHash,
        qlib_config: Mapping[str, object],
    ) -> ConsumerArtifact:
        return self._create(
            kind="qlib_data_manifest",
            owner_id=owner_id,
            decision_time=decision_time,
            requests=requests,
            code_hash=code_hash,
            parameters=qlib_config,
            extra={
                "engine": "qlib",
                "dataset_mode": "frozen_arrow_snapshot",
            },
        )

    def _create(
        self,
        *,
        kind: str,
        owner_id: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        code_hash: ContentHash,
        parameters: Mapping[str, object],
        extra: Mapping[str, object],
    ) -> ConsumerArtifact:
        loaded = load_required_inputs(
            requests=requests,
            required=_REQUIRED,
            port=self._query_port,
            purpose=Purpose.RESEARCH,
            decision_time=decision_time,
            channel=ReleaseChannel.RESEARCH,
        )
        self._validate_decision_time(loaded["labels"].table, decision_time)
        parameter_hash = stable_hash(parameters)
        artifact = ConsumerArtifact(
            id=self._id_factory(),
            kind=kind,
            owner_id=owner_id,
            decision_time=decision_time,
            inputs=evidence_map(loaded),
            payload={
                **dict(extra),
                "code_hash": code_hash,
                "parameters_hash": parameter_hash,
                "input_manifest_hash": stable_hash(evidence_map(loaded)),
                "point_in_time_labels": True,
                "reproducibility_key": stable_hash(
                    {
                        "inputs": evidence_map(loaded),
                        "code_hash": code_hash,
                        "parameters_hash": parameter_hash,
                    }
                ),
            },
            created_at=self._clock().astimezone(UTC),
        )
        self._artifacts.append(artifact)
        return artifact

    @staticmethod
    def _validate_decision_time(table: object, decision_time: datetime) -> None:
        import pyarrow as pa

        if not isinstance(table, pa.Table):
            raise TypeError("labels 必须是 Arrow table。")
        for field in ("known_at", "ingested_at"):
            if field not in table.column_names:
                raise ConsumerDataError(f"标签输入缺少 {field}，无法执行 PIT。")
            if (
                table.num_rows
                and pc.any(pc.greater(table[field], pa.scalar(decision_time))).as_py()
            ):
                raise ConsumerDataError("标签包含决策时点之后才可知的数据。")
