"""任务中心：进度、请求数、重试数、取消/继续/重试。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shared.enums import TaskState
from frontend.state import AppState

STATE_LABELS = {
    TaskState.QUEUED: "排队中",
    TaskState.RUNNING: "运行中",
    TaskState.PAUSED: "已暂停",
    TaskState.CANCELLING: "取消中",
    TaskState.CANCELLED: "已取消",
    TaskState.SUCCEEDED: "已完成",
    TaskState.FAILED: "失败",
    TaskState.PARTIAL: "部分完成",
}

ACTIVE_STATES = {TaskState.QUEUED, TaskState.RUNNING, TaskState.PAUSED}
RETRYABLE_STATES = {TaskState.FAILED, TaskState.CANCELLED, TaskState.PARTIAL}


class TaskCenterPage(QWidget):
    """任务中心视图；数据始终从 TaskService 读取。"""

    def __init__(self, app_state: AppState, services,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app_state = app_state
        self.services = services

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        self.summary_label = QLabel("")
        layout.addWidget(self.summary_label)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["任务", "插件", "状态", "进度", "请求数", "重试数", "错误"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        self.progress_bar = QProgressBar()
        layout.addWidget(self.progress_bar)

        buttons = QHBoxLayout()
        self.cancel_button = QPushButton("取消")
        self.resume_button = QPushButton("继续")
        self.retry_button = QPushButton("重试")
        self.refresh_button = QPushButton("刷新")
        for b in (self.cancel_button, self.resume_button, self.retry_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.refresh_button)
        layout.addLayout(buttons)

        self.cancel_button.clicked.connect(self._on_cancel)
        self.resume_button.clicked.connect(self._on_resume)
        self.retry_button.clicked.connect(self._on_retry)
        self.refresh_button.clicked.connect(self.reload)
        self.app_state.task_updated.connect(lambda _tid: self.reload())
        self.reload()

    def reload(self) -> None:
        tasks = self.services.tasks.list_tasks()
        self.table.setRowCount(len(tasks))
        for row, task in enumerate(tasks):
            progress = (f"{task.progress.completed}/{task.progress.total}"
                        if task.progress.total else "-")
            error = task.error.message if task.error else ""
            values = [
                task.title,
                task.plugin_id or "宿主",
                STATE_LABELS.get(task.state, task.state.value),
                progress,
                str(task.request_count),
                str(task.retry_count),
                error,
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(256, str(task.task_id))
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()

        active = [t for t in tasks if t.state in ACTIVE_STATES]
        total = sum(t.progress.total for t in active)
        done = sum(t.progress.completed for t in active)
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(done)
        self.progress_bar.setVisible(bool(active))
        self.summary_label.setText(
            f"共 {len(tasks)} 个任务，进行中 {len(active)} 个。"
            if tasks else "暂无任务。生成、批改、评测和导出都会进入任务中心。")

    def _selected_task_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        from uuid import UUID
        return UUID(item.data(256))

    def _on_cancel(self) -> None:
        task_id = self._selected_task_id()
        if task_id is not None:
            self.services.tasks.cancel(task_id)
            self.reload()

    def _on_resume(self) -> None:
        task_id = self._selected_task_id()
        if task_id is not None:
            self.services.tasks.resume(task_id)
            self.reload()

    def _on_retry(self) -> None:
        task_id = self._selected_task_id()
        if task_id is not None:
            self.services.tasks.retry(task_id)
            self.reload()
