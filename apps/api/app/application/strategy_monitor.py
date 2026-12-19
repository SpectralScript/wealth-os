"""仅保留冻结回放摘要，不加载完整持仓明细。"""

from app.domain.strategy_kernel import Row


def overview(data: Row) -> Row:
    return {k: v for k, v in data.items() if k not in ("accounts", "calendar", "overview")}
