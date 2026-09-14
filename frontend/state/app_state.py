"""AppState：只保存当前界面上下文和短期 UI 状态。

业务数据不缓存在全局状态；页面通过不可变快照读取，
通过 set_context 请求切换；状态变更以 Qt 信号通知页面。
"""

from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import QObject, Signal

from shared.enums import ApiAvailability
from shared.events import (
    API_STATUS_CHANGED,
    CONTEXT_CHANGED,
    PLUGIN_STATE_CHANGED,
    TASK_UPDATED,
    EventBus,
)
from shared.models import (
    ApiStatus,
    ContextSnapshot,
    SetContextRequest,
    UiPreferences,
)


class AppState(QObject):
    """类型化 UI 状态适配器。

    信号语义：
    - context_changed(ContextSnapshot)：当前项目/课程/班级改变；
    - api_status_changed(ApiStatus)：AI 状态改变；
    - plugin_state_changed(str, str)：插件 ID 与新状态值；
    - task_updated(str)：任务 ID（页面按 ID 从 TaskService 读取权威数据）。
    """

    context_changed = Signal(object)
    api_status_changed = Signal(object)
    plugin_state_changed = Signal(str, str)
    task_updated = Signal(str)

    def __init__(
        self,
        initial_context: ContextSnapshot,
        api_status: ApiStatus | None = None,
        bus: EventBus | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._context = initial_context
        self._api_status = api_status or ApiStatus()
        self.ui_preferences = UiPreferences()
        self.active_page_id: str = "workbench"
        self.read_only_reason: str | None = None
        self._running_task_ids: tuple[str, ...] = ()
        self._enabled_plugin_ids: tuple[str, ...] = ()
        self._unsubscribers: list = []
        if bus is not None:
            self.attach_bus(bus)

    # ---- 只读快照 ----

    def snapshot(self) -> ContextSnapshot:
        return self._context.model_copy()

    @property
    def current_project_id(self) -> UUID | None:
        return self._context.project_id

    @property
    def current_course_id(self) -> str | None:
        return self._context.course_id

    @property
    def current_class_id(self) -> UUID | None:
        return self._context.class_id

    @property
    def api_status(self) -> ApiStatus:
        return self._api_status.model_copy()

    @property
    def ai_available(self) -> bool:
        return self._api_status.status is ApiAvailability.AVAILABLE

    @property
    def running_task_ids(self) -> tuple[str, ...]:
        return self._running_task_ids

    @property
    def enabled_plugin_ids(self) -> tuple[str, ...]:
        return self._enabled_plugin_ids

    # ---- 事件接入 ----

    def attach_bus(self, bus: EventBus) -> None:
        self._unsubscribers.append(
            bus.subscribe(CONTEXT_CHANGED, self._on_context_changed))
        self._unsubscribers.append(
            bus.subscribe(API_STATUS_CHANGED, self._on_api_status_changed))
        self._unsubscribers.append(
            bus.subscribe(PLUGIN_STATE_CHANGED, self._on_plugin_state_changed))
        self._unsubscribers.append(
            bus.subscribe(TASK_UPDATED, self._on_task_updated))

    def detach_bus(self) -> None:
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()

    def _on_context_changed(self, _name: str, payload) -> None:
        self._context = payload.context.model_copy()
        self.context_changed.emit(self.snapshot())

    def _on_api_status_changed(self, _name: str, payload) -> None:
        self._api_status = ApiStatus(status=payload.status,
                                     reason_code=payload.reason_code)
        self.api_status_changed.emit(self.api_status)

    def _on_plugin_state_changed(self, _name: str, payload) -> None:
        enabled = {pid for pid in self._enabled_plugin_ids}
        if payload.state.value in ("built_in", "enabled"):
            enabled.add(payload.plugin_id)
        else:
            enabled.discard(payload.plugin_id)
        self._enabled_plugin_ids = tuple(sorted(enabled))
        self.plugin_state_changed.emit(payload.plugin_id, payload.state.value)

    def _on_task_updated(self, _name: str, payload) -> None:
        task_id = str(payload.task_id)
        running = set(self._running_task_ids)
        if payload.state.value in ("queued", "running", "paused", "cancelling"):
            running.add(task_id)
        else:
            running.discard(task_id)
        self._running_task_ids = tuple(sorted(running))
        self.task_updated.emit(task_id)

    # ---- 直接状态设置（服务调用结果） ----

    def apply_context(self, context: ContextSnapshot) -> None:
        self._context = context.model_copy()
        self.context_changed.emit(self.snapshot())

    def apply_set_context_result(self, request: SetContextRequest,
                                 context: ContextSnapshot) -> None:
        self.apply_context(context)
