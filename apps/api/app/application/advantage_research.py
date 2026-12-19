"""冻结私有研究方案并原子登记一次固定输入与结果。"""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select, update

from app.application.program_runs import ExecutionNotFoundError
from app.application.research_judgments import current_time
from app.application.research_projects import ResearchProjects, utc
from app.domain.advantage_research import (
    AdvantageReportRead,
    AdvantageStudyCreate,
    AdvantageStudyDetail,
    AdvantageStudyPage,
    AdvantageStudyRead,
    AdvantageStudyRunInput,
    EdgeEstimateRead,
    EdgeValidationStatus,
)
from app.domain.execution_identity import content_hash
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import CHINA
from app.infrastructure.wealth_quant.advantage_research import analyze_advantage, native_plan
from app.models.advantage_study import AdvantageStudy
from app.services.auth import write_audit

PAGE_SIZE = 12


class AdvantageResearch:
    def __init__(
        self, projects: ResearchProjects, clock: Callable[[], datetime] = current_time
    ) -> None:
        self.projects, self.db, self.clock = projects, projects.db, clock

    def _row(self, project: str, identifier: UUID) -> AdvantageStudy:
        row = self.db.scalar(
            select(AdvantageStudy).filter_by(project_id=project, id=str(identifier))
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的交易优势研究。")
        return row

    def _read(self, row: AdvantageStudy, available: bool | None) -> AdvantageStudyRead:
        return AdvantageStudyRead.model_validate(
            {
                **row.definition,
                "id": row.id,
                "created_at": utc(row.created_at),
                "evaluated_at": utc(row.evaluated_at) if row.evaluated_at else None,
                "fingerprint": row.fingerprint,
                "origin": row.origin,
                "evidence_id": row.evidence_id,
                "source_available": available,
            }
        )

    def _detail(self, row: AdvantageStudy) -> AdvantageStudyDetail:
        available = None
        if row.evidence_id:
            _, source = self.projects.evidence_source(
                row.project_id, UUID(row.evidence_id), verify=True
            )
            available = source.state == "available"
        read = self._read(row, available)
        report = AdvantageReportRead.model_validate(row.report) if row.report is not None else None
        estimate = None
        if report is not None and report.edge is not None and row.packet is not None:
            sample = report.edge.validation
            validation_status: EdgeValidationStatus = "historical_holdout"
            if sample.known_outcomes == 0 or sample.clusters.confidence_state == "insufficient":
                validation_status = "insufficient"
            elif read.design == "prospective":
                validation_status = "prospective"
            if read.source_available is False:
                validation_status = "source_unavailable"
            elif read.origin == "synthetic":
                validation_status = "synthetic"
            estimate = EdgeEstimateRead(
                as_of=datetime.fromisoformat(row.packet["as_of"]),
                strategy=read.plan.strategy,
                regime=read.plan.regime,
                horizon=read.plan.horizon,
                sample_count=sample.matched,
                known_outcome_count=sample.known_outcomes,
                effective_sample_count=sample.clusters.effective_count
                if sample.known_outcomes
                else None,
                mean_net_return=sample.net_expectancy,
                median_net_return=sample.median_net_return,
                positive_return_ratio=sample.positive_ratio,
                return_quantile_10=sample.return_quantile_10,
                return_quantile_90=sample.return_quantile_90,
                confidence_lower=sample.clusters.confidence_lower,
                confidence_upper=sample.clusters.confidence_upper,
                benchmark_excess_return=sample.benchmark_increment,
                transaction_cost_model=read.plan.costs,
                validation_status=validation_status,
                calculation_version=report.version,
                input_fingerprint=read.fingerprint,
            )
        return AdvantageStudyDetail(**read.model_dump(), report=report, edge_estimate=estimate)

    def list(self, identifier: UUID, cursor: UUID | None) -> AdvantageStudyPage:
        project = self.projects.require_project(identifier).id
        query = select(AdvantageStudy).filter_by(project_id=project)
        if cursor:
            anchor = self._row(project, cursor)
            query = query.where(
                or_(
                    AdvantageStudy.created_at < anchor.created_at,
                    and_(
                        AdvantageStudy.created_at == anchor.created_at,
                        AdvantageStudy.id < anchor.id,
                    ),
                )
            )
        rows = list(
            self.db.scalars(
                query.order_by(AdvantageStudy.created_at.desc(), AdvantageStudy.id.desc()).limit(
                    PAGE_SIZE + 1
                )
            )
        )
        page = rows[:PAGE_SIZE]
        sources = self.projects.evidence_sources(
            project,
            tuple(UUID(row.evidence_id) for row in page if row.evidence_id),
        )
        return AdvantageStudyPage(
            items=[
                self._read(
                    row,
                    sources[UUID(row.evidence_id)][1].state == "available"
                    if row.evidence_id
                    else None,
                )
                for row in page
            ],
            next_cursor=UUID(page[-1].id) if len(rows) > PAGE_SIZE else None,
        )

    def get(self, identifier: UUID, study: UUID) -> AdvantageStudyDetail:
        return self._detail(self._row(self.projects.require_project(identifier).id, study))

    def input(self, identifier: UUID, study: UUID) -> AdvantageStudyRunInput:
        row = self._row(self.projects.require_project(identifier).id, study)
        if row.packet is None:
            raise ExecutionNotFoundError("该方案还没有冻结的研究样本。")
        return AdvantageStudyRunInput.model_validate(row.packet)

    def freeze(
        self, identifier: UUID, command: AdvantageStudyCreate, key: str
    ) -> AdvantageStudyRead:
        self.projects.require_editor()
        project = self.projects.require_project(identifier, lock=True).id
        definition = command.model_dump(mode="json")
        digest = content_hash(definition)
        exists = self.db.scalar(
            select(AdvantageStudy).filter_by(project_id=project, request_key=key)
        )
        if exists is not None:
            if exists.plan_hash != digest:
                raise IdempotencyConflictError("该请求已用于另一份冻结方案。")
            # 重试返回原登记回执，后续结果从详情读取。
            return AdvantageStudyRead.model_validate(
                {
                    **exists.definition,
                    "id": exists.id,
                    "created_at": utc(exists.created_at),
                    "evaluated_at": None,
                    "fingerprint": None,
                    "evidence_id": None,
                    "origin": None,
                    "source_available": None,
                }
            )
        now = self.clock()
        native_plan(command.plan)
        if (
            command.design == "prospective"
            and command.plan.validation_start <= now.astimezone(CHINA).date()
        ):
            raise ValueError("前向方案须在样本外起始日之前冻结。")
        row = AdvantageStudy(
            id=str(uuid4()),
            project_id=project,
            request_key=key,
            plan_hash=digest,
            definition=definition,
            created_at=now,
        )
        self.db.add(row)
        write_audit(
            self.db,
            "freeze",
            "advantage_study",
            "冻结交易优势研究方案",
            self.projects.owner,
            row.id,
        )
        self.db.commit()
        return self._read(row, None)

    def evaluate(
        self, identifier: UUID, study: UUID, packet: AdvantageStudyRunInput
    ) -> AdvantageStudyDetail:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        row = self._row(project, study)
        command = AdvantageStudyCreate.model_validate(row.definition)
        raw = packet.model_dump(mode="json")
        fingerprint = content_hash({"study": row.plan_hash, "input": raw})
        if row.fingerprint:
            if row.fingerprint != fingerprint:
                raise IdempotencyConflictError("该研究已有固定样本。需要新样本时请登记新方案。")
            return self._detail(row)
        now = self.clock()
        fact, source = self.projects.evidence_source(project, packet.evidence_id, verify=True)
        if (
            packet.as_of > now
            or source.state != "available"
            or fact.category != "fact"
            or utc(source.known_at) > packet.as_of
            or (fact.effective_on and fact.effective_on > packet.as_of.astimezone(CHINA).date())
        ):
            raise ValueError("结果须关联计算截止前可知且当前可用的本项目事实。")
        report = analyze_advantage(command.plan, packet)
        saved = self.db.execute(
            update(AdvantageStudy)
            .where(
                AdvantageStudy.id == row.id,
                AdvantageStudy.project_id == project,
                AdvantageStudy.fingerprint.is_(None),
            )
            .values(
                packet=raw,
                report=report.model_dump(mode="json"),
                evaluated_at=now,
                evidence_id=str(packet.evidence_id),
                origin=packet.origin,
                fingerprint=fingerprint,
            )
            .returning(AdvantageStudy.id)
        ).scalar_one_or_none()
        if saved is not None:
            write_audit(
                self.db,
                "evaluate",
                "advantage_study",
                "固定优势研究的样本和结果",
                self.projects.owner,
                row.id,
                {"fingerprint": fingerprint, "engine": report.version},
            )
        self.db.commit()
        result = self._row(project, study)
        if result.fingerprint != fingerprint:
            raise IdempotencyConflictError("已有另一组样本完成登记，请核对研究详情。")
        return self._detail(result)
