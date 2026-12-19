"""历史竞价账本版本校验。"""

from app.domain import ddr_auction
from app.domain import strategy_kernel as api
from app.domain.strategy_kernel import ddr_core as kernel

ddr_overlay = api.ddr_overlay
ENGINE_VERSION = api.ddr.ENGINE_VERSION
ENHANCED = api.ddr.ENHANCED
FUNDS = api.ddr.FUNDS
Row = api.ddr.Row
DYNAMIC = api.ddr_dynamic.DYNAMIC
UNLIMITED = api.ddr_dynamic.UNLIMITED
FeedError = api.FeedError
decision_frame = kernel.decision_frame

# 仅读取量化库已有的历史编号，不在平台维护模型版本清单。
ORIGINAL = {
    code: item.internal_name
    for code, item in api.IDENTITIES.items()
    if code.startswith("DDR-") and code.endswith("-R1")
}
NAMES = {**ddr_auction.NAMES, **ORIGINAL}


def plan(state: Row, code: str, frame: Row, due: str, actual: Row, since: int) -> None:
    if code not in NAMES:
        raise FeedError(f"未登记的竞价策略：{code}")
    kernel.plan(state, code, frame, due, actual, since)
