"""本人策略目录、研究组合与验证依据。"""

import json
from datetime import datetime
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.api.v1.portfolios import CurrentUser, DbSession
from app.api.v1.resonance import edit, snapshot
from app.application.strategy_center import Plan, backtest, frozen
from app.application.strategy_monitor import overview
from app.application.strategy_observations import link_evidence, observation_time, weekly
from app.application.strategy_registry import METHODS
from app.core.time import ensure_china_timezone, now_china
from app.domain.strategy_core import published_codes
from app.domain.strategy_kernel import FeedError, Row
from app.domain.strategy_routing import SUB_STRATEGIES
from app.models import Account, Portfolio
from app.models.decision_outcome import DecisionOutcome, DecisionOutcomeTrade
from app.models.external_fact import ExternalFactImport, ExternalLedgerPosting
from app.models.investment_decision import Decision as InvestmentDecision
from app.models.research_fusion import FusionStudy
from app.models.research_opportunity import ResearchOpportunity
from app.models.research_project import ResearchProject
from app.models.resonance import ResonanceRun
from app.models.strategy_portfolio import StrategyPortfolio
from app.models.strategy_version import StrategyVersion
from app.services.auth import write_audit

router = APIRouter(prefix="/strategy-center", tags=["strategy-center"])


def brief(p: StrategyPortfolio) -> Row:
    return dict(
        id=p.id,
        revision=p.revision,
        digest=p.digest,
        status=p.status,
        created=p.created_at,
        reviews=p.reviews,
        **p.spec,
    )


def run_view(item: Row) -> Row:
    return {
        "generated": item.get("recorded")
        or (item["days"][-1].get("recorded") if item.get("days") else None),
        **{
            key: item.get(key)
            for key in (
                "id",
                "strategy",
                "mode",
                "account_id",
                "paused",
                "expired",
                "error",
                "reason",
                "due",
                "positions",
                "signals",
                "original",
                "equity",
                "version",
            )
        },
    }


def decision_symbol(d: InvestmentDecision) -> str | None:
    evidence = d.evidence
    opportunity = evidence.get("opportunity")
    proposal = evidence.get("proposal")
    if (
        not isinstance(opportunity, dict)
        or not isinstance(proposal, dict)
        or evidence.get("account_id") != d.account_id
    ):
        return None
    symbol = opportunity.get("symbol")
    if isinstance(symbol, str) and any(
        e["symbol"] == symbol for e in proposal["evidence"]["exposures"]
    ):
        return symbol
    return None


def matched_trades(db: DbSession, user: CurrentUser, portfolio: StrategyPortfolio) -> list[Row]:
    links = [
        r
        for r in portfolio.reviews
        if r.get("decision_id") and r.get("reference", {}).get("evidence")
    ]
    if not links:
        return []
    rows = db.execute(
        select(InvestmentDecision, DecisionOutcome, DecisionOutcomeTrade)
        .join(DecisionOutcome, DecisionOutcome.decision_id == InvestmentDecision.id)
        .join(DecisionOutcomeTrade, DecisionOutcomeTrade.outcome_id == DecisionOutcome.id)
        .join(ExternalLedgerPosting, ExternalLedgerPosting.id == DecisionOutcomeTrade.posting_id)
        .join(ExternalFactImport, ExternalFactImport.id == ExternalLedgerPosting.import_id)
        .join(Account, Account.id == InvestmentDecision.account_id)
        .join(Portfolio, Portfolio.id == Account.portfolio_id)
        .where(
            InvestmentDecision.id.in_([r["decision_id"] for r in links]),
            InvestmentDecision.confirmed_by == user.id,
            InvestmentDecision.lifecycle == "current",
            Portfolio.user_id == user.id,
            Portfolio.status == "active",
            DecisionOutcome.account_id == Account.id,
            ExternalFactImport.account_id == Account.id,
            ExternalFactImport.status == "confirmed",
            ExternalLedgerPosting.action == "confirm",
            DecisionOutcome.superseded_at.is_(None),
            DecisionOutcomeTrade.released_at.is_(None),
        )
    )
    trades = []
    for decision, outcome, assignment in rows:
        if outcome.evidence.get("decision_evidence_hash") != decision.evidence_hash:
            continue
        for record in outcome.evidence.get("trades", []):
            if (
                record["posting_id"] != assignment.posting_id
                or record["row_number"] != assignment.row_number
            ):
                continue
            trade = record["trade"]
            day = str(ensure_china_timezone(datetime.fromisoformat(trade["traded_at"])).date())
            if any(
                r["decision_id"] == decision.id
                and ref["evidence"] == decision.evidence_hash
                and ref["account"] == decision.account_id
                and ref["due"] == day
                and ref["symbol"] == trade["symbol"]
                and ref["side"] == ("买入" if trade["side"] == "buy" else "卖出")
                for r in links
                for ref in [r["reference"]]
            ):
                trades.append(
                    dict(
                        day=day,
                        symbol=trade["symbol"],
                        qty=trade["quantity"],
                        price=trade["price"],
                        side=trade["side"],
                        decision=decision.id,
                        posting=assignment.posting_id,
                        row=assignment.row_number,
                    )
                )
    return trades


def decisions(db: DbSession, user: CurrentUser) -> list[Row]:
    statement = (
        select(InvestmentDecision, Account, DecisionOutcome)
        .join(Account, Account.id == InvestmentDecision.account_id)
        .join(Portfolio, Portfolio.id == Account.portfolio_id)
        .outerjoin(
            DecisionOutcome,
            (DecisionOutcome.decision_id == InvestmentDecision.id)
            & (DecisionOutcome.account_id == Account.id)
            & DecisionOutcome.superseded_at.is_(None),
        )
        .where(
            Portfolio.user_id == user.id,
            Portfolio.status == "active",
            InvestmentDecision.confirmed_by == user.id,
        )
        .order_by(InvestmentDecision.confirmed_at.desc())
    )
    return [
        dict(
            id=d.id,
            account=a.id,
            name=a.name,
            portfolio=a.portfolio_id,
            at=d.confirmed_at,
            choice=d.outcome,
            symbol=decision_symbol(d),
            hash=d.evidence_hash,
            current=d.lifecycle == "current",
            result=o.status
            if o and o.evidence.get("decision_evidence_hash") == d.evidence_hash
            else None,
        )
        for d, a, o in db.execute(statement)
    ]


@router.get("", summary="汇总本人策略、实盘计划与研究记录")
def center(db: DbSession, user: CurrentUser) -> Row:
    runs = [
        run_view(snapshot(db, user, r))
        for r in db.scalars(
            select(ResonanceRun).where(
                ResonanceRun.owner == user.id,
                ResonanceRun.mode == "live",
                ResonanceRun.active_key.is_not(None),
                ResonanceRun.strategy.in_(published_codes()),
            )
        )
    ]
    portfolios = []
    now = now_china()
    for p in db.scalars(
        select(StrategyPortfolio)
        .where(StrategyPortfolio.owner == user.id)
        .order_by(StrategyPortfolio.created_at.desc())
    ):
        portfolios.append(brief(p))
    versions = [
        dict(id=v.id, name=v.name, version=v.version, enabled=v.enabled, artifact=v.artifact_id)
        for v in db.scalars(
            select(StrategyVersion)
            .where(StrategyVersion.owner_user_id == user.id)
            .order_by(StrategyVersion.name)
        )
    ]
    research = [
        dict(
            id=o.id,
            symbol=o.symbol,
            code=o.primary,
            title=o.headline,
            state=o.state,
            observed=observation_time(o.original),
            updated=ensure_china_timezone(o.updated_at),
        )
        for o in db.scalars(
            select(ResearchOpportunity)
            .where(
                ResearchOpportunity.owner_user_id == user.id,
                ResearchOpportunity.state.not_in(["closed", "reviewed", "invalidated"]),
                ResearchOpportunity.updated_at <= now,
            )
            .order_by(ResearchOpportunity.updated_at.desc())
        )
    ]
    studies = [
        dict(
            id=s.id,
            project=s.project_id,
            title=s.hypothesis_title,
            origin=s.result_origin,
            report=s.report,
            start=s.plan["calendar"][0],
            end=s.plan["calendar"][-1],
        )
        for s in db.scalars(
            select(FusionStudy)
            .join(ResearchProject, ResearchProject.id == FusionStudy.project_id)
            .where(ResearchProject.owner_user_id == user.id, FusionStudy.result_origin.is_not(None))
        )
    ]
    return dict(
        as_of=now,
        boards=SUB_STRATEGIES,
        benchmarks={k: v.title for k, v in METHODS.items() if k in published_codes()},
        registry=[m.describe() for m in METHODS.values() if m.code in published_codes()],
        runs=runs,
        versions=versions,
        research=research,
        portfolios=portfolios,
        studies=studies,
        decisions=decisions(db, user),
    )


def owned(db: DbSession, user: CurrentUser, identity: str) -> StrategyPortfolio:
    p = db.scalar(
        select(StrategyPortfolio).where(
            StrategyPortfolio.owner == user.id, StrategyPortfolio.id == identity
        )
    )
    if not p:
        raise HTTPException(404, "未找到该组合")
    return p


@router.get("/weekly/snapshot", summary="读取同批完整周线观察")
def weekly_snapshot(user: CurrentUser) -> Row:
    try:
        return weekly(user.id)
    except FeedError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/{identity}", summary="读取冻结回放与归档记录")
def detail(identity: str, db: DbSession, user: CurrentUser, compact: bool = False) -> Row:
    p = owned(db, user, identity)
    trades = matched_trades(db, user, p)
    if compact:
        projection = StrategyPortfolio.ledger
        result = db.execute(
            select(projection["replay"]["overview"], projection["forward"]["overview"]).where(
                StrategyPortfolio.id == p.id, StrategyPortfolio.owner == user.id
            )
        ).one()
        if result[0] and (result[1] or p.status == "ready"):
            return {**brief(p), "trades": trades, "replay": result[0], "forward": result[1]}
    return {**brief(p), "trades": trades, **p.ledger}


@router.get("/{identity}/day/{index}", summary="按交易日读取成员归属和成交")
def day_detail(
    identity: str, index: int, mode: Literal["forward", "replay"], db: DbSession, user: CurrentUser
) -> Row:
    p = owned(db, user, identity)
    if index < 0 or index > 100000:
        raise HTTPException(404, "无此交易日")
    accounts = StrategyPortfolio.ledger[mode]["accounts"]
    codes = list(p.spec["plan"]["weights"])
    query = select(
        *(
            field
            for code in codes
            for field in (
                accounts[code]["days"][index],
                accounts[code]["fills"],
                accounts[code]["capital"],
            )
        )
    ).where(StrategyPortfolio.id == p.id, StrategyPortfolio.owner == user.id)
    values = db.execute(query).one()
    result = {}
    for i, code in enumerate(codes):
        row, fills, capital = values[3 * i : 3 * i + 3]
        if not row:
            raise HTTPException(404, "无此交易日")
        result[code] = dict(
            capital=capital, days=[row], fills=[f for f in fills if f["day"] == row["day"]]
        )
    return result


def save(db: DbSession, user: CurrentUser, p: StrategyPortfolio, action: str) -> Row:
    try:
        db.flush()
        write_audit(
            db,
            "strategy_portfolio." + action,
            "StrategyPortfolio",
            "记录研究组合版本和处置。",
            user.id,
            p.id,
            dict(digest=p.digest, revision=p.revision),
        )
        db.commit()
    except (IntegrityError, StaleDataError) as exc:
        db.rollback()
        raise HTTPException(409, "组合已更新，请重新读取") from exc
    return brief(p)


@router.post("", summary="冻结组合并使用固定版本进行对照")
def create(plan: Plan, db: DbSession, user: CurrentUser) -> Row:
    edit(user)
    if set(plan.weights) - set(published_codes()):
        raise HTTPException(410, "该组合含已下架策略，仅支持查看历史记录")
    try:
        spec = frozen(plan)
    except FeedError as exc:
        raise HTTPException(409, str(exc)) from exc
    digest = sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    existing = db.scalar(
        select(StrategyPortfolio).where(
            StrategyPortfolio.owner == user.id, StrategyPortfolio.digest == digest
        )
    )
    if existing:
        return brief(existing)
    try:
        result = backtest(plan)
    except FeedError as exc:
        raise HTTPException(409, str(exc)) from exc
    result["overview"] = overview(result)
    p = StrategyPortfolio(
        owner=user.id, digest=digest, spec=spec, ledger=dict(replay=result), reviews=[]
    )
    db.add(p)
    return save(db, user, p, "freeze")


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int
    action: Literal["review", "reject"]
    decision_id: str | None = Field(default=None, max_length=36)
    note: str = Field(default="", max_length=500)


@router.post("/{identity}", summary="复核组合验证结果")
def change(identity: str, body: Decision, db: DbSession, user: CurrentUser) -> Row:
    edit(user)
    p = owned(db, user, identity)
    action = body.action
    if p.revision != body.revision:
        raise HTTPException(409, "组合已更新，请重新读取")
    if not body.note:
        raise HTTPException(422, "请填写核对说明")
    reference = {}
    if body.decision_id is not None:
        d = next(
            (d for d in decisions(db, user) if d["id"] == body.decision_id and d["current"]), None
        )
        if action not in ("review", "reject") or d is None:
            raise HTTPException(409, "复核只能关联本人当前有效的正式决定")
        try:
            reference = link_evidence(d, p.ledger)
        except FeedError as exc:
            raise HTTPException(409, str(exc)) from exc
    p.reviews = [
        *p.reviews,
        dict(
            action=action,
            reference=reference,
            decision_id=body.decision_id,
            note=body.note,
            at=now_china().isoformat(),
            revision=body.revision,
        ),
    ]
    return save(db, user, p, action)


@router.get("/etf/versions/list", summary="本人已登记的 ETF 持仓披露版本")
def etf_versions(db: DbSession, user: CurrentUser) -> list[Row]:
    from app.application.strategy_etf import bindings

    if not any(r.code in ("admin", "operator", "trader", "viewer") for r in user.roles):
        raise HTTPException(403, "没有数据读取权限")
    return [dict(id=r.id, label=r.label) for r in bindings(db, user.id)]


@router.get("/etf/{reference}/{symbol}", summary="核验 ETF 股票部分权重")
def etf_weights(reference: str, symbol: str, db: DbSession, user: CurrentUser) -> Row:
    import re

    from app.application.quant_gateway import QuantGatewayError
    from app.application.strategy_etf import lookthrough
    from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

    if not any(r.code in ("admin", "operator", "trader", "viewer") for r in user.roles):
        raise HTTPException(403, "没有数据读取权限")
    if not re.fullmatch(r"(?:5\d{5}\.SH|1[56]\d{4}\.SZ)", symbol):
        raise HTTPException(422, "请选择沪深 ETF")
    try:
        return lookthrough(db, user.id, reference, symbol, get_quant_gateway())
    except (ValueError, KeyError, TypeError, QuantGatewayError) as exc:
        raise HTTPException(409, "请核对本人固定版本、受管来源及最近一年完整披露") from exc
