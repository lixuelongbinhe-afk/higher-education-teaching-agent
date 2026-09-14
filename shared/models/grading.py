"""提交和评分模型（契约 4.4）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.enums import ReviewStatus, ScoreSource
from shared.models.common import SharedModel

# Score 模型在 question.py 中以 Score/ScoreEvidence 定义，此处定义服务层辅助类型。


class GradeDraft(SharedModel):
    """评分草稿：机器初评结果，不能直接写入正式成绩。"""

    submission_id: UUID
    score: float
    max_score: float
    source: ScoreSource
    feedback: str = ""
    evidence: list[dict] = Field(default_factory=list)
    confidence: float | None = None


class ConfirmScoresRequest(SharedModel):
    """教师终评确认请求（契约 4.4）。"""

    assignment_id: UUID
    scores: list[dict] = Field(default_factory=list)


class ImportResult(SharedModel):
    """导入确认结果。"""

    preview_id: UUID
    imported_count: int = 0
    skipped_count: int = 0
    error_count: int = 0
    errors: list[str] = Field(default_factory=list)
