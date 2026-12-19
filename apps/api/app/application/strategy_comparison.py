"""核对固定回测的研究条件，单独保存人工复核。"""

import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningInsert, ReturningUpdate

from app.application.program_runs import (
    ExecutionForbiddenError,
    ExecutionNotFoundError,
    ExecutionRecord,
    query_result,
)
from app.application.quant_gateway import QuantGateway
from app.application.strategy_versions import EDITORS
from app.core.time import now_china
from app.domain.execution_identity import content_hash
from app.domain.fixed_backtest import OPERATION, FixedBacktestInput
from app.domain.strategy_applications import StrategyExecutionSnapshot
from app.domain.strategy_comparison import (
    StrategyComparisonCondition,
    StrategyComparisonMetrics,
    StrategyComparisonRead,
    StrategyComparisonSide,
    StrategyReviewRead,
    StrategyReviewSave,
)
from app.domain.strategy_runs import StrategyRunInput
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import MAX_BYTES, ResultPort, ResultUnavailable
from app.infrastructure.program_runs.strategy import require_run_result_access
from app.models.auth import User
from app.models.strategy_comparison import StrategyComparisonReview
from app.services.auth import write_audit


class StrategyComparisonConflict(ValueError):
    """选择、比较证据或人工结论版本发生冲突。"""


CONDITION_LABELS = {
    "dataset": "来源 Dataset 绑定",
    "logic_time": "策略逻辑时间",
    "strategy_policy": "研究政策与随机种子",
    "profiles": "策略与回测执行规格",
    "portfolio": "初始组合视图",
    "source": "WealthQuant 源码环境",
    "market": "固定行情快照",
    "window": "回测会话区间",
    "cash": "初始资金",
    "currency": "计价币种",
    "delay": "额外执行延迟（会话）",
    "execution_policy": "规则、费用与执行情景",
    "performance_contract": "绩效契约",
}


class StrategyComparisons:
    def __init__(self, db: Session, reader: ResultPort, gateway: QuantGateway, *, user: User):
        self.db = db
        self.reader = reader
        self.gateway = gateway
        self.user = user
        self.repository = SqlExecutionRepository(db)

    def _read(
        self, run_id: str
    ) -> tuple[
        StrategyComparisonSide, dict[str, str], StrategyComparisonMetrics, Mapping[str, object]
    ]:
        def authorize(record: ExecutionRecord) -> None:
            if record.run.runner.name != OPERATION:
                raise ExecutionNotFoundError("该运行没有固定回测结果。")
            require_run_result_access(self.db, record)

        record, value = query_result(
            self.repository,
            self.reader,
            owner=self.user.id,
            active=self.user.is_active,
            run_id=run_id,
            max_bytes=MAX_BYTES,
            check_access=authorize,
        )
        try:
            inputs = FixedBacktestInput.from_json(record.input_json)
            upstream = self.repository.owned(self.user.id, str(inputs.source_run_id))
            reference = record.result_reference
            if upstream is None or reference is None:
                raise ValueError("固定回测缺少来源策略运行或制品引用。")
            snapshot = StrategyRunInput.from_json(upstream.input_json).snapshot
            profiles = {
                "strategy": json.loads(upstream.environment_json)["profile_id"],
                "backtest": json.loads(record.environment_json)["profile_id"],
            }
            performance = value["performance"]
            if not isinstance(performance, Mapping):
                raise ValueError("固定回测的绩效结果格式无效。")
            return (
                *compare_side(run_id, inputs, snapshot, profiles, reference, value),
                performance,
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ResultUnavailable("固定回测的比较证据未通过完整性校验。") from error

    def compare(self, baseline_id: str, variant_id: str) -> StrategyComparisonRead:
        if baseline_id == variant_id:
            raise StrategyComparisonConflict("请选择两次不同的固定回测。")
        baseline, base_scope, base_metrics, base_performance = self._read(baseline_id)
        variant, variant_scope, variant_metrics, variant_performance = self._read(variant_id)
        conditions = [
            StrategyComparisonCondition(
                key=key,
                label=label,
                baseline=base_scope[key],
                variant=variant_scope[key],
                matches=base_scope[key] == variant_scope[key],
            )
            for key, label in CONDITION_LABELS.items()
        ]
        comparable = all(item.matches for item in conditions)
        comparison_hash = "sha256:" + content_hash(
            {
                "contract": "wealth-os.strategy-comparison/v1",
                "baseline": baseline.model_dump(mode="json"),
                "variant": variant.model_dump(mode="json"),
                "baseline_scope": base_scope,
                "variant_scope": variant_scope,
            }
        )
        saved = self.db.get(StrategyComparisonReview, (self.user.id, baseline_id, variant_id))
        return StrategyComparisonRead(
            baseline=baseline,
            variant=variant,
            conditions=conditions,
            comparison_hash=comparison_hash,
            comparable=comparable,
            currency="CNY",
            baseline_metrics=base_metrics if comparable else None,
            variant_metrics=variant_metrics if comparable else None,
            relative_returns=self.gateway.compare_fixed_backtest_returns(
                base_performance, variant_performance
            )
            if comparable
            else None,
            can_review=bool({role.code for role in self.user.roles} & EDITORS),
            review_revision=saved.revision if saved else 0,
            review=StrategyReviewRead.model_validate(saved)
            if saved and comparable and saved.comparison_hash == comparison_hash
            else None,
        )

    def save(
        self, baseline_id: str, variant_id: str, payload: StrategyReviewSave
    ) -> StrategyReviewRead:
        if not bool({role.code for role in self.user.roles} & EDITORS):
            raise ExecutionForbiddenError("当前角色不可保存人工复核。")
        comparison = self.compare(baseline_id, variant_id)
        if not comparison.comparable:
            raise StrategyComparisonConflict("固定条件不一致，无法基于该比较保存复核。")
        if payload.expected_comparison_hash != comparison.comparison_hash:
            raise StrategyComparisonConflict("原生制品或比较条件已变化，请刷新比较。")
        identity = {
            "owner_user_id": self.user.id,
            "baseline_run_id": baseline_id,
            "variant_run_id": variant_id,
        }
        current = comparison.review
        if same_review(current, payload):
            assert current is not None
            return current
        revision = comparison.review_revision
        if payload.expected_revision != revision:
            raise StrategyComparisonConflict("人工结论已被更新，请重新读取后保存。")
        values = {
            "comparison_hash": comparison.comparison_hash,
            "decision": payload.decision,
            "reason": payload.reason,
            "revision": revision + 1,
            "updated_at": now_china(),
        }
        model = StrategyComparisonReview
        statement: (
            ReturningInsert[tuple[StrategyComparisonReview]]
            | ReturningUpdate[tuple[StrategyComparisonReview]]
        )
        if revision == 0:
            insert = (
                sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
            )
            statement = (
                insert(model)
                .values(**identity, **values)
                .on_conflict_do_nothing(index_elements=list(identity))
                .returning(model)
            )
        else:
            statement = (
                update(model)
                .filter_by(**identity, revision=revision)
                .values(**values)
                .returning(model)
            )
        saved = self.db.scalars(
            statement, execution_options={"populate_existing": True}
        ).one_or_none()
        if saved is None:
            self.db.expire_all()
            concurrent = self.db.get(model, tuple(identity.values()))
            latest = (
                StrategyReviewRead.model_validate(concurrent) if concurrent is not None else None
            )
            if same_review(latest, payload):
                assert latest is not None
                return latest
            raise StrategyComparisonConflict("人工结论已被更新，请重新读取后保存。")
        write_audit(
            self.db,
            "strategy_comparison.review_saved",
            "StrategyComparisonReview",
            "已保存固定策略比较的人工复核。",
            user_id=self.user.id,
            entity_id=comparison.comparison_hash,
            details={
                **identity,
                "comparison_hash": comparison.comparison_hash,
                "baseline_manifest_hash": comparison.baseline.manifest_hash,
                "variant_manifest_hash": comparison.variant.manifest_hash,
                "decision": payload.decision,
                "reason": payload.reason,
                "revision": revision + 1,
            },
        )
        response = StrategyReviewRead.model_validate(saved)
        self.db.commit()
        return response


def same_review(current: StrategyReviewRead | None, payload: StrategyReviewSave) -> bool:
    return current is not None and (current.comparison_hash, current.decision, current.reason) == (
        payload.expected_comparison_hash,
        payload.decision,
        payload.reason,
    )


def compare_side(
    run_id: str,
    inputs: FixedBacktestInput,
    snapshot: StrategyExecutionSnapshot,
    profiles: dict[str, str],
    reference: dict[str, Any],
    value: dict[str, Any],
) -> tuple[StrategyComparisonSide, dict[str, str], StrategyComparisonMetrics]:
    spec = value["spec"]
    performance = value["performance"]
    policy = value["execution_policy"]
    dataset_identity = {
        name: item.model_dump(
            mode="json", include={"dataset_id", "snapshot_id", "configuration_hash", "as_of"}
        )
        for name, item in snapshot.datasets.items()
    }
    side = StrategyComparisonSide(
        run_id=run_id,
        source_run_id=str(inputs.source_run_id),
        strategy_name=inputs.strategy_name,
        strategy_version=inputs.strategy_version,
        implementation_hash=snapshot.receipt.reference.implementation_hash,
        parameters=snapshot.parameters,
        request_hash=value["request_hash"],
        result_hash=value["result_hash"],
        artifact_hash=reference["artifact_hash"],
        manifest_hash=reference["manifest_hash"],
    )
    conditions = {
        "dataset": "sha256:"
        + content_hash({"mode": snapshot.dataset_mode, "bindings": dataset_identity}),
        "logic_time": snapshot.logical_time.isoformat(),
        "strategy_policy": "sha256:" + content_hash(snapshot.policy.model_dump(mode="json")),
        "profiles": "sha256:" + content_hash(profiles),
        "portfolio": spec["parameters"]["initial_portfolio_hash"],
        "source": inputs.source_identity,
        "market": spec["parameters"]["market_snapshot_hash"],
        "window": f"{spec['start_date']} 至 {spec['end_date']}",
        "cash": spec["initial_cash"],
        "currency": spec["base_currency"],
        "delay": str(policy["scenario"]["additional_delay_sessions"]),
        "execution_policy": policy["policy_hash"],
        "performance_contract": performance["schema_version"],
    }
    return side, conditions, StrategyComparisonMetrics.model_validate(performance)
