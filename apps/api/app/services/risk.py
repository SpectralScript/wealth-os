from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Portfolio, RiskCheckResult, RiskRule
from app.risk.base import RiskCheck, RiskRuleSnapshot, TradeIntent
from app.risk.engine import check_cash_available
from app.services.portfolio import summarize_portfolio


def get_active_risk_rule(
    db: Session,
    *,
    portfolio_id: str,
    rule_code: str,
    trade_date: date,
) -> RiskRule | None:
    return db.scalar(
        select(RiskRule)
        .where(
            RiskRule.portfolio_id == portfolio_id,
            RiskRule.rule_code == rule_code,
            RiskRule.status == "active",
            RiskRule.effective_from <= trade_date,
            (RiskRule.effective_to.is_(None) | (RiskRule.effective_to >= trade_date)),
        )
        .order_by(RiskRule.effective_from.desc())
    )


def execute_risk_check(
    db: Session,
    *,
    portfolio: Portfolio,
    check_type: str,
    market: str,
    symbol: str,
    side: str,
    quantity: int,
    price: Decimal,
    trade_date: date,
) -> RiskCheckResult:
    risk_rule = get_active_risk_rule(
        db,
        portfolio_id=portfolio.id,
        rule_code=check_type,
        trade_date=trade_date,
    )
    if risk_rule is None:
        raise ValueError(f"未找到有效风控规则：{check_type}")

    if check_type != "cash_check":
        raise ValueError(f"暂不支持该风控检查类型：{check_type}")

    summary = summarize_portfolio(db, portfolio)
    check = check_cash_available(
        intent=TradeIntent(
            market=market,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            trade_date=trade_date,
        ),
        available_cash=summary.available_cash,
        rule=RiskRuleSnapshot(
            rule_code=risk_rule.rule_code,
            severity=risk_rule.severity,
            parameters=risk_rule.parameters,
        ),
    )
    return persist_risk_check_result(db, portfolio=portfolio, check=check, risk_rule=risk_rule)


def list_risk_check_results(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[RiskCheckResult]:
    statement = select(RiskCheckResult).join(Portfolio).where(Portfolio.user_id == user_id)
    if portfolio_id:
        statement = statement.where(RiskCheckResult.portfolio_id == portfolio_id)
    if status:
        statement = statement.where(RiskCheckResult.status == status)
    return list(
        db.scalars(
            statement.order_by(RiskCheckResult.checked_at.desc()).offset(offset).limit(limit)
        )
    )


def persist_risk_check_result(
    db: Session,
    *,
    portfolio: Portfolio,
    check: RiskCheck,
    risk_rule: RiskRule | None = None,
) -> RiskCheckResult:
    result = RiskCheckResult(
        portfolio=portfolio,
        risk_rule=risk_rule,
        check_type=check.check_type,
        status=check.status,
        severity=check.severity,
        subject_type=check.subject_type,
        subject_id=check.subject_id,
        evidence=check.evidence,
        message=check.message,
    )
    db.add(result)
    db.flush()
    db.refresh(result)
    return result
