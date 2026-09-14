"""内置插件页面注册表：page_id / 标题 / 工厂 / 支持课程 / 排序。

第三方插件页面由插件 entrypoint 注册贡献描述，宿主统一管理
创建、缓存、销毁、课程匹配和异常隔离。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtWidgets import QWidget


@dataclass(frozen=True)
class PageContribution:
    page_id: str
    title: str
    factory: Callable[..., QWidget]
    supported_courses: tuple[str, ...] = ()  # 空表示通用
    order: int = 100
    plugin_id: str | None = None

    def supports_course(self, course_id: str | None) -> bool:
        if not self.supported_courses:
            return True
        return course_id is not None and course_id in self.supported_courses


def builtin_contributions() -> list[PageContribution]:
    from frontend.pages.analytics import AnalyticsPage
    from frontend.pages.exam_builder import ExamBuilderPage
    from frontend.pages.grading import GradingPage
    from frontend.pages.knowledge_map import KnowledgeMapPage
    from frontend.pages.lesson_plan import LessonPlanPage
    from frontend.pages.outline import OutlinePage

    return [
        PageContribution("builtin.lesson-plan", "备课教案", LessonPlanPage,
                         order=10, plugin_id="builtin.lesson-plan"),
        PageContribution("builtin.outline", "课件提纲", OutlinePage,
                         order=20, plugin_id="builtin.outline"),
        PageContribution("builtin.knowledge-map", "知识点梳理", KnowledgeMapPage,
                         order=30, plugin_id="builtin.knowledge-map"),
        PageContribution("builtin.exam-builder", "组卷出题", ExamBuilderPage,
                         order=40, plugin_id="builtin.exam-builder"),
        PageContribution("builtin.grading", "作业批改", GradingPage,
                         order=50, plugin_id="builtin.grading"),
        PageContribution("builtin.analytics", "学情分析", AnalyticsPage,
                         order=60, plugin_id="builtin.analytics"),
    ]
