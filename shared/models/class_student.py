"""班级和学生模型"""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from shared.models.base import BaseDTO, TimestampMixin, SoftDeleteMixin


class Student(BaseDTO, TimestampMixin, SoftDeleteMixin):
    """学生"""

    id: UUID = Field(description="学生内部 ID")
    project_id: UUID = Field(description="项目 ID")
    class_id: UUID = Field(description="班级 ID")
    student_id: str = Field(description="学号（项目+班级范围内唯一）")
    display_name: str = Field(description="显示名称")
    external_ref: str | None = Field(default=None, description="外部参考 ID")


class Class(BaseDTO, TimestampMixin, SoftDeleteMixin):
    """班级"""

    id: UUID = Field(description="班级 ID")
    project_id: UUID = Field(description="项目 ID")
    name: str = Field(description="班级名称")
    description: str | None = Field(default=None, description="描述")
    student_count: int = Field(default=0, ge=0, description="学生数")


class ClassSummary(BaseDTO):
    """班级摘要"""

    id: UUID = Field(description="班级 ID")
    name: str = Field(description="班级名称")
    student_count: int = Field(default=0, ge=0, description="学生数")


__all__ = [
    "Student",
    "Class",
    "ClassSummary",
]
