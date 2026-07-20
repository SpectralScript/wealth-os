from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class JobStepRead(BaseModel):
    id: str
    name: str
    sequence: int
    status: str
    progress: int
    attempt: int
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JobRunRead(BaseModel):
    id: str
    job_type: str
    queue: str
    status: str
    progress: int
    current_step: str | None
    attempt: int
    max_attempts: int
    error_code: str | None
    error_message: str | None
    domain_run_id: str | None
    result: dict[str, Any] | None
    queued_at: datetime
    started_at: datetime | None
    heartbeat_at: datetime | None
    finished_at: datetime | None
    cancel_requested_at: datetime | None
    created_at: datetime
    updated_at: datetime
    steps: list[JobStepRead]

    model_config = ConfigDict(from_attributes=True)
