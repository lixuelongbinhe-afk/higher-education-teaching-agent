"""知识点梳理：结构、定义、示例、关系、易错点，可编辑和导出 Word。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
)

from shared.models import ContentType, SaveDraftRequest
from frontend.pages.base import BasePage
from frontend.widgets import DraftAutoSaver


class KnowledgeMapPage(BasePage):
    page_id = "builtin.knowledge-map"
    page_title = "知识点梳理"

    def build_ui(self) -> None:
        layout = self._root_layout
        self.content_id = None

        form_group = QGroupBox("知识点")
        form = QFormLayout(form_group)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如：函数返回值")
        self.definition_edit = QPlainTextEdit()
        self.definition_edit.setPlaceholderText("定义…")
        self.definition_edit.setMaximumHeight(80)
        self.example_edit = QPlainTextEdit()
        self.example_edit.setPlaceholderText("示例…")
        self.example_edit.setMaximumHeight(80)
        self.relations_edit = QLineEdit()
        self.relations_edit.setPlaceholderText("与其他知识点的关系，例如：依赖函数定义")
        self.pitfalls_edit = QPlainTextEdit()
        self.pitfalls_edit.setPlaceholderText("易错点…")
        self.pitfalls_edit.setMaximumHeight(80)
        form.addRow("名称", self.name_edit)
        form.addRow("定义", self.definition_edit)
        form.addRow("示例", self.example_edit)
        form.addRow("关系", self.relations_edit)
        form.addRow("易错点", self.pitfalls_edit)
        layout.addWidget(form_group)

        bottom = QHBoxLayout()
        self.save_version_button = QPushButton("保存版本")
        self.export_button = QPushButton("导出 Word…")
        self.autosave_label = QLabel("")
        bottom.addWidget(self.save_version_button)
        bottom.addWidget(self.export_button)
        bottom.addStretch(1)
        bottom.addWidget(self.autosave_label)
        layout.addLayout(bottom)

        self.autosaver = DraftAutoSaver(self._save_draft)
        for edit in (self.name_edit, self.relations_edit):
            edit.textChanged.connect(self._on_changed)
        for edit in (self.definition_edit, self.example_edit, self.pitfalls_edit):
            edit.textChanged.connect(self._on_changed)
        self.save_version_button.clicked.connect(self._on_save_version)
        self.export_button.clicked.connect(self._on_export_word)

    def _on_changed(self) -> None:
        self.autosave_label.setText("编辑中…")
        self.autosaver.schedule()

    def _save_draft(self) -> None:
        content = self.services.contents.save_draft(SaveDraftRequest(
            content_id=self.content_id,
            content_type=ContentType.KNOWLEDGE_MAP,
            title=self.name_edit.text() or "知识点",
            body={
                "definition": self.definition_edit.toPlainText(),
                "example": self.example_edit.toPlainText(),
                "relations": self.relations_edit.text(),
                "pitfalls": self.pitfalls_edit.toPlainText(),
            },
        ))
        self.content_id = content.content_id
        self.autosaver.mark_saved()
        self.autosave_label.setText("草稿已自动保存")

    def _on_save_version(self) -> None:
        self.autosaver.flush()
        if self.content_id is None:
            self._save_draft()
        content = self.services.contents.publish_version(self.content_id)
        self.autosave_label.setText(f"已保存正式版本 v{content.version}")

    def _on_export_word(self) -> None:
        self.autosaver.flush()
        if self.content_id is None:
            return
        output, _ = QFileDialog.getSaveFileName(
            self, "选择导出位置", "知识点梳理.docx", "Word 文档 (*.docx)")
        if not output:
            return
        from shared.models import WordExportRequest
        self.services.contents.export_word(WordExportRequest(
            content_id=self.content_id, output_path=output))
        self.autosave_label.setText("Word 导出任务已进入任务中心。")
