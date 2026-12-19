"""红利历史输入装配。"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.domain.strategy_kernel import Row, dividend_fees


@dataclass(frozen=True)
class Dividend:
    phase: int
    start: date | None
    end: date | None
    compact: bool = False
    financing_pct: int = 0
    db: Session | None = None
    fee_account: dividend_fees.FeeAccount = "credit"

    def execute(self, code: str, capital: float) -> Row:
        from app.infrastructure.wealth_quant.series.dividend import historical

        result = historical.recalculate(
            code,
            self.phase,
            capital,
            self.start,
            self.end,
            self.compact,
            self.financing_pct,
            db=self.db,
            fee_account=self.fee_account,
        )
        return {**result, "fee_version": dividend_fees.VERSION, "fee_account": self.fee_account}
