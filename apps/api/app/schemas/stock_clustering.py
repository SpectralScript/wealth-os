from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

ClusterStrength = Literal["strong", "weak", "rebound", "cooling", "mixed"]
ClusterSort = Literal[
    "name",
    "member_count",
    "correlation",
    "excess1",
    "excess5",
    "excess20",
    "strength",
    "member_change",
]
ClusterMemberSort = Literal[
    "name",
    "excess1",
    "industry",
    "theme_count",
    "similarity",
    "price_similarity",
    "theme_similarity",
    "industry_similarity",
]
ClusterSortDirection = Literal["asc", "desc"]


class StockClusterTag(BaseModel):
    code: str
    name: str
    count: int


class StockClusterCoverage(BaseModel):
    eligible: int
    clustered: int
    insufficient: int
    unassigned: int
    industry_classified: int
    theme_classified: int
    checked_themes: int
    configured_themes: int
    theme_complete: bool = False
    industry_as_of: date | None
    theme_as_of: date | None


class StockClusterMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    level_one: str | None
    level_two: str | None
    themes: list[str]
    excess5: float | None
    excess20: float | None
    price_similarity: float | None
    correlation: float | None
    theme_similarity: float | None
    industry_similarity: float | None
    similarity: float
    excess_path: tuple[float, ...]
    recent_correlation: float | None = None
    prior_correlation: float | None = None
    peer_support: float | None = None
    earlier_correlation: float | None = None
    excess1: float | None = None


class StockClusterMapPoint(BaseModel):
    id: str
    name: str
    member_count: int
    correlation: float
    excess5: float | None
    excess20: float | None
    strength: ClusterStrength
    excess1: float | None = None


class StockClusterSummary(StockClusterMapPoint):
    representative: str
    representative_name: str
    industries: list[StockClusterTag]
    themes: list[StockClusterTag]
    previous_id: str | None
    added_count: int
    removed_count: int
    stable_pair_ratio: float | None = None


class StockClusterDetail(BaseModel):
    summary: StockClusterSummary
    trade_date: date
    path_dates: list[date]
    total: int
    members: list[StockClusterMemberRead]
    comparison: list[StockClusterMemberRead]
    added: list[str]
    removed: list[str]


class StockClusterMatch(BaseModel):
    symbol: str
    name: str
    status: Literal["clustered", "unassigned", "insufficient"]
    cluster_id: str | None = None
    cluster_name: str | None = None


class StockClusterLinkMember(BaseModel):
    symbol: str
    name: str
    level_one: str | None
    level_two: str | None
    theme_codes: list[str]
    excess_path: tuple[float, ...]


class StockClusterLinkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    left: str
    right: str
    correlation: float | None
    recent_correlation: float | None
    prior_correlation: float | None
    earlier_correlation: float | None
    recent_observations: int
    prior_observations: int
    earlier_observations: int | None
    stable: bool


class StockClusterRelationships(BaseModel):
    focus: str
    members: list[StockClusterLinkMember]
    matrix_symbols: list[str]
    links: list[StockClusterLinkRead]
    themes: dict[str, str]


class StockClusterList(BaseModel):
    status: Literal["ok", "waiting", "unavailable", "unconfigured"]
    trade_date: date | None = None
    trading_days: list[date] = []
    previous_trade_date: date | None = None
    generated_at: datetime | None = None
    algorithm_version: int | None = None
    input_hash: str | None = None
    coverage: StockClusterCoverage | None = None
    total: int = 0
    items: list[StockClusterSummary] = []
    industries: list[StockClusterTag] = []
    themes: list[StockClusterTag] = []
    matches: list[StockClusterMatch] = []
    overview: list[StockClusterMapPoint] = []
