"""将手工账本表单交给现有券商事实规范化逻辑。"""

import csv
from decimal import Decimal
from io import StringIO

from app.domain.external_facts import FactRow, ManualCashFlow, ManualFactBatch, ManualTrade
from app.services.broker_statement_imports import TEMPLATE_COLUMNS


def manual_activity_csv(command: ManualFactBatch, currency: str) -> str:
    output = StringIO()
    # 旧批次复核沿用原列序，避免新增空列改变原始流水指纹。
    columns = TEMPLATE_COLUMNS
    if not any(isinstance(e, ManualTrade) and e.transfer_fee for e in command.entries):
        columns = [key for key in columns if key != "transfer_fee"]
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for entry in command.entries:
        raw = entry.model_dump(mode="json", exclude={"kind", "financing_amount"}, exclude_none=True)
        if isinstance(entry, ManualCashFlow):
            raw["traded_at"] = raw.pop("occurred_at")
            if entry.cash_flow_type == "withdrawal":
                raw["amount"] = str(-entry.amount)
        if entry.kind == "dividend":
            raw["corporate_action_type"] = (
                "cash_and_stock_dividend" if entry.share_quantity_delta else "cash_dividend"
            )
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
            if entry.financing_amount is not None:
                row.normalized_data["financing_amount"] = str(entry.financing_amount)
            if entry.available_quantity is None:
                row.normalized_data["auto_sellable"] = True
                # 成交按时间排序重放后才能确定最终可卖量。
                row.normalized_data["available_quantity"] = "0"
            else:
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
