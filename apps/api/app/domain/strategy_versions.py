"""宿主管理的策略安装清单和固定版本引用。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.domain.execution_identity import content_hash

Hash = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
ParameterValue = Annotated[str, StringConstraints(max_length=256)] | bool | int | float | None


class StrategyPackageError(ValueError):
    """策略制品或受管目录不可用。"""


class StrategyPackageMissing(StrategyPackageError):
    """没有找到该受管策略制品。"""


class StrategyPackage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    schema_version: Literal["wealth-os.strategy-package/v1"]
    name: Identifier
    version: Annotated[str, StringConstraints(pattern=r"^[0-9][a-zA-Z0-9.+_-]{0,63}$")]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    entry: Identifier
    source_hash: Hash
    parameter_defaults: dict[Identifier, ParameterValue] = Field(max_length=24)
    dataset_names: list[Identifier] = Field(min_length=1, max_length=8)

    @field_validator("dataset_names")
    @classmethod
    def unique_dataset_names(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Dataset 名称不得重复。")
        return value


class StrategyReference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: Literal["wealth-quant.strategy-ref/v1"]
    name: Identifier
    version: str
    identity_hash: Hash
    implementation_hash: Hash
    configuration_hash: Hash
    package_hash: None
    reference_hash: Hash


class StrategyReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    package: StrategyPackage
    reference: StrategyReference
    source_identity: Hash

    @property
    def artifact_id(self) -> str:
        return "sha256:" + content_hash(self.model_dump(mode="json"))
