"""已授权真实账户的离线外部事实对账接口。"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header
from sqlalchemy import select

from app.api.v1.portfolios import CurrentUser, DbSession, opening_errors
from app.application.external_facts import ExternalFacts
from app.domain.external_facts import (
    FactDecision,
    FactImportDetail,
    FactImportPage,
    FactReviewVersion,
    ManualFactBatch,
    StatementUpload,
)
from app.domain.strategy_core import published_codes
from app.models.resonance import ResonanceRun
from app.services.strategy_runtime.tracking import advance

router = APIRouter(prefix="/external-facts", tags=["external-facts"])


def external_facts(current_user: CurrentUser, db: DbSession) -> ExternalFacts:
    return ExternalFacts(db, current_user.id, frozenset(role.code for role in current_user.roles))


Facts = Annotated[ExternalFacts, Depends(external_facts)]


@router.post("", status_code=201, summary="登记并核对离线账单")
def upload_external_statement(
    payload: StatementUpload,
    facts: Facts,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> FactImportDetail:
    with opening_errors():
        return facts.upload(payload, key)


@router.post("/manual", status_code=201, summary="登记本人券商已发生的成交和资金事实")
def record_manual_facts(
    payload: ManualFactBatch,
    facts: Facts,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> FactImportDetail:
    with opening_errors():
        return facts.manual(payload, key)


@router.get("", summary="分页列出本人真实账户的离线账单")
def list_external_statements(
    portfolio_id: str,
    account_id: str,
    facts: Facts,
    cursor: str | None = None,
) -> FactImportPage:
    with opening_errors():
        return facts.list_imports(portfolio_id, account_id, cursor)


@router.get("/{identity}", summary="回读离线账单匹配、差异与入账回执")
def get_external_statement(
    identity: str,
    portfolio_id: str,
    account_id: str,
    facts: Facts,
) -> FactImportDetail:
    with opening_errors():
        return facts.get(portfolio_id, account_id, identity)


@router.put("/{identity}/recheck", summary="重核原账单与当前来源")
def recheck_external_statement(
    identity: str,
    portfolio_id: str,
    account_id: str,
    payload: FactReviewVersion,
    facts: Facts,
) -> FactImportDetail:
    with opening_errors():
        return facts.recheck(portfolio_id, account_id, identity, payload.expected_version)


def _refresh_live(facts: Facts, account_id: str, background: BackgroundTasks) -> None:
    runs = facts.db.scalars(
        select(ResonanceRun)
        .filter_by(owner=facts.owner, account_id=account_id, mode="live")
        .where(ResonanceRun.active_key.is_not(None), ResonanceRun.strategy.in_(published_codes()))
    )
    for run in runs:
        if not run.state.get("paused"):
            background.add_task(advance, run.id)


@router.put("/{identity}/withdraw", summary="撤回未入账的待确认记录")
def withdraw_external_statement(
    identity: str,
    portfolio_id: str,
    account_id: str,
    payload: FactReviewVersion,
    background: BackgroundTasks,
    facts: Facts,
) -> FactImportDetail:
    with opening_errors():
        result = facts.withdraw(portfolio_id, account_id, identity, payload.expected_version)
        _refresh_live(facts, account_id, background)
        return result


@router.put("/{identity}/confirmation", summary="人工确认账单并追加真实账本事实")
def confirm_external_statement(
    identity: str,
    portfolio_id: str,
    account_id: str,
    payload: FactDecision,
    background: BackgroundTasks,
    facts: Facts,
) -> FactImportDetail:
    with opening_errors():
        result = facts.confirm(portfolio_id, account_id, identity, payload)
        _refresh_live(facts, account_id, background)
        return result


@router.put("/{identity}/reversal", summary="追加冲销回执并恢复确认前的账本")
def reverse_external_statement(
    identity: str,
    portfolio_id: str,
    account_id: str,
    payload: FactDecision,
    background: BackgroundTasks,
    facts: Facts,
) -> FactImportDetail:
    with opening_errors():
        result = facts.reverse(portfolio_id, account_id, identity, payload)
        _refresh_live(facts, account_id, background)
        return result
