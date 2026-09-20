"""共享枚举定义，取值以 docs/shared-contract.md 第 3 节为准。

任何枚举值的新增必须先更新契约文档；删除或语义变更属于破坏性变更。
"""

from __future__ import annotations

from enum import StrEnum


class QuestionType(StrEnum):
    SINGLE_CHOICE = "single_choice"
    MULTIPLE_CHOICE = "multiple_choice"
    FILL_BLANK = "fill_blank"
    SHORT_ANSWER = "short_answer"
    PYTHON_CODE = "python_code"


class AssignmentStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    ASSIGNED = "assigned"
    GRADING = "grading"
    REVIEW_PENDING = "review_pending"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    REVIEWED = "reviewed"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class ScoreSource(StrEnum):
    OBJECTIVE_RULE = "objective_rule"
    PYTHON_EVALUATOR = "python_evaluator"
    LLM_DRAFT = "llm_draft"
    TEACHER_FINAL = "teacher_final"


class SelectionScoring(StrEnum):
    EXACT = "exact"
    PARTIAL = "partial"


class SubmissionPolicy(StrEnum):
    HIGHEST = "highest"
    LATEST = "latest"
    TEACHER_SELECTED = "teacher_selected"
    PRACTICE_ONLY = "practice_only"


class ExtensionPoint(StrEnum):
    PAGE = "page"
    GENERATOR = "generator"
    GRADER = "grader"
    ANALYZER = "analyzer"
    EXPORTER = "exporter"


class PluginState(StrEnum):
    BUILT_IN = "built_in"
    INSTALLED = "installed"
    ENABLED = "enabled"
    DISABLED = "disabled"
    ERROR = "error"
    UPGRADING = "upgrading"


class TaskState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PARTIAL = "partial"


class TaskKind(StrEnum):
    AI_GENERATION = "ai_generation"
    GRADING = "grading"
    CODE_EVALUATION = "code_evaluation"
    IMPORT = "import"
    EXPORT = "export"
    BACKUP = "backup"
    PLUGIN_INSTALL = "plugin_install"


class TaskPriority(StrEnum):
    NORMAL = "normal"
    HIGH = "high"


class AiStyle(StrEnum):
    STABLE = "stable"
    BALANCED = "balanced"
    DIVERGENT = "divergent"


class AiMode(StrEnum):
    GENERAL = "general"


class AiProvider(StrEnum):
    DEEPSEEK = "deepseek"
    OPENAI_COMPATIBLE = "openai_compatible"


class ApiAvailability(StrEnum):
    UNKNOWN = "unknown"
    NOT_CONFIGURED = "not_configured"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    RATE_LIMITED = "rate_limited"


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    READ_ONLY_MODE = "READ_ONLY_MODE"
    IMPORT_PARSE_FAILED = "IMPORT_PARSE_FAILED"
    IMPORT_VALIDATION_FAILED = "IMPORT_VALIDATION_FAILED"
    AI_NOT_CONFIGURED = "AI_NOT_CONFIGURED"
    AI_AUTH_FAILED = "AI_AUTH_FAILED"
    AI_NETWORK_UNAVAILABLE = "AI_NETWORK_UNAVAILABLE"
    AI_RATE_LIMITED = "AI_RATE_LIMITED"
    AI_TIMEOUT = "AI_TIMEOUT"
    AI_SCHEMA_INVALID = "AI_SCHEMA_INVALID"
    TASK_CANCELLED = "TASK_CANCELLED"
    PLUGIN_INVALID = "PLUGIN_INVALID"
    PLUGIN_DEPENDENCY_MISSING = "PLUGIN_DEPENDENCY_MISSING"
    PLUGIN_PERMISSION_DENIED = "PLUGIN_PERMISSION_DENIED"
    EVALUATION_TIMEOUT = "EVALUATION_TIMEOUT"


# 错误码 -> 是否可重试（契约第 2.3 节）
ERROR_RETRYABLE: dict[ErrorCode, bool] = {
    ErrorCode.VALIDATION_ERROR: False,
    ErrorCode.NOT_FOUND: False,
    ErrorCode.CONFLICT: False,
    ErrorCode.READ_ONLY_MODE: False,
    ErrorCode.IMPORT_PARSE_FAILED: False,
    ErrorCode.IMPORT_VALIDATION_FAILED: False,
    ErrorCode.AI_NOT_CONFIGURED: False,
    ErrorCode.AI_AUTH_FAILED: False,
    ErrorCode.AI_NETWORK_UNAVAILABLE: True,
    ErrorCode.AI_RATE_LIMITED: True,
    ErrorCode.AI_TIMEOUT: True,
    ErrorCode.AI_SCHEMA_INVALID: True,
    ErrorCode.TASK_CANCELLED: False,
    ErrorCode.PLUGIN_INVALID: False,
    ErrorCode.PLUGIN_DEPENDENCY_MISSING: False,
    ErrorCode.PLUGIN_PERMISSION_DENIED: False,
    ErrorCode.EVALUATION_TIMEOUT: False,
}
