"""共享数据模型 - 基础模型"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class BaseDTO(BaseModel):
    """基础 DTO"""

    model_config = {"from_attributes": True, "use_enum_values": True}


class TimestampMixin(BaseModel):
    """时间戳混入"""

    created_at: datetime = Field(description="创建时间（UTC）")
    updated_at: datetime = Field(description="更新时间（UTC）")


class SoftDeleteMixin(BaseModel):
    """软删除混入"""

    deleted_at: datetime | None = Field(default=None, description="删除时间（UTC）")


class ContextSnapshot(BaseDTO):
    """上下文快照"""

    workspace_id: UUID | None = Field(default=None, description="工作区 ID")
    project_id: UUID | None = Field(default=None, description="项目 ID")
    course_id: str | None = Field(default=None, description="课程 ID")
    course_version: str | None = Field(default=None, description="课程版本")
    class_id: UUID | None = Field(default=None, description="班级 ID")


class Page(BaseDTO):
    """分页结果"""

    items: list[Any] = Field(default_factory=list, description="数据项")
    page: int = Field(default=1, ge=1, description="当前页码")
    page_size: int = Field(default=50, ge=1, le=200, description="每页大小")
    total: int = Field(default=0, ge=0, description="总数")


class PaginationQuery(BaseDTO):
    """分页查询参数"""

    page: int = Field(default=1, ge=1, description="页码")
    page_size: int = Field(default=50, ge=1, le=200, description="每页大小")
    sort_by: str | None = Field(default=None, description="排序字段")
    sort_desc: bool = Field(default=False, description="降序")


__all__ = [
    "BaseDTO",
    "TimestampMixin",
    "SoftDeleteMixin",
    "ContextSnapshot",
    "Page",
    "PaginationQuery",
]
