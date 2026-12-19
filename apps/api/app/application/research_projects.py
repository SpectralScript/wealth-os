"""保存私有项目、回链证据并记录引用处置审计。"""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.strategy_watch import StrategyWatch
from app.domain.execution_identity import content_hash
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_projects import (
    ReferenceState,
    ResearchProjectCreate,
    ResearchProjectPage,
    ResearchProjectRead,
    ResearchQuantCreate,
    ResearchReferenceCreate,
    ResearchReferencePage,
    ResearchReferenceRead,
    ResearchResultIdentity,
    material_uri,
)
from app.domain.strategy_routing import SubStrategyCode
from app.domain.strategy_watch import StrategyWatchSelection
from app.models.research_judgment import ResearchEvidence
from app.models.research_project import ResearchProject, ResearchReference
from app.services.auth import write_audit

PAGE_SIZE = 20
READERS = frozenset({"admin", "operator", "researcher", "trader", "viewer"})
EDITORS = frozenset({"admin", "researcher"})


class ResearchResultUnavailable(ValueError):
    """原量化结果无法再通过固定引用读取。"""


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ResearchProjects:
    def __init__(
        self,
        db: Session,
        owner: str,
        roles: frozenset[str],
        inspect_result: Callable[[str, bool], ResearchResultIdentity],
    ) -> None:
        if not roles & READERS:
            raise ExecutionForbiddenError("当前账号无权查看研究项目。")
        self.db = db
        self.owner = owner
        self.can_manage = bool(roles & EDITORS)
        self.inspect_result = inspect_result
        self.insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert

    def require_editor(self) -> None:
        if not self.can_manage:
            raise ExecutionForbiddenError("当前账号只能查看研究项目。")

    def evidence_source(
        self, project_id: str, identifier: UUID, *, verify: bool = False
    ) -> tuple[ResearchEvidence, ResearchReferenceRead]:
        return self.evidence_sources(project_id, (identifier,), verify=verify)[identifier]

    def evidence_sources(
        self, project_id: str, identifiers: tuple[UUID, ...], *, verify: bool = False
    ) -> dict[UUID, tuple[ResearchEvidence, ResearchReferenceRead]]:
        evidence, reference = ResearchEvidence, ResearchReference
        keys = {str(item) for item in identifiers}
        if not keys:
            return {}
        rows = self.db.execute(
            select(evidence, reference)
            .join(
                reference,
                and_(
                    reference.project_id == evidence.project_id,
                    reference.id == evidence.reference_id,
                ),
            )
            .where(evidence.project_id == project_id, evidence.id.in_(keys))
        ).all()
        if len(rows) != len(keys):
            raise ExecutionNotFoundError("未找到该研究项目的证据来源。")
        references = {}
        result = {}
        for fact, source in rows:
            if source.id not in references:
                references[source.id] = self.read_reference(source, verify_result=verify)
            result[UUID(fact.id)] = (fact, references[source.id])
        return result

    def require_project(self, identifier: UUID, *, lock: bool = False) -> ResearchProject:
        statement = select(ResearchProject).where(
            ResearchProject.owner_user_id == self.owner, ResearchProject.id == str(identifier)
        )
        if lock:
            # PostgreSQL 的 FOR NO KEY UPDATE 与子表外键检查的 KEY SHARE 兼容。
            statement = statement.with_for_update(key_share=True)
        row = self.db.scalar(statement)
        if row is None:
            raise ExecutionNotFoundError("未找到该研究项目。")
        return row

    def _read_project(self, row: ResearchProject) -> ResearchProjectRead:
        return ResearchProjectRead(
            id=UUID(row.id),
            title=row.title,
            focus=row.focus,
            question=row.question,
            scope=row.scope,
            strategy_origin=(
                StrategyWatchSelection.model_validate(
                    {"strategy": row.strategy_code, "instrument_id": row.strategy_instrument_id}
                )
                if row.strategy_code is not None
                else None
            ),
            created_at=utc(row.created_at),
            can_manage=self.can_manage,
        )

    def get(self, identifier: UUID) -> ResearchProjectRead:
        return self._read_project(self.require_project(identifier))

    def list(
        self, cursor: UUID | None, *, strategy: SubStrategyCode | None = None
    ) -> ResearchProjectPage:
        statement = select(ResearchProject).where(
            ResearchProject.owner_user_id == self.owner, ResearchProject.id > str(cursor or "")
        )
        if strategy is not None:
            statement = statement.where(ResearchProject.strategy_code == strategy)
        rows = list(self.db.scalars(statement.order_by(ResearchProject.id).limit(PAGE_SIZE + 1)))
        items = [self._read_project(row) for row in rows[:PAGE_SIZE]]
        return ResearchProjectPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def create(self, command: ResearchProjectCreate, key: str) -> ResearchProjectRead:
        self.require_editor()
        origin = command.strategy_origin
        fields = {
            **command.model_dump(exclude={"strategy_origin"}),
            "strategy_code": origin.strategy if origin else None,
            "strategy_instrument_id": str(origin.instrument_id) if origin else None,
        }
        match = select(ResearchProject).where(
            ResearchProject.owner_user_id == self.owner, ResearchProject.request_key == key
        )
        if (
            origin
            and not StrategyWatch(self.db, self.owner).contains(
                origin.strategy, origin.instrument_id
            )
            and self.db.scalar(match) is None
        ):
            raise ExecutionNotFoundError("该策略看板已没有此跟踪标的。")
        identifier = self.db.scalar(
            self.insert(ResearchProject)
            .values(
                id=str(uuid4()),
                owner_user_id=self.owner,
                request_key=key,
                created_at=datetime.now(UTC),
                **fields,
            )
            .on_conflict_do_nothing(index_elements=["owner_user_id", "request_key"])
            .returning(ResearchProject.id)
        )
        row = self.db.scalars(match).one()
        if any(getattr(row, name) != value for name, value in fields.items()):
            raise IdempotencyConflictError("该请求编号已用于不同的研究项目。")
        if identifier:
            write_audit(
                self.db,
                "research_project.created",
                "ResearchProject",
                "已登记研究项目。",
                self.owner,
                identifier,
            )
        result = self._read_project(row)
        self.db.commit()
        return result

    def read_reference(
        self, row: ResearchReference, *, verify_result: bool = False
    ) -> ResearchReferenceRead:
        state = row.state
        backtest = None
        if row.run_id is not None and state != "withdrawn":
            try:
                current = self.inspect_result(row.run_id, verify_result)
                if current.artifact_hash != row.artifact_hash or current.operation != row.operation:
                    state = "unavailable"
                elif verify_result:
                    backtest = current.backtest
            except (ExecutionNotFoundError, ExecutionForbiddenError, ResearchResultUnavailable):
                state = "unavailable"
        return ResearchReferenceRead.model_validate(
            {
                "id": row.id,
                "kind": row.kind,
                "title": row.title,
                "state": state,
                "known_at": utc(row.known_at),
                "created_at": utc(row.created_at),
                "state_updated_at": utc(row.state_updated_at) if row.state_updated_at else None,
                "uri": row.uri,
                "run_id": row.run_id,
                "operation": row.operation,
                "artifact_hash": row.artifact_hash,
                "backtest": backtest,
            }
        )

    def references(self, identifier: UUID, cursor: UUID | None) -> ResearchReferencePage:
        project = self.require_project(identifier)
        rows = list(
            self.db.scalars(
                select(ResearchReference)
                .where(
                    ResearchReference.project_id == project.id,
                    ResearchReference.id > str(cursor or ""),
                )
                .order_by(ResearchReference.id)
                .limit(PAGE_SIZE + 1)
            )
        )
        items = [self.read_reference(row) for row in rows[:PAGE_SIZE]]
        return ResearchReferencePage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def add_reference(
        self, identifier: UUID, command: ResearchReferenceCreate
    ) -> ResearchReferenceRead:
        self.require_editor()
        project = self.require_project(identifier)
        now = datetime.now(UTC)
        target = (
            str(command.run_id)
            if isinstance(command, ResearchQuantCreate)
            else material_uri(command.uri)
        )
        key = content_hash({"kind": command.kind, "target": target})
        statement = select(ResearchReference).where(
            ResearchReference.project_id == project.id, ResearchReference.reference_key == key
        )
        existing = self.db.scalar(statement)
        if existing is not None:
            return self.read_reference(existing)
        if isinstance(command, ResearchQuantCreate):
            result = self.inspect_result(str(command.run_id), True)
            known_at, state = result.known_at, "available"
            details = {
                "run_id": str(command.run_id),
                "operation": result.operation,
                "artifact_hash": result.artifact_hash,
            }
        else:
            if not target.startswith(f"{command.kind}://"):
                raise ValueError("材料类型与链接不一致。")
            if command.known_at > now:
                raise ValueError("材料可得时间不能晚于当前时间。")
            known_at, state = command.known_at, "unverified"
            details = {"uri": target}
        created = self.db.scalar(
            self.insert(ResearchReference)
            .values(
                id=str(uuid4()),
                project_id=project.id,
                reference_key=key,
                kind=command.kind,
                title=command.title,
                known_at=utc(known_at),
                created_at=now,
                state=state,
                **details,
            )
            .on_conflict_do_nothing(index_elements=["project_id", "reference_key"])
            .returning(ResearchReference.id)
        )
        row = self.db.scalars(statement).one()
        if created:
            self._audit_reference(row, "added", "已登记研究引用。")
        response = self.read_reference(row)
        self.db.commit()
        return response

    def change_reference_state(
        self,
        identifier: UUID,
        reference_id: UUID,
        state: ReferenceState,
    ) -> ResearchReferenceRead:
        self.require_editor()
        project = self.require_project(identifier)
        condition = (
            ResearchReference.project_id == project.id,
            ResearchReference.id == str(reference_id),
        )
        row = self.db.scalar(select(ResearchReference).where(*condition))
        if row is None:
            raise ExecutionNotFoundError("未找到该研究引用。")
        if state != "withdrawn" and (row.kind == "quant" or row.state == "withdrawn"):
            raise IdempotencyConflictError("该引用不能修改材料可用状态。")
        changed = self.db.scalar(
            update(ResearchReference)
            .where(*condition, ResearchReference.state.not_in((state, "withdrawn")))
            .values(state=state, state_updated_at=datetime.now(UTC))
            .returning(ResearchReference.id)
        )
        self.db.refresh(row)
        if changed is not None:
            self._audit_reference(row, "state_changed", "已记录研究引用处置。")
        response = self.read_reference(row)
        self.db.commit()
        return response

    def _audit_reference(self, row: ResearchReference, action: str, message: str) -> None:
        write_audit(
            self.db,
            f"research_reference.{action}",
            "ResearchReference",
            message,
            self.owner,
            row.id,
            {"project_id": row.project_id, "kind": row.kind, "state": row.state},
        )
