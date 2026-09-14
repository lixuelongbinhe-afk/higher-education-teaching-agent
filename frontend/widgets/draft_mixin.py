"""草稿自动保存：编辑停止约 1 秒自动保存草稿。"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QTimer


class DraftAutoSaver:
    """通用防抖自动保存器。

    用法：内容变化时调用 schedule()；约 1 秒无变化后触发回调。
    保存完成前页面切换 / 上下文切换可用 flush() 立即保存。
    """

    def __init__(self, save_callback: Callable[[], None],
                 interval_ms: int = 1000) -> None:
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(save_callback)
        self._dirty = False

    def schedule(self) -> None:
        self._dirty = True
        self._timer.start()

    def flush(self) -> None:
        if self._dirty and self._timer.isActive():
            self._timer.stop()
            self._timer.timeout.emit()

    def mark_saved(self) -> None:
        self._dirty = False

    @property
    def dirty(self) -> bool:
        return self._dirty
