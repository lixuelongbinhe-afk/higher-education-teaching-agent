"""任务和进度模型"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from shared.enums import TaskState, TaskKind, TaskPriority
from shared.models.base import BaseDTO, TimestampMixin, ContextSnapshot


class TaskProgress(BaseDTO):
    """任务进度"""

    completed: int = Field(default=0, ge=0, description="已完成数")
    total: int = Field(default=0, ge=0, description="总数")
    unit: str = Field(default="items", description="单位")


class TaskSummary(BaseDTO):
    """任务摘要"""

    task_id: UUID = Field(description="任务 ID")
    kind: TaskKind = Field(description="任务类型")
    title: str = Field(description="任务标题")
    state: TaskState = Field(description="任务状态")
    progress: TaskProgress = Field(description="进度")
    created_at: datetime = Field(description="创建时间")


class TaskRecord(BaseDTO, TimestampMixin):
    """任务记录"""

    task_id: UUID = Field(description="任务 ID")
    kind: TaskKind = Field(description="任务类型")
    title: str = Field(description="任务标题")
    plugin_id: str | None = Field(default=None, description="插件 ID")
    context: ContextSnapshot = Field(description="启动上下文快照")
    state: TaskState = Field(description="任务状态")
    priority: TaskPriority = Field(default=TaskPriority.NORMAL, description="优先级")
    progress: TaskProgress = Field(description="进度")
    request_count: int = Field(default=0, ge=0, description="请求次数")
    retry_count: int = Field(default=0, ge=0, description="重试次数")
    error: str | None = Field(default=None, description="错误摘要")
    result_ref: str | None = Field(default=None, description="结果引用")
    metadata: dict[str, Any] = Field(default_factory=dict, description="元数据")


class TaskHandle(BaseDTO):
    """任务句柄"""

    task_id: UUID = Field(description="任务 ID")
    state: TaskState = Field(description="任务状态")


__all__ = [
    "TaskProgress",
    "TaskSummary",
    "TaskRecord",
    "TaskHandle",
]
