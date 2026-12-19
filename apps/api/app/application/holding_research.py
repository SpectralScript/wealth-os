"""在项目内冻结候选与回放，隔离确认资料和成交后的收益。"""

from collections.abc import Callable
from datetime import datetime, time
from uuid import UUID, uuid4

from sqlalchemy import select, update

from app.application.program_runs import ExecutionNotFoundError
from app.application.research_judgments import ResearchJudgments, current_time
from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.holding_research import (
    HoldingCohortInput,
    HoldingCreate,
    HoldingInputs,
    HoldingReplayInput,
    HoldingReportRead,
    HoldingStudyDetail,
    HoldingStudyPage,
    HoldingStudyRead,
)
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import CHINA
from app.infrastructure.wealth_quant.holding_research import evaluate_holding, freeze_policy
from app.models.holding_study import HoldingObservation, HoldingStudy
from app.services.auth import write_audit

PAGE_SIZE = 12


class HoldingResearch:
    def __init__(self, projects: ResearchProjects, clock: Callable[[], datetime] = current_time):
        self.projects, self.db, self.clock = projects, projects.db, clock

    def _row(self, project: str, study: UUID, *, lock: bool = False) -> HoldingStudy:
        query = select(HoldingStudy).filter_by(project_id=project, id=str(study))
        if lock and self.db.get_bind().dialect.name == "sqlite":
            # SQLite 无行锁，提前取得写事务以串行处理观察与最终归档。
            self.db.execute(
                update(HoldingStudy)
                .where(HoldingStudy.project_id == project, HoldingStudy.id == str(study))
                .values(candidate_count=HoldingStudy.candidate_count)
            )
        row = self.db.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的多周期持有研究。")
        return row

    def _audit(self, row: HoldingStudy, event: str, message: str, **details: object) -> None:
        write_audit(
            self.db,
            f"holding_research.{event}",
            "HoldingStudy",
            message,
            self.projects.owner,
            row.id,
            {"project_id": row.project_id, **details},
        )

    def _read(self, row: HoldingStudy) -> HoldingStudyRead:
        return HoldingStudyRead.model_validate(
            {
                **row.definition,
                "id": row.id,
                "hypothesis_title": row.hypothesis_title,
                "created_at": utc(row.created_at),
                "candidate_count": row.candidate_count,
                "cohort_frozen_at": utc(row.cohort_frozen_at) if row.cohort_frozen_at else None,
                "cohort_evidence_id": row.cohort_evidence_id,
                "evaluated_at": utc(row.evaluated_at) if row.evaluated_at else None,
                "origin": row.origin,
            }
        )

    def _detail(self, row: HoldingStudy) -> HoldingStudyDetail:
        observed = (
            self.latest_observation(row) if row.definition.get("design") == "prospective" else None
        )
        active = observed if row.report is None else None
        result_id = active.evidence_id if active else row.result_evidence_id
        packet = active.packet if active else row.packet
        sources = [UUID(key) for key in (row.cohort_evidence_id, result_id) if key]
        if observed:
            sources.extend(
                UUID(key)
                for key in self.db.scalars(
                    select(HoldingObservation.evidence_id).where(
                        HoldingObservation.holding_id == row.id
                    )
                )
            )
        if packet:
            sources.extend(UUID(item["evidence_id"]) for item in packet["confirmations"])
        current = self.projects.evidence_sources(row.project_id, tuple(sources), verify=True)
        return HoldingStudyDetail.model_validate(
            {
                **self._read(row).model_dump(),
                "cohort": row.cohort,
                "result_evidence_id": result_id,
                "source_available": all(
                    source.state == "available" for _, source in current.values()
                )
                if sources
                else None,
                "report": active.report if active else row.report,
                "fingerprint": active.fingerprint if active else row.fingerprint,
                "origin": "project_evidence" if active else row.origin,
                "observation_revision": active.revision if active else None,
                "observed_through": packet["as_of"] if packet else None,
            }
        )

    def list(self, identifier: UUID, cursor: UUID | None) -> HoldingStudyPage:
        project = self.projects.require_project(identifier).id
        rows = list(
            self.db.scalars(
                select(HoldingStudy)
                .where(HoldingStudy.project_id == project, HoldingStudy.id > str(cursor or ""))
                .order_by(HoldingStudy.id)
                .limit(PAGE_SIZE + 1)
            )
        )
        views = tuple(self._read(row) for row in rows[:PAGE_SIZE])
        return HoldingStudyPage(
            items=views, next_cursor=views[-1].id if len(rows) > PAGE_SIZE else None
        )

    def get(self, identifier: UUID, study: UUID) -> HoldingStudyDetail:
        return self._detail(self._row(self.projects.require_project(identifier).id, study))

    def inputs(self, identifier: UUID, study: UUID) -> HoldingInputs:
        row = self._row(self.projects.require_project(identifier).id, study)
        if row.cohort is None:
            raise ExecutionNotFoundError("尚未登记候选母集。")
        observation = self.latest_observation(row) if row.packet is None else None
        return HoldingInputs.model_validate(
            {"cohort": row.cohort, "replay": observation.packet if observation else row.packet}
        )

    def latest_observation(self, row: HoldingStudy) -> HoldingObservation | None:
        return self.db.scalar(
            select(HoldingObservation)
            .where(HoldingObservation.holding_id == row.id)
            .order_by(HoldingObservation.revision.desc())
            .limit(1)
        )

    def observation(self, row: HoldingStudy, fingerprint: str) -> HoldingObservation | None:
        return self.db.scalar(
            select(HoldingObservation).filter_by(
                holding_id=row.id,
                fingerprint=fingerprint,
            )
        )

    def freeze(self, identifier: UUID, command: HoldingCreate, key: str) -> HoldingStudyRead:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        digest = content_hash(command.model_dump(mode="json"))
        query = select(HoldingStudy).filter_by(project_id=project, request_key=key)
        row = self.db.scalar(query)
        if row is None:
            now = utc(self.clock())
            hypothesis = ResearchJudgments(self.projects, self.clock).get_hypothesis(
                identifier, command.hypothesis_id
            )
            if hypothesis.status != "active":
                raise ValueError("请关联当前有效的研究假设版本。")
            definition = freeze_policy(command).model_dump(mode="json")
            inserted = self.db.scalar(
                self.projects.insert(HoldingStudy)
                .values(
                    id=str(uuid4()),
                    project_id=project,
                    hypothesis_id=str(command.hypothesis_id),
                    hypothesis_title=hypothesis.title,
                    request_key=key,
                    request_hash=digest,
                    definition=definition,
                    created_at=now,
                    candidate_count=0,
                )
                .on_conflict_do_nothing(index_elements=["project_id", "request_key"])
                .returning(HoldingStudy.id)
            )
            row = self.db.scalars(query).one()
            if inserted:
                self._audit(row, "freeze", "冻结确认与多周期持有研究。")
        if row.request_hash != digest:
            raise IdempotencyConflictError("该请求已用于另一份持有研究方案。")
        self.db.commit()
        return self._read(row)

    def check_sources(self, project: str, references: tuple[tuple[UUID, datetime], ...]) -> None:
        sources = self.projects.evidence_sources(
            project, tuple(key for key, _ in references), verify=True
        )
        for identifier, cutoff in references:
            fact, source = sources[identifier]
            if (
                fact.category != "fact"
                or source.state != "available"
                or utc(source.known_at) > cutoff
                or fact.effective_on is not None
                and fact.effective_on > cutoff.astimezone(CHINA).date()
            ):
                raise ValueError("候选、确认和复算均须关联对应时点可知且当前可用的项目事实。")

    def register(
        self, identifier: UUID, study: UUID, cohort: HoldingCohortInput
    ) -> HoldingStudyDetail:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        row = self._row(project, study)
        raw = cohort.model_dump(mode="json")
        if row.cohort is not None:
            if row.cohort != raw:
                raise IdempotencyConflictError("候选母集已冻结，请登记新研究以更换候选。")
            return self._detail(row)
        now = utc(self.clock())
        calendar = cohort.calendar
        slots = {day: index for index, day in enumerate(calendar)}
        definition = HoldingCreate.model_validate(row.definition)
        created = utc(row.created_at)
        if (
            cohort.as_of > now
            or calendar != tuple(sorted(slots))
            or len({item.case_id for item in cohort.candidates}) != len(cohort.candidates)
            or any(
                item.discovered_at > cohort.as_of
                or item.discovered_at.astimezone(CHINA).date() not in slots
                for item in cohort.candidates
            )
        ):
            raise ValueError("候选编号须唯一，发现时点须匹配固定日历及快照截止。")
        if definition.design == "prospective" and any(
            item.discovered_at < created
            or (
                (position := slots[item.discovered_at.astimezone(CHINA).date()]) + 1
                >= len(calendar)
                or now >= datetime.combine(calendar[position + 1], time(9, 30), CHINA)
            )
            for item in cohort.candidates
        ):
            raise ValueError("前向候选须在方案登记后发现，且在其下一开盘前冻结。")
        self.check_sources(project, ((cohort.evidence_id, cohort.as_of),))
        saved = self.db.scalar(
            update(HoldingStudy)
            .where(HoldingStudy.id == row.id, HoldingStudy.candidate_count == 0)
            .values(
                cohort=raw,
                candidate_count=len(cohort.candidates),
                cohort_evidence_id=str(cohort.evidence_id),
                cohort_frozen_at=now,
            )
            .returning(HoldingStudy.id)
        )
        if saved:
            self._audit(row, "register", "锁定候选母集与日历。", candidates=len(cohort.candidates))
        self.db.commit()
        result = self._row(project, study)
        if result.cohort != raw:
            raise IdempotencyConflictError("已经登记另一组候选。")
        return self._detail(result)

    def evaluate(
        self, identifier: UUID, study: UUID, packet: HoldingReplayInput
    ) -> HoldingStudyDetail:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        row = self._row(project, study, lock=True)
        if row.cohort is None or row.cohort_frozen_at is None:
            raise IdempotencyConflictError("请先冻结研究候选。")
        raw = packet.model_dump(mode="json")
        fingerprint = content_hash({"study": row.definition, "cohort": row.cohort, "replay": raw})
        if row.fingerprint:
            if row.fingerprint != fingerprint:
                raise IdempotencyConflictError("回放已冻结，请登记新研究以更换观察资料。")
            return self._detail(row)
        now = utc(self.clock())
        report = self._evaluate_packet(row, packet, now, self.latest_observation(row))
        saved = self.db.scalar(
            update(HoldingStudy)
            .where(HoldingStudy.id == row.id, HoldingStudy.fingerprint.is_(None))
            .values(
                result_evidence_id=str(packet.evidence_id),
                origin=packet.origin,
                evaluated_at=now,
                packet=raw,
                fingerprint=fingerprint,
                report=report.model_dump(mode="json"),
            )
            .returning(HoldingStudy.id)
        )
        if saved:
            self._audit(
                row,
                "evaluate",
                "完成右侧确认及多周期回放。",
                fingerprint=fingerprint,
                version=report.version,
            )
        self.db.commit()
        result = self._row(project, study)
        if result.fingerprint != fingerprint:
            raise IdempotencyConflictError("已有另一组资料完成回放。")
        return self._detail(result)

    def observe(
        self, identifier: UUID, study: UUID, packet: HoldingReplayInput
    ) -> HoldingStudyDetail:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        row = self._row(project, study, lock=True)
        if row.definition.get("design") != "prospective" or packet.origin != "project_evidence":
            raise ValueError("持有观察仅接受前向研究中可核验的项目数据。")
        if row.cohort is None or row.cohort_frozen_at is None:
            raise IdempotencyConflictError("请先冻结研究候选。")
        raw = packet.model_dump(mode="json")
        digest = content_hash({"study": row.definition, "cohort": row.cohort, "replay": raw})
        if self.observation(row, digest):
            return self._detail(row)
        if row.fingerprint is not None:
            raise IdempotencyConflictError("最终回放已冻结。")
        latest = self.latest_observation(row)
        if latest and packet.as_of <= HoldingReplayInput.model_validate(latest.packet).as_of:
            raise IdempotencyConflictError("新的观察截止须晚于上一笔。")
        now = utc(self.clock())
        report = self._evaluate_packet(row, packet, now, latest)
        saved = self.db.scalar(
            self.projects.insert(HoldingObservation)
            .values(
                holding_id=row.id,
                revision=latest.revision + 1 if latest else 1,
                evidence_id=str(packet.evidence_id),
                fingerprint=digest,
                recorded_at=now,
                packet=raw,
                report=report.model_dump(mode="json"),
            )
            .on_conflict_do_nothing()
            .returning(HoldingObservation.revision)
        )
        if saved:
            self._audit(
                row,
                "observe",
                "追加本人持有观察并保留原模拟入场。",
                revision=saved,
                fingerprint=digest,
            )
        elif not self.observation(row, digest):
            raise IdempotencyConflictError("已有新的持有观察，请读取最新记录后继续。")
        self.db.commit()
        return self._detail(row)

    def _evaluate_packet(
        self,
        row: HoldingStudy,
        packet: HoldingReplayInput,
        now: datetime,
        latest: HoldingObservation | None,
    ) -> HoldingReportRead:
        plan = HoldingCreate.model_validate(row.definition)
        cohort = HoldingCohortInput.model_validate(row.cohort)
        if not cohort.as_of <= packet.as_of <= now:
            raise ValueError("回放截止须晚于候选快照且不晚于当前。")
        frozen_at = row.cohort_frozen_at
        if frozen_at is None:
            raise ValueError("缺少候选母集冻结时间，无法核对持有回放。")
        if plan.design == "prospective" and any(
            item.observed_at < utc(frozen_at) for item in packet.confirmations
        ):
            raise ValueError("前向确认须在候选母集冻结后出现。")
        if latest:
            self._check_continuity(row, packet, latest)
        self.check_sources(
            row.project_id,
            (
                (cohort.evidence_id, cohort.as_of),
                (packet.evidence_id, packet.as_of),
                *((item.evidence_id, item.known_at) for item in packet.confirmations),
            ),
        )
        report = evaluate_holding(plan, cohort, packet)
        if latest:
            cases = {case.case_id: case for case in report.cases}
            for previous in HoldingReportRead.model_validate(latest.report).cases:
                if previous.entry is None or previous.entry.filled_at is None:
                    continue
                current = cases[previous.case_id]
                if current.entry != previous.entry:
                    raise IdempotencyConflictError("已登记的模拟入场不得更改。")
                merged = {(item.variant, item.horizon): item.execution for item in current.variants}
                if any(
                    item.execution.exit_at is not None
                    and item.execution.remaining == 0
                    and merged.get((item.variant, item.horizon)) != item.execution
                    for item in previous.variants
                ):
                    raise IdempotencyConflictError("已登记的完整模拟退出不得更改。")
        return report

    def _check_continuity(
        self,
        row: HoldingStudy,
        packet: HoldingReplayInput,
        latest: HoldingObservation,
    ) -> None:
        previous = HoldingReplayInput.model_validate(latest.packet)
        if packet.origin != "project_evidence" or packet.as_of < previous.as_of:
            raise IdempotencyConflictError("需沿用项目数据及上次观察截止。")
        fields = {
            "confirmations": "known_at",
            "feedback": "known_at",
            "instruments": "known_at",
            "daily": "close_known_at",
            "quotes": "known_at",
            "marks": "known_at",
            "queues": "known_at",
        }
        for field, time_key in fields.items():
            known = {
                content_hash(item.model_dump(mode="json")) for item in getattr(previous, field)
            }
            current = {
                content_hash(item.model_dump(mode="json")): getattr(item, time_key)
                for item in getattr(packet, field)
            }
            if known - current.keys() or any(
                current[key] <= previous.as_of for key in current.keys() - known
            ):
                raise IdempotencyConflictError("请保留全部既有资料，并仅补充原截止之后可知的记录。")
        references = self.db.scalars(
            select(HoldingObservation.evidence_id).where(HoldingObservation.holding_id == row.id)
        )
        self.check_sources(row.project_id, tuple((UUID(key), previous.as_of) for key in references))
