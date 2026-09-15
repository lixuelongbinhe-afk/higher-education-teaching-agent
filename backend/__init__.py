"""高校教学智能体后端应用服务层。

后端与 PySide6 前端运行在同一 Python 进程中，不提供本地 HTTP 服务。
公开服务只在边界上使用 ``shared`` 中的 Pydantic 模型。
"""

__all__ = ["ApplicationContainer"]


def __getattr__(name: str):
    if name == "ApplicationContainer":
        from backend.app import ApplicationContainer

        return ApplicationContainer
    raise AttributeError(name)
