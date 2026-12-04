"""因子相关性矩阵的对象、范围及诊断结果。"""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

MatrixObject = Literal[
    "stock", "etf", "market_board", "industry_board", "theme_board", "custom_board",
]
MatrixState = Literal["available", "no_data", "unsupported"]


class FactorCorrelationScopeRead(BaseModel):
    object_type: MatrixObject
    start: date
    end: date
    symbols: list[str]
    groups: list[str]


class FactorCorrelationColumnRead(BaseModel):
    factor_id: str
    definition_id: str | None
    name: str
    status: MatrixState
    eligible_count: int
    message: str | None = None
    window: str | None = None
    value_transform: str | None = None


class FactorCorrelationCellRead(BaseModel):
    correlation: float | None = Field(ge=-1, le=1)
    common_count: int
    used_count: int
    section_count: int
    status: Literal["available", "no_overlap", "insufficient", "constant"]


class FactorCorrelationClusterRead(BaseModel):
    members: list[int]
    minimum_absolute_correlation: float


class FactorIncrementRead(BaseModel):
    status: MatrixState
    candidate: int
    horizon: int
    holdout_start: date
    train_rows: int
    test_rows: int
    train_days: int
    test_days: int
    scored_days: int
    baseline_rank_ic: float | None = None
    expanded_rank_ic: float | None = None
    delta_rank_ic: float | None = None
    baseline_rmse: float | None = None
    expanded_rmse: float | None = None
    message: str | None = None
    evidence_id: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")


class FactorCorrelationRead(BaseModel):
    state: MatrixState
    method: Literal["spearman", "pearson"]
    threshold: float
    columns: list[FactorCorrelationColumnRead] = Field(default_factory=list)
    matrix: list[list[FactorCorrelationCellRead]] = Field(default_factory=list)
    clusters: list[FactorCorrelationClusterRead] = Field(default_factory=list)
    mode: Literal["cross_section", "time_series"] | None = None
    scope: FactorCorrelationScopeRead | None = None
    as_of: AwareDatetime | None = None
    increment: FactorIncrementRead | None = None
    message: str | None = None
