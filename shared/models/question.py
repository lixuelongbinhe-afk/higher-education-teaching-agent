"""题目和作业模型"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from shared.enums import QuestionType, AssignmentStatus, SelectionScoring, SubmissionPolicy
from shared.models.base import BaseDTO, TimestampMixin, SoftDeleteMixin


class QuestionOption(BaseDTO):
    """题目选项"""

    key: str = Field(description="选项键，如 A/B/C/D")
    text: str = Field(description="选项文本")


class QuestionAnswer(BaseDTO):
    """题目答案"""

    keys: list[str] | None = Field(default=None, description="选择题答案键列表")
    text: str | None = Field(default=None, description="填空/简答/编程答案")
    acceptable_texts: list[str] | None = Field(default=None, description="填空题可接受答案列表")


class RubricPoint(BaseDTO):
    """评分点"""

    description: str = Field(description="评分点描述")
    score: float = Field(ge=0, description="分值")


class Rubric(BaseDTO):
    """评分量规"""

    max_score: float = Field(gt=0, description="满分")
    points: list[RubricPoint] = Field(default_factory=list, description="评分点列表")
    selection_scoring: SelectionScoring | None = Field(
        default=None, description="选择题评分模式"
    )


class Question(BaseDTO, TimestampMixin, SoftDeleteMixin):
    """题目"""

    id: UUID = Field(description="题目 ID")
    project_id: UUID = Field(description="项目 ID")
    course_id: str = Field(description="课程 ID")
    type: QuestionType = Field(description="题型")
    display_no: str = Field(description="显示编号")
    stem: str = Field(description="题干")
    options: list[QuestionOption] = Field(default_factory=list, description="选项")
    answer: QuestionAnswer = Field(description="答案")
    rubric: Rubric = Field(description="评分量规")
    explanation: str | None = Field(default=None, description="解析")
    metadata: dict[str, Any] = Field(default_factory=dict, description="元数据（知识点等）")
    version: int = Field(default=1, ge=1, description="版本号")


class QuestionSnapshot(BaseDTO):
    """题目快照（作业确认时冻结）"""

    snapshot_id: UUID = Field(description="快照 ID")
    assignment_id: UUID = Field(description="作业 ID")
    original_question_id: UUID = Field(description="原始题目 ID")
    type: QuestionType = Field(description="题型")
    display_no: str = Field(description="显示编号")
    stem: str = Field(description="题干")
    options: list[QuestionOption] = Field(default_factory=list, description="选项")
    answer: QuestionAnswer = Field(description="答案")
    rubric: Rubric = Field(description="评分量规")
    course_version: str = Field(description="课程版本")
    frozen_at: datetime = Field(description="冻结时间")


class Assignment(BaseDTO, TimestampMixin, SoftDeleteMixin):
    """作业"""

    id: UUID = Field(description="作业 ID")
    project_id: UUID = Field(description="项目 ID")
    course_id: str = Field(description="课程 ID")
    class_id: UUID = Field(description="班级 ID")
    title: str = Field(description="作业标题")
    description: str | None = Field(default=None, description="作业描述")
    status: AssignmentStatus = Field(description="作业状态")
    submission_policy: SubmissionPolicy = Field(description="提交策略")
    confirmed_at: datetime | None = Field(default=None, description="确认时间")


class AssignmentSummary(BaseDTO):
    """作业摘要"""

    id: UUID = Field(description="作业 ID")
    title: str = Field(description="作业标题")
    status: AssignmentStatus = Field(description="作业状态")
    question_count: int = Field(default=0, ge=0, description="题目数")
    total_score: float = Field(default=0, ge=0, description="总分")


class SaveQuestionRequest(BaseDTO):
    """保存题目请求"""

    project_id: UUID = Field(description="项目 ID")
    course_id: str = Field(description="课程 ID")
    type: QuestionType = Field(description="题型")
    stem: str = Field(min_length=1, description="题干")
    options: list[QuestionOption] = Field(default_factory=list, description="选项")
    answer: QuestionAnswer = Field(description="答案")
    rubric: Rubric = Field(description="评分量规")
    explanation: str | None = Field(default=None, description="解析")
    metadata: dict[str, Any] = Field(default_factory=dict, description="元数据")


class CreateAssignmentRequest(BaseDTO):
    """创建作业请求"""

    project_id: UUID = Field(description="项目 ID")
    course_id: str = Field(description="课程 ID")
    class_id: UUID = Field(description="班级 ID")
    title: str = Field(min_length=1, max_length=200, description="作业标题")
    description: str | None = Field(default=None, max_length=2000, description="作业描述")
    question_ids: list[UUID] = Field(description="题目 ID 列表")
    submission_policy: SubmissionPolicy = Field(
        default=SubmissionPolicy.HIGHEST, description="提交策略"
    )


__all__ = [
    "QuestionOption",
    "QuestionAnswer",
    "RubricPoint",
    "Rubric",
    "Question",
    "QuestionSnapshot",
    "Assignment",
    "AssignmentSummary",
    "SaveQuestionRequest",
    "CreateAssignmentRequest",
]
