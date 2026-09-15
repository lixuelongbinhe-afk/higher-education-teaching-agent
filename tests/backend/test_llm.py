from __future__ import annotations

from pathlib import Path

from backend import ApplicationContainer
from backend.llm.client import OpenAICompatibleClient
from shared.enums import AiProvider, ApiAvailability, ErrorCode, TaskState
from shared.models import ChatMessage, ContentQuery, ContentType, LlmTaskRequest, ModelConfig


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.text = str(payload)
        self.content = self.text.encode()

    def json(self):
        return self.payload


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.responses.pop(0)


def _response(content: str):
    return FakeResponse({"choices": [{"message": {"content": content}}]})


def test_non_stream_chat_redacts_sensitive_data_and_uses_compatible_endpoint():
    transport = FakeTransport([_response('{"ok": true}')])
    client = OpenAICompatibleClient(transport=transport)
    config = ModelConfig(api_key="test-key", base_url="https://api.deepseek.com")
    client.chat(config, [{"role": "user", "content": "姓名：张三 学号：2026000123 sk-secretvalue"}])
    url, kwargs = transport.calls[0]
    assert url.endswith("/v1/chat/completions")
    assert kwargs["json"]["stream"] is False
    sent = kwargs["json"]["messages"][0]["content"]
    assert "张三" not in sent and "2026000123" not in sent and "sk-secretvalue" not in sent
    assert "test-key" not in str(kwargs["json"])


def test_structured_json_retries_once_then_saves_draft(tmp_path: Path):
    transport = FakeTransport([_response("not-json"), _response('{"objectives": ["理解函数"]}')])
    app = ApplicationContainer(data_dir=tmp_path / "app", llm_client=OpenAICompatibleClient(transport=transport))
    try:
        app.llm.save_config(ModelConfig(api_key="test-key"))
        handle = app.llm.generate(LlmTaskRequest(task_type="lesson_plan", messages=[ChatMessage(role="user", content="生成教案")], response_format="json"))
        task = app.tasks.get(handle.task_id)
        assert task.state is TaskState.SUCCEEDED
        assert task.request_count == 1
        assert len(transport.calls) == 2
        content = app.contents.list_content(ContentQuery(content_type=ContentType.LESSON_PLAN))
        assert content.total == 1
        assert task.result_ref is not None
    finally:
        app.close()


def test_schema_failure_after_one_retry_is_explicit(tmp_path: Path):
    transport = FakeTransport([_response("bad"), _response("still bad")])
    app = ApplicationContainer(data_dir=tmp_path / "app", llm_client=OpenAICompatibleClient(transport=transport))
    try:
        app.llm.save_config(ModelConfig(api_key="test-key"))
        handle = app.llm.generate(LlmTaskRequest(task_type="lesson_plan", response_format="json"))
        task = app.tasks.get(handle.task_id)
        assert task.state is TaskState.FAILED
        assert task.error.code is ErrorCode.AI_SCHEMA_INVALID
        assert len(transport.calls) == 2
        assert app.contents.list_content(ContentQuery()).total == 0
    finally:
        app.close()


def test_auth_error_maps_status_without_real_network(tmp_path: Path):
    transport = FakeTransport([FakeResponse({"error": "bad key"}, status_code=401)])
    app = ApplicationContainer(data_dir=tmp_path / "app", llm_client=OpenAICompatibleClient(transport=transport))
    try:
        config = ModelConfig(api_key="test-key")
        app.llm.save_config(config)
        from shared.models import TestConnectionRequest
        handle = app.llm.test_connection(TestConnectionRequest(config=config))
        task = app.tasks.get(handle.task_id)
        assert task.state is TaskState.FAILED
        assert task.error.code is ErrorCode.AI_AUTH_FAILED
        assert app.llm.get_status().status is ApiAvailability.UNAVAILABLE
    finally:
        app.close()
