"""核对本人证据，保存人工决定、取代链及撤回记录。"""

from uuid import UUID, uuid4

from sqlalchemy import literal, select, tuple_, update
from sqlalchemy.exc import IntegrityError

from app.application.adjustment_proposals import AdjustmentProposals
from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.application.research_synthesis import ResearchSynthesis
from app.core.time import ensure_china_timezone, now_china
from app.domain.execution_identity import content_hash
from app.domain.investment_decisions import (
    DecisionCreate,
    DecisionEvidence,
    DecisionPage,
    DecisionPreview,
    DecisionQuantEvidence,
    DecisionRead,
    DecisionResearchEvidence,
    DecisionSources,
    DecisionSummary,
    DecisionWithdraw,
    FrozenOpportunity,
)
from app.domain.program_run import ProgramRunStatus
from app.domain.research_opportunities import OpportunityEvent, OpportunityOriginal
from app.models.investment_decision import Decision
from app.models.research_opportunity import ResearchOpportunity, ResearchOpportunityEvent
from app.services.auth import write_audit

PAGE_SIZE = 20


class InvestmentDecisions:
    def __init__(self, proposals: AdjustmentProposals, research: ResearchSynthesis) -> None:
        self.proposals = proposals
        self.research = research
        self.opening = proposals.risks.opening
        self.db = proposals.db
        self.owner = proposals.owner

    def _opportunity(self, sources: DecisionSources, lock: bool) -> FrozenOpportunity | None:
        if sources.opportunity_id is None:
            return None
        query = select(ResearchOpportunity).where(
            ResearchOpportunity.id == str(sources.opportunity_id),
            ResearchOpportunity.owner_user_id == self.owner,
        )
        row = self.db.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise OpeningNotFound("未找到本人的研究机会。")
        project = UUID(row.project_id)
        if sources.research_project_id and project != sources.research_project_id:
            raise OpeningConflict("研究机会与获批结论必须来自同一项目。")
        self.research.projects.require_project(project)
        saved = self.db.get(ResearchOpportunityEvent, (row.id, row.revision))
        if saved is None:
            raise OpeningConflict("研究机会缺少对应版本的记录。")
        event = OpportunityEvent.model_validate(saved.payload)
        if event.revision != row.revision or event.target != row.state:
            raise OpeningConflict("研究机会与处置记录不一致。")
        original = OpportunityOriginal.model_validate(row.original)
        if original.project_id != project or str(original.hypothesis_id) != row.hypothesis_id:
            raise OpeningConflict("原始机会与项目或假设版本不一致。")
        risk = event.links.risk
        if risk and (str(risk.account_id), str(risk.portfolio_id)) != (
            sources.account_id,
            sources.portfolio_id,
        ):
            raise OpeningConflict("研究机会中的风险依据属于其他账户，请重新核对。")
        return FrozenOpportunity(
            hypothesis_id=original.hypothesis_id,
            hypothesis_version=original.hypothesis_version,
            thesis=original.thesis,
            counterargument=original.counterargument,
            falsification=original.falsification,
            id=UUID(row.id),
            project_id=project,
            revision=row.revision,
            headline=row.headline,
            symbol=row.symbol,
            state=event.target,
            reason=event.reason,
            recorded_at=event.recorded_at,
            event_hash="sha256:" + content_hash(saved.payload),
        )

    def preview(self, sources: DecisionSources, *, confirming: bool = False) -> DecisionPreview:
        self.opening.require_account(sources.portfolio_id, sources.account_id)
        quant = None
        if sources.quant_run_id is not None:
            native = self.research.projects.inspect_result(str(sources.quant_run_id), confirming)
            quant = DecisionQuantEvidence(**native.model_dump(), run_id=sources.quant_run_id)
        research = None
        if sources.research_project_id is not None and sources.research_conclusion_id is not None:
            project = self.research.projects.require_project(
                sources.research_project_id, lock=confirming
            )
            conclusion = self.research.get_conclusion(
                sources.research_project_id, sources.research_conclusion_id, lock=confirming
            )
            if conclusion.status != "approved" or conclusion.review_blockers:
                raise OpeningConflict("请选择仍有效且无来源阻断的获批研究结论。")
            research = DecisionResearchEvidence(
                project_id=sources.research_project_id,
                project_title=project.title,
                conclusion=conclusion,
            )
        proposal = self.proposals.get(sources.portfolio_id, sources.account_id, sources.proposal_id)
        approvable = (
            [
                alternative.scenario
                for alternative in proposal.result.alternatives
                if alternative.native is not None
                and alternative.scenario not in proposal.volatility_blocked
            ]
            if proposal.eligibility == "current"
            and proposal.run_status == ProgramRunStatus.SUCCEEDED
            and proposal.result is not None
            else []
        )
        evidence = DecisionEvidence(
            portfolio_id=sources.portfolio_id,
            account_id=sources.account_id,
            proposal=proposal,
            research=research,
            opportunity=self._opportunity(sources, confirming),
            quant=quant,
            approvable_scenarios=approvable,
        )
        return DecisionPreview(
            evidence=evidence,
            evidence_hash="sha256:" + content_hash(evidence.model_dump(mode="json")),
        )

    def _record(self, account: str, identity: str) -> Decision:
        row = self.db.scalar(
            select(Decision).where(Decision.id == identity, Decision.account_id == account)
        )
        if row is None:
            raise OpeningNotFound("未找到本人账户的正式决定。")
        return row

    def _by_key(self, account: str, key: str) -> Decision | None:
        return self.db.scalar(
            select(Decision).where(Decision.account_id == account, Decision.request_key == key)
        )

    @staticmethod
    def _summary(row: Decision) -> DecisionSummary:
        return DecisionSummary.model_validate(row, from_attributes=True).model_copy(
            update={"confirmed_at": ensure_china_timezone(row.confirmed_at)}
        )

    def _read(self, row: Decision) -> DecisionRead:
        successor = self.db.scalar(select(Decision.id).where(Decision.replaces_id == row.id))
        if row.evidence_hash != "sha256:" + content_hash(row.evidence):
            raise OpeningConflict("冻结的决定证据摘要校验失败。")
        return DecisionRead(
            **self._summary(row).model_dump(),
            confirmed_by=row.confirmed_by,
            evidence=DecisionEvidence.model_validate(row.evidence),
            evidence_hash=row.evidence_hash,
            reason=row.reason,
            replaced_by_id=successor,
            retired_at=ensure_china_timezone(row.retired_at) if row.retired_at else None,
            retired_by=row.retired_by,
            withdrawal_reason=row.withdrawal_reason,
        )

    def get(self, portfolio: str, account: str, identity: str) -> DecisionRead:
        self.opening.require_account(portfolio, account)
        return self._read(self._record(account, identity))

    def list(self, portfolio: str, account: str, cursor: str | None) -> DecisionPage:
        self.opening.require_account(portfolio, account)
        query = select(Decision).where(Decision.account_id == account)
        if cursor:
            anchor = self._record(account, cursor)
            query = query.where(
                tuple_(Decision.confirmed_at, Decision.id)
                < tuple_(literal(anchor.confirmed_at), literal(anchor.id))
            )
        rows = self.db.scalars(
            query.order_by(Decision.confirmed_at.desc(), Decision.id.desc()).limit(PAGE_SIZE + 1)
        ).all()
        return DecisionPage(
            items=[self._summary(row) for row in rows[:PAGE_SIZE]],
            next_cursor=rows[PAGE_SIZE - 1].id if len(rows) > PAGE_SIZE else None,
        )

    def _replay(self, row: Decision, digest: str) -> DecisionRead:
        if row.request_hash != digest:
            raise OpeningConflict("该请求编号已用于另一决定。")
        return self._read(row)

    def _retire(self, row: Decision, *, values: dict[str, object]) -> None:
        matched = self.db.scalar(
            update(Decision)
            .where(Decision.id == row.id, Decision.lifecycle == "current")
            .values(**values)
            .returning(Decision.id)
        )
        if matched is None:
            raise OpeningConflict("该决定已撤回或被取代，请刷新记录。")

    def confirm(self, command: DecisionCreate, key: str) -> DecisionRead:
        self.opening.require_editor()
        account = self.opening.require_account(command.portfolio_id, command.account_id, lock=True)
        digest = content_hash(
            command.model_dump(
                mode="json", exclude={"opportunity_id"} if command.opportunity_id is None else set()
            )
        )
        previous = self._by_key(account.id, key)
        if previous is not None:
            return self._replay(previous, digest)
        try:
            return self._confirm_new(command, key, digest)
        except (OpeningConflict, IntegrityError) as error:
            self.db.rollback()
            replay = self._by_key(command.account_id, key)
            if replay is not None:
                return self._replay(replay, digest)
            if isinstance(error, OpeningConflict):
                raise
            raise OpeningConflict("同一建议已有并行确认，请重新读取决定。") from error

    def _confirm_new(self, command: DecisionCreate, key: str, digest: str) -> DecisionRead:
        preview = self.preview(command, confirming=True)
        if preview.evidence_hash != command.evidence_hash:
            raise OpeningConflict("证据或适用状态已变化，请重新预览后再确认。")
        if (
            command.outcome == "approved"
            and command.scenario not in preview.evidence.approvable_scenarios
        ):
            raise OpeningConflict("仅可接受当前适用且通过风险阈值的可行方案。")

        replace = (
            self._record(command.account_id, command.replaces_id) if command.replaces_id else None
        )
        active = self.db.scalar(
            select(Decision.id).where(
                Decision.proposal_id == command.proposal_id, Decision.lifecycle == "current"
            )
        )
        if active is not None and (replace is None or replace.id != active):
            raise OpeningConflict("该建议已有当前决定，请从原决定发起取代。")
        now = now_china()
        identity = str(uuid4())
        if replace is not None:
            self._retire(
                replace,
                values={"lifecycle": "superseded", "retired_at": now, "retired_by": self.owner},
            )
            write_audit(
                self.db,
                "investment_decision.superseded",
                "Decision",
                "已以新确认的决定取代原决定。",
                self.owner,
                replace.id,
                {"replacement_id": identity},
            )
        row = Decision(
            id=identity,
            account_id=command.account_id,
            proposal_id=command.proposal_id,
            confirmed_by=self.owner,
            confirmed_at=now,
            request_key=key,
            request_hash=digest,
            evidence=preview.evidence.model_dump(mode="json"),
            evidence_hash=preview.evidence_hash,
            outcome=command.outcome,
            scenario=command.scenario,
            reason=command.reason,
            replaces_id=command.replaces_id,
            lifecycle="current",
        )
        self.db.add(row)
        write_audit(
            self.db,
            "investment_decision.confirmed",
            "Decision",
            "本人已确认正式投资决定。",
            self.owner,
            identity,
            {
                "proposal_id": command.proposal_id,
                "evidence_hash": row.evidence_hash,
                "outcome": row.outcome,
                "replaces_id": row.replaces_id,
            },
        )
        self.db.flush()
        result = self._read(row)
        self.db.commit()
        return result

    def withdraw(
        self, portfolio: str, account_id: str, identity: str, command: DecisionWithdraw, key: str
    ) -> DecisionRead:
        self.opening.require_editor()
        self.opening.require_account(portfolio, account_id, lock=True)
        row = self._record(account_id, identity)
        if row.evidence_hash != command.evidence_hash:
            raise OpeningConflict("请选择同一份冻结决定后撤回。")
        if row.withdrawal_key == key:
            return self._withdrawal_replay(row, command)
        try:
            self._retire(
                row,
                values={
                    "lifecycle": "withdrawn",
                    "retired_at": now_china(),
                    "retired_by": self.owner,
                    "withdrawal_reason": command.reason,
                    "withdrawal_key": key,
                },
            )
        except OpeningConflict:
            self.db.refresh(row)
            if row.withdrawal_key == key:
                return self._withdrawal_replay(row, command)
            raise
        write_audit(
            self.db,
            "investment_decision.withdrawn",
            "Decision",
            "已按本人要求撤回决定。",
            self.owner,
            row.id,
            {"reason": command.reason, "evidence_hash": command.evidence_hash},
        )
        result = self._read(row)
        self.db.commit()
        return result

    def _withdrawal_replay(self, row: Decision, command: DecisionWithdraw) -> DecisionRead:
        if row.withdrawal_reason != command.reason:
            raise OpeningConflict("该请求编号已用于另一撤回理由。")
        return self._read(row)
