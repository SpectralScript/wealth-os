from __future__ import annotations

from decimal import Decimal
from typing import Literal

PriceAdjustmentMode = Literal["raw", "qfq", "hfq"]

PRICE_ADJUSTMENT_POLICY_VERSION = "explicit-raw-qfq-hfq-v1"
ZERO = Decimal("0")


class PriceAdjustmentError(ValueError):
    """复权口径缺少必要因子或包含无效数值。"""


def adjust_price(
    raw_price: Decimal,
    *,
    factor: Decimal | None,
    mode: PriceAdjustmentMode,
    anchor_factor: Decimal | None = None,
) -> Decimal:
    """按明确口径转换价格，不改变可成交原始价格事实。"""

    if raw_price < ZERO:
        raise PriceAdjustmentError("原始价格不能为负数。")
    if mode == "raw":
        return raw_price
    if factor is None or factor <= ZERO:
        raise PriceAdjustmentError("qfq/hfq 价格必须具有正的复权因子。")
    if mode == "hfq":
        return raw_price * factor
    if mode == "qfq":
        if anchor_factor is None or anchor_factor <= ZERO:
            raise PriceAdjustmentError("qfq 价格必须具有区间末端锚定因子。")
        return raw_price * factor / anchor_factor
    raise PriceAdjustmentError(f"不支持的价格复权口径：{mode}。")


def price_adjustment_evidence(
    *,
    mode: PriceAdjustmentMode,
    anchor_factor: Decimal | None = None,
) -> dict[str, object]:
    return {
        "model_version": PRICE_ADJUSTMENT_POLICY_VERSION,
        "mode": mode,
        "execution_price_mode": "raw",
        "anchor_factor": (
            str(anchor_factor) if anchor_factor is not None else None
        ),
        "formula": {
            "raw": "raw_price",
            "qfq": "raw_price * factor / end_date_factor",
            "hfq": "raw_price * factor",
        }[mode],
        "corporate_action_accounting": (
            "raw 模式由公司行动事件修改现金和数量；qfq/hfq 只用于研究与风险，"
            "不得再次派息或调整持仓。"
        ),
    }
