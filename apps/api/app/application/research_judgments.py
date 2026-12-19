"""在私有项目中登记证据和处置假设，沿用源引用的授权与身份。"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import and_, select, update
from sqlalchemy.orm import aliased

from app.application.fundamental_research import FundamentalResearch
from app.application.leading_momentum import LeadingMomentumResearch
from app.application.market_recovery import MarketRecoveryResearch
from app.application.program_runs import ExecutionNotFoundError
from app.application.research_projects import PAGE_SIZE, ResearchProjects, utc
from app.application.residual_reversal import ResidualReversalResearch
from app.application.sector_rotation import SectorRotationResearch
from app.application.sentiment_research import ShortTermSentimentResearch
from app.domain.execution_identity import content_hash
from app.domain.fundamental_research import FrozenFundamentalResearch
from app.domain.leading_momentum import FrozenLeadingStudy, LeadingReview, LeadingStudyDetail
from app.domain.leading_momentum_replay import LeadingReplayInput, LeadingReplayRead
from app.domain.market_recovery import FrozenRecoveryStudy, RecoveryReview, RecoveryStudyDetail
from app.domain.market_recovery_replay import RecoveryReplayInput, RecoveryReplayRead
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import (
    CHINA,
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
from app.domain.research_validation import FrozenResearchValidation, ResearchValidationPlan
from app.domain.residual_reversal import FrozenReversalStudy, ReversalReview, ReversalStudyDetail
from app.domain.residual_reversal_replay import ReversalReplayInput, ReversalReplayRead
from app.domain.sector_rotation import FrozenRotationStudy, RotationReview, RotationStudyDetail
from app.domain.sector_rotation_replay import RotationReplayInput, RotationReplayRead
from app.domain.sentiment_replay import SentimentReplayInput, SentimentReplayRead
from app.domain.sentiment_research import (
    FrozenSentimentStudy,
    SentimentReview,
    SentimentStudyDetail,
)
from app.domain.strategy_applications import resolve_parameters
from app.domain.strategy_versions import StrategyReceipt
from app.models.research_judgment import ResearchEvidence, ResearchHypothesis
from app.models.research_project import ResearchReference
from app.models.strategy_version import StrategyVersion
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
        self.fundamentals = FundamentalResearch(projects)
        self.leading = LeadingMomentumResearch(projects)
        self.recovery = MarketRecoveryResearch(projects)
        self.reversal = ResidualReversalResearch(projects)
        self.sentiment = ShortTermSentimentResearch(projects)
        self.rotation = SectorRotationResearch(projects)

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
        if row.category == "question":
            raise ValueError("待验证问题需要先补充可供判断的证据。")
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
        fundamentals = (
            FrozenFundamentalResearch.model_validate(row.fundamental_research)
            if row.fundamental_research
            else None
        )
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
                "validation_plan": row.validation_plan,
                "fundamental_plan": fundamentals.plan if fundamentals else None,
                "fundamental_review": self.fundamentals.review(row.project_id, fundamentals),
                "rotation_review": self.rotation.review(
                    row.project_id, RotationReview.model_validate(row.rotation_summary)
                )
                if row.rotation_summary
                else None,
                "leading_review": self.leading.review(
                    row.project_id, LeadingReview.model_validate(row.leading_summary)
                )
                if row.leading_summary
                else None,
                "sentiment_review": self.sentiment.review(
                    row.project_id, SentimentReview.model_validate(row.sentiment_summary)
                )
                if row.sentiment_summary
                else None,
                "reversal_review": self.reversal.review(
                    row.project_id, ReversalReview.model_validate(row.reversal_summary)
                )
                if row.reversal_summary
                else None,
                "recovery_review": self.recovery.review(
                    row.project_id, RecoveryReview.model_validate(row.recovery_summary)
                )
                if row.recovery_summary
                else None,
                "earnings_event": fundamentals.earnings if fundamentals else None,
                "operating_quality": fundamentals.quality if fundamentals else None,
                "earnings_event_key": fundamentals.event_key if fundamentals else None,
                "industrial_assessment": fundamentals.industrial if fundamentals else None,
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

    def get_rotation(self, identifier: UUID, version_id: UUID) -> RotationStudyDetail:
        project = self.projects.require_project(identifier)
        row = self._hypothesis_row(project.id, version_id)
        if row.rotation_summary is None or row.rotation_research is None:
            raise ExecutionNotFoundError("该假设版本没有行业轮动研究。")
        study = FrozenRotationStudy.model_validate(row.rotation_research)
        review = self.rotation.review(
            project.id, RotationReview.model_validate(row.rotation_summary), verify=True
        )
        return RotationStudyDetail(plan=study.plan, result=study.result, review=review)

    def get_leading(self, identifier: UUID, version_id: UUID) -> LeadingStudyDetail:
        project = self.projects.require_project(identifier)
        row = self._hypothesis_row(project.id, version_id)
        if row.leading_summary is None or row.leading_research is None:
            raise ExecutionNotFoundError("该假设版本没有主线龙头研究。")
        study = FrozenLeadingStudy.model_validate(row.leading_research)
        review = self.leading.review(
            project.id, LeadingReview.model_validate(row.leading_summary), verify=True
        )
        return LeadingStudyDetail(plan=study.plan, result=study.result, review=review)

    def get_sentiment(self, identifier: UUID, version_id: UUID) -> SentimentStudyDetail:
        project = self.projects.require_project(identifier)
        row = self._hypothesis_row(project.id, version_id)
        if row.sentiment_summary is None or row.sentiment_research is None:
            raise ExecutionNotFoundError("该假设版本没有短线情绪研究。")
        study = FrozenSentimentStudy.model_validate(row.sentiment_research)
        review = self.sentiment.review(
            project.id,
            SentimentReview.model_validate(row.sentiment_summary),
            verify=True,
        )
        return SentimentStudyDetail(plan=study.plan, result=study.result, review=review)

    def replay_sentiment(
        self, identifier: UUID, version_id: UUID, packet: SentimentReplayInput
    ) -> SentimentReplayRead:
        study = self.get_sentiment(identifier, version_id)
        return self.sentiment.replay(str(identifier), study, packet, self.clock())

    def get_reversal(self, identifier: UUID, version_id: UUID) -> ReversalStudyDetail:
        project = self.projects.require_project(identifier)
        row = self._hypothesis_row(project.id, version_id)
        if row.reversal_summary is None or row.reversal_research is None:
            raise ExecutionNotFoundError("该假设版本没有个股残差反转研究。")
        study = FrozenReversalStudy.model_validate(row.reversal_research)
        review = self.reversal.review(
            project.id, ReversalReview.model_validate(row.reversal_summary), verify=True
        )
        return ReversalStudyDetail(plan=study.plan, result=study.result, review=review)

    def replay_reversal(
        self, identifier: UUID, version_id: UUID, packet: ReversalReplayInput
    ) -> ReversalReplayRead:
        study = self.get_reversal(identifier, version_id)
        return self.reversal.replay(str(identifier), study, packet, self.clock())

    def get_recovery(self, identifier: UUID, version_id: UUID) -> RecoveryStudyDetail:
        project = self.projects.require_project(identifier)
        row = self._hypothesis_row(project.id, version_id)
        if row.recovery_summary is None or row.recovery_research is None:
            raise ExecutionNotFoundError("该假设版本没有超跌修复研究。")
        study = FrozenRecoveryStudy.model_validate(row.recovery_research)
        review = self.recovery.review(
            project.id, RecoveryReview.model_validate(row.recovery_summary), verify=True
        )
        return RecoveryStudyDetail(plan=study.plan, result=study.result, review=review)

    def replay_recovery(
        self, identifier: UUID, version_id: UUID, packet: RecoveryReplayInput
    ) -> RecoveryReplayRead:
        study = self.get_recovery(identifier, version_id)
        return self.recovery.replay(str(identifier), study, packet, self.clock())

    def replay_leading(
        self, identifier: UUID, version_id: UUID, packet: LeadingReplayInput
    ) -> LeadingReplayRead:
        study = self.get_leading(identifier, version_id)
        return self.leading.replay(str(identifier), study, packet, self.clock())

    def replay_rotation(
        self, identifier: UUID, version_id: UUID, packet: RotationReplayInput
    ) -> RotationReplayRead:
        study = self.get_rotation(identifier, version_id)
        return self.rotation.replay(str(identifier), study, packet, self.clock())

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
            validation = self._freeze_validation(command, now)
            fundamentals = (
                self.fundamentals.freeze(project_id, command.fundamental_plan, now)
                if command.fundamental_plan
                else None
            )
            rotation = (
                self.rotation.freeze(project_id, command.rotation_plan, now)
                if command.rotation_plan
                else None
            )
            leading = (
                self.leading.freeze(project_id, command.leading_plan, now)
                if command.leading_plan
                else None
            )
            sentiment = (
                self.sentiment.freeze(project_id, command.sentiment_plan, now)
                if command.sentiment_plan
                else None
            )
            reversal = (
                self.reversal.freeze(project_id, command.reversal_plan, now)
                if command.reversal_plan
                else None
            )
            recovery = (
                self.recovery.freeze(project_id, command.recovery_plan, now)
                if command.recovery_plan
                else None
            )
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
                    validation_plan=validation.model_dump(mode="json") if validation else None,
                    fundamental_research=fundamentals.model_dump(mode="json")
                    if fundamentals
                    else None,
                    rotation_research=rotation.model_dump(mode="json") if rotation else None,
                    leading_research=leading.model_dump(mode="json") if leading else None,
                    sentiment_research=sentiment.model_dump(mode="json") if sentiment else None,
                    sentiment_summary=self.sentiment.summarize(sentiment).model_dump(mode="json")
                    if sentiment
                    else None,
                    reversal_research=reversal.model_dump(mode="json") if reversal else None,
                    reversal_summary=self.reversal.summarize(reversal).model_dump(mode="json")
                    if reversal
                    else None,
                    recovery_research=recovery.model_dump(mode="json") if recovery else None,
                    recovery_summary=self.recovery.summarize(recovery).model_dump(mode="json")
                    if recovery
                    else None,
                    leading_summary=self.leading.summarize(leading).model_dump(mode="json")
                    if leading
                    else None,
                    rotation_summary=self.rotation.summarize(rotation).model_dump(mode="json")
                    if rotation
                    else None,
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

    def _freeze_validation(
        self, command: ResearchHypothesisCreate, now: datetime
    ) -> FrozenResearchValidation | None:
        plan = command.validation_plan
        if plan is None:
            return None
        if plan.end - timedelta(days=1) > command.expires_on:
            raise ValueError("假设检验期限须覆盖验证期的最后一日。")
        if plan.mode == "forward" and plan.start <= now.astimezone(CHINA).date():
            raise ValueError("前向验证须在验证起始日之前登记。")
        return self._bind_validation_strategy(plan)

    def _bind_validation_strategy(self, plan: ResearchValidationPlan) -> FrozenResearchValidation:
        version = self.db.scalar(
            select(StrategyVersion).where(
                StrategyVersion.id == str(plan.strategy_version_id),
                StrategyVersion.owner_user_id == self.projects.owner,
            )
        )
        if version is None:
            raise ExecutionNotFoundError("未找到本人登记的策略版本。")
        receipt = StrategyReceipt.model_validate(version.receipt)
        parameters = resolve_parameters(
            receipt.package.parameter_defaults, plan.parameter_overrides
        )
        return FrozenResearchValidation(
            **plan.model_dump(),
            artifact_id=version.artifact_id,
            parameters_hash="sha256:" + content_hash(parameters),
        )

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
