from app.schemas.stock_listing import StockListingBoard


def stock_listing_board(symbol: str, market: str | None = None) -> StockListingBoard | None:
    """把 WealthQuant 的上市板别映射为行情 API 的稳定字段。"""
    from wealth_quant.providers.tushare.market import tushare_stock_listing_board

    board = tushare_stock_listing_board(symbol, market)
    return StockListingBoard(board.value) if board is not None else None
