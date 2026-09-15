"""非流式 OpenAI-compatible Chat Completions 客户端。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from shared.enums import ErrorCode
from shared.models import ModelConfig

from backend.errors import BackendServiceError, make_error
from backend.llm.redaction import redact_messages


class LLMClientError(RuntimeError):
    def __init__(self, code: ErrorCode, message: str, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def _endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def validate_model_config(config: ModelConfig) -> None:
    if not config.api_key:
        raise BackendServiceError(make_error(ErrorCode.AI_NOT_CONFIGURED, "尚未配置模型 API Key。"))
    if not config.base_url.startswith("https://") and not (config.allow_local_http and config.base_url.startswith("http://localhost")):
        raise BackendServiceError(make_error(ErrorCode.VALIDATION_ERROR, "公网模型地址必须使用 HTTPS；仅允许明确开启的 localhost HTTP。"))


@dataclass(slots=True)
class OpenAICompatibleClient:
    """可注入 transport 的同步客户端，便于完全离线 Mock。"""

    transport: Any | None = None
    timeout_seconds: float = 30.0
    max_response_bytes: int = 4 * 1024 * 1024

    def chat(self, config: ModelConfig, messages: list[dict[str, Any]], *, model: str | None = None, response_format: str | None = "json_object") -> dict[str, Any]:
        validate_model_config(config)
        payload: dict[str, Any] = {
            "model": model or config.model,
            "messages": redact_messages(messages),
            "stream": False,
        }
        if response_format == "json":
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"}
        try:
            if self.transport is not None:
                response = self.transport.post(_endpoint(config.base_url), headers=headers, json=payload, timeout=self.timeout_seconds)
                status = getattr(response, "status_code", 200)
                if status >= 400:
                    body = getattr(response, "text", "")[:500]
                    self._raise_status(status, body)
                data = response.json() if hasattr(response, "json") else response
            else:
                import httpx
                with httpx.Client(timeout=self.timeout_seconds, proxy=config.proxy, follow_redirects=False) as client:
                    response = client.post(_endpoint(config.base_url), headers=headers, json=payload)
                    if response.status_code >= 400:
                        self._raise_status(response.status_code, response.text[:500])
                    if len(response.content) > self.max_response_bytes:
                        raise LLMClientError(ErrorCode.AI_SCHEMA_INVALID, "模型响应超过大小限制。")
                    data = response.json()
        except BackendServiceError:
            raise
        except LLMClientError:
            raise
        except TimeoutError:
            raise LLMClientError(ErrorCode.AI_TIMEOUT, "模型请求超时。") from None
        except Exception as exc:  # noqa: BLE001 - 网络边界统一映射
            name = type(exc).__name__.lower()
            if "timeout" in name:
                raise LLMClientError(ErrorCode.AI_TIMEOUT, "模型请求超时。") from exc
            raise LLMClientError(ErrorCode.AI_NETWORK_UNAVAILABLE, "模型网络不可用，请检查网络或代理。", {"exception": type(exc).__name__}) from exc
        if not isinstance(data, dict):
            raise LLMClientError(ErrorCode.AI_SCHEMA_INVALID, "模型响应不是 JSON 对象。")
        return data

    @staticmethod
    def _raise_status(status: int, body: str) -> None:
        if status in (401, 403):
            raise LLMClientError(ErrorCode.AI_AUTH_FAILED, "模型鉴权失败，请检查 API Key。", {"status": status})
        if status == 429:
            raise LLMClientError(ErrorCode.AI_RATE_LIMITED, "模型请求受到限流，请稍后重试。", {"status": status})
        raise LLMClientError(ErrorCode.AI_NETWORK_UNAVAILABLE, "模型服务暂时不可用，请稍后重试。", {"status": status, "body": body})


def extract_content(response: dict[str, Any]) -> str:
    try:
        choices = response["choices"]
        message = choices[0]["message"]
        content = message.get("content", "")
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMClientError(ErrorCode.AI_SCHEMA_INVALID, "模型响应缺少 choices.message.content。") from exc
    if not isinstance(content, str):
        raise LLMClientError(ErrorCode.AI_SCHEMA_INVALID, "模型内容不是文本。")
    return content
