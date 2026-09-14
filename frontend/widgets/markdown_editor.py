"""Markdown 编辑 / 预览分栏组件。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QSplitter, QTextBrowser, QPlainTextEdit, QWidget


class MarkdownEditor(QSplitter):
    """左编辑右预览；内容变化发出 content_changed 信号。"""

    content_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("在此输入 Markdown 内容…")
        self.preview = QTextBrowser()
        self.addWidget(self.editor)
        self.addWidget(self.preview)
        self.setStretchFactor(0, 1)
        self.setStretchFactor(1, 1)
        self.editor.textChanged.connect(self._on_changed)

    def _on_changed(self) -> None:
        text = self.editor.toPlainText()
        self.preview.setMarkdown(text)
        self.content_changed.emit(text)

    def set_markdown(self, text: str) -> None:
        self.editor.blockSignals(True)
        self.editor.setPlainText(text)
        self.editor.blockSignals(False)
        self.preview.setMarkdown(text)

    def markdown(self) -> str:
        return self.editor.toPlainText()
