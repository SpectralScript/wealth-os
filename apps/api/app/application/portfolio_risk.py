"""冻结业务风险、复用同一 ProgramRun 并追加人工例外。"""

from collections.abc import Mapping
from datetime import timedelta
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from sqlalchemy import literal, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.portfolio_opening import OpeningConflict, OpeningForbidden, OpeningNotFound
from app.application.portfolio_risk_data import RiskDataIncomplete, freeze_risk_history
from app.application.portfolio_valuation import PortfolioValuations
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionRecord,
    submit_execution,
)
from app.application.quant_gateway import QuantGateway, QuantGatewayInputError
from app.core.canonical import stable_hash
from app.core.config import get_settings
from app.core.time import ensure_china_timezone, now_china
from app.domain.portfolio_risk import (
    ANNUALIZATION,
    CASH_ASSET,
    RETURN_SESSIONS,
    PortfolioRiskAssessmentCreate,
    PortfolioRiskBreach,
    PortfolioRiskInput,
    PortfolioRiskList,
    PortfolioRiskListEntry,
    PortfolioRiskNative,
    PortfolioRiskRead,
    PortfolioRiskSummary,
    RiskExceptionCreate,
    RiskExceptionRead,
    RiskExposure,
)
from app.domain.portfolio_valuation import ValuationDetails
from app.domain.program_run import ProgramRunStatus
from app.domain.risk_execution import OPERATION, ExecutionSubmission, freeze_risk_input
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.models import Account, PortfolioRiskAssessment, PortfolioRiskException
from app.services.auth import write_audit

PAGE_SIZE = 20


def _exposures(valuation: ValuationDetails) -> list[RiskExposure]:
    native = valuation.valuation
    labels = {row.instrument_id: row.symbol for row in valuation.business_input.price.prices}
    return [
        RiskExposure(
            instrument_id=identity,
            symbol="现金" if identity == CASH_ASSET else labels[identity],
            weight=Decimal(weight),
            market_value=Decimal(
                native.cash if identity == CASH_ASSET else native.market_values[identity]
            ),
        )
        for identity, weight in native.weights.items()
    ]


def _breaches(
    inputs: PortfolioRiskInput,
    technical: PortfolioRiskNative | None,
) -> list[PortfolioRiskBreach]:
    limits = inputs.request.limits
    checks = [
        PortfolioRiskBreach(
            metric="single_security_weight",
            observed=row.weight,
            limit=limits.single_security_weight,
            instrument_id=row.instrument_id,
        )
        for row in inputs.exposures
        if row.instrument_id != CASH_ASSET and row.weight > limits.single_security_weight
    ]
    if technical:
        actual = Decimal(str(technical.annualized_volatility))
        if actual > limits.annualized_volatility:
            checks.append(
                PortfolioRiskBreach(
                    metric="annualized_volatility",
                    observed=actual,
                    limit=limits.annualized_volatility,
                )
            )
    return checks


class PortfolioRisks:
    def __init__(
        self, db: Session, owner: str, roles: frozenset[str], gateway: QuantGateway
    ) -> None:
        self.db = db
        self.owner = owner
        self.roles = roles
        self.gateway = gateway
        self.valuations = PortfolioValuations(db, owner, roles, gateway)
        self.opening = self.valuations.opening
        self.runs = SqlExecutionRepository(db)

    def _current(self, account: Account, checkpoint_id: str) -> bool:
        latest = self.valuations.checkpoint(account)
        return bool(
            latest
            and latest[0].id == checkpoint_id
            and account.portfolio.status == "active"
            and account.currency == "CNY"
            and account.portfolio.base_currency == "CNY"
            and not self.valuations.facts.has_untracked_movements(account)
        )

    def _record(self, account: Account, identity: str) -> PortfolioRiskAssessment:
        result = self.db.scalar(
            select(PortfolioRiskAssessment).where(
                PortfolioRiskAssessment.account_id == account.id,
                PortfolioRiskAssessment.id == identity,
            )
        )
        if result is None:
            raise OpeningNotFound("未找到本人账户的风险记录。")
        return result

    def list(self, portfolio: str, account_id: str, cursor: str | None) -> PortfolioRiskList:
        account = self.opening.require_account(portfolio, account_id)
        query = select(PortfolioRiskAssessment).where(
            PortfolioRiskAssessment.account_id == account.id
        )
        if cursor:
            previous = self._record(account, cursor)
            query = query.where(
                tuple_(PortfolioRiskAssessment.created_at, PortfolioRiskAssessment.id)
                < tuple_(literal(previous.created_at), literal(previous.id))
            )
        rows = self.db.scalars(
            query.order_by(
                PortfolioRiskAssessment.created_at.desc(),
                PortfolioRiskAssessment.id.desc(),
            ).limit(PAGE_SIZE + 1)
        ).all()
        page = rows[:PAGE_SIZE]
        records = self.runs.owned_many(
            self.owner, {row.program_run_id for row in page if row.program_run_id}
        )
        return PortfolioRiskList(
            items=[
                PortfolioRiskListEntry(
                    **self._summary(row, inputs).model_dump(),
                    history_metrics=self._technical(records.get(row.program_run_id or "")),
                    history_exposures=inputs.exposures,
                )
                for row, inputs in (
                    (row, PortfolioRiskInput.model_validate(row.inputs)) for row in page
                )
            ],
            next_cursor=rows[PAGE_SIZE - 1].id if len(rows) > PAGE_SIZE else None,
        )

    def get(self, portfolio: str, account_id: str, identity: str) -> PortfolioRiskRead:
        account = self.opening.require_account(portfolio, account_id)
        return self._read(account, self._record(account, identity))

    def create(self, command: PortfolioRiskAssessmentCreate) -> PortfolioRiskRead:
        self.opening.require_editor()
        account = self.opening.require_account(command.portfolio_id, command.account_id, lock=True)
        valuation = self.valuations.get(
            command.portfolio_id, command.account_id, command.valuation_id
        )
        checkpoint = valuation.business_input.checkpoint.id
        if not self._current(account, checkpoint):
            raise OpeningConflict("估值对应的账本已失效，请先冻结当前确认版本。")
        inputs = PortfolioRiskInput(
            request=command,
            valued_at=valuation.valued_at,
            valuation_hash=valuation.valuation_hash,
            checkpoint_id=checkpoint,
            exposures=_exposures(valuation),
        )
        matrix = self._prepare(command, valuation, inputs)
        digest = str(stable_hash(inputs.model_dump()))
        lookup = select(PortfolioRiskAssessment).where(
            PortfolioRiskAssessment.input_hash == digest,
            PortfolioRiskAssessment.account_id == account.id,
        )
        row = self.db.scalar(lookup)
        if row is None:
            run_id = self._submit(inputs, matrix, digest) if matrix is not None else None
            insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else pg_insert
            created_id = self.db.scalar(
                insert(PortfolioRiskAssessment)
                .values(
                    id=str(uuid4()),
                    account_id=account.id,
                    valuation_id=valuation.id,
                    program_run_id=run_id,
                    input_hash=digest,
                    created_at=now_china(),
                    inputs=inputs.model_dump(mode="json"),
                )
                .on_conflict_do_nothing(index_elements=["account_id", "input_hash"])
                .returning(PortfolioRiskAssessment.id)
            )
            row = self.db.scalars(lookup).one()
            if created_id:
                write_audit(
                    self.db,
                    "portfolio.risk_frozen",
                    "portfolio_risk_assessment",
                    "已固定估值版本与本次风险阈值。",
                    self.owner,
                    row.id,
                    {"valuation_id": valuation.id, "program_run_id": run_id},
                )
        result = self._read(account, row)
        self.db.commit()
        return result

    def _prepare(
        self,
        command: PortfolioRiskAssessmentCreate,
        valuation: ValuationDetails,
        inputs: PortfolioRiskInput,
    ) -> Mapping[str, Mapping[str, float]] | None:
        try:
            window = freeze_risk_history(self.db, self.gateway, self.owner, command, valuation)
            inputs.history = window.evidence
            return self.gateway.estimate_close_covariance(
                window.closes,
                cash_asset_id=CASH_ASSET,
                minimum_observations=RETURN_SESSIONS,
                source_identity=window.evidence.source_identity,
            )
        except RiskDataIncomplete as error:
            inputs.history = error.history
            inputs.blocker = error.blocker
        except QuantGatewayInputError as error:
            inputs.blocker = RiskDataIncomplete("risk_covariance_unavailable", str(error)).blocker
        return None

    def _submit(
        self,
        inputs: PortfolioRiskInput,
        matrix: Mapping[str, Mapping[str, float]],
        digest: str,
    ) -> str:
        catalog = FixedEnvironmentCatalog()
        profile = next(
            (entry for entry in catalog.entries() if entry["operation"] == OPERATION), None
        )
        if (
            profile is None
            or inputs.history is None
            or profile["execution_environment_id"] != inputs.history.source_identity
        ):
            raise ExecutionEnvironmentError("冻结输入与当前平台风险执行环境不一致。")
        record, _ = submit_execution(
            self.runs,
            catalog,
            owner=self.owner,
            active=True,
            command=ExecutionSubmission(
                freeze_risk_input(
                    matrix,
                    {row.instrument_id: float(row.weight) for row in inputs.exposures},
                    ANNUALIZATION,
                ),
                profile["profile_id"],
                f"portfolio-risk:{digest.removeprefix('sha256:')}",
            ),
            now=now_china(),
            queue=get_settings().celery_research_queue,
            commit=False,
        )
        return record.run.run_id

    def approve(
        self,
        portfolio: str,
        account_id: str,
        identity: str,
        command: RiskExceptionCreate,
        key: str,
    ) -> PortfolioRiskRead:
        if "admin" not in self.roles:
            raise OpeningForbidden("只有管理员可批准固定风险例外。")
        account = self.opening.require_account(portfolio, account_id, lock=True)
        row = self._record(account, identity)
        previous = self.db.scalar(
            select(PortfolioRiskException).where(
                PortfolioRiskException.assessment_id == identity,
                PortfolioRiskException.request_key == key,
            )
        )
        view = self._read(account, row)
        if previous is not None:
            if (
                RiskExceptionRead.model_validate(previous, from_attributes=True).model_dump(
                    include={"reason", "duration_days", "result_hash"}
                )
                != command.model_dump()
            ):
                raise OpeningConflict("该请求编号已用于另一处置。")
            return view
        if view.decision != "review_required" or view.result_hash != command.result_hash:
            raise OpeningConflict("只有当前账本下已完成且仍超限的同一结果可申请豁免。")
        now = now_china()
        disposition = PortfolioRiskException(
            id=str(uuid4()),
            assessment_id=identity,
            request_key=key,
            result_hash=command.result_hash,
            approved_by=self.owner,
            approved_at=now,
            expires_at=now + timedelta(days=command.duration_days),
            duration_days=command.duration_days,
            reason=command.reason,
        )
        self.db.add(disposition)
        write_audit(
            self.db,
            "portfolio.risk_exception_approved",
            "portfolio_risk_assessment",
            "已批准指定风险结果的限期业务例外。",
            self.owner,
            identity,
            {"exception_id": disposition.id, "result_hash": command.result_hash},
        )
        self.db.flush()
        result = self._read(account, row)
        self.db.commit()
        return result

    @staticmethod
    def _technical(record: ExecutionRecord | None) -> PortfolioRiskNative | None:
        if record and record.run.status == ProgramRunStatus.SUCCEEDED and record.result_projection:
            return PortfolioRiskNative.model_validate(record.result_projection)
        return None

    @staticmethod
    def _summary(row: PortfolioRiskAssessment, inputs: PortfolioRiskInput) -> PortfolioRiskSummary:
        return PortfolioRiskSummary(
            id=row.id,
            created_at=ensure_china_timezone(row.created_at),
            valuation_id=row.valuation_id,
            valued_at=inputs.valued_at,
        )

    def _read(self, account: Account, row: PortfolioRiskAssessment) -> PortfolioRiskRead:
        inputs = PortfolioRiskInput.model_validate(row.inputs)
        current = self._current(account, inputs.checkpoint_id)
        record = self.runs.owned(self.owner, row.program_run_id) if row.program_run_id else None
        technical = self._technical(record)
        result_hash = (
            str(stable_hash({"run_id": row.program_run_id, "result": technical.model_dump()}))
            if technical
            else None
        )
        breaches = _breaches(inputs, technical)
        exception = self._latest_exception(row.id)
        active = bool(
            exception
            and exception.result_hash == result_hash
            and exception.expires_at > now_china()
        )
        coverage: Literal["pending", "partial", "ready", "failed"] = (
            "ready"
            if technical
            else "partial"
            if inputs.blocker
            else "pending"
            if record and record.run.status in {ProgramRunStatus.QUEUED, ProgramRunStatus.RUNNING}
            else "failed"
        )
        decision: Literal["blocked", "within_limits", "review_required", "exception_active"] = (
            "blocked"
            if not technical or not current
            else "within_limits"
            if not breaches
            else "exception_active"
            if active
            else "review_required"
        )
        return PortfolioRiskRead(
            **self._summary(row, inputs).model_dump(),
            inputs=inputs,
            run_id=row.program_run_id,
            run_status=record.run.status.value if record else None,
            coverage=coverage,
            decision=decision,
            is_current=current,
            result_hash=result_hash,
            technical=technical,
            breaches=breaches,
            exception=exception,
        )

    def _latest_exception(self, identity: str) -> RiskExceptionRead | None:
        value = self.db.scalar(
            select(PortfolioRiskException)
            .where(
                PortfolioRiskException.assessment_id == identity,
            )
            .order_by(PortfolioRiskException.approved_at.desc(), PortfolioRiskException.id.desc())
            .limit(1)
        )
        if value is None:
            return None
        return RiskExceptionRead(
            id=value.id,
            reason=value.reason,
            duration_days=value.duration_days,
            approved_by=value.approved_by,
            approved_at=ensure_china_timezone(value.approved_at),
            expires_at=ensure_china_timezone(value.expires_at),
            result_hash=value.result_hash,
        )
