"""AI 和模型配置相关模型"""

from typing import Any
from uuid import UUID

from pydantic import Field, HttpUrl

from shared.enums import AiStyle, AiProvider, ApiAvailability
from shared.models.base import BaseDTO, ContextSnapshot


class ModelConfig(BaseDTO):
    """模型配置"""

    provider: AiProvider = Field(description="提供商")
    base_url: str = Field(description="API Base URL")
    model: str = Field(description="模型名称")
    api_key: str = Field(description="API Key（应被遮挡）")
    style: AiStyle = Field(default=AiStyle.BALANCED, description="AI 风格")
    proxy: str | None = Field(default=None, description="代理地址")
    timeout: int = Field(default=60, ge=1, le=300, description="超时秒数")
    max_retries: int = Field(default=2, ge=0, le=5, description="最大重试次数")


class ApiStatus(BaseDTO):
    """API 状态"""

    availability: ApiAvailability = Field(description="可用性")
    message: str | None = Field(default=None, description="状态消息")
    last_test_at: str | None = Field(default=None, description="上次测试时间")


class TestConnectionRequest(BaseDTO):
    """测试连接请求"""

    provider: AiProvider = Field(description="提供商")
    base_url: str = Field(description="API Base URL")
    model: str = Field(description="模型名称")
    api_key: str = Field(description="API Key")
    proxy: str | None = Field(default=None, description="代理地址")


class LlmMessage(BaseDTO):
    """LLM 消息"""

    role: str = Field(description="角色：system/user/assistant")
    content: str = Field(description="内容（已脱敏）")


class LlmTaskRequest(BaseDTO):
    """LLM 任务请求"""

    task_type: str = Field(description="任务类型")
    messages: list[LlmMessage] = Field(description="消息列表")
    response_format: str | None = Field(default=None, description="响应格式：json/text")
    schema_name: str | None = Field(default=None, description="Schema 名称")
    context: ContextSnapshot = Field(description="上下文")
    metadata: dict[str, Any] = Field(default_factory=dict, description="元数据")


__all__ = [
    "ModelConfig",
    "ApiStatus",
    "TestConnectionRequest",
    "LlmMessage",
    "LlmTaskRequest",
]
