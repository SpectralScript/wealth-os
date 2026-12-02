from fastapi import HTTPException

from app.domain.financial_objects import (
    BEIJING_STOCK_MESSAGE,
    is_beijing_exchange_index,
    is_beijing_stock,
)


def require_supported_market_stock(kind: str | None, symbol: str) -> None:
    if kind == "stock" and is_beijing_stock(symbol):
        raise HTTPException(status_code=422, detail=BEIJING_STOCK_MESSAGE)


def require_supported_market_index(symbol: str, excluded: set[str] | None = None) -> None:
    if is_beijing_exchange_index(symbol) or (excluded is not None and symbol in excluded):
        raise HTTPException(status_code=404, detail="该板块或指数暂无可用行情。")
