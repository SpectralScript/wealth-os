"""在私有项目中登记证据和处置假设，沿用源引用的授权与身份。"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import and_, select, update
from sqlalchemy.orm import aliased

from app.application.program_runs import ExecutionNotFoundError
from app.application.research_projects import PAGE_SIZE, ResearchProjects, utc
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import (
    ResearchEvidenceCreate,
    ResearchEvidencePage,
    ResearchEvidenceRead,
    ResearchHypothesisCreate,
    ResearchHypothesisFalsify,
    ResearchHypothesisPage,
    ResearchHypothesisRead,
    ResearchHypothesisSupersede,
    hypothesis_deadline,
)
from app.domain.research_projects import ResearchReferenceRead
from app.domain.risk_execution import content_hash
from app.models.research_judgment import ResearchEvidence, ResearchHypothesis
from app.models.research_project import ResearchReference
from app.services.auth import write_audit


def current_time() -> datetime:
    return datetime.now(UTC)


class ResearchJudgments:
    def __init__(
        self, projects: ResearchProjects, clock: Callable[[], datetime] = current_time
    ) -> None:
        self.projects = projects
        self.db = projects.db
        self.clock = clock

    def _write_project(self, identifier: UUID) -> str:
        self.projects.require_editor()
        return self.projects.require_project(identifier).id

    def _source(
        self, project_id: str, reference_id: UUID, *, validate_available: bool = False
    ) -> ResearchReferenceRead:
        statement = select(ResearchReference).where(
            ResearchReference.project_id == project_id, ResearchReference.id == str(reference_id)
        )
        if validate_available:
            statement = statement.with_for_update()
        row = self.db.scalar(statement)
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的研究引用。")
        source = self.projects.read_reference(row)
        if validate_available and source.state != "available":
            raise IdempotencyConflictError("所选引用当前不可用，请核对引用后重新选择。")
        return source

    def _evidence_row(self, project_id: str, evidence_id: UUID) -> ResearchEvidence:
        row = self.db.scalar(
            select(ResearchEvidence).where(
                ResearchEvidence.project_id == project_id, ResearchEvidence.id == str(evidence_id)
            )
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的研究证据。")
        return row

    def _read_evidence(
        self, row: ResearchEvidence, source: ResearchReferenceRead
    ) -> ResearchEvidenceRead:
        return ResearchEvidenceRead.model_validate(
            {
                "id": row.id,
                "reference_id": row.reference_id,
                "direction": row.direction,
                "category": row.category,
                "title": row.title,
                "statement": row.statement,
                "effective_on": row.effective_on,
                "created_at": utc(row.created_at),
                "source": source,
            }
        )

    def get_evidence(self, identifier: UUID, evidence_id: UUID) -> ResearchEvidenceRead:
        project_id = self.projects.require_project(identifier).id
        row = self._evidence_row(project_id, evidence_id)
        return self._read_evidence(row, self._source(project_id, UUID(row.reference_id)))

    def list_evidence(self, identifier: UUID, cursor: UUID | None) -> ResearchEvidencePage:
        project_id = self.projects.require_project(identifier).id
        rows = self.db.execute(
            select(ResearchEvidence, ResearchReference)
            .join(
                ResearchReference,
                and_(
                    ResearchEvidence.project_id == ResearchReference.project_id,
                    ResearchEvidence.reference_id == ResearchReference.id,
                ),
            )
            .where(
                ResearchEvidence.project_id == project_id, ResearchEvidence.id > str(cursor or "")
            )
            .order_by(ResearchEvidence.id)
            .limit(PAGE_SIZE + 1)
        ).all()
        sources: dict[str, ResearchReferenceRead] = {}
        items = []
        for row, reference in rows[:PAGE_SIZE]:
            if reference.id not in sources:
                sources[reference.id] = self.projects.read_reference(reference)
            items.append(self._read_evidence(row, sources[reference.id]))
        return ResearchEvidencePage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def add_evidence(
        self, identifier: UUID, command: ResearchEvidenceCreate, key: str
    ) -> ResearchEvidenceRead:
        project_id = self._write_project(identifier)
        fields = command.model_dump(mode="json")
        request_hash = content_hash(fields)
        lookup = select(ResearchEvidence).where(
            ResearchEvidence.project_id == project_id, ResearchEvidence.request_key == key
        )
        row = self.db.scalar(lookup)
        if row is None:
            self._source(project_id, command.reference_id, validate_available=True)
            created = self.db.scalar(
                self.projects.insert(ResearchEvidence)
                .values(
                    **{
                        **fields,
                        "effective_on": command.effective_on,
                        "id": str(uuid4()),
                        "project_id": project_id,
                        "request_key": key,
                        "request_hash": request_hash,
                        "created_at": self.clock(),
                    }
                )
                .on_conflict_do_nothing(index_elements=["project_id", "request_key"])
                .returning(ResearchEvidence.id)
            )
            row = self.db.scalars(lookup).one()
            if created:
                self._audit(
                    project_id,
                    created,
                    "research_evidence.added",
                    "ResearchEvidence",
                    "已登记研究证据。",
                )
        if row.request_hash != request_hash:
            raise IdempotencyConflictError("该请求编号已用于不同的研究证据。")
        result = self._read_evidence(row, self._source(project_id, UUID(row.reference_id)))
        self.db.commit()
        return result

    def _require_available_evidence(self, project_id: str, evidence_id: UUID) -> None:
        row = self._evidence_row(project_id, evidence_id)
        self._source(project_id, UUID(row.reference_id), validate_available=True)

    def _hypothesis_row(
        self, project_id: str, version_id: UUID, *, lock: bool = False
    ) -> ResearchHypothesis:
        statement = select(ResearchHypothesis).where(
            ResearchHypothesis.project_id == project_id, ResearchHypothesis.id == str(version_id)
        )
        if lock:
            statement = statement.with_for_update()
        row = self.db.scalar(statement)
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的假设版本。")
        return row

    def _read_hypothesis(
        self, row: ResearchHypothesis, successor_id: str | None, now: datetime
    ) -> ResearchHypothesisRead:
        expires_at = utc(row.expires_at)
        disposed_at = utc(row.disposed_at) if row.disposed_at else None
        expired_at = expires_at if expires_at <= (disposed_at or now) else None
        return ResearchHypothesisRead.model_validate(
            {
                "id": row.id,
                "version": row.version,
                "predecessor_id": row.predecessor_id,
                "successor_id": successor_id,
                "title": row.title,
                "statement": row.statement,
                "falsification": row.falsification,
                "expires_on": row.expires_on,
                "expires_at": expires_at,
                "created_at": utc(row.created_at),
                "expired_at": expired_at,
                "status": row.disposition or ("expired" if expired_at is not None else "active"),
                "basis_evidence_id": row.basis_evidence_id,
                "disposed_at": disposed_at,
                "disposal_evidence_id": row.disposal_evidence_id,
                "disposal_reason": row.disposal_reason,
            }
        )

    def _read_version(self, row: ResearchHypothesis) -> ResearchHypothesisRead:
        successor_id = None
        if row.disposition == "superseded":
            successor_id = self.db.scalar(
                select(ResearchHypothesis.id).where(
                    ResearchHypothesis.project_id == row.project_id,
                    ResearchHypothesis.predecessor_id == row.id,
                )
            )
        return self._read_hypothesis(row, successor_id, self.clock())

    def get_hypothesis(self, identifier: UUID, version_id: UUID) -> ResearchHypothesisRead:
        project_id = self.projects.require_project(identifier).id
        return self._read_version(self._hypothesis_row(project_id, version_id))

    def list_hypotheses(self, identifier: UUID, cursor: UUID | None) -> ResearchHypothesisPage:
        project_id = self.projects.require_project(identifier).id
        successor = aliased(ResearchHypothesis)
        rows = self.db.execute(
            select(ResearchHypothesis, successor.id)
            .outerjoin(
                successor,
                and_(
                    successor.project_id == project_id,
                    successor.predecessor_id == ResearchHypothesis.id,
                ),
            )
            .where(
                ResearchHypothesis.project_id == project_id,
                ResearchHypothesis.id > str(cursor or ""),
            )
            .order_by(ResearchHypothesis.id)
            .limit(PAGE_SIZE + 1)
        ).all()
        now = self.clock()
        items = [self._read_hypothesis(row, next_id, now) for row, next_id in rows[:PAGE_SIZE]]
        return ResearchHypothesisPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def save_hypothesis(
        self,
        identifier: UUID,
        command: ResearchHypothesisCreate,
        key: str,
        predecessor_id: UUID | None = None,
    ) -> ResearchHypothesisRead:
        project_id = self._write_project(identifier)
        previous = (
            self._hypothesis_row(project_id, predecessor_id, lock=True) if predecessor_id else None
        )
        request_hash = content_hash(
            {
                **command.model_dump(mode="json"),
                "predecessor_id": str(predecessor_id) if predecessor_id else None,
            }
        )
        lookup = select(ResearchHypothesis).where(
            ResearchHypothesis.project_id == project_id, ResearchHypothesis.request_key == key
        )
        row = self.db.scalar(lookup)
        if row is None:
            expires_at = hypothesis_deadline(command.expires_on)
            now = self.clock()
            if expires_at <= now:
                raise ValueError("假设期限必须晚于当前时间。")
            if command.basis_evidence_id is not None:
                self._require_available_evidence(project_id, command.basis_evidence_id)
            if previous is not None:
                if not isinstance(command, ResearchHypothesisSupersede):
                    raise ValueError("取代假设须提供依据与原因。")
                self._dispose(
                    previous, "superseded", command.basis_evidence_id, command.reason, now
                )
            created = self.db.scalar(
                self.projects.insert(ResearchHypothesis)
                .values(
                    id=str(uuid4()),
                    project_id=project_id,
                    request_key=key,
                    request_hash=request_hash,
                    version=previous.version + 1 if previous else 1,
                    predecessor_id=previous.id if previous else None,
                    title=command.title,
                    statement=command.statement,
                    falsification=command.falsification,
                    expires_on=command.expires_on,
                    expires_at=expires_at,
                    created_at=now,
                    basis_evidence_id=str(command.basis_evidence_id)
                    if command.basis_evidence_id
                    else None,
                )
                .on_conflict_do_nothing(index_elements=["project_id", "request_key"])
                .returning(ResearchHypothesis.id)
            )
            row = self.db.scalars(lookup).one()
            if created:
                self._audit(
                    project_id,
                    created,
                    "research_hypothesis.created",
                    "ResearchHypothesis",
                    "已登记假设版本。",
                )
        if row.request_hash != request_hash:
            raise IdempotencyConflictError("该请求编号已用于不同的假设版本。")
        result = self._read_version(row)
        self.db.commit()
        return result

    def falsify(
        self, identifier: UUID, version_id: UUID, command: ResearchHypothesisFalsify
    ) -> ResearchHypothesisRead:
        project_id = self._write_project(identifier)
        row = self._hypothesis_row(project_id, version_id, lock=True)
        if not (
            row.disposition == "falsified"
            and row.disposal_evidence_id == str(command.evidence_id)
            and row.disposal_reason == command.reason
        ):
            self._require_available_evidence(project_id, command.evidence_id)
            self._dispose(row, "falsified", command.evidence_id, command.reason, self.clock())
        result = self._read_version(row)
        self.db.commit()
        return result

    def _dispose(
        self,
        row: ResearchHypothesis,
        disposition: Literal["falsified", "superseded"],
        evidence_id: UUID,
        reason: str,
        now: datetime,
    ) -> None:
        changed = self.db.scalar(
            update(ResearchHypothesis)
            .where(ResearchHypothesis.id == row.id, ResearchHypothesis.disposition.is_(None))
            .values(
                disposition=disposition,
                disposed_at=now,
                disposal_evidence_id=str(evidence_id),
                disposal_reason=reason,
            )
            .returning(ResearchHypothesis.id)
        )
        if changed is None:
            raise IdempotencyConflictError("该假设版本已处置，请刷新后查看历史。")
        self.db.refresh(row)
        summary = "已证伪假设版本。" if disposition == "falsified" else "已取代假设版本。"
        self._audit(
            row.project_id,
            row.id,
            f"research_hypothesis.{disposition}",
            "ResearchHypothesis",
            summary,
        )

    def _audit(
        self, project_id: str, identifier: str, event: str, entity: str, summary: str
    ) -> None:
        write_audit(
            self.db,
            event,
            entity,
            summary,
            self.projects.owner,
            identifier,
            {"project_id": project_id},
        )
