import csv
import hashlib
import io
from pathlib import Path

import pytest

from app.connectors.ibkr_flex import (
    ADAPTER_VERSION,
    IbkrFlexParseError,
    convert_ibkr_flex_corporate_actions,
)

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "brokers" / "ibkr"


@pytest.mark.parametrize(
    ("file_name", "content_format"),
    [
        ("flex_corporate_actions.xml", "xml"),
        ("flex_corporate_actions.csv", "csv"),
    ],
)
def test_ibkr_flex_converts_official_sections_without_description_parsing(
    file_name: str,
    content_format: str,
) -> None:
    content = (FIXTURE_ROOT / file_name).read_text(encoding="utf-8")

    conversion = convert_ibkr_flex_corporate_actions(
        content=content,
        content_format=content_format,  # type: ignore[arg-type]
        market="US",
        expected_external_account_id="U1234567",
        entitlement_id="entitlement-1",
    )
    rows = list(csv.DictReader(io.StringIO(conversion.csv_content)))

    assert conversion.external_account_id == "U1234567"
    assert conversion.source_sha256 == hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()
    assert conversion.event_count == 1
    assert conversion.source_row_count == 4
    assert len(rows) == 1
    assert rows[0]["record_date"] == "2026-07-20"
    assert rows[0]["market"] == "US"
    assert rows[0]["symbol"] == "AAPL"
    assert rows[0]["corporate_action_type"] == "mixed"
    assert rows[0]["gross_cash_amount"] == "100"
    assert rows[0]["tax"] == "20"
    assert rows[0]["cash_in_lieu"] == "0"
    assert rows[0]["share_quantity_delta"] == "20"
    assert rows[0]["entitlement_id"] == "entitlement-1"
    assert rows[0]["external_id"] == "ibkr-action:AAPL-20260720-01"
    assert rows[0]["ibkr_action_id"] == "AAPL-20260720-01"
    assert rows[0]["ibkr_adapter_version"] == ADAPTER_VERSION
    assert "AAPL CASH DIVIDEND" in rows[0]["ibkr_source_rows_json"]


def test_ibkr_flex_rejects_unsafe_xml_and_account_mismatch() -> None:
    with pytest.raises(IbkrFlexParseError, match="DOCTYPE"):
        convert_ibkr_flex_corporate_actions(
            content='<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><foo/>',
            content_format="xml",
            market="US",
        )

    content = (FIXTURE_ROOT / "flex_corporate_actions.xml").read_text(
        encoding="utf-8"
    )
    with pytest.raises(IbkrFlexParseError, match="Account ID"):
        convert_ibkr_flex_corporate_actions(
            content=content,
            content_format="xml",
            market="US",
            expected_external_account_id="U9999999",
        )


def test_ibkr_flex_requires_cash_transaction_for_cash_dividend() -> None:
    content = """<?xml version="1.0"?>
    <FlexQueryResponse>
      <CorporateActions>
        <CorporateAction accountId="U1234567" currency="USD" symbol="AAPL"
          conid="265598" reportDate="20260720" actionID="AAPL-20260720-01"
          type="CD" transactionID="9000001" amount="100" proceeds="100"
          quantity="0" />
      </CorporateActions>
    </FlexQueryResponse>
    """

    with pytest.raises(IbkrFlexParseError, match="Cash Transactions"):
        convert_ibkr_flex_corporate_actions(
            content=content,
            content_format="xml",
            market="US",
        )


def test_ibkr_flex_rejects_unsupported_action_type() -> None:
    content = """<?xml version="1.0"?>
    <FlexQueryResponse>
      <CorporateActions>
        <CorporateAction accountId="U1234567" currency="USD" symbol="AAPL"
          conid="265598" reportDate="20260720" actionID="AAPL-20260720-01" type="TC"
          transactionID="9000001" amount="80" proceeds="80" quantity="0" />
      </CorporateActions>
    </FlexQueryResponse>
    """

    with pytest.raises(IbkrFlexParseError, match="尚未受支持"):
        convert_ibkr_flex_corporate_actions(
            content=content,
            content_format="xml",
            market="US",
        )


def test_ibkr_flex_requires_action_id_instead_of_guessing_by_description() -> None:
    content = """<?xml version="1.0"?>
    <FlexQueryResponse>
      <CorporateActions>
        <CorporateAction accountId="U1234567" currency="USD" symbol="AAPL"
          conid="265598" reportDate="20260720" type="SD"
          transactionID="9000001" quantity="20"
          description="AAPL STOCK DIVIDEND" />
      </CorporateActions>
    </FlexQueryResponse>
    """

    with pytest.raises(IbkrFlexParseError, match="Action ID"):
        convert_ibkr_flex_corporate_actions(
            content=content,
            content_format="xml",
            market="US",
        )
