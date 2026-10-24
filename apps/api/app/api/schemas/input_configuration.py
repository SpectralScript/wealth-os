"""输入配置的 HTTP 选择与冻结回读契约。"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.input_configuration import InputConfigurationRequest
from app.schemas.data_platform import SourceApiFieldRead


class InputConfigurationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_-]*$")
    reference_id: str = Field(min_length=1, max_length=36)
    symbols: list[str] = Field(min_length=1, max_length=2)
    start: date
    end: date
    universe: Literal["explicit", "research", "deployable"] = "explicit"
    features: list[str] = Field(default_factory=list, max_length=3)
    labels: list[str] = Field(default_factory=list, max_length=1)
    required_history_mode: Literal["complete", "current_restated"] = "current_restated"
    revision_view: Literal["latest_within_version", "point_in_time"] = "latest_within_version"
    as_of: datetime | None = None

    def to_domain(self) -> InputConfigurationRequest:
        return InputConfigurationRequest(
            **{
                **self.model_dump(),
                "symbols": tuple(self.symbols),
                "features": tuple(self.features),
                "labels": tuple(self.labels),
            }
        )


class InputDefinitionRead(BaseModel):
    kind: Literal["universes", "features", "labels"]
    name: str
    definition_hash: str
    description: str
    fields: list[SourceApiFieldRead]
    declaration_reason: str | None
    input_assets: list[str]


class InputBlockerRead(BaseModel):
    code: str
    owner: str
    message: str


class InputConfigurationOptionsRead(BaseModel):
    source_identity: str
    items: list[InputDefinitionRead]
    can_freeze: bool
    dataset_status: Literal["blocked"]
    blockers: list[InputBlockerRead]


class InputSourceBindingRead(BaseModel):
    preparation_run_id: str
    source_id: str
    source_revision: int


class FrozenInputRead(BaseModel):
    contract: Literal["wealth-os.input-configuration/v1"]
    name: str
    reference_id: str
    item_code: Literal["cn_a_daily_bars"]
    version_id: str
    data_name: str
    schema_hash: str
    recipe_hash: str
    history_mode: str
    source_names: list[str]
    source_binding: InputSourceBindingRead | None
    fields: list[SourceApiFieldRead]
    selection: InputConfigurationCreate
    definitions: list[InputDefinitionRead]
    query_hash: str
    source_identity: str


class InputConfigurationSummaryRead(BaseModel):
    id: str
    name: str
    configuration_hash: str
    created_at: datetime


class InputConfigurationRead(InputConfigurationSummaryRead):
    reused: bool
    snapshot: FrozenInputRead
    dataset_id: None
    dataset_status: Literal["blocked"]
    blockers: list[InputBlockerRead]


class InputConfigurationPageRead(BaseModel):
    items: list[InputConfigurationSummaryRead]
    next_cursor: str | None
