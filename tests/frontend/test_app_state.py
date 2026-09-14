from shared.enums import ApiAvailability, PluginState, TaskState
from shared.events import (
    API_STATUS_CHANGED,
    CONTEXT_CHANGED,
    PLUGIN_STATE_CHANGED,
    TASK_UPDATED,
)
from shared.events.base import (
    ApiStatusChangedPayload,
    ContextChangedPayload,
    PluginStateChangedPayload,
    TaskUpdatedPayload,
)
from shared.models import ApiStatus, SetContextRequest


def test_initial_state(app_state, services):
    snapshot = app_state.snapshot()
    assert snapshot.project_id is not None
    assert snapshot.course_id is None
    assert app_state.api_status.status is ApiAvailability.NOT_CONFIGURED
    assert not app_state.ai_available
    assert app_state.active_page_id == "workbench"


def test_context_switch_via_service_emits_signal(qtbot, app_state, services):
    received = []
    app_state.context_changed.connect(received.append)
    services.projects.set_context(SetContextRequest(course_id="python-functions-101"))
    assert app_state.current_course_id == "python-functions-101"
    assert len(received) == 1
    assert received[0].course_id == "python-functions-101"


def test_api_status_event_updates_state(qtbot, app_state, services):
    received = []
    app_state.api_status_changed.connect(received.append)
    services.bus.publish(API_STATUS_CHANGED, ApiStatusChangedPayload(
        status=ApiAvailability.AVAILABLE, reason_code=None))
    assert app_state.ai_available
    assert len(received) == 1


def test_plugin_state_event_updates_enabled_set(qtbot, app_state, services):
    services.bus.publish(PLUGIN_STATE_CHANGED, PluginStateChangedPayload(
        plugin_id="example.c-language-extension", state=PluginState.ENABLED))
    assert "example.c-language-extension" in app_state.enabled_plugin_ids
    services.bus.publish(PLUGIN_STATE_CHANGED, PluginStateChangedPayload(
        plugin_id="example.c-language-extension", state=PluginState.DISABLED))
    assert "example.c-language-extension" not in app_state.enabled_plugin_ids


def test_task_event_updates_running_set(qtbot, app_state, services):
    from shared.enums import TaskKind
    handle = services.tasks.create(kind=TaskKind.AI_GENERATION, title="测试任务")
    assert str(handle.task_id) in app_state.running_task_ids
    services.tasks.finish(handle.task_id, TaskState.SUCCEEDED)
    assert str(handle.task_id) not in app_state.running_task_ids
