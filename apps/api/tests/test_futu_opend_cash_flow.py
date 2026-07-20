from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.connectors.futu_opend_cash_flow import (
    ADAPTER_VERSION,
    FutuOpenDCashFlowParseError,
    convert_futu_opend_cash_dividend,
    parse_futu_opend_cash_flow_csv,
)

FIXTURE = (
    Path(__file__).parent / "fixtures" / "brokers" / "futu" / "opend_cash_flow.csv"
)


def test_parses_official_opend_fields_and_preserves_exact_source_hash() -> None:
    content = FIXTURE.read_text()

    source = parse_futu_opend_cash_flow_csv(content)

    assert source.source_sha256 == hashlib.sha256(content.encode()).hexdigest()
    assert len(source.rows) == 3
    assert source.rows[0].cashflow_id == "910001"
    assert source.rows[0].cashflow_amount.as_tuple().exponent == -2


def test_converts_explicit_gross_and_tax_ids_without_parsing_remarks() -> None:
    source = parse_futu_opend_cash_flow_csv(FIXTURE.read_text())

    conversion = convert_futu_opend_cash_dividend(
        source=source,
        gross_cashflow_ids=["910001"],
        tax_cashflow_ids=["910002"],
        external_account_id="281756457888247915",
        entitlement_id="entitlement-1",
        market="US",
        symbol="AAPL",
        corporate_action_type="dividend",
    )

    assert "100.00" in conversion.csv_content
    assert "20.00" in conversion.csv_content
    assert "910001|910002" in conversion.csv_content
    assert conversion.source_metadata["adapter"] == ADAPTER_VERSION
    assert conversion.source_metadata["remark_parsing"] is False
    assert conversion.source_metadata["selected_cashflow_ids"] == [
        "910001",
        "910002",
    ]


@pytest.mark.parametrize(
    ("gross_ids", "tax_ids", "message"),
    [
        ([], [], "至少选择一条税前股息流水"),
        (["910001"], ["910001"], "不能同时作为股息和预扣税"),
        (["999999"], [], "不在源文件中"),
        (["910002"], [], "必须是 IN 且金额大于 0"),
        (["910001"], ["910003"], "必须是 OUT 且金额小于 0"),
    ],
)
def test_selected_cashflow_ids_fail_closed(
    gross_ids: list[str],
    tax_ids: list[str],
    message: str,
) -> None:
    source = parse_futu_opend_cash_flow_csv(FIXTURE.read_text())

    with pytest.raises(FutuOpenDCashFlowParseError, match=message):
        convert_futu_opend_cash_dividend(
            source=source,
            gross_cashflow_ids=gross_ids,
            tax_cashflow_ids=tax_ids,
            external_account_id="281756457888247915",
            entitlement_id="entitlement-1",
            market="US",
            symbol="AAPL",
            corporate_action_type="dividend",
        )


def test_missing_official_field_is_rejected() -> None:
    content = (
        "cashflow_id,clearing_date,settlement_date,currency,cashflow_type,"
        "cashflow_direction,cashflow_amount\n"
        "1,2026-06-15,2026-06-15,USD,Dividend,IN,10\n"
    )

    with pytest.raises(FutuOpenDCashFlowParseError, match="cashflow_remark"):
        parse_futu_opend_cash_flow_csv(content)


def test_duplicate_cashflow_id_is_rejected() -> None:
    content = FIXTURE.read_text()
    duplicate = content + content.splitlines()[1] + "\n"

    with pytest.raises(FutuOpenDCashFlowParseError, match="cashflow_id=910001 重复"):
        parse_futu_opend_cash_flow_csv(duplicate)
