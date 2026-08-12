"""Task/ProgramRun 统一列表的无持久化读模型。"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.domain.program_run import ProgramRun, ProgramRunStatus
from app.domain.task import Task, TaskAction, TaskPermission, TaskPriority, TaskStatus

type TaskListView = Literal[
    "pending",
    "running",
    "waiting_human",
    "blocked",
    "failed",
    "completed",
    "cancelled",
]
type TaskListItemKind = Literal["task", "program_run"]
type TaskListEvidenceState = Literal["complete", "missing", "restricted"]

TASK_LIST_VIEWS: tuple[TaskListView, ...] = (
    "pending",
    "running",
    "waiting_human",
    "blocked",
    "failed",
    "completed",
    "cancelled",
)

_TASK_VIEW_BY_STATUS: dict[TaskStatus, TaskListView] = {
    TaskStatus.OPEN: "pending",
    TaskStatus.IN_REVIEW: "pending",
    TaskStatus.WAITING_HUMAN: "waiting_human",
    TaskStatus.BLOCKED: "blocked",
    TaskStatus.COMPLETED: "completed",
    TaskStatus.CANCELLED: "cancelled",
}
_PROGRAM_VIEW_BY_STATUS: dict[ProgramRunStatus, TaskListView] = {
    ProgramRunStatus.QUEUED: "running",
    ProgramRunStatus.RUNNING: "running",
    ProgramRunStatus.SUCCEEDED: "completed",
    ProgramRunStatus.FAILED: "failed",
    ProgramRunStatus.CANCELLED: "cancelled",
}
_CURSOR_VERSION = 1


class TaskListCursorError(ValueError):
    """列表游标无效、损坏或不属于当前查询范围。"""


class TaskListIntegrityError(ValueError):
    """读模型输入违反目标事实唯一性。"""


def _required_text(value: str, *, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label}不能为空。")
    return normalized


def _aware(value: datetime, *, label: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label}必须包含时区。")
    return value


@dataclass(frozen=True, slots=True)
class TaskListQuery:
    actor_ref: str
    view: TaskListView
    owner_ref: str | None = None
    limit: int = 50
    cursor: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "actor_ref", _required_text(self.actor_ref, label="actor_ref"))
        if self.view not in TASK_LIST_VIEWS:
            raise ValueError(f"未知任务列表视图：{self.view}。")
        if self.owner_ref is not None:
            object.__setattr__(
                self,
                "owner_ref",
                _required_text(self.owner_ref, label="owner_ref"),
            )
        if isinstance(self.limit, bool) or not isinstance(self.limit, int):
            raise TypeError("limit 必须是整数。")
        if not 1 <= self.limit <= 100:
            raise ValueError("limit 必须在 1 到 100 之间。")
        if self.cursor is not None:
            object.__setattr__(
                self,
                "cursor",
                _required_text(self.cursor, label="cursor"),
            )


@dataclass(frozen=True, slots=True)
class TaskListBusinessObject:
    owner: str
    object_type: str
    object_id: str
    version: str | None
    href: str


@dataclass(frozen=True, slots=True)
class TaskListActionSummary:
    key: str
    label: str
    kind: str
    target: str | None


@dataclass(frozen=True, slots=True)
class TaskListItem:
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
    business_object: TaskListBusinessObject | None
    priority: TaskPriority | None
    progress_percent: int | None
    status_summary: str
    action_summaries: tuple[TaskListActionSummary, ...]
    evidence_state: TaskListEvidenceState
    evidence_summary: str
    updated_at: datetime

    def __post_init__(self) -> None:
        if (self.task_status is None) == (self.program_run_status is None):
            raise ValueError("列表项必须且只能携带一种来源状态。")
        if self.item_kind == "task":
            if self.task_status is None or self.view != _TASK_VIEW_BY_STATUS[self.task_status]:
                raise ValueError("Task 列表项的视图与来源状态不一致。")
        elif self.program_run_status is None or self.view != _PROGRAM_VIEW_BY_STATUS[
            self.program_run_status
        ]:
            raise ValueError("ProgramRun 列表项的视图与来源状态不一致。")
        _aware(self.updated_at, label="updated_at")

    @property
    def source_status(self) -> str:
        status = self.task_status or self.program_run_status
        if status is None:  # pragma: no cover - 已由 __post_init__ 拦截
            raise TaskListIntegrityError("列表项缺少来源状态。")
        return status.value


@dataclass(frozen=True, slots=True)
class TaskListPage:
    view: TaskListView
    items: tuple[TaskListItem, ...]
    next_cursor: str | None
    has_more: bool

    def __post_init__(self) -> None:
        if self.view not in TASK_LIST_VIEWS:
            raise ValueError(f"未知任务列表视图：{self.view}。")
        if any(item.view != self.view for item in self.items):
            raise ValueError("列表页只能包含当前视图的项目。")
        if self.has_more != (self.next_cursor is not None):
            raise ValueError("has_more 必须与 next_cursor 是否存在保持一致。")


@dataclass(frozen=True, slots=True)
class _CursorPosition:
    updated_at: datetime
    item_key: str


def _scope_hash(query: TaskListQuery) -> str:
    value = json.dumps(
        {
            "actor_ref": query.actor_ref,
            "view": query.view,
            "owner_ref": query.owner_ref,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _encode_cursor(query: TaskListQuery, item: TaskListItem) -> str:
    payload = json.dumps(
        {
            "version": _CURSOR_VERSION,
            "scope": _scope_hash(query),
            "updated_at": item.updated_at.isoformat(),
            "item_key": item.item_key,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(query: TaskListQuery) -> _CursorPosition | None:
    if query.cursor is None:
        return None
    try:
        padding = "=" * (-len(query.cursor) % 4)
        decoded = base64.b64decode(
            query.cursor + padding,
            altchars=b"-_",
            validate=True,
        )
        payload = json.loads(decoded)
        if not isinstance(payload, dict) or set(payload) != {
            "version",
            "scope",
            "updated_at",
            "item_key",
        }:
            raise ValueError
        if payload["version"] != _CURSOR_VERSION:
            raise ValueError
        if not isinstance(payload["scope"], str) or not isinstance(payload["item_key"], str):
            raise ValueError
        if not isinstance(payload["updated_at"], str):
            raise ValueError
        updated_at = _aware(
            datetime.fromisoformat(payload["updated_at"]),
            label="cursor updated_at",
        )
        item_key = _required_text(payload["item_key"], label="cursor item_key")
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise TaskListCursorError("无效的任务列表游标。") from exc
    if payload["scope"] != _scope_hash(query):
        raise TaskListCursorError("任务列表游标不属于当前查询范围。")
    return _CursorPosition(updated_at=updated_at, item_key=item_key)


def _business_object(task: Task) -> TaskListBusinessObject:
    return TaskListBusinessObject(
        owner=task.business_object.owner,
        object_type=task.business_object.object_type,
        object_id=task.business_object.object_id,
        version=task.business_object.version,
        href=task.business_object.href,
    )


def _task_action_summary(action: TaskAction) -> TaskListActionSummary:
    return TaskListActionSummary(
        key=action.key,
        label=action.label,
        kind=action.kind.value,
        target=action.target,
    )


def _task_item(task: Task) -> TaskListItem:
    actions = task.recovery_actions
    if not actions and task.next_action is not None:
        actions = (task.next_action,)
    if task.waiting_reason is not None:
        status_summary = task.waiting_reason.summary
    elif task.next_action is not None:
        status_summary = task.next_action.label
    elif task.status is TaskStatus.COMPLETED:
        status_summary = "事项已完成。"
    else:
        status_summary = "事项已取消。"
    return TaskListItem(
        item_key=f"task:{task.task_id}",
        item_kind="task",
        source_id=task.task_id,
        view=_TASK_VIEW_BY_STATUS[task.status],
        task_status=task.status,
        program_run_status=None,
        title=task.title,
        owner_ref=task.owner_ref,
        task_id=task.task_id,
        source_ref=task.trigger.source_ref,
        business_object=_business_object(task),
        priority=task.priority,
        progress_percent=None,
        status_summary=status_summary,
        action_summaries=tuple(_task_action_summary(action) for action in actions),
        evidence_state="complete",
        evidence_summary="业务对象链接和 Task 状态证据完整。",
        updated_at=task.updated_at,
    )


def _program_action_summaries(run: ProgramRun) -> tuple[TaskListActionSummary, ...]:
    if run.status in {ProgramRunStatus.QUEUED, ProgramRunStatus.RUNNING}:
        return (
            TaskListActionSummary(
                key="request-cancel",
                label="请求取消运行",
                kind="PROGRAM_RUN_COMMAND",
                target=None,
            ),
        )
    if run.status in {ProgramRunStatus.FAILED, ProgramRunStatus.CANCELLED}:
        return (
            TaskListActionSummary(
                key="create-recovery-run",
                label="创建恢复运行",
                kind="PROGRAM_RUN_COMMAND",
                target=None,
            ),
        )
    return ()


def _program_item(
    run: ProgramRun,
    *,
    linked_task: Task | None,
    linked_task_exists_but_restricted: bool,
) -> TaskListItem:
    if linked_task is not None:
        title = f"{linked_task.title} · {run.runner.name}"
        business_object = _business_object(linked_task)
        evidence_state: TaskListEvidenceState = "complete"
        evidence_summary = "运行已关联可见 Task 和业务对象。"
    elif linked_task_exists_but_restricted:
        title = f"{run.runner.name} 运行"
        business_object = None
        evidence_state = "restricted"
        evidence_summary = "关联 Task 不在当前 actor 的可见范围内。"
    else:
        title = f"{run.runner.name} 运行"
        business_object = None
        evidence_state = "missing"
        evidence_summary = "运行缺少可解析的 Task 关联，无法提供业务对象链接。"
    status_summary = (
        run.failures[-1].summary
        if run.status is ProgramRunStatus.FAILED and run.failures
        else run.progress.message
    )
    return TaskListItem(
        item_key=f"program-run:{run.run_id}",
        item_kind="program_run",
        source_id=run.run_id,
        view=_PROGRAM_VIEW_BY_STATUS[run.status],
        task_status=None,
        program_run_status=run.status,
        title=title,
        owner_ref=run.owner_ref,
        task_id=run.task_id,
        source_ref=run.domain_run_ref,
        business_object=business_object,
        priority=None,
        progress_percent=run.progress.percent,
        status_summary=status_summary,
        action_summaries=_program_action_summaries(run),
        evidence_state=evidence_state,
        evidence_summary=evidence_summary,
        updated_at=run.updated_at,
    )


def _unique_by_id[T](
    items: Iterable[T],
    *,
    id_getter: Callable[[T], str],
    label: str,
) -> dict[str, T]:
    result: dict[str, T] = {}
    for item in items:
        item_id = id_getter(item)
        if item_id in result:
            raise TaskListIntegrityError(f"{label} 标识重复：{item_id}。")
        result[item_id] = item
    return result


def build_task_list_page(
    *,
    tasks: Iterable[Task],
    program_runs: Iterable[ProgramRun],
    query: TaskListQuery,
) -> TaskListPage:
    """按 actor 权限构建稳定的 Task/ProgramRun 统一列表页。"""

    if not isinstance(query, TaskListQuery):
        raise TypeError("query 必须是 TaskListQuery。")
    task_by_id = _unique_by_id(tasks, id_getter=lambda item: item.task_id, label="Task")
    run_by_id = _unique_by_id(
        program_runs,
        id_getter=lambda item: item.run_id,
        label="ProgramRun",
    )
    visible_tasks = {
        task_id: task
        for task_id, task in task_by_id.items()
        if task.access_policy.allows(query.actor_ref, TaskPermission.VIEW)
    }
    items: list[TaskListItem] = [
        _task_item(task)
        for task in visible_tasks.values()
        if _TASK_VIEW_BY_STATUS[task.status] == query.view
        and (query.owner_ref is None or task.owner_ref == query.owner_ref)
    ]
    for run in run_by_id.values():
        linked_task = visible_tasks.get(run.task_id) if run.task_id is not None else None
        if run.owner_ref != query.actor_ref and linked_task is None:
            continue
        if _PROGRAM_VIEW_BY_STATUS[run.status] != query.view:
            continue
        if query.owner_ref is not None and run.owner_ref != query.owner_ref:
            continue
        linked_task_exists_but_restricted = (
            run.task_id is not None and run.task_id in task_by_id and linked_task is None
        )
        items.append(
            _program_item(
                run,
                linked_task=linked_task,
                linked_task_exists_but_restricted=linked_task_exists_but_restricted,
            )
        )

    items.sort(key=lambda item: (-item.updated_at.timestamp(), item.item_key))
    cursor = _decode_cursor(query)
    if cursor is not None:
        items = [
            item
            for item in items
            if item.updated_at < cursor.updated_at
            or (item.updated_at == cursor.updated_at and item.item_key > cursor.item_key)
        ]
    has_more = len(items) > query.limit
    page_items = tuple(items[: query.limit])
    next_cursor = _encode_cursor(query, page_items[-1]) if has_more else None
    return TaskListPage(
        view=query.view,
        items=page_items,
        next_cursor=next_cursor,
        has_more=has_more,
    )


__all__ = (
    "TASK_LIST_VIEWS",
    "TaskListActionSummary",
    "TaskListBusinessObject",
    "TaskListCursorError",
    "TaskListEvidenceState",
    "TaskListIntegrityError",
    "TaskListItem",
    "TaskListItemKind",
    "TaskListPage",
    "TaskListQuery",
    "TaskListView",
    "build_task_list_page",
)
