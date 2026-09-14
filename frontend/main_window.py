"""QMainWindow 壳：顶部上下文栏、左侧动态导航、中央页面栈、状态栏。"""

from __future__ import annotations

import logging

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from frontend.navigation.sidebar import NavigationPanel
from frontend.pages.base import BasePage
from frontend.pages.builtin_pages import PageContribution, builtin_contributions
from frontend.pages.plugin_manager import PluginManagerPage
from frontend.pages.workbench import WorkbenchPage
from frontend.state import AppState
from frontend.tasks import TaskCenterPage
from shared.enums import PluginState
from shared.models import SetContextRequest

logger = logging.getLogger(__name__)


class PluginErrorPage(BasePage):
    """插件页面异常隔离卡片：异常只影响自身入口。"""

    def __init__(self, app_state, services, plugin_id: str, message: str,
                 parent: QWidget | None = None) -> None:
        self._plugin_id = plugin_id
        self._error_message = message
        super().__init__(app_state, services, parent)

    def build_ui(self) -> None:
        self.banner.show_message(
            f"插件 {self._plugin_id} 页面加载失败：{self._error_message}。"
            "可在插件管理中停用或重试；其他功能不受影响。")


class MainWindow(QMainWindow):
    def __init__(self, app_state: AppState, services,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app_state = app_state
        self.services = services
        self.setWindowTitle("高校教学智能体")
        self.resize(1200, 800)
        self.setMinimumSize(960, 640)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 顶部上下文栏 ----
        context_bar = QWidget()
        context_bar.setObjectName("contextBar")
        bar = QHBoxLayout(context_bar)
        bar.setContentsMargins(12, 6, 12, 6)
        bar.addWidget(self._caption("当前项目"))
        self.project_combo = QComboBox()
        bar.addWidget(self.project_combo)
        bar.addWidget(self._caption("当前课程"))
        self.course_combo = QComboBox()
        bar.addWidget(self.course_combo)
        bar.addWidget(self._caption("当前班级"))
        self.class_combo = QComboBox()
        bar.addWidget(self.class_combo)
        bar.addStretch(1)
        self.api_status_label = QLabel()
        bar.addWidget(self.api_status_label)
        root.addWidget(context_bar)

        # ---- 主体：导航 + 页面栈 ----
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        self.navigation = NavigationPanel()
        self.stack = QStackedWidget()
        body_layout.addWidget(self.navigation)
        body_layout.addWidget(self.stack, 1)
        root.addWidget(body, 1)

        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar())

        # ---- 页面注册 ----
        self._contributions: dict[str, PageContribution] = {}
        self._pages: dict[str, QWidget] = {}
        self._register_host_pages()
        self.rebuild_navigation()

        self.navigation.page_selected.connect(self.show_page)
        self.app_state.context_changed.connect(self._on_context_changed)
        self.app_state.api_status_changed.connect(self._on_api_status_changed)
        self.app_state.plugin_state_changed.connect(self._on_plugin_state_changed)

        self._reload_context_combos()
        self._on_api_status_changed(self.app_state.api_status)
        self.show_page("workbench")

    # ---- 页面注册与导航 ----

    def _register_host_pages(self) -> None:
        host = [
            PageContribution("workbench", "工作台", WorkbenchPage, order=0),
            PageContribution("task-center", "任务中心", TaskCenterPage, order=90),
            PageContribution("plugin-manager", "插件管理", PluginManagerPage, order=95),
        ]
        for contribution in host + builtin_contributions():
            self._contributions[contribution.page_id] = contribution

    def rebuild_navigation(self) -> None:
        """按当前课程和插件状态过滤导航条目。"""
        course_id = self.app_state.current_course_id
        disabled = self._disabled_plugin_ids()
        visible = [
            c for c in self._contributions.values()
            if c.supports_course(course_id) and c.plugin_id not in disabled
        ]
        self.navigation.set_pages(visible)
        # 当前页面被过滤掉时回到工作台
        current = self.app_state.active_page_id
        if current not in {c.page_id for c in visible}:
            self.show_page("workbench")

    def _disabled_plugin_ids(self) -> set[str]:
        disabled = set()
        for record in self.services.plugins.list_plugins():
            if record.state in (PluginState.DISABLED, PluginState.ERROR):
                disabled.add(record.plugin_id)
        return disabled

    def show_page(self, page_id: str) -> None:
        if page_id not in self._contributions:
            return
        if page_id not in self._pages:
            contribution = self._contributions[page_id]
            try:
                page = contribution.factory(self.app_state, self.services, self)
            except Exception as exc:  # noqa: BLE001 - 插件页面异常隔离
                logger.exception("页面创建失败: %s", page_id)
                page = PluginErrorPage(self.app_state, self.services,
                                       contribution.plugin_id or page_id, str(exc), self)
            self._pages[page_id] = page
            self.stack.addWidget(page)
        self.stack.setCurrentWidget(self._pages[page_id])
        self.app_state.active_page_id = page_id
        self.navigation.select_page(page_id)
        page = self._pages[page_id]
        if hasattr(page, "reload"):
            page.reload()
        self.statusBar().showMessage(f"当前页面：{self._contributions[page_id].title}", 3000)

    # ---- 上下文栏 ----

    @staticmethod
    def _caption(text: str) -> QLabel:
        label = QLabel(f"{text}：")
        label.setProperty("role", "caption")
        return label

    def _reload_context_combos(self) -> None:
        ctx = self.app_state.snapshot()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for project in self.services.projects.list_projects().items:
            self.project_combo.addItem(project.name, project.id)
        if ctx.project_id is not None:
            index = self.project_combo.findData(ctx.project_id)
            if index >= 0:
                self.project_combo.setCurrentIndex(index)
        self.project_combo.blockSignals(False)

        self.course_combo.blockSignals(True)
        self.course_combo.clear()
        for course in self.services.courses.list_courses():
            self.course_combo.addItem(course.title, course.course_id)
        if ctx.course_id:
            index = self.course_combo.findData(ctx.course_id)
            if index >= 0:
                self.course_combo.setCurrentIndex(index)
        self.course_combo.blockSignals(False)

        self._reload_class_combo()

        self.project_combo.currentIndexChanged.connect(self._on_project_changed)
        self.course_combo.currentIndexChanged.connect(self._on_course_changed)

    def _reload_class_combo(self) -> None:
        ctx = self.app_state.snapshot()
        self.class_combo.blockSignals(True)
        self.class_combo.clear()
        self.class_combo.addItem("未选择班级", None)
        for cls in self.services.projects.list_classes():
            self.class_combo.addItem(cls.name, cls.id)
        if ctx.class_id is not None:
            index = self.class_combo.findData(ctx.class_id)
            if index >= 0:
                self.class_combo.setCurrentIndex(index)
        self.class_combo.blockSignals(False)
        if not getattr(self, "_class_combo_connected", False):
            self.class_combo.currentIndexChanged.connect(self._on_class_changed)
            self._class_combo_connected = True

    def _on_project_changed(self, _index: int) -> None:
        project_id = self.project_combo.currentData()
        if project_id is not None:
            self.services.projects.set_context(SetContextRequest(project_id=project_id))
            self._reload_class_combo()

    def _on_course_changed(self, _index: int) -> None:
        course_id = self.course_combo.currentData()
        if course_id:
            self.services.projects.set_context(SetContextRequest(course_id=course_id))

    def _on_class_changed(self, _index: int) -> None:
        class_id = self.class_combo.currentData()
        self.services.projects.set_context(SetContextRequest(class_id=class_id))

    # ---- AppState 事件 ----

    def _on_context_changed(self, _ctx) -> None:
        self.rebuild_navigation()
        for page in self._pages.values():
            if isinstance(page, BasePage):
                page.on_context_changed()
        self._reload_context_combos()

    def _on_api_status_changed(self, status) -> None:
        labels = {
            "available": "DeepSeek：已配置",
            "not_configured": "DeepSeek：未配置",
            "unavailable": "DeepSeek：不可用",
            "rate_limited": "DeepSeek：限流",
            "unknown": "DeepSeek：未知",
        }
        self.api_status_label.setText(labels.get(status.status.value, "DeepSeek：未知"))
        if status.message:
            self.api_status_label.setToolTip(status.message)

    def _on_plugin_state_changed(self, _plugin_id: str, _state: str) -> None:
        self.rebuild_navigation()
        manager = self._pages.get("plugin-manager")
        if isinstance(manager, PluginManagerPage):
            manager.reload()

    # ---- 退出 ----

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        active = self.services.tasks.list_tasks(active_only=True)
        if active:
            answer = QMessageBox.question(
                self, "任务仍在运行",
                f"还有 {len(active)} 个任务在进行中。关闭前可以等待完成或取消任务。\n"
                "是否直接退出（未开始项将被取消，已完成草稿保留）？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                self.show_page("task-center")
                return
        super().closeEvent(event)
