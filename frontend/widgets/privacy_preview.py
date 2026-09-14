"""发送模型前的数据摘要与脱敏预览对话框。

首次使用每类 AI 功能做一次隐私确认；姓名、学号、API Key、
教师身份信息永不发送（契约第 10 节、架构第 10 节）。
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

SENSITIVE_PATTERNS_HINT = "姓名、学号、教师身份信息和 API Key 已在发送前移除。"


class DataSendPreviewDialog(QDialog):
    """显示本次发送摘要 + 可展开脱敏预览；教师确认后才创建任务。"""

    def __init__(
        self,
        task_type: str,
        summary: str,
        sanitized_preview: str,
        require_privacy_confirm: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("发送到模型的数据预览")
        self.setMinimumSize(560, 420)
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(f"任务类型：{task_type}"))
        summary_label = QLabel(f"发送摘要：{summary}")
        summary_label.setWordWrap(True)
        layout.addWidget(summary_label)

        hint = QLabel(SENSITIVE_PATTERNS_HINT)
        hint.setWordWrap(True)
        layout.addWidget(hint)

        preview_group = QGroupBox("脱敏预览（发送给模型的完整内容）")
        preview_layout = QVBoxLayout(preview_group)
        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setReadOnly(True)
        self.preview_edit.setPlainText(sanitized_preview)
        preview_layout.addWidget(self.preview_edit)
        layout.addWidget(preview_group)

        self.privacy_check = QCheckBox(
            "我已了解上述内容将发送到模型服务，且不含学生身份信息和 API Key。")
        self.privacy_check.setVisible(require_privacy_confirm)
        layout.addWidget(self.privacy_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确认发送")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._require_confirm = require_privacy_confirm

    def _on_accept(self) -> None:
        if self._require_confirm and not self.privacy_check.isChecked():
            self.privacy_check.setStyleSheet("color: #b3161f;")
            return
        self.accept()
