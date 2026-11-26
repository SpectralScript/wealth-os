"""独立策略制品验收样本。"""

from wealth_quant.strategy import Context, Decision, hold


def decide(context: Context) -> Decision:
    return hold(reason="策略目录验收样本")
