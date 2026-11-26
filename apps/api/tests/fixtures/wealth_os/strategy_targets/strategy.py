"""固定的 S03 目标值与技术失败验收样本。"""

from decimal import Decimal

from wealth_quant.strategy import Context, Output, quantities, weights


def decide(context: Context) -> Output:
    if context.params["fail"]:
        raise ValueError("构造策略失败样本")
    return Output(
        decisions=(
            weights({"600000.SH": Decimal("0.35")}, reason="固定权重样本"),
            quantities({"600000.SH": Decimal("125.5")}, reason="固定数量样本"),
        )
    )
