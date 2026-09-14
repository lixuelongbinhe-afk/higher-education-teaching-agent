"""统一错误包络和错误码定义"""

from typing import Any
from pydantic import BaseModel, Field


class ErrorEnvelope(BaseModel):
    """统一错误包络"""

    code: str = Field(description="稳定的错误码")
    message: str = Field(description="用户可读的中文消息")
    retryable: bool = Field(default=False, description="是否可重试")
    details: dict[str, Any] = Field(default_factory=dict, description="错误详情")
    trace_id: str | None = Field(default=None, description="追踪 ID")


# ===== 固定错误码 =====

class ErrorCode:
    """错误码常量"""

    # 通用错误
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    READ_ONLY_MODE = "READ_ONLY_MODE"

    # 导入错误
    IMPORT_PARSE_FAILED = "IMPORT_PARSE_FAILED"
    IMPORT_VALIDATION_FAILED = "IMPORT_VALIDATION_FAILED"

    # AI 错误
    AI_NOT_CONFIGURED = "AI_NOT_CONFIGURED"
    AI_AUTH_FAILED = "AI_AUTH_FAILED"
    AI_NETWORK_UNAVAILABLE = "AI_NETWORK_UNAVAILABLE"
    AI_RATE_LIMITED = "AI_RATE_LIMITED"
    AI_TIMEOUT = "AI_TIMEOUT"
    AI_SCHEMA_INVALID = "AI_SCHEMA_INVALID"

    # 任务错误
    TASK_CANCELLED = "TASK_CANCELLED"

    # 插件错误
    PLUGIN_INVALID = "PLUGIN_INVALID"
    PLUGIN_DEPENDENCY_MISSING = "PLUGIN_DEPENDENCY_MISSING"
    PLUGIN_PERMISSION_DENIED = "PLUGIN_PERMISSION_DENIED"

    # 评测错误
    EVALUATION_TIMEOUT = "EVALUATION_TIMEOUT"


# ===== 错误消息模板 =====

ERROR_MESSAGES = {
    ErrorCode.VALIDATION_ERROR: "输入数据不符合要求，请检查后重试。",
    ErrorCode.NOT_FOUND: "未找到指定的资源。",
    ErrorCode.CONFLICT: "操作冲突，资源可能已被修改。",
    ErrorCode.READ_ONLY_MODE: "当前处于只读恢复模式，无法执行写入操作。",
    ErrorCode.IMPORT_PARSE_FAILED: "文件格式无法解析，请检查文件格式。",
    ErrorCode.IMPORT_VALIDATION_FAILED: "导入数据存在错误，请修正后重试。",
    ErrorCode.AI_NOT_CONFIGURED: "尚未配置模型，请先在设置中配置 API。",
    ErrorCode.AI_AUTH_FAILED: "模型鉴权失败，请检查 API Key。",
    ErrorCode.AI_NETWORK_UNAVAILABLE: "网络不可用，请检查网络连接或代理设置。",
    ErrorCode.AI_RATE_LIMITED: "模型请求过于频繁，请稍后重试。",
    ErrorCode.AI_TIMEOUT: "模型请求超时，请重试。",
    ErrorCode.AI_SCHEMA_INVALID: "模型返回格式不符合预期，已自动重试。",
    ErrorCode.TASK_CANCELLED: "任务已被取消。",
    ErrorCode.PLUGIN_INVALID: "插件清单或入口无效，无法加载。",
    ErrorCode.PLUGIN_DEPENDENCY_MISSING: "插件依赖未安装，请安装依赖后重试。",
    ErrorCode.PLUGIN_PERMISSION_DENIED: "插件权限不足，无法执行此操作。",
    ErrorCode.EVALUATION_TIMEOUT: "代码评测超时。",
}


__all__ = ["ErrorEnvelope", "ErrorCode", "ERROR_MESSAGES"]
