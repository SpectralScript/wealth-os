"""固定估值、风险结果和换手约束，登记本人账户的调整候选。"""

import json
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from sqlalchemy import literal, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.application.portfolio_risk import PortfolioRisks
from app.application.program_runs import ExecutionEnvironmentError, submit_execution
from app.core.config import get_settings
from app.core.time import ensure_china_timezone, now_china
from app.domain.adjustment_proposals import (
    MAX_SECURITIES,
    OPERATION,
    AdjustmentEvidence,
    AdjustmentInput,
    AdjustmentProposalCreate,
    AdjustmentProposalList,
    AdjustmentProposalRead,
    AdjustmentProposalSummary,
    AdjustmentSubmission,
    validate_adjustment_result,
)
from app.domain.execution_identity import canonical, content_hash
from app.domain.portfolio_risk import ANNUALIZATION, CASH_ASSET, PortfolioRiskRead
from app.domain.program_run import ProgramRunStatus
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.models.adjustment_proposal import AdjustmentProposal
from app.services.auth import write_audit

PAGE_SIZE = 20
Eligibility = Literal["current", "risk_unavailable", "exception_inactive"]


class AdjustmentProposals:
    def __init__(self, risks: PortfolioRisks) -> None:
        self.risks = risks
        self.db = risks.db
        self.owner = risks.owner

    def _row(self, account: str, identity: str) -> AdjustmentProposal:
        row = self.db.scalar(
            select(AdjustmentProposal).where(
                AdjustmentProposal.account_id == account, AdjustmentProposal.id == identity
            )
        )
        if row is None:
            raise OpeningNotFound("未找到本人账户的调整建议。")
        return row

    @staticmethod
    def _summary(row: AdjustmentProposal) -> AdjustmentProposalSummary:
        return AdjustmentProposalSummary(
            id=row.id,
            risk_id=row.risk_id,
            valuation_id=row.valuation_id,
            run_id=row.run_id,
            created_at=ensure_china_timezone(row.created_at),
        )

    def list(self, portfolio: str, account_id: str, cursor: str | None) -> AdjustmentProposalList:
        account = self.risks.opening.require_account(portfolio, account_id)
        proposal = AdjustmentProposal
        query = select(proposal).where(proposal.account_id == account.id)
        if cursor:
            previous = self._row(account.id, cursor)
            query = query.where(
                tuple_(proposal.created_at, proposal.id)
                < tuple_(literal(previous.created_at), literal(previous.id))
            )
        rows = self.db.scalars(
            query.order_by(proposal.created_at.desc(), proposal.id.desc()).limit(PAGE_SIZE + 1)
        ).all()
        return AdjustmentProposalList(
            items=[self._summary(row) for row in rows[:PAGE_SIZE]],
            next_cursor=rows[PAGE_SIZE - 1].id if len(rows) > PAGE_SIZE else None,
        )

    def get(self, portfolio: str, account: str, identity: str) -> AdjustmentProposalRead:
        self.risks.opening.require_account(portfolio, account)
        row = self._row(account, identity)
        return self._read(row, self.risks.get(portfolio, account, row.risk_id))

    def create(self, command: AdjustmentProposalCreate) -> AdjustmentProposalRead:
        self.risks.opening.require_editor()
        account = self.risks.opening.require_account(
            command.portfolio_id, command.account_id, lock=True
        )
        risk = self.risks.get(command.portfolio_id, account.id, command.risk_id)
        if (
            not risk.is_current
            or risk.decision not in {"within_limits", "exception_active"}
            or risk.result_hash != command.risk_result_hash
            or risk.technical is None
            or risk.run_id is None
        ):
            raise OpeningConflict("请选择当前账本下风险已就绪且阈值通过或例外仍有效的固定结果。")
        source = self.risks.runs.owned(self.owner, risk.run_id)
        if source is None or source.run.runner.name != "risk.calculate":
            raise OpeningConflict("固定风险运行不可读取。")
        values = json.loads(source.input_json)
        weights = values["weights"]
        if (
            not 1 <= len(weights) - 1 <= MAX_SECURITIES
            or CASH_ASSET not in weights
            or values["annualization_factor"] != ANNUALIZATION
            or values["covariance_scale"] != "daily"
            or weights != {row.instrument_id: float(row.weight) for row in risk.inputs.exposures}
        ):
            raise OpeningConflict("当前支持含现金及 1—12 只证券的固定 CNY 组合。")
        valuation = self.risks.valuations.get(command.portfolio_id, account.id, risk.valuation_id)
        if valuation.valuation_hash != risk.inputs.valuation_hash or valuation.total_equity <= 0:
            raise OpeningConflict("固定估值需与风险输入匹配且净值为正。")
        exception = risk.exception if risk.decision == "exception_active" else None
        inputs = AdjustmentInput(
            evidence=AdjustmentEvidence(
                risk_id=risk.id,
                risk_result_hash=risk.result_hash,
                risk_run_id=risk.run_id,
                risk_run_input_hash="sha256:" + content_hash(values),
                risk_exception_id=exception.id if exception else None,
                risk_exception_expires_at=exception.expires_at if exception else None,
                valuation_id=valuation.id,
                valuation_hash=valuation.valuation_hash,
                checkpoint_id=valuation.checkpoint_id,
                valued_at=valuation.valued_at,
                limits=risk.inputs.request.limits,
                total_equity=valuation.total_equity,
                baseline_volatility=risk.technical.annualized_volatility,
                exposures=risk.inputs.exposures,
            ),
            policy=command.policy,
            covariance=values["covariance"],
            weights=weights,
        )
        frozen = inputs.model_dump(mode="json")
        digest = "sha256:" + content_hash(frozen)
        lookup = select(AdjustmentProposal).where(
            AdjustmentProposal.account_id == account.id, AdjustmentProposal.input_hash == digest
        )
        existing = self.db.scalar(lookup)
        if existing is not None:
            return self._read(existing, risk)
        catalog = FixedEnvironmentCatalog()
        profile = next((row for row in catalog.entries() if row["operation"] == OPERATION), None)
        if profile is None or not profile["dispatch_enabled"]:
            raise ExecutionEnvironmentError("当前没有可用的调整候选执行环境。")
        now = now_china()
        run, _ = submit_execution(
            self.risks.runs,
            catalog,
            owner=self.owner,
            active=True,
            command=AdjustmentSubmission(
                canonical(frozen), profile["profile_id"], "adjustment:" + digest
            ),
            now=now,
            queue=get_settings().celery_research_queue,
            commit=False,
        )
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else pg_insert
        created_id = self.db.scalar(
            insert(AdjustmentProposal)
            .values(
                id=str(uuid4()),
                account_id=account.id,
                risk_id=risk.id,
                valuation_id=valuation.id,
                input_hash=digest,
                run_id=run.run.run_id,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["account_id", "input_hash"])
            .returning(AdjustmentProposal.id)
        )
        row = self.db.scalars(lookup).one()
        if created_id:
            write_audit(
                self.db,
                "portfolio.adjustment_proposed",
                "adjustment_proposal",
                "已冻结估值、风险与约束，登记调整候选运行。",
                self.owner,
                row.id,
                {"run_id": row.run_id, "input_hash": digest, "risk_result_hash": risk.result_hash},
            )
        result = self._read(row, risk)
        self.db.commit()
        return result

    def _read(self, row: AdjustmentProposal, risk: PortfolioRiskRead) -> AdjustmentProposalRead:
        run = self.risks.runs.owned(self.owner, row.run_id)
        if run is None or run.run.runner.name != OPERATION:
            raise OpeningNotFound("调整候选的运行不可读取。")
        inputs = AdjustmentInput.model_validate_json(run.input_json)
        if row.input_hash != "sha256:" + content_hash(inputs.model_dump(mode="json")):
            raise OpeningConflict("调整候选的固定证据不一致。")
        result = (
            validate_adjustment_result(run.result_projection, inputs)
            if run.run.status == ProgramRunStatus.SUCCEEDED and run.result_projection is not None
            else None
        )
        limit = inputs.evidence.limits.annualized_volatility
        volatility_blocked = (
            [
                item.scenario
                for item in result.alternatives
                if item.native and Decimal(str(item.native.annualized_volatility)) > limit
            ]
            if result
            else []
        )
        return AdjustmentProposalRead(
            **self._summary(row).model_dump(),
            evidence=inputs.evidence,
            policy=inputs.policy,
            input_hash=row.input_hash,
            source_identity=json.loads(run.environment_json)["execution_environment_id"],
            run_status=run.run.status,
            result_hash="sha256:" + content_hash(result.model_dump(mode="json"))
            if result
            else None,
            result=result,
            eligibility=self._eligibility(inputs.evidence, risk),
            volatility_blocked=volatility_blocked,
        )

    @staticmethod
    def _eligibility(evidence: AdjustmentEvidence, risk: PortfolioRiskRead) -> Eligibility:
        if not risk.is_current or risk.result_hash != evidence.risk_result_hash:
            return "risk_unavailable"
        if evidence.risk_exception_id is not None:
            return (
                "current"
                if risk.decision == "exception_active"
                and risk.exception is not None
                and risk.exception.id == evidence.risk_exception_id
                else "exception_inactive"
            )
        return "current" if risk.decision == "within_limits" else "risk_unavailable"
