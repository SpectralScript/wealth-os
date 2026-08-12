"""Task/ProgramRun 统一列表的查询与读取 schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.application.task_list import (
    TaskListEvidenceState,
    TaskListItemKind,
    TaskListQuery,
    TaskListView,
)
from app.domain.program_run import ProgramRunStatus
from app.domain.task import TaskPriority, TaskStatus


class TaskListContractModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class TaskListQueryParams(TaskListContractModel):
    """HTTP query 预备契约；actor_ref 必须由认证上下文注入。"""

    view: TaskListView = "pending"
    owner_ref: str | None = None
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = None

    @field_validator("owner_ref", "cursor")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("查询字符串不能为空。")
        return normalized

    def to_application_query(self, *, actor_ref: str) -> TaskListQuery:
        return TaskListQuery(
            actor_ref=actor_ref,
            view=self.view,
            owner_ref=self.owner_ref,
            limit=self.limit,
            cursor=self.cursor,
        )


class TaskListBusinessObjectRead(TaskListContractModel):
    owner: str
    object_type: str
    object_id: str
    version: str | None
    href: str


class TaskListActionSummaryRead(TaskListContractModel):
    key: str
    label: str
    kind: str
    target: str | None


class TaskListItemRead(TaskListContractModel):
    item_key: str
    item_kind: TaskListItemKind
    source_id: str
    view: TaskListView
    task_status: TaskStatus | None
    program_run_status: ProgramRunStatus | None
    title: str
    owner_ref: str
    task_id: str | None
    source_ref: str | None
    business_object: TaskListBusinessObjectRead | None
    priority: TaskPriority | None
    progress_percent: int | None
    status_summary: str
    action_summaries: tuple[TaskListActionSummaryRead, ...]
    evidence_state: TaskListEvidenceState
    evidence_summary: str
    updated_at: datetime

    @model_validator(mode="after")
    def keep_source_status_layers_separate(self) -> TaskListItemRead:
        if (self.task_status is None) == (self.program_run_status is None):
            raise ValueError("列表项必须且只能携带一种来源状态。")
        if self.item_kind == "task" and self.task_status is None:
            raise ValueError("Task 列表项必须携带 task_status。")
        if self.item_kind == "program_run" and self.program_run_status is None:
            raise ValueError("ProgramRun 列表项必须携带 program_run_status。")
        return self


class TaskListPageRead(TaskListContractModel):
    view: TaskListView
    items: tuple[TaskListItemRead, ...]
    next_cursor: str | None
    has_more: bool

    @model_validator(mode="after")
    def validate_cursor_state(self) -> TaskListPageRead:
        if self.has_more != (self.next_cursor is not None):
            raise ValueError("has_more 必须与 next_cursor 是否存在保持一致。")
        if any(item.view != self.view for item in self.items):
            raise ValueError("列表页只能包含当前视图的项目。")
        return self


__all__ = (
    "TaskListActionSummaryRead",
    "TaskListBusinessObjectRead",
    "TaskListItemRead",
    "TaskListPageRead",
    "TaskListQueryParams",
)
