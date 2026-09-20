"""前端开发阶段的内存服务存根。

仅用于让前端在无后端实现时可启动、可测试；后端服务层交付后
应整体替换为实现 shared.services 协议的真实服务。所有返回数据
均为 shared 契约模型，不访问数据库、不联网、不调用真实模型。
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from shared.enums import (
    AiMode,
    ApiAvailability,
    AssignmentStatus,
    PluginState,
    QuestionType,
    TaskKind,
    TaskState,
)
from shared.events import EventBus
from shared.events.base import (
    API_STATUS_CHANGED,
    CONTEXT_CHANGED,
    ApiStatusChangedPayload,
    ContextChangedPayload,
    PluginStateChangedPayload,
    PLUGIN_STATE_CHANGED,
    TaskUpdatedPayload,
    TASK_UPDATED,
)
from shared.models import (
    AiModeInfo,
    ApiStatus,
    Assignment,
    ClassInfo,
    ConfirmScoresRequest,
    Content,
    ContentQuery,
    ContentStatus,
    ContentSummary,
    ContextSnapshot,
    Course,
    CourseSummary,
    CreateAssignmentRequest,
    CreateProjectRequest,
    ExcelExportRequest,
    ImportPreview,
    ImportResult,
    LlmTaskRequest,
    ModelConfig,
    Page,
    PluginManifest,
    PluginRecord,
    Project,
    ProjectSummary,
    Question,
    QuestionQuery,
    QuestionSnapshot,
    Recommendation,
    RecommendationQuery,
    SaveDraftRequest,
    Score,
    ScoreQuery,
    SetContextRequest,
    TaskHandle,
    TaskSummary,
    TestConnectionRequest,
    TrendQuery,
    TrendResult,
    WordExportRequest,
)

BUILTIN_COURSES: list[CourseSummary] = [
    CourseSummary(
        course_id="python-functions-101",
        version="1.0.0",
        title="Python 程序设计：函数第一课",
        description="面向大学一年级零基础学生：函数定义、调用、参数、返回值。",
        topics=["函数定义", "函数调用", "参数", "返回值"],
    ),
    CourseSummary(
        course_id="chinese-language-101",
        version="1.0.0",
        title="大学语文",
        description="高校通识大学语文课程。",
        topics=["现代文阅读", "写作基础"],
    ),
    CourseSummary(
        course_id="c-programming-101",
        version="1.0.0",
        title="C 程序设计",
        description="C 语言基础课程，可通过 C 语言教学扩展插件增强。",
        topics=["数据类型", "控制结构", "函数"],
    ),
]

#: 六个内置默认插件清单（页面注册见 frontend/pages/builtin_pages.py）
BUILTIN_PLUGIN_MANIFESTS: list[PluginManifest] = [
    PluginManifest(
        id="builtin.lesson-plan",
        name="备课教案",
        version="1.0.0",
        builtin=True,
        extension_points=["page", "generator"],
        permissions=["course.read", "content.read", "content.write", "llm.generate", "export.write", "task.create"],
        description="生成和编辑结构化教案草稿，支持版本化和 Word 导出。",
    ),
    PluginManifest(
        id="builtin.outline",
        name="课件提纲",
        version="1.0.0",
        builtin=True,
        extension_points=["page"],
        permissions=["course.read", "content.read", "content.write"],
        description="树形课件提纲编辑与预览；不生成或导出 PPT。",
    ),
    PluginManifest(
        id="builtin.knowledge-map",
        name="知识点梳理",
        version="1.0.0",
        builtin=True,
        extension_points=["page", "analyzer"],
        permissions=["course.read", "content.read", "content.write", "export.write"],
        description="知识点结构、定义、示例、关系与易错点梳理。",
    ),
    PluginManifest(
        id="builtin.exam-builder",
        name="组卷出题",
        version="1.0.0",
        builtin=True,
        extension_points=["page", "generator"],
        permissions=["course.read", "content.read", "content.write", "llm.generate", "task.create"],
        description="混合题型组卷，确认后保存不可变题目快照。",
    ),
    PluginManifest(
        id="builtin.grading",
        name="作业批改",
        version="1.0.0",
        builtin=True,
        extension_points=["page", "grader"],
        permissions=["grading.read", "grading.write", "llm.generate", "task.create"],
        description="导入作答、机器初评和教师终评；终评确认后才计入成绩。",
    ),
    PluginManifest(
        id="builtin.analytics",
        name="学情分析",
        version="1.0.0",
        builtin=True,
        extension_points=["page", "analyzer"],
        permissions=["analytics.read", "project.read"],
        description="成绩趋势、薄弱知识点、预警和个性化建议。",
    ),
]


def demo_question_fixtures(project_id: UUID, course_id: str) -> list[Question]:
    """Python 函数第一课的 8 道演示题（2 单选、2 填空、2 简答、2 编程）。"""
    def q(t: QuestionType, no: str, stem: str, **kw) -> Question:
        return Question(
            question_id=uuid4(), project_id=project_id, course_id=course_id,
            type=t, display_no=no, stem=stem,
            rubric={"max_score": 10, "points": []},
            metadata={"knowledge_ids": kw.pop("knowledge_ids", [])},
            **kw,
        )

    return [
        q(QuestionType.SINGLE_CHOICE, "1", "下列哪个关键字用于定义函数？",
          options=[{"key": k, "text": v} for k, v in
                   [("A", "func"), ("B", "def"), ("C", "function"), ("D", "define")]],
          answer={"keys": ["B"]}, knowledge_ids=["function-define"]),
        q(QuestionType.SINGLE_CHOICE, "2", "函数使用哪个语句返回结果？",
          options=[{"key": k, "text": v} for k, v in
                   [("A", "return"), ("B", "yield"), ("C", "print"), ("D", "break")]],
          answer={"keys": ["A"]}, knowledge_ids=["function-return"]),
        q(QuestionType.FILL_BLANK, "3", "函数定义以 def 开头，后跟函数名和______。",
          answer={"text": "参数列表（圆括号）"}, knowledge_ids=["function-params"]),
        q(QuestionType.FILL_BLANK, "4", "调用函数 add(1, 2) 时，1 和 2 被称为______。",
          answer={"text": "实际参数（实参）"}, knowledge_ids=["function-params"]),
        q(QuestionType.SHORT_ANSWER, "5", "简述形式参数和实际参数的区别。",
          answer={"reference": "形参在定义时声明，实参在调用时传入。"},
          knowledge_ids=["function-params"]),
        q(QuestionType.SHORT_ANSWER, "6", "说明 return 语句的两个作用。",
          answer={"reference": "返回结果并结束函数执行。"},
          knowledge_ids=["function-return"]),
        q(QuestionType.PYTHON_CODE, "7",
          "编写函数 add(a, b)，返回两个数的和。",
          answer={"tests": [{"args": [1, 2], "expect": 3}, {"args": [-1, 1], "expect": 0}]},
          knowledge_ids=["function-define", "function-return"]),
        q(QuestionType.PYTHON_CODE, "8",
          "编写函数 is_even(n)，判断整数是否为偶数，返回布尔值。",
          answer={"tests": [{"args": [4], "expect": True}, {"args": [3], "expect": False}]},
          knowledge_ids=["function-return"]),
    ]


class StubTaskService:
    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._tasks: dict[UUID, TaskSummary] = {}

    def create(self, kind: TaskKind, title: str, plugin_id: str | None = None,
               context: ContextSnapshot | None = None) -> TaskHandle:
        task = TaskSummary(task_id=uuid4(), kind=kind, title=title,
                           plugin_id=plugin_id, context=context)
        self._tasks[task.task_id] = task
        self._emit(task)
        return TaskHandle(task_id=task.task_id, kind=kind)

    def finish(self, task_id: UUID, state: TaskState = TaskState.SUCCEEDED,
               completed: int = 1, total: int = 1) -> None:
        task = self._tasks[task_id]
        task.state = state
        task.progress.completed = completed
        task.progress.total = total
        self._emit(task)

    def list_tasks(self, active_only: bool = False) -> list[TaskSummary]:
        tasks = list(self._tasks.values())
        if active_only:
            active = {TaskState.QUEUED, TaskState.RUNNING, TaskState.PAUSED,
                      TaskState.CANCELLING}
            tasks = [t for t in tasks if t.state in active]
        return tasks

    def cancel(self, task_id: UUID) -> None:
        task = self._tasks[task_id]
        if task.state in (TaskState.QUEUED, TaskState.RUNNING, TaskState.PAUSED):
            task.state = (TaskState.CANCELLED if task.progress.completed == 0
                          else TaskState.PARTIAL)
            self._emit(task)

    def resume(self, task_id: UUID) -> TaskHandle:
        task = self._tasks[task_id]
        task.state = TaskState.QUEUED
        self._emit(task)
        return TaskHandle(task_id=task_id, kind=task.kind)

    def retry(self, task_id: UUID) -> TaskHandle:
        task = self._tasks[task_id]
        task.state = TaskState.QUEUED
        task.retry_count += 1
        self._emit(task)
        return TaskHandle(task_id=task_id, kind=task.kind)

    def _emit(self, task: TaskSummary) -> None:
        self._bus.publish(TASK_UPDATED, TaskUpdatedPayload(
            task_id=task.task_id, state=task.state, progress=task.progress))


class StubProjectService:
    def __init__(self, bus: EventBus, task_service: StubTaskService) -> None:
        self._bus = bus
        self._tasks = task_service
        self.workspace_id = uuid4()
        self._projects: dict[UUID, Project] = {}
        self._classes: dict[UUID, ClassInfo] = {}
        self._context = ContextSnapshot(workspace_id=self.workspace_id)
        default = self.create_project(CreateProjectRequest(name="默认项目"))
        self._context.project_id = default.id

    def list_projects(self) -> Page[ProjectSummary]:
        return Page(items=[ProjectSummary(**p.model_dump()) for p in self._projects.values()],
                    total=len(self._projects))

    def create_project(self, request: CreateProjectRequest) -> Project:
        project = Project(id=uuid4(), workspace_id=self.workspace_id,
                          name=request.name, course_id=request.course_id,
                          description=request.description)
        self._projects[project.id] = project
        return project

    def list_classes(self, project_id: UUID | None = None) -> list[ClassInfo]:
        pid = project_id or self._context.project_id
        return [c for c in self._classes.values() if c.project_id == pid]

    def get_context(self) -> ContextSnapshot:
        return self._context.model_copy()

    def set_context(self, request: SetContextRequest) -> ContextSnapshot:
        if request.project_id is not None:
            self._context.project_id = request.project_id
        if request.course_id is not None:
            self._context.course_id = request.course_id
            self._context.course_version = next(
                (c.version for c in BUILTIN_COURSES if c.course_id == request.course_id), None)
        if request.class_id is not None:
            self._context.class_id = request.class_id
        self._bus.publish(CONTEXT_CHANGED, ContextChangedPayload(context=self._context))
        return self._context.model_copy()

    def load_demo_project(self) -> Project:
        """创建独立的演示项目（3 名合成学生、3 次作业、8 道示例题）。"""
        demo = Project(id=uuid4(), workspace_id=self.workspace_id,
                       name="函数基础教学演示", course_id="python-functions-101",
                       is_demo=True)
        self._projects[demo.id] = demo
        cls = ClassInfo(id=uuid4(), project_id=demo.id, name="演示班级", student_count=3)
        self._classes[cls.id] = cls
        return demo

    def reset_demo_project(self) -> None:
        demo_ids = [p.id for p in self._projects.values() if p.is_demo]
        for pid in demo_ids:
            del self._projects[pid]
        self._classes = {k: c for k, c in self._classes.items()
                         if c.project_id not in demo_ids}


class StubCourseService:
    def list_courses(self, include_builtin: bool = True) -> list[CourseSummary]:
        return list(BUILTIN_COURSES)

    def import_course(self, source: Path) -> ImportPreview:  # pragma: no cover - 后端职责
        return ImportPreview(preview_id=uuid4(), kind="course")

    def confirm_course_import(self, preview_id: UUID) -> Course:  # pragma: no cover
        raise NotImplementedError("课程导入由后端服务实现")


class StubContentService:
    def __init__(self, project_service: StubProjectService,
                 task_service: StubTaskService) -> None:
        self._projects = project_service
        self._tasks = task_service
        self._contents: dict[UUID, Content] = {}

    def list_content(self, query: ContentQuery) -> Page[ContentSummary]:
        items = [
            ContentSummary(
                content_id=c.content_id, content_type=c.content_type,
                status=c.status, version=c.version, title=c.title,
                updated_at=c.updated_at)
            for c in self._contents.values()
            if query.content_type is None or c.content_type == query.content_type
        ]
        return Page(items=items, total=len(items), page=query.page,
                    page_size=query.page_size)

    def get_content(self, content_id: UUID) -> Content | None:
        return self._contents.get(content_id)

    def save_draft(self, request: SaveDraftRequest) -> Content:
        ctx = self._projects.get_context()
        if request.content_id and request.content_id in self._contents:
            content = self._contents[request.content_id]
            content.title = request.title
            content.body = request.body
            content.status = ContentStatus.DRAFT
        else:
            content = Content(
                content_id=uuid4(), content_type=request.content_type,
                project_id=ctx.project_id or uuid4(),
                course_id=ctx.course_id or "python-functions-101",
                title=request.title, body=request.body)
            self._contents[content.content_id] = content
        return content

    def publish_version(self, content_id: UUID) -> Content:
        content = self._contents[content_id]
        content.status = ContentStatus.PUBLISHED
        content.version += 1
        return content

    def export_word(self, request: WordExportRequest) -> TaskHandle:
        handle = self._tasks.create(TaskKind.EXPORT, "导出 Word 文档",
                                    context=self._projects.get_context())
        self._tasks.finish(handle.task_id)
        return handle


class StubQuestionService:
    def __init__(self, project_service: StubProjectService) -> None:
        self._projects = project_service
        self._assignments: dict[UUID, Assignment] = {}

    def list_questions(self, query: QuestionQuery) -> Page[Question]:
        ctx = self._projects.get_context()
        course_id = query.course_id or ctx.course_id or "python-functions-101"
        items = demo_question_fixtures(ctx.project_id or uuid4(), course_id)
        if query.type is not None:
            items = [q for q in items if q.type == query.type]
        return Page(items=items, total=len(items), page=query.page,
                    page_size=query.page_size)

    def create_assignment(self, request: CreateAssignmentRequest) -> Assignment:
        ctx = self._projects.get_context()
        assignment = Assignment(
            assignment_id=uuid4(), project_id=ctx.project_id or uuid4(),
            title=request.title, submission_policy=request.submission_policy,
            context=ctx)
        self._assignments[assignment.assignment_id] = assignment
        return assignment

    def confirm_assignment(self, assignment_id: UUID) -> Assignment:
        assignment = self._assignments[assignment_id]
        if not assignment.question_snapshots:
            ctx = self._projects.get_context()
            course_id = ctx.course_id or "python-functions-101"
            course_version = ctx.course_version or "1.0.0"
            questions = demo_question_fixtures(assignment.project_id, course_id)
            assignment.question_snapshots = [
                QuestionSnapshot(
                    question_id=q.question_id, course_version=course_version,
                    type=q.type, display_no=q.display_no, stem=q.stem,
                    options=q.options, answer=q.answer, rubric=q.rubric)
                for q in questions
            ]
        assignment.status = AssignmentStatus.CONFIRMED
        return assignment

    def list_assignments(self) -> list[Assignment]:
        return list(self._assignments.values())


class StubGradingService:
    def __init__(self, project_service: StubProjectService,
                 task_service: StubTaskService) -> None:
        self._projects = project_service
        self._tasks = task_service
        self._previews: dict[UUID, ImportPreview] = {}
        self._scores: list[Score] = []

    def preview_import(self, source: Path, kind: str) -> ImportPreview:
        preview = ImportPreview(preview_id=uuid4(), kind=kind)
        self._previews[preview.preview_id] = preview
        return preview

    def confirm_import(self, preview_id: UUID) -> ImportResult:
        preview = self._previews[preview_id]
        return ImportResult(preview_id=preview_id,
                            imported_count=len(preview.rows))

    def grade_objective(self, assignment_id: UUID) -> TaskHandle:
        handle = self._tasks.create(TaskKind.GRADING, "客观题评分",
                                    plugin_id="builtin.grading",
                                    context=self._projects.get_context())
        self._tasks.finish(handle.task_id)
        return handle

    def grade_python(self, assignment_id: UUID) -> TaskHandle:
        handle = self._tasks.create(TaskKind.CODE_EVALUATION, "Python 代码评测",
                                    plugin_id="builtin.grading",
                                    context=self._projects.get_context())
        self._tasks.finish(handle.task_id)
        return handle

    def draft_short_answer_review(self, assignment_id: UUID) -> TaskHandle:
        handle = self._tasks.create(TaskKind.GRADING, "简答题 AI 初评",
                                    plugin_id="builtin.grading",
                                    context=self._projects.get_context())
        self._tasks.finish(handle.task_id)
        return handle

    def list_scores(self, query: ScoreQuery) -> list[Score]:
        return list(self._scores)

    def confirm_teacher_scores(self, request: ConfirmScoresRequest) -> int:
        return len(request.scores)


class StubAnalyticsService:
    def get_trend(self, query: TrendQuery) -> TrendResult:
        return TrendResult()

    def get_recommendations(self, query: RecommendationQuery) -> list[Recommendation]:
        return []


class StubLLMService:
    """不联网、不消耗额度；test_connection 仅返回一个排队任务句柄。"""

    def __init__(self, bus: EventBus, task_service: StubTaskService) -> None:
        self._bus = bus
        self._tasks = task_service
        self.config = ModelConfig()
        self._status = ApiStatus(status=ApiAvailability.NOT_CONFIGURED,
                                 reason_code="AI_NOT_CONFIGURED",
                                 message="尚未配置模型，AI 功能不可用。")

    def get_status(self) -> ApiStatus:
        return self._status.model_copy()

    def list_modes(self) -> list[AiModeInfo]:
        return [
            AiModeInfo(
                mode=AiMode.GENERAL,
                title="通用模式",
                description="使用默认内置 AI 行为",
            )
        ]

    def save_config(self, config: ModelConfig) -> None:
        self.config = config
        status = (ApiAvailability.AVAILABLE if config.configured
                  else ApiAvailability.NOT_CONFIGURED)
        self._status = ApiStatus(
            status=status,
            reason_code=None if config.configured else "AI_NOT_CONFIGURED",
            message="" if config.configured else "尚未配置模型，AI 功能不可用。")
        self._bus.publish(API_STATUS_CHANGED, ApiStatusChangedPayload(
            status=status, reason_code=self._status.reason_code))

    def test_connection(self, request: TestConnectionRequest) -> TaskHandle:
        return self._tasks.create(TaskKind.AI_GENERATION, "测试模型连接")

    def generate(self, request: LlmTaskRequest) -> TaskHandle:
        return self._tasks.create(TaskKind.AI_GENERATION, "AI 生成任务")


class StubPluginService:
    def __init__(self, bus: EventBus, task_service: StubTaskService) -> None:
        self._bus = bus
        self._tasks = task_service
        self._records: dict[str, PluginRecord] = {
            m.id: PluginRecord(plugin_id=m.id, manifest=m, state=PluginState.BUILT_IN)
            for m in BUILTIN_PLUGIN_MANIFESTS
        }

    def list_plugins(self) -> list[PluginRecord]:
        return list(self._records.values())

    def install_local(self, source: Path) -> TaskHandle:
        # 真实 ZIP 校验、权限检查和解压由后端实现；此处只登记安装任务。
        return self._tasks.create(TaskKind.PLUGIN_INSTALL, f"安装插件 {source.name}")

    def register_third_party(self, manifest: PluginManifest) -> PluginRecord:
        record = PluginRecord(plugin_id=manifest.id, manifest=manifest,
                              state=PluginState.INSTALLED)
        self._records[manifest.id] = record
        self._bus.publish(PLUGIN_STATE_CHANGED, PluginStateChangedPayload(
            plugin_id=manifest.id, state=PluginState.INSTALLED))
        return record

    def set_enabled(self, plugin_id: str, enabled: bool) -> PluginRecord:
        record = self._records[plugin_id]
        record.state = PluginState.ENABLED if enabled else PluginState.DISABLED
        self._bus.publish(PLUGIN_STATE_CHANGED, PluginStateChangedPayload(
            plugin_id=plugin_id, state=record.state))
        return record

    def rollback(self, plugin_id: str) -> PluginRecord:
        return self._records[plugin_id]


class StubExportService:
    def __init__(self, project_service: StubProjectService,
                 task_service: StubTaskService) -> None:
        self._projects = project_service
        self._tasks = task_service

    def export_excel(self, request: ExcelExportRequest) -> TaskHandle:
        handle = self._tasks.create(TaskKind.EXPORT, "导出 Excel 成绩表",
                                    context=self._projects.get_context())
        self._tasks.finish(handle.task_id)
        return handle


class StubServiceContainer:
    """开发期服务容器：后端交付后替换为真实服务容器。"""

    def __init__(self, bus: EventBus | None = None) -> None:
        self.bus = bus or EventBus()
        self.tasks = StubTaskService(self.bus)
        self.projects = StubProjectService(self.bus, self.tasks)
        self.courses = StubCourseService()
        self.contents = StubContentService(self.projects, self.tasks)
        self.questions = StubQuestionService(self.projects)
        self.grading = StubGradingService(self.projects, self.tasks)
        self.analytics = StubAnalyticsService()
        self.llm = StubLLMService(self.bus, self.tasks)
        self.plugins = StubPluginService(self.bus, self.tasks)
        self.exports = StubExportService(self.projects, self.tasks)
