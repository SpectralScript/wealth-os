from datetime import date

from app.datahub.providers.common import NormalizedCorporateAction
from app.datahub.validators.corporate_actions import validate_corporate_actions


def action(
    *,
    source_hash: str = "a" * 64,
    payable_date: date | None = date(2026, 6, 28),
    terms: dict[str, object] | None = None,
) -> NormalizedCorporateAction:
    return NormalizedCorporateAction(
        market="CN_A",
        symbol="600000.SH",
        action_type="dividend",
        source_event_id="dividend:600000.SH:2025-12-31",
        source_hash=source_hash,
        ex_date=date(2026, 6, 20),
        record_date=date(2026, 6, 19),
        payable_date=payable_date,
        known_date=date(2026, 3, 15),
        status="implemented",
        terms=terms or {"cash_dividend_before_tax_per_share": "0.12"},
        lineage={},
    )


def test_valid_corporate_action_has_no_quality_findings() -> None:
    assert validate_corporate_actions([action()]) == []


def test_corporate_action_quality_detects_duplicate_date_and_term_errors() -> None:
    invalid = action(
        payable_date=date(2026, 6, 1),
        terms={"cash_dividend_before_tax_per_share": "-0.12"},
    )

    findings = validate_corporate_actions([invalid, invalid])
    codes = {finding.check_code for finding in findings}

    assert codes == {
        "CORPORATE_ACTION_DATE_ORDER",
        "CORPORATE_ACTION_TERMS_NEGATIVE",
        "DUPLICATE_CORPORATE_ACTION_VERSION",
    }
