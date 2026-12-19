"""以固定历史行情逐日核验上线策略的信号、预留、成交和净资产。

PYTHONPATH=apps/api:scripts infra/quant-development/.venv/bin/python scripts/strategy_fee_parity.py
"""

import csv
from bisect import bisect_left
from pathlib import Path

import dividend_live_audit as audit
from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_core import published_codes
from app.domain.strategy_kernel import dividend_fees


def main():
    if not __debug__:
        raise RuntimeError("核验必须启用 Python 断言")
    output = Path("output/strategy-fee-parity/核验汇总.csv")
    output.parent.mkdir(parents=True, exist_ok=True)
    cases = [
        *((n, 100000, audit.days[0], len(audit.days), "credit") for n in (1, 2, 3)),
        (1, 200000, "2025-01-02", 252, "credit"),
        (2, 30000, "2023-06-01", 126, "credit"),
        (3, 500000, "2024-10-08", 252, "ordinary"),
        (2, 30000, "2023-06-01", 126, "ordinary"),
    ]
    failures = 0
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            "账户,策略,周位,初始资金,起点,终点,交易日,委托数,成交数,差异天数,首个差异日,最大金额误差,期末净资产,年化收益率,最大回撤,费率版本,行情版本".split(
                ","
            )
        )
        for phase, capital, start, span, account in cases:
            i = bisect_left(audit.days, start)
            for code in published_codes():
                if account == "ordinary" and code in dividend_rules.HF_VERSIONS:
                    continue
                row = audit.check(
                    code, phase, capital, i, i + span, fee_account=account
                )
                failures += row[8]
                data = audit.g if code in dividend_rules.G4_VARIANTS else audit.m
                writer.writerow([account, *row, dividend_fees.VERSION, data["version"]])
                f.flush()
                print(code, phase, capital, "差异天数", row[8], flush=True)
    if failures:
        raise SystemExit(f"发现 {failures} 个差异日")


if __name__ == "__main__":
    main()
