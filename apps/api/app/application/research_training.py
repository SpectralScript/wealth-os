"""登记个人训练成果，并在锁定判断之后开放案例结果。"""

from collections import Counter
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, tuple_, update

from app.application.holding_research import HoldingResearch
from app.application.program_runs import ExecutionNotFoundError
from app.application.research_projects import ResearchProjects, utc
from app.application.training_sources import (
    DEMO_OUTCOMES,
    anonymous_context,
    demo_cases,
    historical_cases,
)
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_training import (
    ERROR_CODES,
    CaseType,
    ErrorCode,
    TrainingAttemptPage,
    TrainingAttemptRead,
    TrainingAttemptSummary,
    TrainingCoverage,
    TrainingImport,
    TrainingImportRead,
    TrainingJudgment,
    TrainingMilestoneRead,
    TrainingMilestoneSubmit,
    TrainingOrigin,
    TrainingOutcomeRead,
    TrainingOverview,
    TrainingReview,
    TrainingStart,
    TrainingState,
    TrainingStudySource,
)
from app.domain.strategy_routing import SUB_STRATEGIES, SUB_STRATEGIES_BY_CODE, SubStrategyCode
from app.domain.training_curriculum import STAGES, TRACK_BY_CODE, TRACK_BY_FAMILY, TRACKS
from app.models.research_training import TrainingAttempt, TrainingCase, TrainingMilestone
from app.services.auth import write_audit

PAGE_SIZE = 20
HISTORICAL_CASE_TARGET = 50


class ResearchTraining:
    def __init__(self, projects: ResearchProjects):
        self.projects, self.db, self.owner = projects, projects.db, projects.owner
        self.holdings = HoldingResearch(projects)

    def _audit(self, action: str, entity: str, identifier: str, text: str, **details) -> None:
        write_audit(
            self.db, f"research_training.{action}", entity, text, self.owner, identifier, details
        )

    def _attempts(self):
        return (
            select(TrainingAttempt, TrainingCase)
            .join(
                TrainingCase,
                (TrainingCase.id == TrainingAttempt.case_id)
                & (TrainingCase.owner_user_id == self.owner),
            )
            .where(TrainingAttempt.owner_user_id == self.owner)
        )

    def _pair(self, identifier: UUID) -> tuple[TrainingAttempt, TrainingCase]:
        pair = self.db.execute(
            self._attempts().where(TrainingAttempt.id == str(identifier))
        ).one_or_none()
        if pair is None:
            raise ExecutionNotFoundError("未找到本人的练习记录。")
        return pair[0], pair[1]

    @staticmethod
    def _summary(row: TrainingAttempt, case: TrainingCase) -> TrainingAttemptSummary:
        return TrainingAttemptSummary.model_validate(
            {
                "id": row.id,
                "strategy": case.strategy if row.revealed_at else row.requested_strategy,
                "origin": case.origin,
                "state": row.state,
                "started_at": utc(row.started_at),
                "reviewed_at": utc(row.reviewed_at) if row.reviewed_at else None,
                "case_type": row.review["case_type"] if row.review else None,
                "codes": row.review["codes"] if row.review else (),
                "outcome": row.outcome,
            }
        )

    def _source_available(self, case: TrainingCase, verified: dict[tuple[str, str], bool]) -> bool:
        if case.source_project_id is None or case.source_study_id is None:
            return case.origin == "demo"
        key = (case.source_project_id, case.source_study_id)
        try:
            if key not in verified:
                study = self.holdings.get(UUID(key[0]), UUID(key[1]))
                verified[key] = (
                    study.source_available is True and study.origin == "project_evidence"
                )
            if not verified[key]:
                return False
            if case.context_evidence_id:
                fact, reference = self.projects.evidence_source(
                    key[0], UUID(case.context_evidence_id), verify=True
                )
                return fact.category == "fact" and reference.state == "available"
        except ExecutionNotFoundError:
            return False
        return True

    def _view(self, row: TrainingAttempt, case: TrainingCase) -> TrainingAttemptRead:
        # 预览与结果分别持久化，提交及列表响应不读取解封资料。
        revealed = row.revealed_at is not None
        source_available = self._source_available(case, {}) if case.origin == "historical" else None
        preview = dict(case.preview)
        if source_available is False and not revealed:
            preview = {"prices": (), "context": None}
        return TrainingAttemptRead.model_validate(
            {
                **self._summary(row, case).model_dump(),
                "preview": preview,
                "judgment": row.judgment,
                "judged_at": utc(row.judged_at) if row.judged_at else None,
                "revealed_at": utc(row.revealed_at) if revealed else None,
                "result": case.outcome if revealed else None,
                "review": row.review if revealed else None,
                "current_source_available": source_available,
            }
        )

    def get(self, identifier: UUID) -> TrainingAttemptRead:
        return self._view(*self._pair(identifier))

    def list_attempts(
        self,
        strategy: SubStrategyCode | None,
        state: TrainingState | None,
        origin: TrainingOrigin | None,
        case_type: CaseType | None,
        error_code: ErrorCode | None,
        cursor: UUID | None,
    ) -> TrainingAttemptPage:
        query = self._attempts()
        if strategy:
            query = query.where(
                or_(
                    and_(
                        TrainingAttempt.revealed_at.is_not(None), TrainingCase.strategy == strategy
                    ),
                    and_(
                        TrainingAttempt.revealed_at.is_(None),
                        TrainingAttempt.requested_strategy == strategy,
                    ),
                )
            )
        if state:
            query = query.where(TrainingAttempt.state == state)
        if origin:
            query = query.where(TrainingCase.origin == origin)
        if case_type:
            query = query.where(TrainingAttempt.review["case_type"].as_string() == case_type)
        if error_code:
            query = query.where(
                TrainingAttempt.review["codes"].as_string().contains(f'"{error_code}"')
            )
        if cursor:
            edge = self.db.execute(query.where(TrainingAttempt.id == str(cursor))).one_or_none()
            if edge is None:
                raise ExecutionNotFoundError("未找到该筛选下的练习记录。")
            query = query.where(
                tuple_(TrainingAttempt.started_at, TrainingAttempt.id)
                < (edge[0].started_at, edge[0].id)
            )
        rows = self.db.execute(
            query.order_by(TrainingAttempt.started_at.desc(), TrainingAttempt.id.desc()).limit(
                PAGE_SIZE + 1
            )
        ).all()
        items = tuple(self._summary(row, case) for row, case in rows[:PAGE_SIZE])
        return TrainingAttemptPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def overview(self) -> TrainingOverview:
        cases = self.db.execute(
            select(TrainingCase.strategy, TrainingCase.origin, func.count())
            .where(TrainingCase.owner_user_id == self.owner)
            .group_by(TrainingCase.strategy, TrainingCase.origin)
        ).all()
        attempts = self.db.execute(
            select(TrainingCase.strategy, TrainingCase.origin, TrainingAttempt.state, func.count())
            .join(TrainingAttempt, TrainingAttempt.case_id == TrainingCase.id)
            .where(
                TrainingAttempt.owner_user_id == self.owner,
                TrainingCase.owner_user_id == self.owner,
                or_(
                    TrainingAttempt.revealed_at.is_not(None),
                    TrainingAttempt.requested_strategy.is_not(None),
                ),
            )
            .group_by(TrainingCase.strategy, TrainingCase.origin, TrainingAttempt.state)
        ).all()
        imported = {(code, origin): count for code, origin, count in cases}
        practiced = Counter()
        demo_seen = Counter()
        historical_seen = Counter()
        for code, origin, state, count in attempts:
            if origin == "demo":
                demo_seen[code] += count
            else:
                historical_seen[code] += count
                if state == "reviewed":
                    practiced[code] += count
        errors = Counter(
            code
            for record in self.db.scalars(
                select(TrainingAttempt.review).where(
                    TrainingAttempt.owner_user_id == self.owner, TrainingAttempt.state == "reviewed"
                )
            )
            for code in record["codes"]
        )
        milestones = self.db.scalars(
            select(TrainingMilestone)
            .where(TrainingMilestone.owner_user_id == self.owner)
            .order_by(
                TrainingMilestone.completed_at, TrainingMilestone.track, TrainingMilestone.stage
            )
        )
        return TrainingOverview(
            can_manage=self.projects.can_manage,
            case_target=HISTORICAL_CASE_TARGET,
            tracks=TRACKS,
            stages=STAGES,
            definitions=SUB_STRATEGIES,
            coverage=tuple(
                TrainingCoverage(
                    strategy=item.code,
                    historical=imported.get((item.code, "historical"), 0),
                    practiced=practiced[item.code],
                    remaining=imported.get((item.code, "historical"), 0)
                    - historical_seen[item.code],
                    demo_available=len(DEMO_OUTCOMES) - demo_seen[item.code],
                )
                for item in SUB_STRATEGIES
            ),
            milestones=tuple(self._milestone(row) for row in milestones),
            errors={code: errors[code] for code in ERROR_CODES if code != "ERR14"},
            normal_losses=errors["ERR14"],
        )

    def import_cohort(self, command: TrainingImport) -> TrainingImportRead:
        self.projects.require_editor()
        source = TrainingStudySource(project_id=command.project_id, study_id=command.study_id)
        study = self._validated_study(source, "historical")
        inputs = self.holdings.inputs(source.project_id, source.study_id)
        if inputs.replay is None or study.report is None or not study.report.cases:
            raise ValueError("历史案例须来自包含完整候选母集的冻结回放。")
        observed = {case.case_id: case.discovered_at for case in study.report.cases}
        if set(observed) != {candidate.case_id for candidate in inputs.cohort.candidates}:
            raise ValueError("回放未覆盖全部冻结候选。")
        contexts = {row.case_id: row for row in command.contexts}
        if contexts.keys() - observed.keys():
            raise ValueError("匿名材料包含冻结母集之外的候选。")
        sources = self.projects.evidence_sources(
            str(source.project_id), tuple(row.evidence_id for row in contexts.values()), verify=True
        )
        excerpts = {
            key: anonymous_context(row, sources[row.evidence_id], observed[key])
            for key, row in contexts.items()
        }
        rows = []
        missing = 0
        for key, preview, outcome in historical_cases(source, study, inputs, excerpts):
            missing += not preview.prices and not preview.context
            rows.append(
                {
                    "id": str(uuid4()),
                    "owner_user_id": self.owner,
                    "source_key": f"{source.study_id}:{key}",
                    "strategy": study.strategy,
                    "origin": "historical",
                    "preview": preview.model_dump(mode="json"),
                    "outcome": outcome.model_dump(mode="json"),
                    "source_project_id": str(source.project_id),
                    "source_study_id": str(source.study_id),
                    "context_evidence_id": str(contexts[key].evidence_id)
                    if key in contexts
                    else None,
                }
            )
        added = self._insert_cases(rows)
        if added:
            self._audit(
                "import",
                "TrainingCase",
                str(source.study_id),
                "导入冻结母集中的全部历史候选。",
                added=added,
                cohort_count=len(rows),
            )
        self.db.commit()
        return TrainingImportRead(cohort_count=len(rows), added=added, missing_context=missing)

    def _insert_cases(self, values: list[dict]) -> int:
        return len(
            self.db.scalars(
                self.projects.insert(TrainingCase)
                .values(values)
                .on_conflict_do_nothing(index_elements=["owner_user_id", "source_key"])
                .returning(TrainingCase.id)
            ).all()
        )

    def _seed_demo(self, strategy: SubStrategyCode) -> None:
        self._insert_cases(
            [
                {
                    "id": str(uuid4()),
                    "owner_user_id": self.owner,
                    "source_key": f"demo:{strategy}:{key}",
                    "strategy": strategy,
                    "origin": "demo",
                    "preview": preview.model_dump(mode="json"),
                    "outcome": outcome.model_dump(mode="json"),
                }
                for key, preview, outcome in demo_cases(strategy)
            ]
        )

    def _request(self, command: TrainingStart, key: str) -> TrainingAttemptRead | None:
        pair = self.db.execute(
            self._attempts().where(TrainingAttempt.request_key == key)
        ).one_or_none()
        if pair is None:
            return None
        if (pair[0].requested_strategy, pair[1].origin) != (command.strategy, command.origin):
            raise IdempotencyConflictError("该请求已用于其他策略或样本类型。")
        return self._view(pair[0], pair[1])

    def start(self, command: TrainingStart, key: str, now: datetime) -> TrainingAttemptRead:
        self.projects.require_editor()
        if existing := self._request(command, key):
            return existing
        if command.origin == "demo":
            for code in (command.strategy,) if command.strategy else SUB_STRATEGIES_BY_CODE:
                self._seed_demo(code)
        seen = select(TrainingAttempt.case_id).where(TrainingAttempt.owner_user_id == self.owner)
        verified: dict[tuple[str, str], bool] = {}
        query = (
            select(TrainingCase)
            .where(
                TrainingCase.owner_user_id == self.owner,
                TrainingCase.origin == command.origin,
                TrainingCase.id.not_in(seen),
            )
            .order_by(TrainingCase.id)
        )
        if command.strategy is not None:
            query = query.where(TrainingCase.strategy == command.strategy)
        for case in self.db.scalars(query).all():
            if not self._source_available(case, verified):
                continue
            identifier = self.db.scalar(
                self.projects.insert(TrainingAttempt)
                .values(
                    id=str(uuid4()),
                    owner_user_id=self.owner,
                    case_id=case.id,
                    requested_strategy=command.strategy,
                    request_key=key,
                    state="awaiting",
                    started_at=utc(now),
                )
                .on_conflict_do_nothing()
                .returning(TrainingAttempt.id)
            )
            if identifier:
                self._audit(
                    "start",
                    "TrainingAttempt",
                    identifier,
                    "按冻结母集抽取未做过的匿名案例。",
                    strategy=case.strategy,
                    origin=case.origin,
                )
                self.db.commit()
                return self.get(UUID(identifier))
            if existing := self._request(command, key):
                self.db.commit()
                return existing
        raise ExecutionNotFoundError("该子策略暂无来源可用且尚未练习的案例。")

    def judge(
        self, identifier: UUID, command: TrainingJudgment, now: datetime
    ) -> TrainingAttemptRead:
        self.projects.require_editor()
        row, case = self._pair(identifier)
        payload = command.model_dump(mode="json")
        if row.judgment == payload:
            return self._view(row, case)
        if not self._source_available(case, {}):
            raise IdempotencyConflictError("案例来源当前不可用，请保留已有记录。")
        changed = self._advance(row, "awaiting", "sealed", judgment=payload, judged_at=utc(now))
        if not changed:
            reread, candidate = self._pair(identifier)
            if reread.judgment == payload:
                return self._view(reread, candidate)
            raise IdempotencyConflictError("原判断已经封存。")
        self._audit("judge", "TrainingAttempt", row.id, "封存原判断、失败条件及反馈窗口。")
        self.db.commit()
        return self.get(identifier)

    def reveal(self, identifier: UUID, now: datetime) -> TrainingAttemptRead:
        self.projects.require_editor()
        row, case = self._pair(identifier)
        if row.revealed_at is None:
            if row.state != "sealed":
                raise IdempotencyConflictError("请先提交并锁定当时判断。")
            result = TrainingOutcomeRead.model_validate(case.outcome)
            if self._advance(
                row, "sealed", "revealed", revealed_at=utc(now), outcome=result.classification
            ):
                self._audit("reveal", "TrainingAttempt", row.id, "解封后续行情及冻结回放结果。")
            self.db.commit()
        return self.get(identifier)

    def review(
        self, identifier: UUID, command: TrainingReview, now: datetime
    ) -> TrainingAttemptRead:
        self.projects.require_editor()
        row, case = self._pair(identifier)
        payload = command.model_dump(mode="json")
        if row.review == payload:
            return self._view(row, case)
        if row.state != "revealed":
            raise IdempotencyConflictError("须解封后保存复盘，已登记的复盘保留原记录。")
        if "ERR14" in command.codes and row.outcome != "loss":
            raise ValueError("正常概率性亏损只适用于已观察到的负收益案例。")
        if not self._advance(row, "revealed", "reviewed", review=payload, reviewed_at=utc(now)):
            reread, candidate = self._pair(identifier)
            if reread.review == payload:
                return self._view(reread, candidate)
            raise IdempotencyConflictError("复盘已登记，请查看先前提交。")
        self._audit(
            "review", "TrainingAttempt", row.id, "保存过程归因和改进动作。", codes=command.codes
        )
        self.db.commit()
        return self.get(identifier)

    def _advance(
        self, row: TrainingAttempt, previous: TrainingState, target: TrainingState, **values
    ) -> bool:
        changed = self.db.scalar(
            update(TrainingAttempt)
            .where(
                TrainingAttempt.id == row.id,
                TrainingAttempt.owner_user_id == self.owner,
                TrainingAttempt.state == previous,
            )
            .values(state=target, **values)
            .returning(TrainingAttempt.id)
        )
        if not changed:
            self.db.expire(row)
        return changed is not None

    @staticmethod
    def _milestone(row: TrainingMilestone) -> TrainingMilestoneRead:
        return TrainingMilestoneRead.model_validate(
            {**row.payload, "completed_at": utc(row.completed_at)}
        )

    def _validated_study(self, source: TrainingStudySource, design: str):
        study = self.holdings.get(source.project_id, source.study_id)
        if (
            study.report is None
            or study.evaluated_at is None
            or not study.fingerprint
            or study.design != design
            or study.source_available is not True
            or study.origin != "project_evidence"
        ):
            raise ValueError("请选择方案类型匹配、来源当前可用且已冻结的项目回放。")
        return study

    def complete(self, command: TrainingMilestoneSubmit, now: datetime) -> TrainingMilestoneRead:
        self.projects.require_editor()
        track = TRACK_BY_CODE[command.track]
        if command.stage not in track.stages:
            raise ValueError("该训练阶段不属于所选方向。")
        key = (self.owner, command.track, command.stage)
        raw = command.model_dump(mode="json")
        existing = self.db.get(TrainingMilestone, key)
        if existing:
            if existing.payload != raw:
                raise IdempotencyConflictError("该阶段的原始成果已保存。")
            return self._milestone(existing)
        index = track.stages.index(command.stage)
        if (
            index
            and self.db.get(TrainingMilestone, (self.owner, command.track, track.stages[index - 1]))
            is None
        ):
            raise IdempotencyConflictError("请先登记该方向的上一阶段成果。")
        self._validate_milestone(command)
        saved = self.db.scalar(
            self.projects.insert(TrainingMilestone)
            .values(
                owner_user_id=self.owner,
                track=command.track,
                stage=command.stage,
                payload=raw,
                completed_at=utc(now),
            )
            .on_conflict_do_nothing()
            .returning(TrainingMilestone.stage)
        )
        result = self.db.get(TrainingMilestone, key)
        if result.payload != raw:
            raise IdempotencyConflictError("该阶段的原始成果已保存。")
        if saved:
            self._audit(
                "milestone",
                "TrainingMilestone",
                f"{command.track}:{command.stage}",
                "记录个人训练阶段成果。",
            )
        self.db.commit()
        return self._milestone(result)

    def _validate_milestone(self, command: TrainingMilestoneSubmit) -> None:
        if command.stage in {"T2", "T5"} and not command.attempts:
            raise ValueError("请关联本方向已完成复盘的案例。")
        if len(set(command.attempts)) != len(command.attempts):
            raise ValueError("同一练习记录不可重复引用。")
        verified: dict[tuple[str, str], bool] = {}
        for identifier in command.attempts:
            attempt, case = self._pair(identifier)
            family = TRACK_BY_FAMILY[SUB_STRATEGIES_BY_CODE[case.strategy].family]
            if (
                attempt.state != "reviewed"
                or command.track != family
                or command.stage == "T5"
                and case.origin != "historical"
                or not self._source_available(case, verified)
            ):
                raise ValueError("请核对案例方向、样本类型、复盘状态及当前来源。")
        if command.stage in {"T4", "T6"}:
            if command.study is None:
                raise ValueError("该阶段须关联本人完成的冻结回放。")
            study = self._validated_study(
                command.study, "prospective" if command.stage == "T6" else "historical"
            )
            if TRACK_BY_FAMILY[SUB_STRATEGIES_BY_CODE[study.strategy].family] != command.track:
                raise ValueError("回放所属策略须与训练方向一致。")
            if not any(
                variant.variant == "baseline"
                and variant.execution.entry.quantity > 0
                and variant.execution.remaining == 0
                and variant.execution.net_return is not None
                for case in study.report.cases
                for variant in case.variants
            ):
                raise ValueError("回放须至少有可核对的完整成交和成本后结果。")
        elif command.study is not None:
            raise ValueError("当前阶段使用训练成果或案例说明。")
