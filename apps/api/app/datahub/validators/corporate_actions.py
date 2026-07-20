from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from app.datahub.providers.common import NormalizedCorporateAction


@dataclass(frozen=True)
class CorporateActionQualityFinding:
    check_code: str
    severity: str
    market: str
    symbol: str
    issue_date: date
    message: str
    evidence: dict[str, object] = field(default_factory=dict)


def validate_corporate_actions(
    actions: list[NormalizedCorporateAction],
) -> list[CorporateActionQualityFinding]:
    findings: list[CorporateActionQualityFinding] = []
    version_counts = Counter((action.source_event_id, action.source_hash) for action in actions)
    for action in actions:
        if version_counts[(action.source_event_id, action.source_hash)] > 1:
            findings.append(
                finding(
                    action,
                    check_code="DUPLICATE_CORPORATE_ACTION_VERSION",
                    severity="error",
                    message="同一公司行动来源版本在本批次重复出现。",
                    evidence={
                        "source_event_id": action.source_event_id,
                        "source_hash": action.source_hash,
                        "duplicate_count": version_counts[
                            (action.source_event_id, action.source_hash)
                        ],
                    },
                )
            )
        if action.payable_date is not None and action.payable_date < action.ex_date:
            findings.append(
                finding(
                    action,
                    check_code="CORPORATE_ACTION_DATE_ORDER",
                    severity="error",
                    message="公司行动派付日早于除权除息日。",
                    evidence={
                        "ex_date": action.ex_date.isoformat(),
                        "payable_date": action.payable_date.isoformat(),
                    },
                )
            )
        economic_terms = [
            value for key, value in action.terms.items() if key.endswith("_per_share")
        ]
        if not economic_terms:
            findings.append(
                finding(
                    action,
                    check_code="CORPORATE_ACTION_TERMS_MISSING",
                    severity="warning",
                    message="公司行动没有可用于现金或持仓调整的每股条款。",
                    evidence={"terms": action.terms},
                )
            )
        negative_terms = {
            key: value
            for key, value in action.terms.items()
            if key.endswith("_per_share") and is_negative_decimal(value)
        }
        if negative_terms:
            findings.append(
                finding(
                    action,
                    check_code="CORPORATE_ACTION_TERMS_NEGATIVE",
                    severity="error",
                    message="公司行动每股条款不能为负数。",
                    evidence={"negative_terms": negative_terms},
                )
            )
    return findings


def is_negative_decimal(value: object) -> bool:
    try:
        return Decimal(str(value)) < 0
    except (InvalidOperation, ValueError):
        return False


def finding(
    action: NormalizedCorporateAction,
    *,
    check_code: str,
    severity: str,
    message: str,
    evidence: dict[str, object],
) -> CorporateActionQualityFinding:
    return CorporateActionQualityFinding(
        check_code=check_code,
        severity=severity,
        market=action.market,
        symbol=action.symbol,
        issue_date=action.ex_date,
        message=message,
        evidence=evidence,
    )
