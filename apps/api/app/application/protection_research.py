"""在原持有回放上登记退出试验，重新参与关联独立研究。"""

from collections.abc import Callable
from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import select, update

from app.application.holding_research import HoldingResearch
from app.application.program_runs import ExecutionNotFoundError
from app.application.research_judgments import ResearchJudgments, current_time
from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.holding_research import (
    HoldingBarInput,
    HoldingCohortInput,
    HoldingCreate,
    HoldingReplayInput,
    HoldingReportRead,
)
from app.domain.program_run import IdempotencyConflictError
from app.domain.protection_research import (
    ProtectionCreate,
    ProtectionDetail,
    ProtectionPage,
    ProtectionPreset,
    ProtectionReplay,
    ProtectionReportRead,
    ProtectionStudyRead,
    ReentryCreate,
    ReentryRead,
)
from app.domain.research_judgments import CHINA
from app.domain.sentiment_replay import SentimentDailyMarkInput
from app.infrastructure.wealth_quant.protection_research import (
    evaluate_protection,
    native_exit_policy,
    protection_preset,
    reentry_cost,
)
from app.models.holding_study import HoldingStudy
from app.models.protection_study import ProtectionReentry, ProtectionStudy
from app.services.auth import write_audit

PAGE_SIZE = 12


class ProtectionResearch:
    def __init__(self, projects: ResearchProjects, clock: Callable[[], datetime] = current_time):
        self.projects, self.db, self.clock = projects, projects.db, clock
        self.holdings = HoldingResearch(projects, clock)

    def _holding(self, project: str, identifier: UUID) -> HoldingStudy:
        row = self.db.scalar(select(HoldingStudy).filter_by(project_id=project, id=str(identifier)))
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的原持有研究。")
        return row

    def _study(self, project: str, holding: UUID, study: UUID) -> ProtectionStudy:
        row = self.db.scalar(
            select(ProtectionStudy).filter_by(
                project_id=project,
                holding_id=str(holding),
                id=str(study),
            )
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该项目的退出实验。")
        return row

    def _read(self, row: ProtectionStudy) -> ProtectionStudyRead:
        return ProtectionStudyRead.model_validate(
            {
                **row.definition,
                "id": row.id,
                "holding_id": row.holding_id,
                "created_at": utc(row.created_at),
                "evaluated_at": utc(row.evaluated_at) if row.evaluated_at else None,
                "origin": row.origin,
                "evidence_id": row.evidence_id,
            }
        )

    def _detail(self, row: ProtectionStudy) -> ProtectionDetail:
        reentries = list(
            self.db.scalars(
                select(ProtectionReentry)
                .filter_by(protection_id=row.id)
                .order_by(ProtectionReentry.created_at)
            )
        )
        refs = [UUID(item.evidence_id) for item in reentries]
        if row.packet:
            refs.append(UUID(row.packet["evidence_id"]))
            refs.extend(UUID(item["evidence_id"]) for item in row.packet["signals"])
        sources = self.projects.evidence_sources(row.project_id, tuple(refs), verify=True)
        flags = {key: source.state == "available" for key, (_, source) in sources.items()}
        original = (
            self.holdings.get(UUID(row.project_id), UUID(row.holding_id)) if row.report else None
        )
        return ProtectionDetail.model_validate(
            {
                **self._read(row).model_dump(),
                "report": row.report,
                "fingerprint": row.fingerprint,
                "source_available": (all(flags.values()) and original.source_available is not False)
                if original
                else None,
                "reentries": [
                    {
                        **item.definition,
                        **item.result,
                        "id": item.id,
                        "created_at": utc(item.created_at),
                        "source_available": flags[UUID(item.evidence_id)],
                    }
                    for item in reentries
                ],
            }
        )

    def _audit(
        self, row: ProtectionStudy, action: str, description: str, **details: object
    ) -> None:
        write_audit(
            self.db,
            f"protection_research.{action}",
            "ProtectionStudy",
            description,
            self.projects.owner,
            row.id,
            {"project_id": row.project_id, **details},
        )

    def preset(self, project: UUID, holding: UUID) -> ProtectionPreset:
        parent = self._holding(self.projects.require_project(project).id, holding)
        original = HoldingCreate.model_validate(parent.definition)
        assert original.policy is not None
        return protection_preset(original.strategy, original.policy.holding_windows[-1])

    def list(self, project: UUID, holding: UUID, cursor: UUID | None) -> ProtectionPage:
        project_id = self.projects.require_project(project).id
        self._holding(project_id, holding)
        rows = list(
            self.db.scalars(
                select(ProtectionStudy)
                .where(
                    ProtectionStudy.holding_id == str(holding),
                    ProtectionStudy.id > str(cursor or ""),
                )
                .order_by(ProtectionStudy.id)
                .limit(PAGE_SIZE + 1)
            )
        )
        views = tuple(self._read(row) for row in rows[:PAGE_SIZE])
        return ProtectionPage(
            items=views, next_cursor=views[-1].id if len(rows) > PAGE_SIZE else None
        )

    def get(self, project: UUID, holding: UUID, study: UUID) -> ProtectionDetail:
        return self._detail(self._study(self.projects.require_project(project).id, holding, study))

    def inputs(self, project: UUID, holding: UUID, study: UUID) -> ProtectionReplay:
        row = self._study(self.projects.require_project(project).id, holding, study)
        if row.packet is None:
            raise ExecutionNotFoundError("尚未冻结退出回放资料。")
        return ProtectionReplay.model_validate(row.packet)

    def freeze(
        self, project: UUID, holding: UUID, command: ProtectionCreate, key: str
    ) -> ProtectionStudyRead:
        self.projects.require_editor()
        project_id = self.projects.require_project(project).id
        parent = self._holding(project_id, holding)
        observation = (
            self.holdings.latest_observation(parent) if parent.fingerprint is None else None
        )
        report = observation.report if observation else parent.report
        anchor = observation.fingerprint if observation else parent.fingerprint
        if (
            anchor is None
            or report is None
            or not any(
                case.get("entry") and case["entry"].get("filled_at") for case in report["cases"]
            )
        ):
            raise ValueError("请先完成包含实际模拟成交的原持有回放。")
        values = command.model_dump(mode="json")
        digest = content_hash(values)
        original = HoldingCreate.model_validate(parent.definition)
        assert original.policy is not None
        if command.policy.horizon not in original.policy.holding_windows:
            raise ValueError("退出期限须选自原持有方案的冻结窗口。")
        native_exit_policy(command.policy)
        identifier = self.db.scalar(
            self.projects.insert(ProtectionStudy)
            .values(
                id=str(uuid4()),
                project_id=project_id,
                holding_id=parent.id,
                request_key=key,
                request_hash=digest,
                parent_fingerprint=anchor,
                definition=values,
                created_at=utc(self.clock()),
            )
            .on_conflict_do_nothing(index_elements=["holding_id", "request_key"])
            .returning(ProtectionStudy.id)
        )
        row = self.db.scalars(
            select(ProtectionStudy).filter_by(holding_id=parent.id, request_key=key)
        ).one()
        if row.request_hash != digest:
            raise IdempotencyConflictError("该请求已用于另一份退出方案。")
        if identifier:
            self._audit(row, "freeze", "冻结退出证据与动态保护规则。")
        self.db.commit()
        return self._read(row)

    def evaluate(
        self, project: UUID, holding: UUID, study: UUID, packet: ProtectionReplay
    ) -> ProtectionDetail:
        self.projects.require_editor()
        project_id = self.projects.require_project(project).id
        row = self._study(project_id, holding, study)
        values = packet.model_dump(mode="json")
        digest = content_hash(
            {"parent": row.parent_fingerprint, "policy": row.definition, "input": values}
        )
        if row.fingerprint:
            if row.fingerprint != digest:
                raise IdempotencyConflictError("该退出结果已冻结，更换资料需登记另一份实验。")
            return self._detail(row)
        parent = self._holding(project_id, holding)
        original_observation = (
            self.holdings.observation(parent, row.parent_fingerprint)
            if parent.fingerprint != row.parent_fingerprint
            else None
        )
        if (
            parent.fingerprint is None
            or parent.fingerprint != row.parent_fingerprint
            and original_observation is None
            or parent.cohort is None
            or parent.packet is None
            or parent.report is None
        ):
            raise IdempotencyConflictError("请先冻结延续原模拟入场的最终持有回放。")
        if original_observation and not self.holdings.get(project, holding).source_available:
            raise IdempotencyConflictError("原前向持有观察的项目来源当前不可用。")
        now = utc(self.clock())
        cohort = HoldingCohortInput.model_validate(parent.cohort)
        bound = HoldingReplayInput.model_validate(parent.packet)
        if not cohort.as_of <= packet.as_of <= min(now, bound.as_of):
            raise ValueError("退出资料截止须在候选快照与原回放截止之间。")
        self.holdings.check_sources(
            project_id,
            (
                (cohort.evidence_id, cohort.as_of),
                (bound.evidence_id, bound.as_of),
                *((item.evidence_id, item.known_at) for item in bound.confirmations),
                (packet.evidence_id, packet.as_of),
                *((item.evidence_id, item.known_at) for item in packet.signals),
            ),
        )
        definition = ProtectionCreate.model_validate(row.definition)
        result = evaluate_protection(
            HoldingCreate.model_validate(parent.definition),
            cohort,
            bound,
            HoldingReportRead.model_validate(parent.report),
            definition.policy,
            packet,
        )
        saved = self.db.scalar(
            update(ProtectionStudy)
            .where(ProtectionStudy.id == row.id, ProtectionStudy.fingerprint.is_(None))
            .values(
                packet=values,
                report=result.model_dump(mode="json"),
                evaluated_at=now,
                fingerprint=digest,
                origin="synthetic" if parent.origin == "synthetic" else packet.origin,
                evidence_id=str(packet.evidence_id),
            )
            .returning(ProtectionStudy.id)
        )
        if saved:
            self._audit(
                row,
                "evaluate",
                "复算持有状态和四类退出。",
                fingerprint=digest,
                version=result.version,
            )
        self.db.commit()
        current = self._study(project_id, holding, study)
        if current.fingerprint != digest:
            raise IdempotencyConflictError("已有另一组资料完成退出回放。")
        return self._detail(current)

    def reenter(
        self, project: UUID, holding: UUID, study: UUID, command: ReentryCreate
    ) -> ReentryRead:
        self.projects.require_editor()
        project_id = self.projects.require_project(project).id
        row = self._study(project_id, holding, study)
        values = command.model_dump(mode="json")
        digest = content_hash(values)
        query = select(ProtectionReentry).filter_by(
            protection_id=row.id, case_id=command.case_id, arm=command.arm
        )
        existing = self.db.scalar(query)
        if existing is None:
            current = self._holding(project_id, command.new_study_id)
            previous = self._holding(project_id, holding)
            result = self._reentry_result(project, row, previous, current, command)
            inserted = self.db.scalar(
                self.projects.insert(ProtectionReentry)
                .values(
                    id=str(uuid4()),
                    protection_id=row.id,
                    case_id=command.case_id,
                    arm=command.arm,
                    new_study_id=current.id,
                    evidence_id=str(command.evidence_id),
                    request_hash=digest,
                    definition=values,
                    result=result,
                    created_at=utc(self.clock()),
                )
                .on_conflict_do_nothing(index_elements=["protection_id", "case_id", "arm"])
                .returning(ProtectionReentry.id)
            )
            existing = self.db.scalars(query).one()
            if inserted:
                self._audit(row, "reentry", "登记独立的新确认与重新参与证据。", reentry_id=inserted)
        if existing.request_hash != digest:
            raise IdempotencyConflictError("该退出记录已关联不同的重新参与研究。")
        self.db.commit()
        existing_id = UUID(existing.id)
        return next(item for item in self._detail(row).reentries if item.id == existing_id)

    def _reentry_result(
        self,
        project: UUID,
        row: ProtectionStudy,
        old: HoldingStudy,
        new: HoldingStudy,
        command: ReentryCreate,
    ) -> dict[str, object]:
        if row.report is None:
            raise ValueError("请先完成退出实验。")
        book = ProtectionReportRead.model_validate(row.report)
        previous = next((item for item in book.cases if item.case_id == command.case_id), None)
        selected = (
            next((item for item in previous.outcomes if item.arm == command.arm), None)
            if previous
            else None
        )
        if (
            selected is None
            or previous is None
            or selected.execution.status != "closed"
            or selected.execution.remaining
            or selected.execution.exit_at is None
        ):
            raise ValueError("清仓确认之前，请继续观察原持仓。")
        original_exit = selected.execution.exit_at
        if new.hypothesis_id == old.hypothesis_id or new.report is None:
            raise ValueError("重新参与须另建研究假设版本，并完成独立的确认回放。")
        new_thesis = ResearchJudgments(self.projects, self.clock).get_hypothesis(
            project, UUID(new.hypothesis_id)
        )
        report = HoldingReportRead.model_validate(new.report)
        next_case = next(
            (case for case in report.cases if case.case_id == command.new_case_id), None
        )
        if (
            next_case is None
            or next_case.symbol != previous.symbol
            or next_case.discovered_at <= original_exit
            or new_thesis.created_at <= original_exit
            or next_case.confirmed_at is None
            or not new_thesis.created_at <= next_case.confirmed_at <= utc(self.clock())
            or next_case.confirmation is None
            or next_case.confirmation.evidence_id != command.evidence_id
        ):
            raise ValueError("新假设、同一证券的观察及确认依据须在清仓后形成。")
        self.holdings.check_sources(
            row.project_id, ((command.evidence_id, next_case.confirmed_at),)
        )
        if row.packet:
            old_evidence = ProtectionReplay.model_validate(row.packet)
            ids = {old_evidence.evidence_id, *(item.evidence_id for item in old_evidence.signals)}
            if command.evidence_id in ids:
                raise ValueError("重新参与须使用独立的确认事实。")
        _, source = self.projects.evidence_source(row.project_id, command.evidence_id, verify=True)
        if utc(source.known_at) <= original_exit:
            raise ValueError("重新确认来源须在清仓后新出现。")
        buy = next_case.entry
        fee = buy.fees if buy and buy.filled_at else None
        price_gap = total = None
        if (
            buy
            and buy.filled_at
            and buy.price is not None
            and selected.execution.exit_price is not None
        ):
            if buy.filled_at <= original_exit:
                raise ValueError("新模拟成交须晚于原清仓。")
            if self._continuous_basis(previous.symbol, original_exit, buy.filled_at, old, new):
                price_gap, total = reentry_cost(
                    selected.execution.exit_price, buy.price, buy.quantity, fee
                )
        return {
            "old_exit_at": original_exit.isoformat(),
            "new_hypothesis_id": new.hypothesis_id,
            "confirmed_at": next_case.confirmed_at.isoformat(),
            "filled_at": buy.filled_at.isoformat() if buy and buy.filled_at else None,
            "fill_qty": buy.quantity if buy else 0,
            "fee": str(fee) if fee is not None else None,
            "price_difference_cost": str(price_gap) if price_gap is not None else None,
            "total_entry_cost": str(total) if total is not None else None,
        }

    @staticmethod
    def _continuous_basis(
        symbol: str, sold: datetime, bought: datetime, old: HoldingStudy, new: HoldingStudy
    ) -> bool:
        start, end = sold.astimezone(CHINA).date(), bought.astimezone(CHINA).date()
        known: dict[date, bool] = {}
        days: set[date] = set()
        for row in (old, new):
            if row.cohort is None or row.packet is None:
                return False
            cohort = HoldingCohortInput.model_validate(row.cohort)
            archived = HoldingReplayInput.model_validate(row.packet)
            days.update(day for day in cohort.calendar if start <= day <= end)
            records: tuple[HoldingBarInput | SentimentDailyMarkInput, ...] = (
                *archived.daily,
                *archived.marks,
            )
            for record in records:
                if record.symbol == symbol and start <= record.day <= end:
                    known[record.day] = known.get(record.day, False) or record.corporate_action
        return {start, end} <= days <= known.keys() and not any(known.values())
