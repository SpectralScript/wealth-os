from sqlalchemy.orm import Session

from app.models import Portfolio, RiskCheckResult, RiskRule
from app.risk.base import RiskCheck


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
