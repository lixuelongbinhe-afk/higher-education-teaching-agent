"""项目和工作区模型（契约 4.1）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.models.common import SharedModel


class Workspace(SharedModel):
    id: UUID
    name: str
    current_project_id: UUID | None = None


class Project(SharedModel):
    id: UUID
    workspace_id: UUID
    name: str
    description: str = ""
    is_demo: bool = False
    course_id: str | None = None
    created_at: str | None = None


class ProjectSummary(SharedModel):
    id: UUID
    workspace_id: UUID
    name: str
    description: str = ""
    is_demo: bool = False
    course_id: str | None = None
    created_at: str | None = None


class CreateProjectRequest(SharedModel):
    workspace_id: UUID
    name: str
    description: str = ""
    course_id: str | None = None


class SetContextRequest(SharedModel):
    project_id: UUID | None = None
    course_id: str | None = None
    class_id: UUID | None = None
