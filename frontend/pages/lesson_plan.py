"""备课教案：结构化字段 + Markdown 内容，AI 结果始终先是草稿。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from shared.models import ContentType, SaveDraftRequest
from frontend.pages.base import BasePage
from frontend.widgets import DraftAutoSaver, MarkdownEditor
from frontend.widgets.privacy_preview import DataSendPreviewDialog


class LessonPlanPage(BasePage):
    page_id = "builtin.lesson-plan"
    page_title = "备课教案"

    def build_ui(self) -> None:
        layout = self._root_layout
        self.content_id = None

        form_group = QGroupBox("教案信息")
        form = QFormLayout(form_group)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("例如：函数第一课教案")
        self.audience_edit = QLineEdit("大学一年级零基础学生")
        self.hours_edit = QLineEdit("2")
        self.objectives_edit = QLineEdit()
        self.objectives_edit.setPlaceholderText("教学目标，例如：理解函数定义、调用、参数和返回值")
        form.addRow("标题", self.title_edit)
        form.addRow("授课对象", self.audience_edit)
        form.addRow("课时", self.hours_edit)
        form.addRow("教学目标", self.objectives_edit)
        layout.addWidget(form_group)

        self.editor = MarkdownEditor(self)
        layout.addWidget(self.editor, 1)

        button_row = QHBoxLayout()
        self.generate_button = QPushButton("生成教案草稿")
        self.generate_button.setProperty("variant", "primary")
        self.save_version_button = QPushButton("保存版本")
        self.export_button = QPushButton("导出 Word…")
        self.autosave_label = QLabel("")
        button_row.addWidget(self.generate_button)
        button_row.addWidget(self.save_version_button)
        button_row.addWidget(self.export_button)
        button_row.addStretch(1)
        button_row.addWidget(self.autosave_label)
        layout.addLayout(button_row)

        self.autosaver = DraftAutoSaver(self._save_draft)
        self.editor.content_changed.connect(self._on_content_changed)
        self.generate_button.clicked.connect(self._on_generate)
        self.save_version_button.clicked.connect(self._on_save_version)
        self.export_button.clicked.connect(self._on_export_word)

        self._update_ai_state()

    def _update_ai_state(self) -> None:
        reason = self.ai_disabled_reason()
        self.set_ai_action_enabled(self.generate_button, reason is None, reason)

    def on_context_changed(self) -> None:
        self._update_ai_state()

    def _on_content_changed(self, _text: str) -> None:
        self.autosave_label.setText("编辑中…")
        self.autosaver.schedule()

    def _save_draft(self) -> None:
        content = self.services.contents.save_draft(SaveDraftRequest(
            content_id=self.content_id,
            content_type=ContentType.LESSON_PLAN,
            title=self.title_edit.text(),
            body={
                "audience": self.audience_edit.text(),
                "hours": self.hours_edit.text(),
                "objectives": self.objectives_edit.text(),
                "markdown": self.editor.markdown(),
            },
        ))
        self.content_id = content.content_id
        self.autosaver.mark_saved()
        self.autosave_label.setText(f"草稿已自动保存（v{content.version}）")

    def _on_generate(self) -> None:
        reason = self.ai_disabled_reason()
        if reason:
            QMessageBox.information(self, "AI 不可用", reason)
            return
        summary = (f"课程：{self.app_state.current_course_id}；"
                   f"授课对象：{self.audience_edit.text()}；"
                   f"课时：{self.hours_edit.text()}；教学目标 1 项。")
        preview = (
            "【系统】你是高校教学助手，根据输入生成结构化教案 JSON。\n"
            f"【用户】课程：{self.app_state.current_course_id}\n"
            f"授课对象：{self.audience_edit.text()}\n"
            f"课时：{self.hours_edit.text()}\n"
            f"教学目标：{self.objectives_edit.text()}"
        )
        dialog = DataSendPreviewDialog("lesson_plan", summary, preview, parent=self)
        if not dialog.exec():
            return
        # 真实生成走 LLMService.generate；后端未接入前仅创建任务记录。
        from shared.models import LlmTaskRequest
        self.services.llm.generate(LlmTaskRequest(
            task_type="lesson_plan",
            messages=[],
        ))
        QMessageBox.information(
            self, "任务已创建",
            "教案生成任务已进入任务中心。生成结果将先保存为草稿，不会直接成为正式版本。")

    def _on_save_version(self) -> None:
        self.autosaver.flush()
        if self.content_id is None:
            self._save_draft()
        content = self.services.contents.publish_version(self.content_id)
        self.autosave_label.setText(f"已保存正式版本 v{content.version}")

    def _on_export_word(self) -> None:
        self.autosaver.flush()
        if self.content_id is None:
            QMessageBox.information(self, "无法导出", "请先保存草稿或生成教案内容。")
            return
        output, _ = QFileDialog.getSaveFileName(
            self, "选择导出位置", "教案.docx", "Word 文档 (*.docx)")
        if not output:
            return
        from shared.models import WordExportRequest
        self.services.contents.export_word(WordExportRequest(
            content_id=self.content_id, output_path=output))
        self.autosave_label.setText("Word 导出任务已进入任务中心。")
