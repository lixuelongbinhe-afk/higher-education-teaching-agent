"""进程内事件总线契约（契约第 7 节）。

事件只是通知，SQLite 中的业务数据才是权威来源；订阅者必须幂等。
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.enums import ApiAvailability, PluginState, TaskState
from shared.models.common import ContextSnapshot, SharedModel
from shared.models.task import TaskProgress

# 事件名常量（点分隔小写）
CONTEXT_CHANGED = "context.changed"
DRAFT_CHANGED = "draft.changed"
CONTENT_PUBLISHED = "content.published"
ASSIGNMENT_CONFIRMED = "assignment.confirmed"
IMPORT_PREVIEW_READY = "import.preview_ready"
GRADING_STARTED = "grading.started"
GRADING_COMPLETED = "grading.completed"
SCORE_REVIEW_REQUIRED = "score.review_required"
SCORE_CONFIRMED = "score.confirmed"
ANALYTICS_UPDATED = "analytics.updated"
TASK_UPDATED = "task.updated"
PLUGIN_STATE_CHANGED = "plugin.state_changed"
API_STATUS_CHANGED = "api.status_changed"


class ContextChangedPayload(SharedModel):
    context: ContextSnapshot


class DraftChangedPayload(SharedModel):
    content_id: UUID
    version: int


class ContentPublishedPayload(SharedModel):
    content_id: UUID
    version: int


class AssignmentConfirmedPayload(SharedModel):
    assignment_id: UUID


class ImportPreviewReadyPayload(SharedModel):
    preview_id: UUID
    row_count: int
    error_count: int


class GradingStartedPayload(SharedModel):
    task_id: UUID
    assignment_id: UUID


class GradingCompletedPayload(SharedModel):
    task_id: UUID
    assignment_id: UUID
    completed_count: int


class ScoreReviewRequiredPayload(SharedModel):
    score_id: UUID
    assignment_id: UUID


class ScoreConfirmedPayload(SharedModel):
    score_id: UUID
    assignment_id: UUID


class AnalyticsUpdatedPayload(SharedModel):
    project_id: UUID
    class_id: UUID


class TaskUpdatedPayload(SharedModel):
    task_id: UUID
    state: TaskState
    progress: TaskProgress = Field(default_factory=TaskProgress)


class PluginStateChangedPayload(SharedModel):
    plugin_id: str
    state: PluginState


class ApiStatusChangedPayload(SharedModel):
    status: ApiAvailability
    reason_code: str | None = None


EVENT_PAYLOADS: dict[str, type[SharedModel]] = {
    CONTEXT_CHANGED: ContextChangedPayload,
    DRAFT_CHANGED: DraftChangedPayload,
    CONTENT_PUBLISHED: ContentPublishedPayload,
    ASSIGNMENT_CONFIRMED: AssignmentConfirmedPayload,
    IMPORT_PREVIEW_READY: ImportPreviewReadyPayload,
    GRADING_STARTED: GradingStartedPayload,
    GRADING_COMPLETED: GradingCompletedPayload,
    SCORE_REVIEW_REQUIRED: ScoreReviewRequiredPayload,
    SCORE_CONFIRMED: ScoreConfirmedPayload,
    ANALYTICS_UPDATED: AnalyticsUpdatedPayload,
    TASK_UPDATED: TaskUpdatedPayload,
    PLUGIN_STATE_CHANGED: PluginStateChangedPayload,
    API_STATUS_CHANGED: ApiStatusChangedPayload,
}
