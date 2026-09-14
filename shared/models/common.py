"""通用模型：错误包络、分页、上下文快照。"""

from __future__ import annotations

from typing import Generic, TypeVar
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from shared.enums import ERROR_RETRYABLE, ErrorCode

T = TypeVar("T")


class SharedModel(BaseModel):
    """所有共享模型的基类。

    - 忽略未知字段：新增可选字段不破坏旧插件（契约第 10 节）。
    - 校验赋值：前端编辑模型时尽早暴露类型错误。
    """

    model_config = ConfigDict(extra="ignore", validate_assignment=True)


class ServiceError(SharedModel):
    """统一错误包络（契约 2.3）。服务接口不得向 UI 抛出原始异常。"""

    code: ErrorCode
    message: str
    retryable: bool = False
    details: dict = Field(default_factory=dict)
    trace_id: UUID = Field(default_factory=uuid4)

    @classmethod
    def from_code(
        cls, code: ErrorCode, message: str, details: dict | None = None
    ) -> "ServiceError":
        return cls(
            code=code,
            message=message,
            retryable=ERROR_RETRYABLE.get(code, False),
            details=details or {},
        )


class Page(SharedModel, Generic[T]):
    items: list[T] = Field(default_factory=list)
    page: int = 1
    page_size: int = 50
    total: int = 0


class ContextSnapshot(SharedModel):
    """当前上下文快照。project_id / class_id 允许为空（契约 4.1）。"""

    workspace_id: UUID
    project_id: UUID | None = None
    course_id: str | None = None
    course_version: str | None = None
    class_id: UUID | None = None
