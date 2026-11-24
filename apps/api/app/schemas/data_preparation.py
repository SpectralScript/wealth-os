"""有限范围的离线数据准备 HTTP 输入。"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class DataPreparationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(min_length=1, max_length=36)
    environment_profile_id: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    symbols: list[str] = Field(min_length=1, max_length=2)
    start: date
    end: date
    shared: bool = Field(default=False, strict=True)
    plan_ids: dict[str, str] | None = Field(default=None, max_length=4)


class DataPreparationSourceRead(BaseModel):
    id: str
    name: str
    revision: int


class DataPreparationOptionsRead(BaseModel):
    can_submit: bool
    mode: str = "cache_only"
    sources: list[DataPreparationSourceRead]
