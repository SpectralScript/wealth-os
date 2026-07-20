from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.backtesting.python_runner import (
    PythonDailyBar,
    PythonDataDependency,
    PythonDataItemSnapshot,
    PythonResearchSnapshot,
)
from app.jobs.types import JobType

SANDBOX_PROTOCOL_VERSION = 3
RESEARCH_ENGINE_SEMANTICS_VERSION = "daily-open-decision-v1"


class SandboxDailyBar(BaseModel):
    instrument_id: str | None = None
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


class SandboxDataItemRecord(BaseModel):
    data_item_code: str
    provider_code: str
    record_key: dict[str, object] = Field(default_factory=dict)
    values: dict[str, object] = Field(default_factory=dict)
    key_hash: str
    source_hash: str
    observed_at: datetime
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    created_at: datetime


class SandboxDataDependency(BaseModel):
    data_item_code: str
    status: str
    record_count: int
    latest_observed_at: str | None
    coverage: dict[str, Any]
    message: str


class SandboxResearchInput(BaseModel):
    protocol_version: Literal[3] = 3
    job_type: JobType
    payload: dict[str, Any]
    bars_by_symbol: dict[str, list[SandboxDailyBar]]
    instrument_ids_by_symbol: dict[str, str | None] = Field(default_factory=dict)
    data_item_records: dict[str, list[SandboxDataItemRecord]]
    data_dependencies: list[SandboxDataDependency]

    @classmethod
    def from_snapshot(
        cls,
        *,
        job_type: JobType,
        payload: dict[str, Any],
        snapshot: PythonResearchSnapshot,
    ) -> SandboxResearchInput:
        return cls(
            job_type=job_type,
            payload=payload,
            bars_by_symbol={
                symbol: [SandboxDailyBar.model_validate(row, from_attributes=True) for row in rows]
                for symbol, rows in snapshot.bars_by_symbol.items()
            },
            instrument_ids_by_symbol=dict(snapshot.instrument_ids_by_symbol),
            data_item_records={
                code: [
                    SandboxDataItemRecord.model_validate(row, from_attributes=True) for row in rows
                ]
                for code, rows in snapshot.data_item_records.items()
            },
            data_dependencies=[
                SandboxDataDependency.model_validate(item, from_attributes=True)
                for item in snapshot.data_dependencies
            ],
        )

    def to_snapshot(self) -> PythonResearchSnapshot:
        return PythonResearchSnapshot(
            bars_by_symbol={
                symbol: [PythonDailyBar(**row.model_dump()) for row in rows]
                for symbol, rows in self.bars_by_symbol.items()
            },
            instrument_ids_by_symbol=dict(self.instrument_ids_by_symbol),
            data_item_records={
                code: [PythonDataItemSnapshot(**row.model_dump()) for row in rows]
                for code, rows in self.data_item_records.items()
            },
            data_dependencies=[
                PythonDataDependency(**item.model_dump()) for item in self.data_dependencies
            ],
        )


class SandboxResearchOutput(BaseModel):
    protocol_version: Literal[3] = 3
    status: Literal["succeeded", "failed"]
    result: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    stdout_log: str = ""
    stderr_log: str = ""


class SandboxGatewayExecutionRequest(BaseModel):
    execution_id: str = Field(min_length=8, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    request: SandboxResearchInput
    timeout_seconds: int = Field(ge=1, le=3600)
    memory_mb: int = Field(ge=256, le=32768)
    output_limit_bytes: int = Field(ge=1024, le=256 * 1024 * 1024)


class SandboxGatewayExecutionResponse(BaseModel):
    execution_id: str
    output: SandboxResearchOutput
