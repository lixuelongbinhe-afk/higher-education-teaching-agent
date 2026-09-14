"""内容与版本模型：教案、知识点、课件提纲、建议（契约 4.5）。"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import Field

from shared.models.common import SharedModel


class ContentType(StrEnum):
    LESSON_PLAN = "lesson_plan"
    KNOWLEDGE_MAP = "knowledge_map"
    OUTLINE = "outline"
    RECOMMENDATION = "recommendation"


class ContentStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Content(SharedModel):
    content_id: UUID
    content_type: ContentType
    project_id: UUID
    course_id: str
    status: ContentStatus = ContentStatus.DRAFT
    version: int = 1
    title: str = ""
    body: dict = Field(default_factory=dict)
    created_by: str = "local_teacher"
    source_task_id: UUID | None = None
    updated_at: str | None = None


class ContentSummary(SharedModel):
    content_id: UUID
    content_type: ContentType
    status: ContentStatus
    version: int
    title: str
    updated_at: str | None = None


class SaveDraftRequest(SharedModel):
    content_id: UUID | None = None
    content_type: ContentType
    title: str = ""
    body: dict = Field(default_factory=dict)


class ContentQuery(SharedModel):
    content_type: ContentType | None = None
    status: ContentStatus | None = None
    page: int = 1
    page_size: int = 50
