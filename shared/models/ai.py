"""AI 配置、状态和请求模型（契约第 9 节）。"""

from __future__ import annotations

from pydantic import Field

from shared.enums import AiMode, AiProvider, AiStyle, ApiAvailability
from shared.models.common import ContextSnapshot, SharedModel


class ApiStatus(SharedModel):
    status: ApiAvailability = ApiAvailability.UNKNOWN
    reason_code: str | None = None
    message: str = ""

    @property
    def ai_enabled(self) -> bool:
        return self.status is ApiAvailability.AVAILABLE


class ModelConfig(SharedModel):
    """当前唯一模型配置；API Key 只在本地保存，永不发送日志。"""

    provider: AiProvider = AiProvider.DEEPSEEK
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    api_key: str | None = None
    proxy: str | None = None
    allow_local_http: bool = False

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def masked_key(self) -> str | None:
        if not self.api_key:
            return None
        tail = self.api_key[-4:] if len(self.api_key) >= 4 else self.api_key
        return f"****{tail}"


class ChatMessage(SharedModel):
    role: str
    content: str


class AiModeInfo(SharedModel):
    mode: AiMode
    title: str
    description: str
    builtin: bool = True


class LlmTaskRequest(SharedModel):
    task_type: str
    provider: AiProvider = AiProvider.DEEPSEEK
    model: str = "deepseek-chat"
    mode: AiMode = AiMode.GENERAL
    style: AiStyle = AiStyle.BALANCED
    messages: list[ChatMessage] = Field(default_factory=list)
    response_format: str | None = "json"
    schema_name: str | None = None
    context: ContextSnapshot | None = None


class TestConnectionRequest(SharedModel):
    config: ModelConfig = Field(default_factory=ModelConfig)
