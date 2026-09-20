"""项目、课程、内容、题库和作业服务。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from uuid import UUID, uuid4

from sqlalchemy import select

from shared.enums import AssignmentStatus, ErrorCode, QuestionType
from shared.events import EventBus
from shared.events.base import (
    ASSIGNMENT_CONFIRMED,
    CONTENT_PUBLISHED,
    CONTEXT_CHANGED,
    DRAFT_CHANGED,
    AssignmentConfirmedPayload,
    ContentPublishedPayload,
    ContextChangedPayload,
    DraftChangedPayload,
)
from shared.models import (
    Assignment,
    ClassInfo,
    Content,
    ContentQuery,
    ContentStatus,
    ContentSummary,
    ContextSnapshot,
    Course,
    CourseSummary,
    CreateAssignmentRequest,
    CreateProjectRequest,
    ImportPreview,
    Page,
    Project,
    ProjectSummary,
    Question,
    QuestionOption,
    QuestionQuery,
    QuestionSnapshot,
    SaveDraftRequest,
    SetContextRequest,
    Student,
)

from backend.catalog import BUILTIN_COURSES, demo_questions
from backend.db.models import (
    Assignment as AssignmentRow,
    AssignmentSnapshot,
    ClassInfo as ClassRow,
    ContentDocument,
    ContentVersion,
    Course as CourseRow,
    ImportPreviewRecord,
    Project as ProjectRow,
    Question as QuestionRow,
    Student as StudentRow,
    Workspace,
)
from backend.errors import BackendServiceError, conflict, make_error, not_found, validation
from backend.services.base import ServiceBase, context_from_json, context_json
from backend.utils import iso_time, json_dumps, json_loads, now_utc


def _uuid(value: str | UUID) -> UUID:
    return value if isinstance(value, UUID) else UUID(value)


def _project(row: ProjectRow) -> Project:
    return Project(
        id=_uuid(row.id),
        workspace_id=_uuid(row.workspace_id),
        name=row.name,
        description=row.description,
        is_demo=row.is_demo,
        course_id=row.course_id,
        created_at=iso_time(row.created_at),
    )


def _project_summary(row: ProjectRow) -> ProjectSummary:
    return ProjectSummary(
        id=_uuid(row.id),
        workspace_id=_uuid(row.workspace_id),
        name=row.name,
        description=row.description,
        is_demo=row.is_demo,
        course_id=row.course_id,
        created_at=iso_time(row.created_at),
    )


def _question(row: QuestionRow) -> Question:
    return Question(
        question_id=_uuid(row.id),
        project_id=_uuid(row.project_id),
        course_id=row.course_id,
        type=QuestionType(row.type),
        display_no=row.display_no,
        stem=row.stem,
        options=[QuestionOption.model_validate(v) for v in json_loads(row.options_json, [])],
        answer=json_loads(row.answer_json, {}),
        rubric=json_loads(row.rubric_json, {}),
        metadata=json_loads(row.metadata_json, {}),
        version=row.version,
    )


def _content(row: ContentDocument) -> Content:
    return Content(
        content_id=_uuid(row.id),
        content_type=row.content_type,
        project_id=_uuid(row.project_id),
        course_id=row.course_id,
        status=row.status,
        version=row.version,
        title=row.title,
        body=json_loads(row.body_json, {}),
        created_by=row.created_by,
        source_task_id=_uuid(row.source_task_id) if row.source_task_id else None,
        updated_at=iso_time(row.updated_at),
    )


def _assignment(row: AssignmentRow, snapshots: list[AssignmentSnapshot]) -> Assignment:
    context = context_from_json(row.context_json)
    selected_ids = json_loads(row.selected_question_ids_json, [])
    if selected_ids:
        snapshots_by_id = {item.question_id: item for item in snapshots}
        ordered_ids = list(dict.fromkeys(selected_ids))
        ordered_snapshots = [
            snapshots_by_id[question_id]
            for question_id in ordered_ids
            if question_id in snapshots_by_id
        ]
        selected_id_set = set(ordered_ids)
        ordered_snapshots.extend(
            item for item in snapshots if item.question_id not in selected_id_set
        )
        snapshots = ordered_snapshots
    return Assignment(
        assignment_id=_uuid(row.id),
        project_id=_uuid(row.project_id),
        title=row.title,
        status=AssignmentStatus(row.status),
        submission_policy=row.submission_policy,
        question_snapshots=[
            QuestionSnapshot(
                question_id=_uuid(item.question_id),
                course_version=item.course_version,
                type=QuestionType(item.type),
                display_no=item.display_no,
                stem=item.stem,
                options=[QuestionOption.model_validate(v) for v in json_loads(item.options_json, [])],
                answer=json_loads(item.answer_json, {}),
                rubric=json_loads(item.rubric_json, {}),
            )
            for item in snapshots
        ],
        context=context,
    )


class ProjectService(ServiceBase):
    def __init__(self, session_factory, bus: EventBus, config, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._bus = bus
        self._config = config
        self.workspace_id: UUID
        self._demo_callback: Callable[[UUID], None] | None = None
        self._reset_callback: Callable[[set[UUID]], None] | None = None
        self._ensure_workspace()

    def set_demo_callbacks(self, load: Callable[[UUID], None], reset: Callable[[set[UUID]], None]) -> None:
        self._demo_callback = load
        self._reset_callback = reset

    def _ensure_workspace(self) -> None:
        try:
            with self.session(write=not self.read_only) as session:
                workspace = session.execute(select(Workspace).order_by(Workspace.created_at)).scalars().first()
                if workspace is None:
                    if self.read_only:
                        # 损坏/旧库只读时不能创建默认数据。
                        self.workspace_id = uuid4()
                        return
                    workspace = Workspace(id=str(uuid4()), name="默认工作区")
                    session.add(workspace)
                    session.flush()
                self.workspace_id = _uuid(workspace.id)
                if not self.read_only:
                    project = session.execute(
                        select(ProjectRow).where(ProjectRow.workspace_id == workspace.id, ProjectRow.deleted_at.is_(None)).order_by(ProjectRow.created_at)
                    ).scalars().first()
                    if project is None:
                        project = ProjectRow(id=str(uuid4()), workspace_id=workspace.id, name="默认项目", description="")
                        session.add(project)
                        session.flush()
                    if workspace.current_project_id is None:
                        workspace.current_project_id = project.id
                        session.flush()
        except Exception:
            if not self.read_only:
                raise
            self.workspace_id = uuid4()

    def _current_context(self) -> ContextSnapshot:
        saved = self._config.load_context()
        if saved and saved.workspace_id == self.workspace_id:
            with self.session() as session:
                project_ok = saved.project_id is None or session.get(ProjectRow, str(saved.project_id)) is not None
                class_ok = saved.class_id is None or session.get(ClassRow, str(saved.class_id)) is not None
            if project_ok and class_ok:
                return saved
        try:
            with self.session() as session:
                project = session.execute(
                    select(ProjectRow).where(ProjectRow.workspace_id == str(self.workspace_id), ProjectRow.deleted_at.is_(None)).order_by(ProjectRow.created_at)
                ).scalars().first()
        except Exception:
            project = None
        return ContextSnapshot(workspace_id=self.workspace_id, project_id=_uuid(project.id) if project else None)

    def list_projects(self) -> Page[ProjectSummary]:
        with self.session() as session:
            rows = session.execute(
                select(ProjectRow).where(ProjectRow.workspace_id == str(self.workspace_id), ProjectRow.deleted_at.is_(None)).order_by(ProjectRow.created_at)
            ).scalars().all()
            items = [_project_summary(row) for row in rows]
            return Page(items=items, page=1, page_size=max(50, len(items)), total=len(items))

    def create_project(self, request: CreateProjectRequest) -> Project:
        if not request.name.strip():
            raise validation("项目名称不能为空。")
        with self.session(write=True) as session:
            row = ProjectRow(
                id=str(uuid4()),
                workspace_id=str(self.workspace_id),
                name=request.name.strip(),
                description=request.description,
                course_id=request.course_id,
            )
            session.add(row)
            session.flush()
            return _project(row)

    def get_context(self) -> ContextSnapshot:
        return self._current_context().model_copy(deep=True)

    def set_context(self, request: SetContextRequest) -> ContextSnapshot:
        current = self._current_context()
        fields = request.model_fields_set
        project_id = request.project_id if "project_id" in fields else current.project_id
        course_id = request.course_id if "course_id" in fields else current.course_id
        class_id = request.class_id if "class_id" in fields else current.class_id
        if "project_id" in fields and "class_id" not in fields:
            class_id = None
        course_version = current.course_version
        with self.session() as session:
            if project_id is not None:
                project = session.get(ProjectRow, str(project_id))
                if project is None or project.deleted_at is not None or project.workspace_id != str(self.workspace_id):
                    raise not_found("项目", project_id)
                if "project_id" in fields and "course_id" not in fields:
                    course_id = project.course_id or course_id
            if course_id is not None:
                course = session.execute(
                    select(CourseRow).where(CourseRow.course_id == course_id, CourseRow.deleted_at.is_(None)).order_by(CourseRow.builtin.desc(), CourseRow.version.desc())
                ).scalars().first()
                if course is None and course_id not in {c.course_id for c in BUILTIN_COURSES}:
                    raise not_found("课程", course_id)
                course_version = course.version if course else next(c.version for c in BUILTIN_COURSES if c.course_id == course_id)
            if class_id is not None:
                cls = session.get(ClassRow, str(class_id))
                if cls is None or cls.deleted_at is not None or (project_id and cls.project_id != str(project_id)):
                    raise not_found("班级", class_id)
        context = ContextSnapshot(
            workspace_id=self.workspace_id,
            project_id=project_id,
            course_id=course_id,
            course_version=course_version,
            class_id=class_id,
        )
        self._config.save_context(context)
        self._bus.publish(CONTEXT_CHANGED, ContextChangedPayload(context=context))
        return context.model_copy(deep=True)

    def list_classes(self, project_id: UUID | None = None) -> list[ClassInfo]:
        pid = project_id or self.get_context().project_id
        if pid is None:
            return []
        with self.session() as session:
            rows = session.execute(select(ClassRow).where(ClassRow.project_id == str(pid), ClassRow.deleted_at.is_(None)).order_by(ClassRow.created_at)).scalars().all()
            result = []
            for row in rows:
                count = session.execute(select(StudentRow).where(StudentRow.class_id == row.id, StudentRow.deleted_at.is_(None))).scalars().all()
                result.append(ClassInfo(id=_uuid(row.id), project_id=_uuid(row.project_id), name=row.name, student_count=len(count)))
            return result

    def create_class(self, name: str, project_id: UUID | None = None) -> ClassInfo:
        pid = project_id or self.get_context().project_id
        if pid is None or not name.strip():
            raise validation("创建班级需要当前项目和班级名称。")
        with self.session(write=True) as session:
            project = session.get(ProjectRow, str(pid))
            if project is None or project.deleted_at is not None:
                raise not_found("项目", pid)
            row = ClassRow(id=str(uuid4()), project_id=str(pid), name=name.strip())
            session.add(row)
            session.flush()
            return ClassInfo(id=_uuid(row.id), project_id=pid, name=row.name, student_count=0)

    def add_student(self, class_id: UUID, student_id: str, display_name: str, external_ref: str | None = None) -> Student:
        if not student_id.strip() or not display_name.strip():
            raise validation("学号和显示姓名不能为空。")
        with self.session(write=True) as session:
            cls = session.get(ClassRow, str(class_id))
            if cls is None or cls.deleted_at is not None:
                raise not_found("班级", class_id)
            existing = session.execute(select(StudentRow).where(StudentRow.class_id == str(class_id), StudentRow.student_id == student_id.strip(), StudentRow.deleted_at.is_(None))).scalars().first()
            if existing:
                raise conflict("同一班级中的学号不能重复。", {"student_id": student_id})
            row = StudentRow(id=f"{class_id}:{student_id.strip()}", class_id=str(class_id), student_id=student_id.strip(), display_name=display_name.strip(), external_ref=external_ref)
            session.add(row)
            return Student(student_id=row.student_id, display_name=row.display_name, class_id=class_id, external_ref=external_ref)

    def list_students(self, class_id: UUID | None = None) -> list[Student]:
        cid = class_id or self.get_context().class_id
        if cid is None:
            return []
        with self.session() as session:
            rows = session.execute(select(StudentRow).where(StudentRow.class_id == str(cid), StudentRow.deleted_at.is_(None)).order_by(StudentRow.student_id)).scalars().all()
            return [Student(student_id=row.student_id, display_name=row.display_name, class_id=_uuid(row.class_id), external_ref=row.external_ref) for row in rows]

    def load_demo_project(self) -> Project:
        ensure = self._ensure_writable()
        with self.session(write=True) as session:
            row = ProjectRow(
                id=str(uuid4()), workspace_id=str(self.workspace_id), name="函数基础教学演示",
                description="本地合成数据演示项目", is_demo=True, course_id="python-functions-101",
            )
            session.add(row)
            session.flush()
            cls = ClassRow(id=str(uuid4()), project_id=row.id, name="演示班级")
            session.add(cls)
            for number in ("S001", "S002", "S003"):
                session.add(StudentRow(id=f"{cls.id}:{number}", class_id=cls.id, student_id=number, display_name=f"学生 {number[-1]}"))
            project = _project(row)
            project_id = _uuid(row.id)
        if self._demo_callback:
            self._demo_callback(project_id)
        return project

    def reset_demo_project(self) -> None:
        self._ensure_writable()
        with self.session(write=True) as session:
            rows = session.execute(select(ProjectRow).where(ProjectRow.workspace_id == str(self.workspace_id), ProjectRow.is_demo.is_(True), ProjectRow.deleted_at.is_(None))).scalars().all()
            ids = {_uuid(row.id) for row in rows}
            stamp = now_utc()
            for row in rows:
                row.deleted_at = stamp
            for row in session.execute(select(ClassRow).where(ClassRow.project_id.in_([str(i) for i in ids]), ClassRow.deleted_at.is_(None))).scalars().all():
                row.deleted_at = stamp
            if ids and self.get_context().project_id in ids:
                self._config.save_context(ContextSnapshot(workspace_id=self.workspace_id, project_id=None))
        if ids and self._reset_callback:
            self._reset_callback(ids)

    def _ensure_writable(self) -> None:
        if self.read_only:
            raise BackendServiceError(make_error(ErrorCode.READ_ONLY_MODE, "当前处于只读恢复模式，无法加载演示项目。"))


class CourseService(ServiceBase):
    def __init__(self, session_factory, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        if not read_only:
            self._seed_builtins()

    def _seed_builtins(self) -> None:
        with self.session(write=True) as session:
            for course in BUILTIN_COURSES:
                key = f"{course.course_id}:{course.version}"
                if session.get(CourseRow, key) is None:
                    session.add(CourseRow(
                        id=key,
                        course_id=course.course_id,
                        version=course.version,
                        title=course.title,
                        description=course.description,
                        language=course.language,
                        topics_json=json_dumps(course.topics),
                        chapters_json=json_dumps([]),
                        builtin=True,
                        source="builtin",
                    ))

    def list_courses(self, include_builtin: bool = True) -> list[CourseSummary]:
        with self.session() as session:
            query = select(CourseRow).where(CourseRow.deleted_at.is_(None)).order_by(CourseRow.title, CourseRow.version)
            if not include_builtin:
                query = query.where(CourseRow.builtin.is_(False))
            rows = session.execute(query).scalars().all()
            return [CourseSummary(course_id=r.course_id, version=r.version, title=r.title, description=r.description, language=r.language, topics=json_loads(r.topics_json, []), builtin=r.builtin) for r in rows]

    def get_course(self, course_id: str, version: str | None = None) -> Course | None:
        with self.session() as session:
            query = select(CourseRow).where(CourseRow.course_id == course_id, CourseRow.deleted_at.is_(None))
            if version:
                query = query.where(CourseRow.version == version)
            row = session.execute(query.order_by(CourseRow.version.desc())).scalars().first()
            if row is None:
                return None
            return Course(course_id=row.course_id, version=row.version, title=row.title, description=row.description, language=row.language, topics=json_loads(row.topics_json, []), builtin=row.builtin, chapters=json_loads(row.chapters_json, []))

    def import_course(self, source: Path) -> ImportPreview:
        from backend.imports.course_package import preview_course_package

        if self.read_only:
            raise BackendServiceError(make_error(ErrorCode.READ_ONLY_MODE, "当前处于只读恢复模式，不能导入课程。"))
        preview = preview_course_package(source)
        with self.session(write=True) as session:
            session.add(ImportPreviewRecord(
                id=str(preview.preview_id),
                kind=preview.kind,
                source_path=str(source),
                rows_json=json_dumps([row.model_dump(mode="json") for row in preview.rows]),
                issues_json=json_dumps([issue.model_dump(mode="json") for issue in preview.issues]),
                token_hash=str(preview.preview_id),
            ))
        return preview

    def confirm_course_import(self, preview_id: UUID) -> Course:
        from backend.imports.course_package import load_course_package

        with self.session(write=True) as session:
            record = session.get(ImportPreviewRecord, str(preview_id))
            if record is None or record.confirmed:
                raise not_found("课程导入预览", preview_id)
            preview = ImportPreview.model_validate({
                "preview_id": preview_id,
                "kind": record.kind,
                "rows": json_loads(record.rows_json, []),
                "issues": json_loads(record.issues_json, []),
            })
            if not preview.can_confirm:
                raise BackendServiceError(make_error(ErrorCode.IMPORT_VALIDATION_FAILED, "课程包存在错误，修正后才能确认导入。", {"error_count": preview.error_count}))
            payload = load_course_package(Path(record.source_path or ""))
            course = Course.model_validate(payload)
            key = f"{course.course_id}:{course.version}"
            if session.get(CourseRow, key) is not None:
                raise BackendServiceError(make_error(ErrorCode.CONFLICT, "该课程版本已经存在。", {"course_id": course.course_id, "version": course.version}))
            session.add(CourseRow(id=key, course_id=course.course_id, version=course.version, title=course.title, description=course.description, language=course.language, topics_json=json_dumps(course.topics), chapters_json=json_dumps(course.chapters), builtin=False, source="imported", package_json=json_dumps(payload)))
            record.confirmed = True
            return course.model_copy(update={"builtin": False})


class ContentService(ServiceBase):
    def __init__(self, session_factory, project_service: ProjectService, bus: EventBus, task_service=None, *, read_only: bool = False, word_exporter=None) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._projects = project_service
        self._bus = bus
        self._tasks = task_service
        self._word_exporter = word_exporter

    def list_content(self, query: ContentQuery) -> Page[ContentSummary]:
        context = self._projects.get_context()
        if context.project_id is None:
            return Page(page=query.page, page_size=query.page_size)
        page_size = min(max(query.page_size, 1), 200)
        with self.session() as session:
            stmt = select(ContentDocument).where(ContentDocument.project_id == str(context.project_id), ContentDocument.deleted_at.is_(None))
            if query.content_type:
                stmt = stmt.where(ContentDocument.content_type == query.content_type.value)
            if query.status:
                stmt = stmt.where(ContentDocument.status == query.status.value)
            rows = session.execute(stmt.order_by(ContentDocument.updated_at.desc())).scalars().all()
            total = len(rows)
            rows = rows[(query.page - 1) * page_size: query.page * page_size]
            return Page(items=[ContentSummary(content_id=_uuid(r.id), content_type=r.content_type, status=r.status, version=r.version, title=r.title, updated_at=iso_time(r.updated_at)) for r in rows], page=query.page, page_size=page_size, total=total)

    def get_content(self, content_id: UUID) -> Content | None:
        with self.session() as session:
            row = session.get(ContentDocument, str(content_id))
            if row is None or row.deleted_at is not None:
                return None
            return _content(row)

    def list_versions(self, content_id: UUID) -> list[Content]:
        with self.session() as session:
            current = session.get(ContentDocument, str(content_id))
            if current is None:
                raise not_found("内容", content_id)
            rows = session.execute(select(ContentVersion).where(ContentVersion.content_id == str(content_id)).order_by(ContentVersion.version)).scalars().all()
            return [Content(content_id=content_id, content_type=current.content_type, project_id=_uuid(current.project_id), course_id=current.course_id, status=row.status, version=row.version, title=row.title, body=json_loads(row.body_json, {}), created_by=current.created_by, updated_at=iso_time(row.updated_at)) for row in rows]

    def save_draft(self, request: SaveDraftRequest) -> Content:
        context = self._projects.get_context()
        if context.project_id is None:
            raise validation("请先选择项目。")
        course_id = context.course_id or "python-functions-101"
        with self.session(write=True) as session:
            row = session.get(ContentDocument, str(request.content_id)) if request.content_id else None
            if row is not None and (row.deleted_at is not None or row.project_id != str(context.project_id)):
                raise not_found("内容", request.content_id)
            if row is None:
                row = ContentDocument(id=str(uuid4()), project_id=str(context.project_id), course_id=course_id, content_type=request.content_type.value, status=ContentStatus.DRAFT.value, version=1, title=request.title, body_json=json_dumps(request.body))
                session.add(row)
            else:
                row.title = request.title
                row.body_json = json_dumps(request.body)
                row.status = ContentStatus.DRAFT.value
            session.flush()
            # 每次保存都留一个可恢复草稿版本；相同版本允许多次自动保存。
            existing = session.execute(select(ContentVersion).where(ContentVersion.content_id == row.id, ContentVersion.version == row.version, ContentVersion.status == ContentStatus.DRAFT.value)).scalars().first()
            if existing is None:
                session.add(ContentVersion(id=str(uuid4()), content_id=row.id, version=row.version, status=ContentStatus.DRAFT.value, title=row.title, body_json=row.body_json))
            result = _content(row)
        self._bus.publish(DRAFT_CHANGED, DraftChangedPayload(content_id=result.content_id, version=result.version))
        return result

    def publish_version(self, content_id: UUID) -> Content:
        with self.session(write=True) as session:
            row = session.get(ContentDocument, str(content_id))
            if row is None or row.deleted_at is not None:
                raise not_found("内容", content_id)
            row.version += 1
            row.status = ContentStatus.PUBLISHED.value
            session.add(ContentVersion(id=str(uuid4()), content_id=row.id, version=row.version, status=row.status, title=row.title, body_json=row.body_json))
            session.flush()
            result = _content(row)
        self._bus.publish(CONTENT_PUBLISHED, ContentPublishedPayload(content_id=content_id, version=result.version))
        return result

    def restore_version(self, content_id: UUID, version: int) -> Content:
        with self.session(write=True) as session:
            row = session.get(ContentDocument, str(content_id))
            source = session.execute(select(ContentVersion).where(ContentVersion.content_id == str(content_id), ContentVersion.version == version).order_by(ContentVersion.created_at.desc())).scalars().first()
            if row is None or source is None:
                raise not_found("内容版本", f"{content_id}/v{version}")
            row.title, row.body_json, row.status = source.title, source.body_json, ContentStatus.DRAFT.value
            session.flush()
            return _content(row)

    def export_word(self, request) -> object:
        if self._word_exporter is None or self._tasks is None:
            raise validation("Word 导出服务尚未初始化。")
        context = self._projects.get_context()
        return self._word_exporter.submit(request, context)


class QuestionService(ServiceBase):
    def __init__(self, session_factory, project_service: ProjectService, bus: EventBus, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._projects = project_service
        self._bus = bus

    def list_questions(self, query: QuestionQuery) -> Page[Question]:
        context = self._projects.get_context()
        if context.project_id is None:
            return Page(page=query.page, page_size=query.page_size)
        course_id = query.course_id or context.course_id
        with self.session() as session:
            stmt = select(QuestionRow).where(QuestionRow.project_id == str(context.project_id), QuestionRow.deleted_at.is_(None))
            if course_id:
                stmt = stmt.where(QuestionRow.course_id == course_id)
            if query.type:
                stmt = stmt.where(QuestionRow.type == query.type.value)
            rows = session.execute(stmt.order_by(QuestionRow.display_no, QuestionRow.created_at)).scalars().all()
            total = len(rows)
            size = min(max(query.page_size, 1), 200)
            rows = rows[(query.page - 1) * size: query.page * size]
            return Page(items=[_question(r) for r in rows], page=query.page, page_size=size, total=total)

    def save_question(self, question: Question) -> Question:
        context = self._projects.get_context()
        if context.project_id is None or question.project_id != context.project_id:
            raise validation("题目必须属于当前项目。")
        with self.session(write=True) as session:
            row = session.get(QuestionRow, str(question.question_id))
            if row is None:
                row = QuestionRow(id=str(question.question_id), project_id=str(question.project_id), course_id=question.course_id, type=question.type.value, display_no=question.display_no, stem=question.stem, options_json=json_dumps([o.model_dump(mode="json") for o in question.options]), answer_json=json_dumps(question.answer), rubric_json=json_dumps(question.rubric), metadata_json=json_dumps(question.metadata), version=question.version)
                session.add(row)
            else:
                if row.deleted_at is not None:
                    raise not_found("题目", question.question_id)
                row.version += 1
                row.type, row.display_no, row.stem = question.type.value, question.display_no, question.stem
                row.options_json, row.answer_json = json_dumps([o.model_dump(mode="json") for o in question.options]), json_dumps(question.answer)
                row.rubric_json, row.metadata_json = json_dumps(question.rubric), json_dumps(question.metadata)
            session.flush()
            return _question(row)

    def create_assignment(self, request: CreateAssignmentRequest) -> Assignment:
        context = self._projects.get_context()
        if context.project_id is None:
            raise validation("请先选择项目。")
        with self.session(write=True) as session:
            row = AssignmentRow(
                id=str(uuid4()),
                project_id=str(context.project_id),
                title=request.title.strip() or "未命名作业",
                status=AssignmentStatus.DRAFT.value,
                submission_policy=request.submission_policy.value,
                selected_question_ids_json=json_dumps([str(item) for item in request.question_ids]),
                context_json=context_json(context),
            )
            session.add(row)
            session.flush()
            return _assignment(row, [])

    def confirm_assignment(self, assignment_id: UUID) -> Assignment:
        context = self._projects.get_context()
        with self.session(write=True) as session:
            row = session.get(AssignmentRow, str(assignment_id))
            if row is None or row.deleted_at is not None:
                raise not_found("作业", assignment_id)
            if context.project_id is None or row.project_id != str(context.project_id):
                raise not_found("当前项目中的作业", assignment_id)
            if row.status not in (AssignmentStatus.DRAFT.value, AssignmentStatus.CONFIRMED.value):
                raise BackendServiceError(make_error(ErrorCode.CONFLICT, "当前作业状态不能确认。", {"state": row.status}))
            existing = session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == row.id).order_by(AssignmentSnapshot.created_at)).scalars().all()
            if not existing:
                selected_ids = json_loads(row.selected_question_ids_json, [])
                question_stmt = select(QuestionRow).where(
                    QuestionRow.project_id == row.project_id,
                    QuestionRow.deleted_at.is_(None),
                )
                if selected_ids:
                    if len(selected_ids) != len(set(selected_ids)):
                        raise validation("作业不能重复选择同一道题目。")
                    selected_rows = session.execute(
                        question_stmt.where(QuestionRow.id.in_(selected_ids))
                    ).scalars().all()
                    rows_by_id = {question.id: question for question in selected_rows}
                    if len(rows_by_id) != len(set(selected_ids)):
                        raise validation(
                            "作业包含不存在或已删除的题目。",
                            {"requested": len(set(selected_ids)), "found": len(rows_by_id)},
                        )
                    # The assignment stores an explicit selection order. Do not
                    # replace it with database/display ordering when freezing the
                    # immutable snapshots.
                    question_rows = [rows_by_id[question_id] for question_id in selected_ids]
                else:
                    question_rows = session.execute(
                        question_stmt.order_by(QuestionRow.display_no, QuestionRow.created_at)
                    ).scalars().all()
                if not question_rows:
                    raise validation("作业至少需要一道有效题目。")
                assignment_context = context_from_json(row.context_json)
                course_version = assignment_context.course_version if assignment_context and assignment_context.course_version else "1.0.0"
                for qrow in question_rows:
                    session.add(AssignmentSnapshot(id=str(uuid4()), assignment_id=row.id, question_id=qrow.id, course_version=course_version, type=qrow.type, display_no=qrow.display_no, stem=qrow.stem, options_json=qrow.options_json, answer_json=qrow.answer_json, rubric_json=qrow.rubric_json, metadata_json=qrow.metadata_json))
                session.flush()
            row.status = AssignmentStatus.CONFIRMED.value
            row.confirmed_at = now_utc()
            snapshots = session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == row.id).order_by(AssignmentSnapshot.created_at)).scalars().all()
            result = _assignment(row, snapshots)
        self._bus.publish(ASSIGNMENT_CONFIRMED, AssignmentConfirmedPayload(assignment_id=assignment_id))
        return result

    def get_assignment(self, assignment_id: UUID) -> Assignment | None:
        with self.session() as session:
            row = session.get(AssignmentRow, str(assignment_id))
            if row is None or row.deleted_at is not None:
                return None
            snaps = session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == row.id).order_by(AssignmentSnapshot.created_at)).scalars().all()
            return _assignment(row, snaps)

    def list_assignments(self, project_id: UUID | None = None) -> list[Assignment]:
        pid = project_id or self._projects.get_context().project_id
        if pid is None:
            return []
        with self.session() as session:
            rows = session.execute(select(AssignmentRow).where(AssignmentRow.project_id == str(pid), AssignmentRow.deleted_at.is_(None)).order_by(AssignmentRow.created_at)).scalars().all()
            return [_assignment(row, session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == row.id).order_by(AssignmentSnapshot.created_at)).scalars().all()) for row in rows]

    def seed_demo(self, project_id: UUID) -> None:
        """为显式演示项目写入题库、三次作业和合成成绩前的提交数据。"""
        with self.session(write=True) as session:
            existing = session.execute(select(QuestionRow).where(QuestionRow.project_id == str(project_id), QuestionRow.deleted_at.is_(None))).scalars().first()
            if existing is None:
                for item in demo_questions(project_id):
                    session.add(QuestionRow(id=str(item.question_id), project_id=str(project_id), course_id=item.course_id, type=item.type.value, display_no=item.display_no, stem=item.stem, options_json=json_dumps([o.model_dump(mode="json") for o in item.options]), answer_json=json_dumps(item.answer), rubric_json=json_dumps(item.rubric), metadata_json=json_dumps(item.metadata), version=1))
