"""进程内同步事件总线。

订阅者异常被隔离，不影响其他订阅者；事件只携带摘要，
订阅者应通过服务接口按 ID 读取权威数据。
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable

from shared.models.common import SharedModel

logger = logging.getLogger(__name__)

EventCallback = Callable[[str, SharedModel], None]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventCallback]] = defaultdict(list)

    def subscribe(self, event_name: str, callback: EventCallback) -> Callable[[], None]:
        self._subscribers[event_name].append(callback)

        def unsubscribe() -> None:
            try:
                self._subscribers[event_name].remove(callback)
            except ValueError:
                pass

        return unsubscribe

    def publish(self, event_name: str, payload: SharedModel) -> None:
        for callback in list(self._subscribers.get(event_name, [])):
            try:
                callback(event_name, payload)
            except Exception:  # noqa: BLE001 - 订阅者异常隔离
                logger.exception("事件订阅者处理失败: %s", event_name)
