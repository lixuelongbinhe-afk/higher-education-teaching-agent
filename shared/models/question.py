"""题目、作业、快照、提交和评分模型（契约 4.3、4.4）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.enums import (
    AssignmentStatus,
    QuestionType,
    ReviewStatus,
    ScoreSource,
    SubmissionPolicy,
)
from shared.models.common import ContextSnapshot, SharedModel


class QuestionOption(SharedModel):
    key: str
    text: str


class Question(SharedModel):
    question_id: UUID
    project_id: UUID
    course_id: str
    type: QuestionType
    display_no: str = ""
    stem: str = ""
    options: list[QuestionOption] = Field(default_factory=list)
    answer: dict = Field(default_factory=dict)
    rubric: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)
    version: int = 1


class QuestionSnapshot(SharedModel):
    """作业确认时生成的不可变快照：修改题库不影响已确认作业。"""

    question_id: UUID
    course_version: str
    type: QuestionType
    display_no: str = ""
    stem: str = ""
    options: list[QuestionOption] = Field(default_factory=list)
    answer: dict = Field(default_factory=dict)
    rubric: dict = Field(default_factory=dict)


class Assignment(SharedModel):
    assignment_id: UUID
    project_id: UUID
    title: str
    status: AssignmentStatus = AssignmentStatus.DRAFT
    submission_policy: SubmissionPolicy = SubmissionPolicy.HIGHEST
    question_snapshots: list[QuestionSnapshot] = Field(default_factory=list)
    context: ContextSnapshot | None = None


class Submission(SharedModel):
    submission_id: UUID
    assignment_id: UUID
    student_id: str
    question_id: UUID
    answer: str = ""
    submitted_at: str | None = None
    source_file: str | None = None


class ScoreEvidence(SharedModel):
    kind: str
    label: str
    value: str


class Score(SharedModel):
    """teacher_final 是唯一计入正式成绩走势的来源。"""

    score_id: UUID
    submission_id: UUID
    score: float
    max_score: float
    source: ScoreSource
    review_status: ReviewStatus = ReviewStatus.PENDING
    feedback: str = ""
    evidence: list[ScoreEvidence] = Field(default_factory=list)


class ScoreQuery(SharedModel):
    assignment_id: UUID
    review_status: ReviewStatus | None = None


class TeacherScoreInput(SharedModel):
    score_id: UUID
    score: float
    feedback: str = ""


class ConfirmScoresRequest(SharedModel):
    assignment_id: UUID
    scores: list[TeacherScoreInput] = Field(default_factory=list)


class QuestionQuery(SharedModel):
    course_id: str | None = None
    type: QuestionType | None = None
    page: int = 1
    page_size: int = 50


class CreateAssignmentRequest(SharedModel):
    title: str
    question_ids: list[UUID] = Field(default_factory=list)
    submission_policy: SubmissionPolicy = SubmissionPolicy.HIGHEST


class WordExportRequest(SharedModel):
    content_id: UUID
    template_path: str | None = None
    output_path: str
    include_privacy_fields: bool = False
