import pytest
from pydantic import ValidationError

from shared.enums import ApiAvailability, TaskState
from shared.models import ApiStatus, PluginManifest, ServiceError, TaskSummary
from shared.enums import ErrorCode


def test_service_error_retryable_from_code():
    error = ServiceError.from_code(ErrorCode.AI_TIMEOUT, "请求超时")
    assert error.retryable is True
    auth = ServiceError.from_code(ErrorCode.AI_AUTH_FAILED, "鉴权失败")
    assert auth.retryable is False


def test_unknown_fields_ignored_for_compat():
    manifest = PluginManifest.model_validate({
        "id": "a.b", "name": "n", "version": "1.0.0",
        "future_field": {"any": "thing"},
    })
    assert manifest.id == "a.b"


def test_task_summary_roundtrip():
    task = TaskSummary(task_id="12345678123456781234567812345678",
                       kind="export", title="导出")
    data = task.model_dump(mode="json")
    restored = TaskSummary.model_validate(data)
    assert restored.state is TaskState.QUEUED


def test_enum_value_enforced():
    with pytest.raises(ValidationError):
        ApiStatus(status="bogus")


def test_ai_enabled_property():
    assert ApiStatus(status=ApiAvailability.AVAILABLE).ai_enabled
    assert not ApiStatus(status=ApiAvailability.RATE_LIMITED).ai_enabled
