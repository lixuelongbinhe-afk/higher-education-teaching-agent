"""课程、项目、班级模型（契约 4.2）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.models.common import SharedModel


class CourseSummary(SharedModel):
    course_id: str
    version: str
    title: str
    description: str = ""
    language: str = "zh-CN"
    topics: list[str] = Field(default_factory=list)
    builtin: bool = True


class Course(CourseSummary):
    """完整课程信息；章节、附件等结构由后端扩展，前端只读取。"""

    chapters: list[str] = Field(default_factory=list)


class ProjectSummary(SharedModel):
    id: UUID
    workspace_id: UUID
    name: str
    course_id: str | None = None
    created_at: str | None = None


class Project(ProjectSummary):
    description: str = ""
    is_demo: bool = False


class ClassInfo(SharedModel):
    id: UUID
    project_id: UUID
    name: str
    student_count: int = 0


class Student(SharedModel):
    """身份字段只在本地数据层使用，不进入 AI 请求（契约 4.4）。"""

    student_id: str
    display_name: str
    class_id: UUID
    external_ref: str | None = None
