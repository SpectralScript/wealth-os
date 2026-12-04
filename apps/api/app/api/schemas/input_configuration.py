"""输入配置的 HTTP 选择与冻结回读契约。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.schemas.factor_catalog import FactorWindowTemplateRead
from app.domain.factor_observation_scope import ObservationProfile
from app.domain.input_configuration import FactorTransformSelection, InputConfigurationRequest
from app.schemas.data_platform import SourceApiFieldRead


class FactorTransformCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,99}$")
    factor: str = Field(pattern=r"^[a-z][a-z0-9_]{0,99}$")
    method: Literal[
        "RAW",
        "LOG",
        "LAG",
        "DELTA",
        "CHANGE",
        "TS_MEAN",
        "TS_STD",
        "TS_SLOPE",
        "TS_RANK",
        "TS_ZSCORE",
        "CS_RANK",
        "CS_ZSCORE",
        "IND_RANK",
        "IND_NEUTRAL",
        "RESIDUALIZE",
        "MISSING_FLAG",
    ]
    lookback: int | None = Field(default=None, ge=1, le=252, strict=True)
    exposures: list[str] = Field(default_factory=list, max_length=2)
    taxonomy_version: str | None = Field(default=None, min_length=1, max_length=48)

    @model_validator(mode="after")
    def validate_parameters(self) -> FactorTransformCreate:
        needs_window = self.method.startswith("TS_") or self.method in {"LAG", "DELTA", "CHANGE"}
        if needs_window != (self.lookback is not None) or (
            self.method in {"TS_STD", "TS_SLOPE", "TS_RANK", "TS_ZSCORE"} and self.lookback == 1
        ):
            raise ValueError("请按变换要求配置交易日窗口。")
        if (self.method == "RESIDUALIZE") != bool(self.exposures) or (
            len(self.exposures) != len(set(self.exposures)) or self.factor in self.exposures
        ):
            raise ValueError("风险残差化需要不同于原因子的独立风险暴露。")
        if (self.method in {"IND_RANK", "IND_NEUTRAL"}) != (self.taxonomy_version is not None) or (
            self.taxonomy_version is not None
            and self.taxonomy_version.strip() != self.taxonomy_version
        ):
            raise ValueError("行业排名和中性化需要明确的标准行业分类版本。")
        return self

    def to_domain(self) -> FactorTransformSelection:
        return FactorTransformSelection(**{**self.model_dump(), "exposures": tuple(self.exposures)})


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
    factor_transforms: list[FactorTransformCreate] = Field(default_factory=list, max_length=6)

    def to_domain(self) -> InputConfigurationRequest:
        return InputConfigurationRequest(
            **{
                **self.model_dump(),
                "symbols": tuple(self.symbols),
                "features": tuple(self.features),
                "labels": tuple(self.labels),
                "factor_transforms": tuple(item.to_domain() for item in self.factor_transforms),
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
    window_templates: list[FactorWindowTemplateRead] = Field(default_factory=list)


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
