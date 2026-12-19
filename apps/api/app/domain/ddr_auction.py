"""历史竞价账本使用的量化计算接口。"""

from app.domain import strategy_kernel as api
from app.domain.strategy_kernel import ddr_auction as kernel

ddr_dynamic = api.ddr_dynamic
BUDGETS = api.ddr.BUDGETS
ENHANCED = api.ddr.ENHANCED
FUNDS = api.ddr.FUNDS
Account = api.ddr.Account
Position = api.ddr.Position
Row = api.ddr.Row
RECOVERY = api.ddr_recovery.RECOVERY
day_signals = api.ddr_recovery.day_signals
reconcile = api.ddr_recovery.reconcile
NAMES = kernel.NAMES
reserve = kernel.reserve
exposure = kernel.exposure
plan = kernel.plan
