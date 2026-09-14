"""上下文切换等通用请求模型。"""

from __future__ import annotations

from uuid import UUID

from shared.models.common import SharedModel


class SetContextRequest(SharedModel):
    project_id: UUID | None = None
    course_id: str | None = None
    class_id: UUID | None = None


class CreateProjectRequest(SharedModel):
    name: str
    course_id: str | None = None
    description: str = ""
