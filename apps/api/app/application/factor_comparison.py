"""授权回读固定评估，将用户筛选视图保存为独立平台记录。"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.factor_execution import require_factor_access
from app.application.program_runs import ExecutionNotFoundError, ExecutionRecord, query_result
from app.core.time import now_china
from app.domain.factor_comparison import compatibility_differences
from app.domain.factor_execution import OPERATION
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import MAX_BYTES, ResultPort
from app.models.factor_comparison import FactorComparisonView


class FactorComparisonConflict(ValueError):
    """制品或可比性发生变化。"""


class FactorComparisons:
    def __init__(self, db: Session, reader: ResultPort, *, owner: str, active: bool):
        self.db = db
        self.reader = reader
        self.owner = owner
        self.active = active

    def _read(self, run_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        def authorize(record: ExecutionRecord) -> None:
            if record.run.runner.name != OPERATION:
                raise ExecutionNotFoundError("该运行不是已保存的固定因子评估。")
            require_factor_access(self.db, record)

        record, value = query_result(
            SqlExecutionRepository(self.db),
            self.reader,
            owner=self.owner,
            active=self.active,
            run_id=run_id,
            max_bytes=MAX_BYTES,
            check_access=authorize,
        )
        reference = record.result_reference
        assert reference is not None
        values: Any = value["input"]
        side = {
            **values,
            **values["selection"],
            **values["parameters"],
            "run_id": run_id,
            "artifact_hash": reference["artifact_hash"],
            "manifest_hash": reference["manifest_hash"],
        }
        return side, value

    def compare(self, left: str, right: str) -> dict[str, Any]:
        if left == right:
            raise FactorComparisonConflict("请选择两条不同的固定评估运行。")
        left_run, left_result = self._read(left)
        right_run, right_result = self._read(right)
        differences = compatibility_differences(left_result, right_result)
        view = self.db.get(FactorComparisonView, (self.owner, left, right))
        stale = view is not None and (
            view.left_manifest_hash != left_run["manifest_hash"]
            or view.right_manifest_hash != right_run["manifest_hash"]
        )
        return {
            "left": left_run,
            "right": right_run,
            "differences": differences,
            "left_metrics": None if differences else left_result["summary"],
            "right_metrics": None if differences else right_result["summary"],
            "saved_view": view if not stale and not differences else None,
            "saved_view_stale": stale,
        }

    def save(self, left: str, right: str, payload: dict[str, Any]) -> dict[str, Any]:
        result = self.compare(left, right)
        if result["differences"]:
            raise FactorComparisonConflict("两条固定评估不可比，无法保存筛选视图。")
        if (payload["left_manifest_hash"], payload["right_manifest_hash"]) != (
            result["left"]["manifest_hash"],
            result["right"]["manifest_hash"],
        ):
            raise FactorComparisonConflict("制品引用已变化，请重新核对后保存。")
        values = {**payload, "updated_at": now_china()}
        identity = {"owner_user_id": self.owner, "left_run_id": left, "right_run_id": right}
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        statement = insert(FactorComparisonView).values(**identity, **values)
        self.db.execute(statement.on_conflict_do_update(index_elements=list(identity), set_=values))
        self.db.commit()
        return {**values, "left_run_id": left, "right_run_id": right}

    def recent(self) -> list[FactorComparisonView]:
        view = FactorComparisonView
        rows = self.db.scalars(
            select(view)
            .where(view.owner_user_id == self.owner)
            .order_by(
                view.updated_at.desc(),
                view.left_run_id.desc(),
                view.right_run_id.desc(),
            )
            .limit(20)
        )
        return list(rows)
