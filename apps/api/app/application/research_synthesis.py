"""研究结论复核、失效和人工事件候选处置。"""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, select, update

from app.application.fundamental_research import FundamentalResearch
from app.application.leading_momentum import LeadingMomentumResearch
from app.application.market_recovery import MarketRecoveryResearch
from app.application.program_runs import ExecutionNotFoundError
from app.application.research_judgments import current_time
from app.application.research_projects import PAGE_SIZE, ResearchProjects, utc
from app.application.residual_reversal import ResidualReversalResearch
from app.application.sector_rotation import SectorRotationResearch
from app.application.sentiment_research import ShortTermSentimentResearch
from app.domain.execution_identity import content_hash
from app.domain.fundamental_research import FrozenFundamentalResearch
from app.domain.leading_momentum import LeadingReview
from app.domain.market_recovery import RecoveryReview
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import CHINA
from app.domain.research_synthesis import (
    ResearchConclusionCreate,
    ResearchConclusionDetail,
    ResearchConclusionPage,
    ResearchConclusionRead,
    ResearchEventCreate,
    ResearchEventDetail,
    ResearchEventPage,
    ResearchEventRead,
    ResearchEvidenceLocator,
    ResearchReviewCommand,
    ResearchReviewRead,
)
from app.domain.research_validation import (
    FrozenResearchValidation,
    ResearchEvidenceFilter,
    matches_frozen_validation,
)
from app.domain.residual_reversal import ReversalReview
from app.domain.sector_rotation import RotationReview
from app.domain.sentiment_research import SentimentReview
from app.models.research_judgment import ResearchEvidence, ResearchHypothesis
from app.models.research_project import ResearchReference
from app.models.research_synthesis import ResearchConclusion, ResearchEventCandidate
from app.services.auth import write_audit


class ResearchSynthesis:
    def __init__(
        self, projects: ResearchProjects, clock: Callable[[], datetime] = current_time
    ) -> None:
        self.projects = projects
        self.fundamentals = FundamentalResearch(projects)
        self.leading = LeadingMomentumResearch(projects)
        self.recovery = MarketRecoveryResearch(projects)
        self.reversal = ResidualReversalResearch(projects)
        self.sentiment = ShortTermSentimentResearch(projects)
        self.rotation = SectorRotationResearch(projects)
        self.db = projects.db
        self.clock = clock

    def _write_project(self, identifier: UUID) -> str:
        self.projects.require_editor()
        return self.projects.require_project(identifier, lock=True).id

    def _conclusion(self, project_id: str, item: UUID) -> ResearchConclusion:
        row = self.db.scalar(
            select(ResearchConclusion).where(
                ResearchConclusion.project_id == project_id, ResearchConclusion.id == str(item)
            )
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的研究结论。")
        return row

    def _event(self, project_id: str, item: UUID) -> ResearchEventCandidate:
        row = self.db.scalar(
            select(ResearchEventCandidate).where(
                ResearchEventCandidate.project_id == project_id,
                ResearchEventCandidate.id == str(item),
            )
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的事件候选。")
        return row

    def _hypothesis(
        self, project_id: str, hypothesis_id: str, *, lock: bool = False
    ) -> ResearchHypothesis:
        statement = select(ResearchHypothesis).where(
            ResearchHypothesis.project_id == project_id, ResearchHypothesis.id == hypothesis_id
        )
        if lock:
            statement = statement.with_for_update()
        row = self.db.scalar(statement)
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的假设版本。")
        return row

    def _evidence(
        self, project_id: str, ids: list[str], *, lock: bool = False, verify_results: bool = False
    ) -> list[ResearchEvidenceLocator]:
        statement = (
            select(ResearchEvidence, ResearchReference)
            .join(
                ResearchReference,
                and_(
                    ResearchEvidence.project_id == ResearchReference.project_id,
                    ResearchEvidence.reference_id == ResearchReference.id,
                ),
            )
            .where(ResearchEvidence.project_id == project_id, ResearchEvidence.id.in_(ids))
            .order_by(ResearchReference.id, ResearchEvidence.id)
        )
        if lock:
            statement = statement.with_for_update(of=ResearchReference)
        rows = self.db.execute(statement).all()
        if len(rows) != len(ids):
            raise ExecutionNotFoundError("未找到该项目的部分研究证据。")
        sources = {}
        locators = {}
        for entry, reference in rows:
            if reference.id not in sources:
                sources[reference.id] = self.projects.read_reference(
                    reference, verify_result=verify_results
                )
            source = sources[reference.id]
            locators[entry.id] = ResearchEvidenceLocator.model_validate(
                {
                    "id": entry.id,
                    "title": entry.title,
                    "statement": entry.statement,
                    "category": entry.category,
                    "direction": entry.direction,
                    "reference_id": reference.id,
                    "known_at": source.known_at,
                    "source_state": source.state,
                    "operation": source.operation,
                    "run_id": source.run_id,
                    "backtest": source.backtest,
                }
            )
        return [locators[item] for item in ids]

    def _source_blockers(self, evidence: list[ResearchEvidenceLocator]) -> list[str]:
        return [
            f"「{item.title}」的来源当前不可用。"
            for item in evidence
            if item.source_state != "available"
        ]

    def _conclusion_context(
        self, row: ResearchConclusion, *, lock: bool = False, verify_results: bool = False
    ) -> tuple[
        list[ResearchEvidenceLocator],
        list[str],
        FrozenResearchValidation | None,
        list[ResearchEvidenceLocator],
        FrozenFundamentalResearch | None,
        RotationReview | None,
        LeadingReview | None,
        RecoveryReview | None,
        ReversalReview | None,
        SentimentReview | None,
    ]:
        hypothesis = self._hypothesis(row.project_id, row.hypothesis_id, lock=lock)
        plan = (
            FrozenResearchValidation.model_validate(hypothesis.validation_plan)
            if hypothesis.validation_plan is not None
            else None
        )
        evidence = self._evidence(
            row.project_id,
            row.evidence_ids,
            lock=lock,
            verify_results=verify_results
            or row.evidence_level in {"strategy_backtest", "out_of_sample_forward"},
        )
        blockers = self._source_blockers(evidence)
        if all(item.category == "question" for item in evidence):
            blockers.append("待验证问题须与能够支持或反驳判断的证据共同复核。")
        if hypothesis.disposition is not None or utc(hypothesis.expires_at) <= self.clock():
            blockers.append("关联假设版本已到期、证伪或被取代。")
        results = []
        if row.evidence_level == "out_of_sample_forward":
            if plan is None:
                blockers.append("该证据层次须关联已登记样本外或前向验证计划的假设。")
            else:
                results = [
                    item
                    for item in evidence
                    if item.direction == "support"
                    and item.category != "question"
                    and item.source_state == "available"
                    and item.backtest is not None
                    and matches_frozen_validation(plan, utc(hypothesis.created_at), item.backtest)
                ]
                if not results:
                    blockers.append(
                        "请关联匹配冻结版本、参数、验证期和信号时点的真实归档行情回测支持证据。"
                    )
        fundamental = (
            FrozenFundamentalResearch.model_validate(hypothesis.fundamental_research)
            if hypothesis.fundamental_research
            else None
        )
        rotation = (
            self.rotation.review(
                row.project_id,
                RotationReview.model_validate(hypothesis.rotation_summary),
                verify=verify_results,
            )
            if hypothesis.rotation_summary
            else None
        )
        leading = (
            self.leading.review(
                row.project_id,
                LeadingReview.model_validate(hypothesis.leading_summary),
                verify=verify_results,
            )
            if hypothesis.leading_summary
            else None
        )
        recovery = (
            self.recovery.review(
                row.project_id,
                RecoveryReview.model_validate(hypothesis.recovery_summary),
                verify=verify_results,
            )
            if hypothesis.recovery_summary
            else None
        )
        reversal = (
            self.reversal.review(
                row.project_id,
                ReversalReview.model_validate(hypothesis.reversal_summary),
                verify=verify_results,
            )
            if hypothesis.reversal_summary
            else None
        )
        sentiment = (
            self.sentiment.review(
                row.project_id,
                SentimentReview.model_validate(hypothesis.sentiment_summary),
                verify=verify_results,
            )
            if hypothesis.sentiment_summary
            else None
        )
        return (
            evidence,
            blockers,
            plan,
            results,
            fundamental,
            rotation,
            leading,
            recovery,
            reversal,
            sentiment,
        )

    @staticmethod
    def _read_review(row: ResearchConclusion | ResearchEventCandidate) -> ResearchReviewRead | None:
        if row.reviewed_at is None:
            return None
        return ResearchReviewRead.model_validate(
            {
                "decision": row.decision,
                "reason": row.review_reason,
                "reviewed_at": utc(row.reviewed_at),
                "reviewer_id": row.reviewed_by,
            }
        )

    def _read_conclusion(
        self, row: ResearchConclusion, successor_id: str | None
    ) -> ResearchConclusionRead:
        status = row.decision or "pending"
        if row.superseded_by_id is not None:
            status = "superseded"
        if row.invalidated_at is not None:
            status = "invalidated"
        return ResearchConclusionRead.model_validate(
            {
                "id": row.id,
                "title": row.title,
                "summary": row.summary,
                "scope": row.scope,
                "invalidation_condition": row.invalidation_condition,
                "hypothesis_id": row.hypothesis_id,
                "evidence_level": row.evidence_level,
                "evidence_ids": row.evidence_ids,
                "predecessor_id": row.predecessor_id,
                "version": row.version,
                "created_at": utc(row.created_at),
                "status": status,
                "review": self._read_review(row),
                "successor_id": successor_id,
                "superseded_by_id": row.superseded_by_id,
                "superseded_at": utc(row.superseded_at) if row.superseded_at else None,
                "invalidated_at": utc(row.invalidated_at) if row.invalidated_at else None,
                "invalidation_reason": row.invalidation_reason,
            }
        )

    def _read_event(self, row: ResearchEventCandidate) -> ResearchEventRead:
        return ResearchEventRead.model_validate(
            {
                "id": row.id,
                "title": row.title,
                "event_type": row.event_type,
                "entities": row.entities,
                "published_on": row.published_on,
                "fact_ids": row.fact_ids,
                "assessment": row.assessment,
                "created_at": utc(row.created_at),
                "available_at": utc(row.available_at),
                "status": row.decision or "pending",
                "review": self._read_review(row),
            }
        )

    def _successor(self, row: ResearchConclusion) -> str | None:
        return self.db.scalar(
            select(ResearchConclusion.id).where(
                ResearchConclusion.project_id == row.project_id,
                ResearchConclusion.predecessor_id == row.id,
            )
        )

    def _conclusion_detail(
        self, row: ResearchConclusion, *, lock: bool = False, verify_results: bool = False
    ) -> ResearchConclusionDetail:
        (
            evidence,
            blockers,
            plan,
            results,
            fundamental,
            rotation,
            leading,
            recovery,
            reversal,
            sentiment,
        ) = self._conclusion_context(row, lock=lock, verify_results=verify_results)
        result = self._read_conclusion(row, self._successor(row))
        return ResearchConclusionDetail(
            **result.model_dump(),
            evidence=evidence,
            review_blockers=blockers,
            validation_results=results,
            fundamental_review=self.fundamentals.review(
                row.project_id, fundamental, verify=verify_results
            ),
            rotation_review=rotation,
            leading_review=leading,
            recovery_review=recovery,
            reversal_review=reversal,
            sentiment_review=sentiment,
            validation_plan=plan if result.evidence_level == "out_of_sample_forward" else None,
        )

    def _event_detail(self, row: ResearchEventCandidate) -> ResearchEventDetail:
        evidence = self._evidence(row.project_id, row.fact_ids)
        return ResearchEventDetail(
            **self._read_event(row).model_dump(),
            facts=evidence,
            review_blockers=self._source_blockers(evidence),
        )

    def get_conclusion(
        self, identifier: UUID, item: UUID, *, lock: bool = False, verify_results: bool = False
    ) -> ResearchConclusionDetail:
        project = self.projects.require_project(identifier, lock=lock)
        return self._conclusion_detail(
            self._conclusion(project.id, item), lock=lock, verify_results=verify_results
        )

    def get_event(self, identifier: UUID, item: UUID) -> ResearchEventDetail:
        project = self.projects.require_project(identifier)
        return self._event_detail(self._event(project.id, item))

    def list_conclusions(
        self,
        identifier: UUID,
        cursor: UUID | None,
        evidence_level: ResearchEvidenceFilter | None = None,
    ) -> ResearchConclusionPage:
        project = self.projects.require_project(identifier)
        query = select(ResearchConclusion).where(
            ResearchConclusion.project_id == project.id,
            ResearchConclusion.id > str(cursor or ""),
        )
        if evidence_level == "unclassified":
            query = query.where(ResearchConclusion.evidence_level.is_(None))
        elif evidence_level is not None:
            query = query.where(ResearchConclusion.evidence_level == evidence_level)
        rows = self.db.scalars(query.order_by(ResearchConclusion.id).limit(PAGE_SIZE + 1)).all()
        successors = {
            predecessor: successor
            for predecessor, successor in self.db.execute(
                select(ResearchConclusion.predecessor_id, ResearchConclusion.id).where(
                    ResearchConclusion.project_id == project.id,
                    ResearchConclusion.predecessor_id.in_([row.id for row in rows[:PAGE_SIZE]]),
                )
            )
        }
        items = [self._read_conclusion(row, successors.get(row.id)) for row in rows[:PAGE_SIZE]]
        return ResearchConclusionPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def list_events(self, identifier: UUID, cursor: UUID | None) -> ResearchEventPage:
        project = self.projects.require_project(identifier)
        rows = self.db.scalars(
            select(ResearchEventCandidate)
            .where(
                ResearchEventCandidate.project_id == project.id,
                ResearchEventCandidate.id > str(cursor or ""),
            )
            .order_by(ResearchEventCandidate.id)
            .limit(PAGE_SIZE + 1)
        ).all()
        items = [self._read_event(row) for row in rows[:PAGE_SIZE]]
        return ResearchEventPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def add_conclusion(
        self, identifier: UUID, command: ResearchConclusionCreate, key: str
    ) -> ResearchConclusionDetail:
        project_id = self._write_project(identifier)
        fields = command.model_dump(mode="json")
        digest = content_hash(fields)
        lookup = select(ResearchConclusion).where(
            ResearchConclusion.project_id == project_id,
            ResearchConclusion.request_key == key,
        )
        row = self.db.scalar(lookup)
        if row is None:
            self._hypothesis(project_id, str(command.hypothesis_id))
            evidence = self._evidence(project_id, [str(item) for item in command.evidence_ids])
            if {item.direction for item in evidence} != {"support", "oppose"}:
                raise ValueError("结论必须关联至少一条支持和一条反对证据。")
            previous = (
                self._conclusion(project_id, command.predecessor_id)
                if command.predecessor_id
                else None
            )
            if previous is not None and previous.decision is None:
                raise IdempotencyConflictError("请先复核原版本，再起草新版本。")
            new_id = str(uuid4())
            created = self.db.scalar(
                self.projects.insert(ResearchConclusion)
                .values(
                    **fields,
                    id=new_id,
                    project_id=project_id,
                    request_key=key,
                    request_hash=digest,
                    series_id=previous.series_id if previous else new_id,
                    version=previous.version + 1 if previous else 1,
                    created_at=self.clock(),
                )
                .on_conflict_do_nothing()
                .returning(ResearchConclusion.id)
            )
            row = self.db.scalar(lookup)
            if row is None:
                raise IdempotencyConflictError("该版本已有后继，请从最新版本起草。")
            if created is not None:
                self._audit(row, "created", "已登记待复核研究结论。")
        self._check_replay(row.request_hash, digest)
        result = self._conclusion_detail(row)
        self.db.commit()
        return result

    def add_event(
        self, identifier: UUID, command: ResearchEventCreate, key: str
    ) -> ResearchEventDetail:
        project_id = self._write_project(identifier)
        fields = command.model_dump(mode="json")
        digest = content_hash(fields)
        lookup = select(ResearchEventCandidate).where(
            ResearchEventCandidate.project_id == project_id,
            ResearchEventCandidate.request_key == key,
        )
        row = self.db.scalar(lookup)
        if row is None:
            facts = self._evidence(project_id, [str(item) for item in command.fact_ids])
            if any(item.category != "fact" for item in facts):
                raise ValueError("事件事实只能引用已分类为事实的证据。")
            available_at = max(item.known_at for item in facts)
            now = self.clock()
            if command.published_on > min(available_at, now).astimezone(CHINA).date():
                raise ValueError("发布日期不能晚于事实可得日或当前日期。")
            created = self.db.scalar(
                self.projects.insert(ResearchEventCandidate)
                .values(
                    **{**fields, "published_on": command.published_on},
                    id=str(uuid4()),
                    project_id=project_id,
                    request_key=key,
                    request_hash=digest,
                    available_at=available_at,
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["project_id", "request_key"])
                .returning(ResearchEventCandidate.id)
            )
            row = self.db.scalars(lookup).one()
            if created is not None:
                self._audit(row, "created", "已登记待处置的人工事件候选。")
        self._check_replay(row.request_hash, digest)
        result = self._event_detail(row)
        self.db.commit()
        return result

    def review_conclusion(
        self, identifier: UUID, item: UUID, command: ResearchReviewCommand
    ) -> ResearchConclusionDetail:
        row = self._conclusion(self._write_project(identifier), item)
        if self._review_pending(row, command):
            now = self.clock()
            if command.decision == "approved":
                _, blockers, _, _, _, _, _, _, _, _ = self._conclusion_context(row, lock=True)
                if blockers:
                    raise IdempotencyConflictError(blockers[0])
                replaced = self.db.scalars(
                    update(ResearchConclusion)
                    .where(
                        ResearchConclusion.project_id == row.project_id,
                        ResearchConclusion.series_id == row.series_id,
                        ResearchConclusion.decision == "approved",
                        ResearchConclusion.superseded_by_id.is_(None),
                        ResearchConclusion.invalidated_at.is_(None),
                    )
                    .values(superseded_by_id=row.id, superseded_at=now)
                    .returning(ResearchConclusion)
                ).one_or_none()
                if replaced is not None:
                    self._audit(
                        replaced, "superseded", "已由新获批版本取代。", {"successor_id": row.id}
                    )
            self._record_review(row, command, now)
        result = self._conclusion_detail(row)
        self.db.commit()
        return result

    def review_event(
        self, identifier: UUID, item: UUID, command: ResearchReviewCommand
    ) -> ResearchEventDetail:
        row = self._event(self._write_project(identifier), item)
        if self._review_pending(row, command):
            if command.decision == "approved":
                blockers = self._source_blockers(
                    self._evidence(row.project_id, row.fact_ids, lock=True)
                )
                if blockers:
                    raise IdempotencyConflictError(blockers[0])
            self._record_review(row, command, self.clock())
        result = self._event_detail(row)
        self.db.commit()
        return result

    def invalidate(self, identifier: UUID, item: UUID, reason: str) -> ResearchConclusionDetail:
        row = self._conclusion(self._write_project(identifier), item)
        if row.invalidation_reason != reason:
            changed = self.db.scalar(
                update(ResearchConclusion)
                .where(
                    ResearchConclusion.id == row.id,
                    ResearchConclusion.decision == "approved",
                    ResearchConclusion.superseded_by_id.is_(None),
                    ResearchConclusion.invalidated_at.is_(None),
                )
                .values(invalidated_at=self.clock(), invalidation_reason=reason)
                .returning(ResearchConclusion.id)
            )
            if changed is None:
                raise IdempotencyConflictError("仅可记录当前获批结论的失效。")
            self.db.refresh(row)
            self._audit(row, "invalidated", "已人工确认研究结论失效。")
        result = self._conclusion_detail(row)
        self.db.commit()
        return result

    @staticmethod
    def _check_replay(previous: str, digest: str) -> None:
        if previous != digest:
            raise IdempotencyConflictError("该请求编号已用于不同的研究记录。")

    @staticmethod
    def _review_pending(
        row: ResearchConclusion | ResearchEventCandidate, command: ResearchReviewCommand
    ) -> bool:
        if row.decision is None:
            return True
        if row.decision == command.decision and row.review_reason == command.reason:
            return False
        raise IdempotencyConflictError("该记录已经人工复核。")

    def _record_review(
        self,
        row: ResearchConclusion | ResearchEventCandidate,
        command: ResearchReviewCommand,
        now: datetime,
    ) -> None:
        model = type(row)
        changed = self.db.scalar(
            update(model)
            .where(
                model.id == row.id,
                model.decision.is_(None),
            )
            .values(
                decision=command.decision,
                review_reason=command.reason,
                reviewed_at=now,
                reviewed_by=self.projects.owner,
            )
            .returning(model.id)
        )
        if changed is None:
            raise IdempotencyConflictError("该记录已人工复核，请刷新。")
        self.db.refresh(row)
        self._audit(row, command.decision, "已记录人工复核。")

    def _audit(
        self,
        row: ResearchConclusion | ResearchEventCandidate,
        action: str,
        summary: str,
        details: dict[str, str] | None = None,
    ) -> None:
        resource = (
            "research_conclusion" if isinstance(row, ResearchConclusion) else "research_event"
        )
        write_audit(
            self.db,
            f"{resource}.{action}",
            type(row).__name__,
            summary,
            self.projects.owner,
            row.id,
            {"project_id": row.project_id, **(details or {})},
        )
