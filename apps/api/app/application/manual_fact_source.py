"""将手工账本表单交给现有券商事实规范化逻辑。"""

import csv
from decimal import Decimal
from io import StringIO

from app.domain.external_facts import FactRow, ManualCashFlow, ManualFactBatch, ManualTrade
from app.services.broker_statement_imports import TEMPLATE_COLUMNS


def manual_activity_csv(command: ManualFactBatch, currency: str) -> str:
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=TEMPLATE_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for entry in command.entries:
        raw = entry.model_dump(mode="json", exclude={"kind"}, exclude_none=True)
        if isinstance(entry, ManualCashFlow):
            raw["traded_at"] = raw.pop("occurred_at")
            if entry.cash_flow_type == "withdrawal":
                raw["amount"] = str(-entry.amount)
        if entry.kind == "dividend":
            raw["corporate_action_type"] = "cash_dividend"
        writer.writerow(
            {
                **raw,
                "record_type": "corporate_action" if entry.kind == "dividend" else entry.kind,
                "record_date": command.record_date.isoformat(),
                "currency": currency,
            }
        )
    return output.getvalue()


def manual_trade_availability(command: ManualFactBatch, rows: list[FactRow]) -> None:
    for entry, row in zip(command.entries, rows, strict=True):
        if isinstance(entry, ManualTrade):
            row.normalized_data["available_quantity"] = str(entry.available_quantity)


def activity_cash_delta(rows: list[FactRow]) -> Decimal:
    fields = {
        "trade": "net_cash_effect",
        "cash_flow": "amount",
        "corporate_action": "actual_net_cash",
    }
    return sum(
        (Decimal(str(row.normalized_data[fields[row.record_type]])) for row in rows), Decimal(0)
    )
