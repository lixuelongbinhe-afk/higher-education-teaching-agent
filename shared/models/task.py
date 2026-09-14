"""任务契约（契约第 6 节）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.enums import TaskKind, TaskPriority, TaskState
from shared.models.common import ContextSnapshot, ServiceError, SharedModel


class TaskProgress(SharedModel):
    completed: int = 0
    total: int = 0
    unit: str = "items"


class TaskSummary(SharedModel):
    task_id: UUID
    kind: TaskKind
    title: str
    plugin_id: str | None = None
    context: ContextSnapshot | None = None
    state: TaskState = TaskState.QUEUED
    progress: TaskProgress = Field(default_factory=TaskProgress)
    request_count: int = 0
    retry_count: int = 0
    priority: TaskPriority = TaskPriority.NORMAL
    error: ServiceError | None = None
    result_ref: str | None = None


class TaskHandle(SharedModel):
    """耗时操作的句柄；状态通过 TaskService 查询或 task.updated 事件获得。"""

    task_id: UUID
    kind: TaskKind
    state: TaskState = TaskState.QUEUED
