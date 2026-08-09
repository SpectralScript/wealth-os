from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

WorkflowId = Literal[
    "WA-WF-01",
    "WA-WF-02",
    "WA-WF-03",
    "WA-WF-04",
    "WA-WF-05",
    "WA-WF-06",
    "WA-WF-07",
    "WA-WF-08",
    "WA-WF-09",
    "WA-WF-10",
    "WA-WF-11",
]
WorkflowRunStatus = Literal[
    "OPEN", "IN_REVIEW", "WAITING_HUMAN", "BLOCKED", "COMPLETED", "CANCELLED"
]
WorkflowTaskStatus = Literal[
    "PENDING", "IN_PROGRESS", "WAITING_HUMAN", "BLOCKED", "COMPLETED", "CANCELLED"
]
ExecutionMode = Literal["AUTOMATED", "HUMAN_IN_LOOP", "MANUAL"]
ObjectStatus = Literal["DRAFT", "CANDIDATE", "VALIDATED", "APPROVED", "REJECTED", "SUPERSEDED"]
ResultWriteStatus = Literal["NOT_STARTED", "WRITTEN", "VERIFIED", "FAILED"]
ApprovalDecision = Literal["APPROVED", "REJECTED", "REVISION_REQUIRED"]


class WorkflowCatalogStepRead(BaseModel):
    sequence: int
    title: str
    description: str
    execution_mode: ExecutionMode
    planned_actor: str


class WorkflowCatalogItemRead(BaseModel):
    workflow_id: WorkflowId
    name: str
    purpose: str
    default_result_location: str
    steps: list[WorkflowCatalogStepRead]


class WorkflowRunCreate(BaseModel):
    workflow_id: WorkflowId
    object_type: str = Field(min_length=1, max_length=80)
    object_id: str | None = Field(default=None, max_length=120)
    object_title: str = Field(min_length=1, max_length=200)
    object_status: ObjectStatus = "DRAFT"
    execution_mode: ExecutionMode = "HUMAN_IN_LOOP"
    trigger_reason: str = Field(min_length=1, max_length=2000)
    expected_outcome: str = Field(min_length=1, max_length=2000)
    allowed_scope: str = Field(min_length=1, max_length=2000)
    completion_criteria: str = Field(min_length=1, max_length=2000)
    as_of: datetime
    source_ids: list[str] = Field(default_factory=list, max_length=100)
    input_versions: dict[str, str] = Field(default_factory=dict)
    unknowns: list[str] = Field(default_factory=list, max_length=100)
    result_location: str | None = Field(default=None, max_length=500)
    next_action: str = Field(min_length=1, max_length=2000)
    review_at: datetime | None = None

    @field_validator(
        "object_type",
        "object_id",
        "object_title",
        "trigger_reason",
        "expected_outcome",
        "allowed_scope",
        "completion_criteria",
        "result_location",
        "next_action",
    )
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value


class WorkflowRunStatusUpdate(BaseModel):
    status: WorkflowRunStatus
    reason: str = Field(min_length=1, max_length=2000)
    next_action: str = Field(min_length=1, max_length=2000)
    human_question: str | None = Field(default=None, min_length=1, max_length=2000)
    result_object_id: str | None = Field(default=None, max_length=120)
    result_object_version: str | None = Field(default=None, max_length=120)
    result_object_status: ObjectStatus | None = None
    result_write_status: ResultWriteStatus | None = None
    completion_evidence: str | None = Field(default=None, max_length=4000)


class WorkflowTaskUpdate(BaseModel):
    status: WorkflowTaskStatus
    actual_actor: str = Field(min_length=1, max_length=120)
    completion_evidence: str | None = Field(default=None, max_length=4000)
    output_refs: list[str] = Field(default_factory=list, max_length=100)
    error_message: str | None = Field(default=None, max_length=4000)
    next_action: str = Field(min_length=1, max_length=2000)


class WorkflowApprovalDecisionCreate(BaseModel):
    decision: ApprovalDecision
    decision_note: str = Field(min_length=1, max_length=4000)
    conditions: list[str] = Field(default_factory=list, max_length=100)
    next_action: str = Field(min_length=1, max_length=2000)


class WorkflowTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sequence: int
    title: str
    description: str
    execution_mode: ExecutionMode
    planned_actor: str
    actual_actor: str | None
    status: WorkflowTaskStatus
    completion_evidence: str | None
    output_refs: list[str]
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WorkflowApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str | None
    question: str
    requested_by: str
    approver_user_id: str | None
    decision: Literal["PENDING", "APPROVED", "REJECTED", "REVISION_REQUIRED"]
    decision_note: str | None
    conditions: list[str]
    expires_at: datetime | None
    decided_at: datetime | None
    created_at: datetime


class WorkflowAuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str | None
    actor_type: str
    actor_id: str
    action: str
    message: str
    details: dict[str, object]
    occurred_at: datetime


class WorkflowRunListItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_number: str
    workflow_id: WorkflowId
    workflow_name: str
    object_type: str
    object_id: str | None
    object_title: str
    object_status: ObjectStatus
    status: WorkflowRunStatus
    execution_mode: ExecutionMode
    as_of: datetime
    result_location: str
    result_write_status: ResultWriteStatus
    next_action: str
    review_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WorkflowRunRead(WorkflowRunListItemRead):
    trigger_reason: str
    expected_outcome: str
    allowed_scope: str
    completion_criteria: str
    source_ids: list[str]
    input_versions: dict[str, str]
    unknowns: list[str]
    result_object_id: str | None
    result_object_version: str | None
    result_object_status: ObjectStatus | None
    result_read_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    tasks: list[WorkflowTaskRead]
    approvals: list[WorkflowApprovalRead]
    audit_events: list[WorkflowAuditEventRead]


class WorkflowRunSummaryRead(BaseModel):
    total: int
    open: int
    in_review: int
    waiting_human: int
    blocked: int
    completed_today: int
