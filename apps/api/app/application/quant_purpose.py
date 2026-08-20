"""WealthOS 调用 WealthQuant 时使用的业务用途标签。"""

from enum import StrEnum


class QuantPurpose(StrEnum):
    RESEARCH = "research"
    BACKTEST = "backtest"
    RISK = "risk"
    PERFORMANCE = "performance"
    TRADING = "trading"


__all__ = ("QuantPurpose",)
