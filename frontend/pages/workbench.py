"""工作台：最近内容、待审核任务、成绩摘要和演示项目控制。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from shared.models import ContentQuery, ContentType, SetContextRequest
from frontend.pages.base import BasePage
from frontend.widgets import EmptyState


class WorkbenchPage(BasePage):
    page_id = "workbench"
    page_title = "工作台"

    def build_ui(self) -> None:
        layout = self._root_layout

        top_row = QHBoxLayout()
        self.context_label = QLabel()
        top_row.addWidget(self.context_label, 1)
        self.demo_load_button = QPushButton("加载演示项目")
        self.demo_reset_button = QPushButton("重置演示项目")
        top_row.addWidget(self.demo_load_button)
        top_row.addWidget(self.demo_reset_button)
        layout.addLayout(top_row)

        self.demo_load_button.clicked.connect(self._on_load_demo)
        self.demo_reset_button.clicked.connect(self._on_reset_demo)

        # 最近内容
        recent_group = QGroupBox("最近内容")
        recent_layout = QVBoxLayout(recent_group)
        self.recent_list = QListWidget()
        recent_layout.addWidget(self.recent_list)
        layout.addWidget(recent_group)

        # 待审核任务
        review_group = QGroupBox("待审核")
        review_layout = QVBoxLayout(review_group)
        self.review_list = QListWidget()
        review_layout.addWidget(self.review_list)
        layout.addWidget(review_group)

        # 成绩摘要
        score_group = QGroupBox("成绩摘要")
        score_layout = QVBoxLayout(score_group)
        self.score_summary = QLabel("暂无成绩数据。完成作业批改并确认终评后，此处显示班级成绩摘要。")
        self.score_summary.setWordWrap(True)
        score_layout.addWidget(self.score_summary)
        layout.addWidget(score_group)

        self.empty_state = EmptyState(
            "当前项目还没有内容。可以加载演示项目，或从左侧打开插件开始备课。",
            parent=self)
        layout.addWidget(self.empty_state)
        layout.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        ctx = self.app_state.snapshot()
        api = self.app_state.api_status
        api_text = {"available": "已配置", "not_configured": "未配置",
                    "unavailable": "不可用", "rate_limited": "限流"}.get(
            api.status.value, "未知")
        self.context_label.setText(
            f"当前项目：{ctx.project_id or '未选择'}　|　"
            f"当前课程：{ctx.course_id or '未选择'}　|　"
            f"当前班级：{ctx.class_id or '未选择'}　|　"
            f"DeepSeek：{api_text}")

        page = self.services.contents.list_content(ContentQuery())
        self.recent_list.clear()
        for item in page.items[:10]:
            self.recent_list.addItem(
                f"[{item.content_type.value}] {item.title or '未命名'} v{item.version}（{item.status.value}）")
        self.empty_state.setVisible(page.total == 0)

        self.review_list.clear()
        active = self.services.tasks.list_tasks(active_only=True)
        for task in active:
            self.review_list.addItem(f"{task.title}（{task.state.value}）")
        if not active:
            self.review_list.addItem("暂无待处理任务。")

    def on_context_changed(self) -> None:
        self.refresh()

    def _on_load_demo(self) -> None:
        answer = QMessageBox.question(
            self, "加载演示项目",
            "将创建独立的“函数基础教学演示”项目（3 名合成学生、3 次作业、8 道示例题），"
            "不会影响你已有的真实项目。是否继续？")
        if answer == QMessageBox.StandardButton.Yes:
            demo = self.services.projects.load_demo_project()
            classes = self.services.projects.list_classes(demo.id)
            self.services.projects.set_context(SetContextRequest(
                project_id=demo.id,
                course_id="python-functions-101",
                class_id=classes[0].id if classes else None,
            ))
            self.refresh()

    def _on_reset_demo(self) -> None:
        answer = QMessageBox.question(
            self, "重置演示项目",
            "将删除演示项目及其中的合成学生、作业和成绩数据。是否继续？")
        if answer == QMessageBox.StandardButton.Yes:
            self.services.projects.reset_demo_project()
            self.refresh()
