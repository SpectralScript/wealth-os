"""管理主观判断的封存边界、冻结材料及平行研究复算。"""

from collections.abc import Callable
from datetime import date, datetime, time
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy import select, update

from app.application.program_runs import ExecutionNotFoundError
from app.application.research_judgments import ResearchJudgments, current_time
from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_fusion import (
    FusionBatch,
    FusionCaseInput,
    FusionCaseRead,
    FusionCreate,
    FusionEvidenceRead,
    FusionJudgment,
    FusionJudgmentRead,
    FusionReplay,
    FusionStudyDetail,
    FusionStudyPage,
    FusionStudyRead,
)
from app.domain.research_judgments import CHINA
from app.infrastructure.wealth_quant.research_fusion import evaluate_fusion
from app.models.research_fusion import FusionCase, FusionStudy
from app.services.auth import write_audit

PAGE_SIZE = 12
MAX_CASES = 200


def china_date(at: datetime) -> date:
    return at.astimezone(CHINA).date()


def entry_on(day: date) -> datetime:
    return datetime.combine(day, time(9, 30), CHINA)


class ResearchFusion:
    """同一项目内按研究加写锁，防止录入与封存交错。"""

    def __init__(self, projects: ResearchProjects, clock: Callable[[], datetime] = current_time):
        self.projects, self.db, self.clock = projects, projects.db, clock

    def _study(self, project: str, study_id: UUID, *, lock: bool = False) -> FusionStudy:
        match = (FusionStudy.project_id == project, FusionStudy.id == str(study_id))
        query = (
            update(FusionStudy)
            .where(*match)
            .values(sealed_at=FusionStudy.sealed_at)
            .returning(FusionStudy)
            if lock
            else select(FusionStudy).where(*match)
        )
        row = self.db.scalar(query)
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的融合研究。")
        return row

    def _cases(self, row: FusionStudy) -> list[FusionCase]:
        return list(
            self.db.scalars(
                select(FusionCase).where(FusionCase.study_id == row.id).order_by(FusionCase.case_id)
            )
        )

    def _audit(self, row: FusionStudy, action: str, summary: str, **details: object) -> None:
        write_audit(
            self.db,
            f"research_fusion.{action}",
            "FusionStudy",
            summary,
            self.projects.owner,
            row.id,
            {"project_id": row.project_id, **details},
        )

    def _read(self, row: FusionStudy, plan: FusionCreate) -> FusionStudyRead:
        return FusionStudyRead(
            id=UUID(row.id),
            title=plan.title,
            hypothesis_id=plan.hypothesis_id,
            hypothesis_title=row.hypothesis_title,
            strategy=plan.strategy,
            mode=plan.mode,
            created_at=utc(row.created_at),
            sealed_at=utc(row.sealed_at) if row.sealed_at else None,
            result_origin=row.result_origin,  # type: ignore[arg-type]
            start=plan.calendar[0],
            end=plan.calendar[-1],
        )

    def list(self, identifier: UUID, cursor: UUID | None) -> FusionStudyPage:
        project = self.projects.require_project(identifier).id
        rows = list(
            self.db.scalars(
                select(FusionStudy)
                .where(FusionStudy.project_id == project, FusionStudy.id > str(cursor or ""))
                .order_by(FusionStudy.id)
                .limit(PAGE_SIZE + 1)
            )
        )
        items = tuple(
            self._read(row, FusionCreate.model_validate(row.plan)) for row in rows[:PAGE_SIZE]
        )
        return FusionStudyPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def _detail(self, row: FusionStudy) -> FusionStudyDetail:
        plan = FusionCreate.model_validate(row.plan)
        cases = self._cases(row)
        need = {UUID(item.source_id) for item in cases}
        need.update(UUID(item["id"]) for case in cases for item in case.evidence)
        if row.result_evidence_id:
            need.add(UUID(row.result_evidence_id))
        sources = self.projects.evidence_sources(row.project_id, tuple(need), verify=True)
        states = {key: value[1].state == "available" for key, value in sources.items()}
        blind = plan.mode == "blind" and row.sealed_at is None
        now = self.clock()
        views = []
        for case in cases:
            spec = FusionCaseInput.model_validate(case.payload)
            evidence = tuple(
                FusionEvidenceRead.model_validate(
                    {
                        **item,
                        "available": states[UUID(item["id"])],
                        **(
                            {
                                "id": None,
                                "reference_id": None,
                                "reference_title": None,
                                "known_at": None,
                            }
                            if blind
                            else {}
                        ),
                    }
                )
                for item in case.evidence
            )
            state: Literal["awaiting", "late", "recorded", "missing"] = (
                "recorded"
                if case.recorded_at
                else "missing"
                if row.sealed_at
                else "late"
                if plan.mode == "forward" and now >= spec.decision_until
                else "awaiting"
            )
            views.append(
                FusionCaseRead(
                    case_id=case.case_id,
                    title=spec.title,
                    evidence=evidence,
                    state=state,
                    judgment=FusionJudgmentRead.model_validate(
                        {**case.judgment, "recorded_at": utc(case.recorded_at)}
                    )
                    if case.judgment and case.recorded_at
                    else None,
                    formed_at=None if blind else spec.formed_at,
                    decision_until=None if blind else spec.decision_until,
                    quant_known_at=spec.quant_known_at if row.sealed_at else None,
                    cohort_evidence_id=UUID(case.source_id) if row.sealed_at else None,
                    quant_selected=spec.quant_selected if row.sealed_at else None,
                    risk_veto=spec.risk_veto if row.sealed_at else None,
                    risk_veto_reason=spec.risk_veto_reason if row.sealed_at else None,
                )
            )
        return FusionStudyDetail.model_validate(
            {
                **self._read(row, plan).model_dump(),
                "universe": plan.universe,
                "quant_rule": plan.quant_rule if row.sealed_at else None,
                "human_protocol": plan.human_protocol,
                "execution_costs": plan.execution_costs,
                "calendar": () if blind else plan.calendar,
                "horizon": plan.horizon,
                "cases": views,
                "report": row.report,
                "fingerprint": row.fingerprint,
                "result_evidence_id": row.result_evidence_id,
                "sources_available": all(states.values()),
            }
        )

    def get(self, identifier: UUID, study: UUID) -> FusionStudyDetail:
        return self._detail(self._study(self.projects.require_project(identifier).id, study))

    def freeze(self, identifier: UUID, command: FusionCreate, key: str) -> FusionStudyRead:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        native = command.model_dump(mode="json")
        digest = content_hash(native)
        query = select(FusionStudy).filter_by(project_id=project, request_key=key)
        row = self.db.scalar(query)
        if row is None:
            now = self.clock()
            hypothesis = ResearchJudgments(self.projects, self.clock).get_hypothesis(
                identifier, command.hypothesis_id
            )
            if hypothesis.status != "active":
                raise ValueError("请为融合研究选择当前有效的假设版本。")
            if command.mode == "forward" and (
                command.calendar[0] <= china_date(now)
                or entry_on(command.calendar[-command.horizon]) > hypothesis.expires_at
            ):
                raise ValueError("前向方案须在首个交易日前登记，且判断窗口须落在假设有效期内。")
            if command.mode == "blind" and command.calendar[-1] >= china_date(now):
                raise ValueError("历史盲测须使用已经结束的会话。")
            created = self.db.scalar(
                self.projects.insert(FusionStudy)
                .values(
                    id=str(uuid4()),
                    project_id=project,
                    hypothesis_id=str(command.hypothesis_id),
                    request_key=key,
                    plan_hash=digest,
                    plan=native,
                    hypothesis_title=hypothesis.title,
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["project_id", "request_key"])
                .returning(FusionStudy.id)
            )
            row = self.db.scalars(query).one()
            if created:
                self._audit(row, "freeze", "冻结融合研究方案。")
        if row.plan_hash != digest:
            raise IdempotencyConflictError("该请求已用于另一份融合方案。")
        self.db.commit()
        return self._read(row, command)

    def register(self, identifier: UUID, study: UUID, command: FusionBatch) -> FusionStudyDetail:
        self.projects.require_editor()
        project = self.projects.require_project(identifier).id
        row = self._study(project, study, lock=True)
        plan = FusionCreate.model_validate(row.plan)
        cases = command.cases
        existing = {case.case_id: case for case in self._cases(row)}
        keys = {case.case_id for case in cases}
        if len(keys) != len(cases) or len(keys | existing.keys()) > MAX_CASES:
            raise ValueError("同一研究最多登记两百个唯一观察。")
        if all(
            (same := existing.get(case.case_id)) is not None
            and same.payload == case.model_dump(mode="json")
            and same.source_id == str(command.source_id)
            for case in cases
        ):
            self.db.commit()
            return self._detail(row)
        if row.sealed_at or keys & existing.keys() or (plan.mode == "blind" and existing):
            raise IdempotencyConflictError("当前研究的观察已经冻结。")
        now = self.clock()
        if plan.mode == "forward" and (
            ResearchJudgments(self.projects, self.clock)
            .get_hypothesis(identifier, plan.hypothesis_id)
            .status
            != "active"
        ):
            raise IdempotencyConflictError("该假设版本已失效，停止登记新观察。")
        evidence = self.projects.evidence_sources(
            project,
            (command.source_id, *(key for case in cases for key in case.evidence_ids)),
            verify=True,
        )
        fact, batch_source = evidence[command.source_id]
        if (
            fact.category != "fact"
            or batch_source.state != "available"
            or utc(batch_source.known_at) > now
            or fact.effective_on is not None
            and fact.effective_on > china_date(now)
        ):
            raise ValueError("观察母集须关联当前可用的事实来源。")
        slots = {day: i for i, day in enumerate(plan.calendar)}
        for case in cases:
            formed = china_date(case.formed_at)
            position = slots.get(formed)
            if (
                position is None
                or position >= len(slots) - plan.horizon
                or not entry_on(formed) <= case.formed_at < case.decision_until
                or case.decision_until > entry_on(plan.calendar[position + 1])
                or not case.quant_known_at <= case.formed_at <= now
                or plan.mode == "forward"
                and now >= case.decision_until
            ):
                raise ValueError("请核对形成会话、量化证据时点及下一开盘前的判断截止。")
            snapshots = []
            for key in case.evidence_ids:
                item, source = evidence[key]
                if (
                    source.kind == "quant"
                    or source.state != "available"
                    or utc(source.known_at) > case.formed_at
                    or item.effective_on is not None
                    and item.effective_on > formed
                ):
                    raise ValueError("独立审查材料须在形成时已可知且是当前可用的非量化来源。")
                snapshots.append(
                    {
                        "id": str(key),
                        "category": item.category,
                        "direction": item.direction,
                        "title": item.title,
                        "statement": item.statement,
                        "reference_id": str(source.id),
                        "reference_title": source.title,
                        "known_at": utc(source.known_at).isoformat(),
                        "lag_minutes": int(
                            (case.formed_at - utc(source.known_at)).total_seconds() // 60
                        ),
                    }
                )
            if not any(item["category"] == "fact" for item in snapshots):
                raise ValueError("每项观察至少需要一条已分类为事实的证据。")
            self.db.add(
                FusionCase(
                    study_id=row.id,
                    case_id=case.case_id,
                    source_id=str(command.source_id),
                    payload=case.model_dump(mode="json"),
                    evidence=snapshots,
                )
            )
        self._audit(row, "register", "冻结融合研究观察和可见材料。", count=len(cases))
        self.db.commit()
        return self._detail(row)

    def judge(
        self, identifier: UUID, study: UUID, case_id: str, judgment: FusionJudgment
    ) -> FusionStudyDetail:
        self.projects.require_editor()
        row = self._study(self.projects.require_project(identifier).id, study, lock=True)
        case = self.db.get(FusionCase, (row.id, case_id))
        if case is None:
            raise ExecutionNotFoundError("未找到该研究中的观察。")
        decision = judgment.model_dump(mode="json")
        if case.judgment is not None:
            if case.judgment != decision:
                raise IdempotencyConflictError("独立判断已封存，请保留原记录。")
            self.db.commit()
            return self._detail(row)
        if row.sealed_at:
            raise IdempotencyConflictError("研究已封存，无法追加判断。")
        plan = FusionCreate.model_validate(row.plan)
        now = self.clock()
        spec = FusionCaseInput.model_validate(case.payload)
        if plan.mode == "forward" and now >= spec.decision_until:
            raise IdempotencyConflictError("判断窗口已截止，保留缺席记录。")
        sources = self.projects.evidence_sources(
            row.project_id, (UUID(case.source_id), *spec.evidence_ids), verify=True
        )
        usable = {
            key: fact for key, (fact, source) in sources.items() if source.state == "available"
        }
        if judgment.audit.authenticity.status == "supported":
            corroboration = {
                urlsplit(source.uri).path if source.kind == "zotero" and source.uri else source.uri
                for key, (fact, source) in sources.items()
                if key in spec.evidence_ids and fact.category == "fact" and key in usable
            }
            if len(corroboration) < 2:
                raise ValueError("确认真实性须至少有两个不同来源的可用事实。")
        if judgment.decision == "include" and (
            len(usable) != len(sources)
            or judgment.audit.source.status != "supported"
            or judgment.audit.authenticity.status != "supported"
            or any(finding["status"] == "contradicted" for finding in decision["audit"].values())
        ):
            raise ValueError("纳入独立方案需要来源及真实性通过，且当前材料可用、无明确反证。")
        case.judgment = decision
        case.recorded_at = now
        self._audit(
            row, "judge", "记录并锁定独立主观判断。", case_id=case_id, decision=judgment.decision
        )
        self.db.commit()
        return self._detail(row)

    def seal(self, identifier: UUID, study: UUID) -> FusionStudyDetail:
        self.projects.require_editor()
        row = self._study(self.projects.require_project(identifier).id, study, lock=True)
        if row.sealed_at is None:
            plan = FusionCreate.model_validate(row.plan)
            cases = self._cases(row)
            now = self.clock()
            if not cases:
                raise ValueError("须先登记研究观察。")
            if plan.mode == "blind" and any(case.recorded_at is None for case in cases):
                raise IdempotencyConflictError("请完成所有盲审，可以登记暂缓。")
            if plan.mode == "forward" and now < entry_on(plan.calendar[-plan.horizon]):
                raise IdempotencyConflictError("前向观察期尚未结束。")
            row.sealed_at = now
            self._audit(row, "seal", "封存主观和量化的独立记录，允许归因复算。")
        self.db.commit()
        return self._detail(row)

    def replay(self, identifier: UUID, study: UUID, packet: FusionReplay) -> FusionStudyDetail:
        self.projects.require_editor()
        row = self._study(self.projects.require_project(identifier).id, study, lock=True)
        if row.sealed_at is None:
            raise IdempotencyConflictError("须先封存判断，再登记收益与成交。")
        cases = self._cases(row)
        raw = packet.model_dump(mode="json")
        fingerprint = content_hash(
            {
                "plan": row.plan_hash,
                "cases": [
                    (
                        case.payload,
                        case.evidence,
                        case.judgment,
                        utc(case.recorded_at).isoformat() if case.recorded_at else None,
                        case.source_id,
                    )
                    for case in cases
                ],
                "outcomes": raw,
            }
        )
        if row.fingerprint:
            if row.fingerprint != fingerprint:
                raise IdempotencyConflictError("复算结果已冻结，请登记新研究以更换样本。")
            self.db.commit()
            return self._detail(row)
        fact, source = self.projects.evidence_source(
            row.project_id, packet.evidence_id, verify=True
        )
        if (
            packet.as_of > self.clock()
            or fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > packet.as_of
            or fact.effective_on
            and fact.effective_on > china_date(packet.as_of)
        ):
            raise ValueError("复算须关联截止时已可知且当前可用的同项目事实。")
        plan = FusionCreate.model_validate(row.plan)
        report = evaluate_fusion(
            plan,
            packet,
            [
                (
                    FusionCaseInput.model_validate(case.payload),
                    FusionJudgment.model_validate(case.judgment) if case.judgment else None,
                )
                for case in cases
            ],
        )
        row.fingerprint = fingerprint
        row.packet = raw
        row.report = report.model_dump(mode="json")
        row.result_origin = packet.origin
        row.result_evidence_id = str(packet.evidence_id)
        self._audit(
            row, "evaluate", "完成三组纸面对照。", fingerprint=fingerprint, engine=report.version
        )
        self.db.commit()
        return self._detail(row)

    def inputs(self, identifier: UUID, study: UUID) -> FusionReplay:
        row = self._study(self.projects.require_project(identifier).id, study)
        if row.packet is None:
            raise ExecutionNotFoundError("该研究暂无冻结的复算输入。")
        return FusionReplay.model_validate(row.packet)
