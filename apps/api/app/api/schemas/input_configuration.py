"""输入配置的 HTTP 选择与冻结回读契约。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.factor_observation_scope import ObservationProfile
from app.domain.input_configuration import InputConfigurationRequest
from app.schemas.data_platform import SourceApiFieldRead


class InputConfigurationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_-]*$")
    reference_id: str = Field(min_length=1, max_length=36)
    symbols: list[str] = Field(min_length=1, max_length=20)
    start: date
    end: date
    universe: Literal["explicit", "research", "deployable"] = "explicit"
    features: list[str] = Field(default_factory=list, max_length=3)
    labels: list[str] = Field(default_factory=list, max_length=1)
    required_history_mode: Literal["complete", "current_restated"] = "current_restated"
    revision_view: Literal["latest_within_version", "point_in_time"] = "latest_within_version"
    as_of: datetime | None = None
    dependency_references: dict[str, str] = Field(default_factory=dict, max_length=3)
    readiness_profile: Literal["standard", "complete_history"] = "standard"

    observation_profile: ObservationProfile | None = None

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
    evaluation_reason: str | None = None


class InputBlockerRead(BaseModel):
    code: str
    owner: str
    message: str


class InputConfigurationOptionsRead(BaseModel):
    source_identity: str
    items: list[InputDefinitionRead]
    can_freeze: bool
    observation_profile: ObservationProfile | None = None
    dataset_status: Literal["conditional"]
    blockers: list[InputBlockerRead]
    readiness_policies: dict[str, dict[str, float | int | bool]] = Field(default_factory=dict)


class InputSourceBindingRead(BaseModel):
    preparation_run_id: str
    source_id: str
    source_revision: int


class FrozenInputRead(BaseModel):
    contract: Literal[
        "wealth-os.input-configuration/v1",
        "wealth-os.input-configuration/v2",
        "wealth-os.input-configuration/v3",
    ]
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
    input_bindings: list[dict[str, Any]] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    assembly_start: str | None = None
    assembly_end: str | None = None
    dataset_as_of: str | None = None
    fixed_dataset_id: str | None = None
    readiness_policy: dict[str, Any] | None = None


class InputConfigurationSummaryRead(BaseModel):
    id: str
    name: str
    configuration_hash: str
    created_at: datetime


class InputConfigurationRead(InputConfigurationSummaryRead):
    reused: bool
    snapshot: FrozenInputRead
    dataset_id: str | None
    dataset_run_id: str | None = None
    dataset_status: Literal["blocked", "ready_to_build", "building", "saved"]
    dataset: FixedDatasetRead | None = None
    blockers: list[InputBlockerRead]


class InputConfigurationPageRead(BaseModel):
    items: list[InputConfigurationSummaryRead]
    next_cursor: str | None


class DatasetMaterializationRead(BaseModel):
    run_id: str
    reused: bool
    status: str


class FixedDatasetRead(BaseModel):
    dataset_id: str
    snapshot_id: str
    source_identity: str
    source_versions: list[str]
    standard_inputs: list[dict[str, str]]
    components: list[str]
    features: list[str]
    labels: list[str]
    symbols: list[str]
    start: str
    end: str
    history_mode: str
    rows: list[dict[str, Any]] = Field(default_factory=list, max_length=62)


class FactorEvaluationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factor: str = Field(max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    horizon: Literal[1, 5]
    direction: Literal[-1, 1] = 1

    @field_validator("horizon", "direction", mode="before")
    @classmethod
    def require_integer(cls, value: Any) -> int:
        if type(value) is not int:
            raise ValueError("收益周期和因子方向必须使用整数。")
        return value
