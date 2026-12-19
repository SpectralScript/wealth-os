"""策略计划与单次申请的固定输入。"""

from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.domain.execution_identity import content_hash
from app.domain.model_adoption import StrategyModelBinding
from app.domain.strategy_versions import Hash, Identifier, ParameterValue, StrategyReceipt

CAPACITY = 24
Seed = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]
PortfolioKey = Annotated[str, StringConstraints(min_length=1, max_length=128)]
Amount = Annotated[str, StringConstraints(pattern=r"^-?\d{1,18}(\.\d{1,12})?$")]
WorkspaceKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def require_explicit_time(value: object) -> object:
    if not isinstance(value, (str, datetime)) or isinstance(value, str) and "T" not in value:
        raise ValueError("时点须使用包含日期、时间与时区的 ISO 字符串。")
    return value


Timestamp = Annotated[AwareDatetime, BeforeValidator(require_explicit_time)]


class StrategyInputError(ValueError):
    """计划无法绑定到当前固定输入。"""


class StrategyApplicationConflict(ValueError):
    """预检、固定输入或申请身份已经变化。"""


class FixedFields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DatasetChoice(FixedFields):
    configuration_id: UUID
    dataset_id: Hash


class PortfolioInput(FixedFields):
    as_of: Timestamp
    positions: dict[PortfolioKey, Amount] = Field(default_factory=dict, max_length=64)
    cash: dict[PortfolioKey, Amount] = Field(default_factory=dict, max_length=16)
    exposures: dict[PortfolioKey, Annotated[float, Field(strict=True)]] = Field(
        default_factory=dict, max_length=32
    )

    @field_validator("as_of")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class StrategyExecutionPlan(FixedFields):
    strategy_version_id: UUID
    strategy_revision: Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
    datasets: dict[Identifier, DatasetChoice] = Field(max_length=8)
    parameter_overrides: dict[Identifier, ParameterValue] = Field(
        default_factory=dict, max_length=CAPACITY
    )
    random_seed: Seed
    logical_time: Timestamp
    portfolio: PortfolioInput | None = None

    @field_validator("logical_time")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @field_validator("parameter_overrides", mode="before")
    @classmethod
    def scalar_parameters(cls, value: object) -> object:
        if isinstance(value, dict) and any(
            item is not None and type(item) not in {str, bool, int, float}
            for item in value.values()
        ):
            raise ValueError("参数覆盖只接受已声明的标量值。")
        return value


class DatasetInputVersion(FixedFields):
    data_name: str
    version_id: Hash
    reference_id: UUID


class StrategyDatasetSnapshot(FixedFields):
    configuration_id: UUID
    configuration_hash: Hash
    dataset_id: Hash
    workspace_key: WorkspaceKey
    snapshot_id: Hash
    name: str
    as_of: Timestamp
    start: date
    end: date
    source_versions: list[Hash]
    input_versions: list[DatasetInputVersion]


class StrategyPolicySnapshot(FixedFields):
    profile: Literal["research"]
    random_seed: Seed
    maximum_observed_steps: int
    cooperative_timeout_seconds: float | None


class StrategyPortfolioSnapshot(PortfolioInput):
    view_hash: Hash


class StrategyExecutionSnapshot(FixedFields):
    contract: Literal["wealth-os.strategy-execution/v1"] = "wealth-os.strategy-execution/v1"
    artifact_id: Hash
    receipt: StrategyReceipt
    dataset_mode: Literal["single", "named"]
    datasets: dict[Identifier, StrategyDatasetSnapshot]
    parameters: dict[Identifier, ParameterValue]
    policy: StrategyPolicySnapshot
    logical_time: Timestamp
    portfolio: StrategyPortfolioSnapshot | None
    model_binding: StrategyModelBinding | None = Field(
        default=None, exclude_if=lambda binding: binding is None
    )


class StrategyPreflight(FixedFields):
    plan: StrategyExecutionPlan
    snapshot: StrategyExecutionSnapshot
    snapshot_hash: Hash

    @classmethod
    def freeze(cls, plan: StrategyExecutionPlan, snapshot: StrategyExecutionSnapshot) -> Self:
        return cls(
            plan=plan,
            snapshot=snapshot,
            snapshot_hash="sha256:"
            + content_hash(
                {"plan": plan.model_dump(mode="json"), "snapshot": snapshot.model_dump(mode="json")}
            ),
        )


def resolve_parameters(
    defaults: dict[str, ParameterValue], overrides: dict[str, ParameterValue]
) -> dict[str, ParameterValue]:
    for name, value in overrides.items():
        if name not in defaults:
            raise StrategyInputError(f"策略未声明参数 {name}。")
        default = defaults[name]
        if default is not None and type(value) is not type(default):
            if type(default) is not float or type(value) is not int:
                raise StrategyInputError(f"参数 {name} 的类型与默认值不同。")
    return {**defaults, **overrides}
