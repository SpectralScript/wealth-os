from datetime import datetime

from pydantic import BaseModel, Field


class ResearchEvidenceRecordRead(BaseModel):
    record_id: str
    data_item_code: str
    provider_code: str
    subject: str
    period: str
    values: dict[str, object] = Field(default_factory=dict)
    value_field_count: int = 0
    values_truncated: bool = False
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    source_hash: str
    revision_count: int = 1


class ResearchDataContextRead(BaseModel):
    as_of: datetime
    symbol: str | None = None
    macro_records: list[ResearchEvidenceRecordRead] = Field(default_factory=list)
    money_flow_records: list[ResearchEvidenceRecordRead] = Field(default_factory=list)
    open_quality_issue_count: int = 0
    findings: list[str] = Field(default_factory=list)
