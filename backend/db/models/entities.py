"""SQLAlchemy 2 持久化模型。

这些类只属于基础设施层，绝不跨越服务边界返回；服务会在事务提交后
转换成 ``shared.models`` DTO。可变结构存为 JSON 文本，写入前由服务
使用 Pydantic 模型校验。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    current_project_id: Mapped[str | None] = mapped_column(String(36))


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_workspace_deleted", "workspace_id", "deleted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    course_id: Mapped[str | None] = mapped_column(String(120))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Course(Base, TimestampMixin):
    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("course_id", "version", name="uq_courses_id_version"),)

    id: Mapped[str] = mapped_column(String(72), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="zh-CN", nullable=False)
    topics_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    chapters_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    builtin: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="builtin", nullable=False)
    package_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClassInfo(Base, TimestampMixin):
    __tablename__ = "classes"
    __table_args__ = (Index("ix_classes_project_deleted", "project_id", "deleted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Student(Base, TimestampMixin):
    __tablename__ = "students"
    __table_args__ = (UniqueConstraint("class_id", "student_id", name="uq_students_class_student"),)

    id: Mapped[str] = mapped_column(String(72), primary_key=True)
    class_id: Mapped[str] = mapped_column(String(36), ForeignKey("classes.id"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(120), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    external_ref: Mapped[str | None] = mapped_column(String(200))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Question(Base, TimestampMixin):
    __tablename__ = "questions"
    __table_args__ = (Index("ix_questions_project_course_deleted", "project_id", "course_id", "deleted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False)
    course_id: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    display_no: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    stem: Mapped[str] = mapped_column(Text, default="", nullable=False)
    options_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    answer_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    rubric_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Assignment(Base, TimestampMixin):
    __tablename__ = "assignments"
    __table_args__ = (Index("ix_assignments_project_deleted", "project_id", "deleted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    submission_policy: Mapped[str] = mapped_column(String(40), nullable=False)
    selected_question_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    context_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AssignmentSnapshot(Base, TimestampMixin):
    __tablename__ = "assignment_snapshots"
    __table_args__ = (UniqueConstraint("assignment_id", "question_id", name="uq_assignment_question_snapshot"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assignment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assignments.id"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), nullable=False)
    course_version: Mapped[str] = mapped_column(String(40), nullable=False)
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    display_no: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    stem: Mapped[str] = mapped_column(Text, default="", nullable=False)
    options_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    answer_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    rubric_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class Submission(Base, TimestampMixin):
    __tablename__ = "submissions"
    __table_args__ = (Index("ix_submissions_assignment_question", "assignment_id", "question_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assignment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assignments.id"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(120), nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), nullable=False)
    answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_file: Mapped[str | None] = mapped_column(String(300))
    attempt_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class Score(Base, TimestampMixin):
    __tablename__ = "scores"
    __table_args__ = (Index("ix_scores_assignment_submission", "assignment_id", "submission_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assignment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assignments.id"), nullable=False)
    submission_id: Mapped[str] = mapped_column(String(36), ForeignKey("submissions.id"), nullable=False)
    score: Mapped[float] = mapped_column(Numeric(10, 3), nullable=False)
    max_score: Mapped[float] = mapped_column(Numeric(10, 3), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), nullable=False)
    feedback: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    confidence: Mapped[float | None] = mapped_column(Numeric(6, 4))
    parent_score_id: Mapped[str | None] = mapped_column(String(36))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentDocument(Base, TimestampMixin):
    __tablename__ = "content_documents"
    __table_args__ = (Index("ix_content_project_type_deleted", "project_id", "content_type", "deleted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False)
    course_id: Mapped[str] = mapped_column(String(120), nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    body_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), default="local_teacher", nullable=False)
    source_task_id: Mapped[str | None] = mapped_column(String(36))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentVersion(Base, TimestampMixin):
    __tablename__ = "content_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    content_id: Mapped[str] = mapped_column(String(36), ForeignKey("content_documents.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    body_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class TaskRecord(Base, TimestampMixin):
    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_state_created", "state", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    plugin_id: Mapped[str | None] = mapped_column(String(120))
    context_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), default="items", nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="normal", nullable=False)
    error_json: Mapped[str | None] = mapped_column(Text)
    result_ref: Mapped[str | None] = mapped_column(String(500))
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True)


class PluginRecord(Base, TimestampMixin):
    __tablename__ = "plugin_records"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    install_path: Mapped[str | None] = mapped_column(Text)
    backup_path: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)


class ImportPreviewRecord(Base, TimestampMixin):
    __tablename__ = "import_previews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    source_path: Mapped[str | None] = mapped_column(Text)
    rows_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    issues_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecommendationRecord(Base, TimestampMixin):
    __tablename__ = "recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False)
    class_id: Mapped[str | None] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[str] = mapped_column(String(120), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="analytics_rule", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditRecord(Base, TimestampMixin):
    __tablename__ = "audit_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str | None] = mapped_column(String(36))
    actor: Mapped[str] = mapped_column(String(120), default="local_teacher", nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(36))
