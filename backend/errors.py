"""后端内部错误与共享错误包络适配。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from shared.enums import ErrorCode
from shared.models import ServiceError


class BackendServiceError(RuntimeError):
    """可安全跨越服务边界的异常。

    服务方法保留同步 Python 调用习惯，但不会把 SQLAlchemy、HTTP 或文件
    系统异常直接暴露给前端；调用方可读取 ``error`` 取得稳定错误包络。
    """

    def __init__(self, error: ServiceError):
        self.error = error
        super().__init__(error.message)


ServiceErrorException = BackendServiceError


def make_error(
    code: ErrorCode,
    message: str,
    details: Mapping[str, Any] | None = None,
    *,
    trace_id: UUID | None = None,
) -> ServiceError:
    error = ServiceError.from_code(code, message, dict(details or {}))
    if trace_id is not None:
        error.trace_id = trace_id
    return error


def fail(
    code: ErrorCode,
    message: str,
    details: Mapping[str, Any] | None = None,
) -> None:
    raise BackendServiceError(make_error(code, message, details))


def validation(message: str, details: Mapping[str, Any] | None = None) -> BackendServiceError:
    return BackendServiceError(make_error(ErrorCode.VALIDATION_ERROR, message, details))


def not_found(resource: str, identifier: object) -> BackendServiceError:
    return BackendServiceError(
        make_error(
            ErrorCode.NOT_FOUND,
            f"未找到{resource}，请刷新后重试。",
            {"resource": resource, "id": str(identifier)},
        )
    )


def conflict(message: str, details: Mapping[str, Any] | None = None) -> BackendServiceError:
    return BackendServiceError(make_error(ErrorCode.CONFLICT, message, details))


def ensure_writable(read_only: bool) -> None:
    if read_only:
        fail(
            ErrorCode.READ_ONLY_MODE,
            "数据库迁移失败，当前处于只读恢复模式；可查询和导出已有数据。",
        )


def as_service_error(exc: Exception) -> ServiceError:
    if isinstance(exc, BackendServiceError):
        return exc.error
    return make_error(
        ErrorCode.VALIDATION_ERROR,
        "操作未完成，请检查输入后重试。",
        {"exception": type(exc).__name__},
    )
