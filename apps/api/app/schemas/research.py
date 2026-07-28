from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RunArtifactRead(BaseModel):
    id: str
    research_run_id: str
    kind: str
    storage_backend: str
    media_type: str
    content_encoding: str | None
    size_bytes: int
    sha256: str
    row_count: int | None
    metadata: dict[str, Any] = Field(validation_alias="artifact_metadata")
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ResearchRunRead(BaseModel):
    id: str
    job_run_id: str
    run_type: str
    name: str
    status: str
    review_status: str
    review_version: int
    review_note: str | None
    reviewed_at: datetime | None
    reviewed_by_user_id: str | None
    quality_status: str
    quality_findings: list[dict[str, Any]]
    quality_policy_version: str
    quality_policy_snapshot: dict[str, Any]
    engine: str
    market: str
    universe: dict[str, Any]
    start_date: date
    end_date: date
    parameters: dict[str, Any]
    data_items: list[str]
    metrics: dict[str, Any]
    summary: str
    input_hash: str
    code_hash: str
    dataset_snapshot_hash: str
    dataset_snapshot_id: str | None
    dataset_release_id: str | None
    dataset_read_mode: str
    dataset_query_summary: dict[str, Any]
    environment_hash: str
    result_hash: str
    started_at: datetime
    finished_at: datetime
    created_at: datetime
    artifacts: list[RunArtifactRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class ResearchRunReviewRequest(BaseModel):
    review_status: Literal["pending", "approved", "rejected"]
    note: str | None = Field(default=None, max_length=2000)
    expected_review_version: int = Field(ge=0)


class FactorModelReleaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    version: str = Field(min_length=1, max_length=80)
    as_of: date | None = None


class FactorModelReleaseRead(BaseModel):
    id: str
    owner_user_id: str
    research_run_id: str
    artifact_id: str
    model_code: str
    name: str
    version: str
    status: str
    as_of: date
    known_at: datetime
    normalization: str
    factor_definitions: list[dict[str, Any]]
    history_start: date
    exposure_date_count: int
    universe_size: int
    factor_risk_status: str
    factor_return_model_version: str | None
    factor_covariance_model_version: str | None
    factor_return_observation_count: int
    factor_returns: list[dict[str, Any]]
    annualized_expected_returns: dict[str, Any]
    annualized_factor_volatility: dict[str, Any]
    factor_covariance: dict[str, Any]
    factor_correlation: dict[str, Any]
    regression_weight_scheme: str | None
    categorical_control_statuses: dict[str, Any]
    categorical_control_schemes: dict[str, Any]
    industry_control_status: str
    industry_classification_scheme: str | None
    specific_risk_model_version: str | None
    specific_risk_status: str
    annualized_specific_volatility: dict[str, Any]
    specific_risk_observation_counts: dict[str, Any]
    factor_risk_findings: list[dict[str, Any]]
    source_hash: str
    published_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResearchHistoryItemRead(BaseModel):
    id: str
    source_type: Literal["formal", "legacy"]
    job_run_id: str | None
    run_type: str
    name: str
    status: str
    review_status: str | None
    quality_status: str
    quality_policy_version: str | None
    engine: str
    market: str
    universe: dict[str, Any]
    start_date: date
    end_date: date
    metrics: dict[str, Any]
    summary: str
    environment_hash: str | None
    dataset_snapshot_id: str | None
    dataset_read_mode: str | None
    artifact_count: int
    review_supported: bool
    is_shared_legacy: bool
    created_at: datetime
