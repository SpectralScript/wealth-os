"""待观察证券及其向研究项目交接的公开契约。"""

from uuid import UUID

from pydantic import BaseModel

from app.domain.strategy_routing import SubStrategyCode


class StrategyWatchSelection(BaseModel):
    strategy: SubStrategyCode
    instrument_id: UUID


class StrategyWatchAdd(BaseModel):
    instrument_id: UUID


class StrategyWatchTargetRead(BaseModel):
    instrument_id: UUID
    market: str
    symbol: str
    quote_symbol: str | None
    name: str
    eligible: bool


class StrategyWatchRead(BaseModel):
    strategy: SubStrategyCode
    targets: list[StrategyWatchTargetRead]
    capacity: int
