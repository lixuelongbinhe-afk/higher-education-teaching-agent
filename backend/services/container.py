"""应用服务容器与启动顺序。"""

from __future__ import annotations

from pathlib import Path

from shared.events import EventBus

from backend.config.logging import configure_logging
from backend.config.paths import AppPaths
from backend.config.settings import JsonConfigStore
from backend.db.database import Database
from backend.exports.word import WordExporter
from backend.llm.client import OpenAICompatibleClient
from backend.llm.service import LLMService
from backend.llm.skills import BuiltinSkillRegistry
from backend.plugins.host import PluginService
from backend.services.analytics import AnalyticsService
from backend.services.backup import BackupService
from backend.services.core import ContentService, CourseService, ProjectService, QuestionService
from backend.services.demo import DemoDataService
from backend.services.export import ExportService
from backend.services.grading import GradingService
from backend.tasks.service import TaskService
from shared.models import ContentType, SaveDraftRequest


class ApplicationContainer:
    """与 ``StubServiceContainer`` 同形状的真实服务容器。

    测试通过 ``data_dir`` 注入临时目录；生产默认使用平台用户数据目录。
    ``asynchronous=False`` 让同步 Qt 调用保持确定性，正式前端接入后台线程时
    可设为 True。无论哪种模式，状态都会写入 SQLite。
    """

    def __init__(
        self,
        bus: EventBus | None = None,
        *,
        data_dir: Path | str | None = None,
        paths: AppPaths | None = None,
        asynchronous_tasks: bool = False,
        llm_client: OpenAICompatibleClient | None = None,
        auto_migrate: bool = True,
    ) -> None:
        self.paths = paths or (AppPaths.from_root(data_dir) if data_dir is not None else AppPaths.default())
        self.paths.ensure()
        self.logger = configure_logging(self.paths.logs)
        self.config = JsonConfigStore(self.paths.config)
        self.database = Database(
            self.paths.database,
            backup_dir=self.paths.backups,
            migrations_dir=self.paths.migrations,
            auto_migrate=auto_migrate,
        )
        self.read_only = self.database.read_only
        self.bus = bus or EventBus()
        self.tasks = TaskService(self.database.session_factory, self.bus, read_only=self.read_only, asynchronous=asynchronous_tasks)
        self.projects = ProjectService(self.database.session_factory, self.bus, self.config, read_only=self.read_only)
        self.courses = CourseService(self.database.session_factory, read_only=self.read_only)
        self.questions = QuestionService(self.database.session_factory, self.projects, self.bus, read_only=self.read_only)
        self.contents = ContentService(self.database.session_factory, self.projects, self.bus, self.tasks, read_only=self.read_only)
        self.llm = LLMService(
            self.config,
            self.tasks,
            self.bus,
            client=llm_client,
            skill_registry=BuiltinSkillRegistry(self.paths),
            read_only=self.read_only,
        )
        self.llm.set_result_sink(self._save_llm_draft)
        self.grading = GradingService(self.database.session_factory, self.projects, self.tasks, self.bus, read_only=self.read_only, llm_service=self.llm)
        self.analytics = AnalyticsService(self.database.session_factory, self.projects, read_only=self.read_only)
        self.exports = ExportService(self.database.session_factory, self.projects, self.analytics, self.tasks, read_only=self.read_only)
        self.demo = DemoDataService(self.database.session_factory, self.questions, read_only=self.read_only)
        self.projects.set_demo_callbacks(self.demo.seed_project, self.demo.reset_projects)

        self._word_exporter = WordExporter(
            self.tasks,
            self.contents.get_content,
            self.courses.get_course,
            self.paths.templates,
            read_only=self.read_only,
        )
        self.contents._word_exporter = self._word_exporter
        self.plugins = PluginService(
            self.database.session_factory,
            self.paths,
            self,
            self.tasks,
            self.bus,
            read_only=self.read_only,
        )
        self.backups = BackupService(self.database, self.paths, self.config)

    def _save_llm_draft(self, request, result: dict, task_id) -> str | None:
        mapping = {
            "lesson_plan": ContentType.LESSON_PLAN,
            "knowledge_map": ContentType.KNOWLEDGE_MAP,
            "outline": ContentType.OUTLINE,
        }
        content_type = mapping.get(request.task_type)
        if content_type is None:
            return None
        body = result.get("json") if isinstance(result.get("json"), dict) else {"raw_text": result.get("content", "")}
        content = self.contents.save_draft(SaveDraftRequest(content_type=content_type, title=f"AI {request.task_type} 草稿", body=body))
        return str(content.content_id)

    def close(self, *, wait_for_tasks: bool = True) -> None:
        self.tasks.close(wait=wait_for_tasks)
        self.database.close()

    def __enter__(self) -> "ApplicationContainer":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
