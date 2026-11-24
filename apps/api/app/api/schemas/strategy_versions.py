"""受管策略登记和目录的 HTTP 投影。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.domain.strategy_versions import Hash, StrategyReceipt


class StrategyRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_id: Hash


class StrategyAvailabilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool
    revision: Annotated[int, Field(strict=True, ge=1)]


class InstalledStrategyRead(BaseModel):
    artifact_id: Hash
    receipt: StrategyReceipt


class StrategyVersionRead(InstalledStrategyRead):
    id: str
    enabled: bool
    revision: int
    available: bool


class StrategyDirectoryRead(BaseModel):
    can_manage: bool
    catalog_configured: bool
    catalog_issue: str | None
    rejected_packages: int
    packages: list[InstalledStrategyRead]
    items: list[StrategyVersionRead]
    next_offset: int | None
