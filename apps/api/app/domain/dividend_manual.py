"""红利策略上线范围与信用账户准入。"""

from app.domain import strategy_kernel as api
from app.domain.resonance import uses_margin as uses_margin
from app.domain.strategy_kernel import dividend_manual as kernel
from app.domain.strategy_release import FORMAL_NAMES

dc = api.dividend_credit
BOND = kernel.BOND
FEE_VERSION = api.dividend_fees.VERSION
FeeAccount = api.dividend_fees.FeeAccount
affordable_qty = api.dividend_fees.affordable_qty
order_cost = api.dividend_fees.order_cost
NAMES = kernel.NAMES
G4_NAMES = kernel.G4_NAMES
G4_VARIANTS = kernel.G4_VARIANTS
allocation_limits = kernel.allocation_limits
G4_VERSION = kernel.G4_VERSION
HF_CODE = kernel.HF_CODE
HF_VERSION = kernel.HF_VERSION
J40_CODE = kernel.J40_CODE
HF_VERSIONS = kernel.HF_VERSIONS
ALL_NAMES = kernel.ALL_NAMES
PLAN_VERSION = kernel.PLAN_VERSION
STOCK_CAP = kernel.STOCK_CAP
INDUSTRY_CAP = kernel.INDUSTRY_CAP
bond_ask = kernel.bond_ask
bond_bid = kernel.bond_bid
auction_budget = kernel.auction_budget
split_cash = kernel.split_cash
plan = kernel.plan
plan_version = kernel.plan_version
target_code = kernel.target_code
fixed_financing_pct = kernel.fixed_financing_pct
requested_financing_pct = kernel.requested_financing_pct
needs_shadow = kernel.needs_shadow
G4_MIN_CAPITAL = kernel.G4_MIN_CAPITAL

PRIMARY = {k: ALL_NAMES[k] for k in FORMAL_NAMES if k in ALL_NAMES}
# 仅用于识别早期账本和不支持重算的冻结版本。
RETIRED = frozenset({"DIV-P08-M", "DIV-G4-A", "DIV-G4-B8", "DIV-G4-BD"})


CREDIT_REQUIRED = "融资策略仅支持信用账户"


def requires_credit(code: str, financing_pct: float = 0) -> bool:
    # 即使当期防御规则暂停借款或实际负债为零，账户要求仍由策略决定。
    return fixed_financing_pct(code) > 0 or uses_margin(code) or financing_pct > 0


def margin_ratio(code: str) -> float:
    return 0.5 if uses_margin(code) else 0.0
