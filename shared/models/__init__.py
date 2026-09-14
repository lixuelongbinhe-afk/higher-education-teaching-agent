"""共享数据模型"""

from shared.models.ai import *
from shared.models.base import *
from shared.models.class_student import *
from shared.models.content import *
from shared.models.course import *
from shared.models.grading import *
from shared.models.plugin import *
from shared.models.project import *
from shared.models.question import *
from shared.models.task import *

__all__ = [
    # base
    "BaseDTO",
    "TimestampMixin",
    "SoftDeleteMixin",
    "ContextSnapshot",
    "Page",
    "PaginationQuery",
    # project
    "Workspace",
    "Project",
    "ProjectSummary",
    "CreateProjectRequest",
    "SetContextRequest",
    # course
    "CourseSummary",
    "Course",
    "ImportPreview",
    # class_student
    "Student",
    "Class",
    "ClassSummary",
    # question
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
    # grading
    "Submission",
    "EvidenceItem",
    "MachineGrade",
    "TeacherGrade",
    "GradeDraft",
    "ConfirmScoresRequest",
    # task
    "TaskProgress",
    "TaskSummary",
    "TaskRecord",
    "TaskHandle",
    # ai
    "ModelConfig",
    "ApiStatus",
    "TestConnectionRequest",
    "LlmMessage",
    "LlmTaskRequest",
    # content
    "ContentDocument",
    "ContentVersion",
    "ContentSummary",
    "SaveDraftRequest",
    "Recommendation",
    # plugin
    "PluginManifest",
    "PluginRecord",
    "PluginSummary",
]
