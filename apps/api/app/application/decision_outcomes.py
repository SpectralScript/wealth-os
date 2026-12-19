"""追加人工核验与复盘，保护成交归属和历史证据。"""

from uuid import uuid4

from sqlalchemy import literal, select, tuple_, update
from sqlalchemy.exc import IntegrityError

from app.application.decision_outcome_evidence import DecisionOutcomeEvidence
from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.core.time import ensure_china_timezone, now_china
from app.domain.decision_outcomes import (
    ImprovementAction,
    OutcomeCreate,
    OutcomeEvidence,
    OutcomePage,
    OutcomeRead,
    OutcomeSummary,
)
from app.domain.execution_identity import content_hash
from app.models.decision_outcome import DecisionOutcome, DecisionOutcomeTrade
from app.models.external_fact import ExternalLedgerPosting
from app.services.auth import write_audit

PAGE_SIZE = 20


class DecisionOutcomes:
    def __init__(self, evidence: DecisionOutcomeEvidence) -> None:
        self.evidence = evidence
        self.opening = evidence.decisions.opening
        self.db = evidence.decisions.db
        self.owner = evidence.decisions.owner

    def _row(self, account: str, identity: str) -> DecisionOutcome:
        row = self.db.scalar(
            select(DecisionOutcome).where(
                DecisionOutcome.account_id == account, DecisionOutcome.id == identity
            )
        )
        if row is None:
            raise OpeningNotFound("未找到本人账户的结果核验。")
        return row

    @staticmethod
    def _summary(row: DecisionOutcome) -> OutcomeSummary:
        return OutcomeSummary.model_validate(row, from_attributes=True).model_copy(
            update={
                "recorded_at": ensure_china_timezone(row.recorded_at),
                "superseded_at": ensure_china_timezone(row.superseded_at)
                if row.superseded_at
                else None,
            }
        )

    def list(
        self, portfolio: str, account: str, decision: str | None, cursor: str | None
    ) -> OutcomePage:
        self.opening.require_account(portfolio, account)
        query = select(DecisionOutcome).where(DecisionOutcome.account_id == account)
        if decision is not None:
            self.evidence.decisions.get(portfolio, account, decision)
            query = query.where(DecisionOutcome.decision_id == decision)
        if cursor:
            before = self._row(account, cursor)
            if decision is not None and before.decision_id != decision:
                raise OpeningNotFound("分页位置与所选决定不一致。")
            query = query.where(
                tuple_(DecisionOutcome.recorded_at, DecisionOutcome.id)
                < tuple_(literal(before.recorded_at), literal(before.id))
            )
        rows = self.db.scalars(
            query.order_by(DecisionOutcome.recorded_at.desc(), DecisionOutcome.id.desc()).limit(
                PAGE_SIZE + 1
            )
        ).all()
        return OutcomePage(
            items=[self._summary(row) for row in rows[:PAGE_SIZE]],
            next_cursor=rows[PAGE_SIZE - 1].id if len(rows) > PAGE_SIZE else None,
        )

    def get(self, portfolio: str, account: str, identity: str) -> OutcomeRead:
        self.opening.require_account(portfolio, account)
        return self._read(self._row(account, identity))

    def _read(self, row: DecisionOutcome) -> OutcomeRead:
        if "sha256:" + content_hash(row.evidence) != row.evidence_hash:
            raise OpeningConflict("冻结复盘的证据摘要校验失败。")
        evidence = OutcomeEvidence.model_validate(row.evidence)
        confirmations = {item.posting_id for item in evidence.trades}
        reversed_postings = (
            self.db.scalars(
                select(ExternalLedgerPosting.reverses_id)
                .where(
                    ExternalLedgerPosting.action == "reverse",
                    ExternalLedgerPosting.reverses_id.in_(confirmations),
                )
                .order_by(ExternalLedgerPosting.reverses_id)
            ).all()
            if confirmations
            else []
        )
        successor = self.db.scalar(
            select(DecisionOutcome.id).where(DecisionOutcome.replaces_id == row.id)
        )
        return OutcomeRead(
            **self._summary(row).model_dump(),
            evidence=evidence,
            evidence_hash=row.evidence_hash,
            recorded_by=row.recorded_by,
            assessment=row.assessment,
            difference=row.difference,
            review=row.review,
            actions=[ImprovementAction.model_validate(item) for item in row.actions],
            replaces_id=row.replaces_id,
            replaced_by_id=successor,
            reversed_posting_ids=[item for item in reversed_postings if item],
        )

    def _retry(self, command: OutcomeCreate, key: str, digest: str) -> OutcomeRead | None:
        row = self.db.scalar(
            select(DecisionOutcome).where(
                DecisionOutcome.account_id == command.account_id, DecisionOutcome.request_key == key
            )
        )
        if row is None:
            return None
        if row.request_hash != digest:
            raise OpeningConflict("该请求编号已用于另一份结果核验。")
        return self._read(row)

    def record(self, command: OutcomeCreate, key: str) -> OutcomeRead:
        self.opening.require_editor()
        self.opening.require_account(command.portfolio_id, command.account_id, lock=True)
        digest = content_hash(command.model_dump(mode="json"))
        replay = self._retry(command, key, digest)
        if replay is not None:
            return replay
        try:
            return self._record_new(command, key, digest)
        except (OpeningConflict, IntegrityError) as error:
            self.db.rollback()
            replay = self._retry(command, key, digest)
            if replay is not None:
                return replay
            if isinstance(error, OpeningConflict):
                raise
            raise OpeningConflict("所选成交行已有当前归属，或核验版本已变化。") from error

    def _record_new(self, command: OutcomeCreate, key: str, digest: str) -> OutcomeRead:
        preview = self.evidence.preview(command)
        if preview.evidence_hash != command.evidence_hash:
            raise OpeningConflict("核验来源或决定状态已变化，请重新预览。")
        retired = preview.evidence.decision_retired_at
        if (
            retired
            and command.status != "deviated"
            and any(row.trade.traded_at > retired for row in preview.evidence.trades)
        ):
            raise OpeningConflict("决定退役后发生的成交须按偏差记录并说明原因。")
        latest = self.db.scalar(
            select(DecisionOutcome.id).where(
                DecisionOutcome.decision_id == command.decision_id,
                DecisionOutcome.superseded_at.is_(None),
            )
        )
        if latest != command.replaces_id:
            raise OpeningConflict("当前核验版本已变化，请从最新记录追加复核。")
        now = now_china()
        if latest is not None:
            replaced = self.db.scalar(
                update(DecisionOutcome)
                .where(DecisionOutcome.id == latest, DecisionOutcome.superseded_at.is_(None))
                .values(superseded_at=now)
                .returning(DecisionOutcome.id)
            )
            if replaced is None:
                raise OpeningConflict("当前核验版本已变化，请刷新记录。")
            self.db.execute(
                update(DecisionOutcomeTrade)
                .where(
                    DecisionOutcomeTrade.outcome_id == latest,
                    DecisionOutcomeTrade.released_at.is_(None),
                )
                .values(released_at=now)
            )
        row = DecisionOutcome(
            id=str(uuid4()),
            account_id=command.account_id,
            decision_id=command.decision_id,
            request_key=key,
            request_hash=digest,
            status=command.status,
            evidence=preview.evidence.model_dump(mode="json"),
            evidence_hash=preview.evidence_hash,
            assessment=command.assessment,
            difference=command.difference,
            review=command.review,
            actions=[
                ImprovementAction(
                    **action.model_dump(), id=str(uuid4()), owner_id=self.owner
                ).model_dump(mode="json")
                for action in command.actions
            ],
            recorded_by=self.owner,
            recorded_at=now,
            replaces_id=latest,
        )
        self.db.add(row)
        self.db.flush()
        self.db.add_all(
            DecisionOutcomeTrade(
                outcome_id=row.id, posting_id=item.posting_id, row_number=item.row_number
            )
            for item in preview.evidence.trades
        )
        write_audit(
            self.db,
            "decision_outcome.recorded",
            "DecisionOutcome",
            "已记录人工结果核验与复盘。",
            self.owner,
            row.id,
            {
                "decision_id": row.decision_id,
                "evidence_hash": row.evidence_hash,
                "status": row.status,
                "replaces_id": latest,
            },
        )
        self.db.flush()
        result = self._read(row)
        self.db.commit()
        return result
