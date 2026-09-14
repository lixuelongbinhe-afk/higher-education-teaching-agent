"""学情分析和个性化建议模型（契约 4.5）。"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import Field

from shared.models.common import SharedModel


class TrendPoint(SharedModel):
    assignment_id: UUID
    assignment_title: str
    submitted_at: str | None = None
    average_score: float
    max_score: float
    student_count: int = 0


class TrendQuery(SharedModel):
    class_id: UUID | None = None
    student_id: str | None = None
    knowledge_id: str | None = None


class TrendResult(SharedModel):
    points: list[TrendPoint] = Field(default_factory=list)
    weak_knowledge: list[str] = Field(default_factory=list)


class RecommendationScope(StrEnum):
    STUDENT = "student"
    CLASS = "class"


class RecommendationStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"


class RecommendationEvidence(SharedModel):
    knowledge_id: str
    mastery: float
    sample_size: int = 0


class Recommendation(SharedModel):
    """个性化建议必须带依据和生成时间，不得伪造为确定性结论。"""

    recommendation_id: UUID
    scope: RecommendationScope
    target_id: str
    text: str
    evidence: list[RecommendationEvidence] = Field(default_factory=list)
    source: str = "analytics_rule"
    status: RecommendationStatus = RecommendationStatus.DRAFT
    generated_at: str | None = None


class RecommendationQuery(SharedModel):
    class_id: UUID | None = None
    scope: RecommendationScope | None = None
