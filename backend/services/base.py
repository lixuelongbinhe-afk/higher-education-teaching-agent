"""服务共用的数据库、上下文和 DTO 转换工具。"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy.orm import Session, sessionmaker

from backend.errors import ensure_writable
from backend.utils import json_dumps, json_loads, iso_time
from shared.models import ContextSnapshot


class ServiceBase:
    def __init__(self, session_factory: sessionmaker[Session], *, read_only: bool = False) -> None:
        self._session_factory = session_factory
        self.read_only = read_only

    @contextmanager
    def session(self, *, write: bool = False) -> Iterator[Session]:
        if write:
            ensure_writable(self.read_only)
        session = self._session_factory()
        try:
            yield session
            if write:
                session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def context_json(context: ContextSnapshot | None) -> str:
    return json_dumps(context.model_dump(mode="json") if context else {})


def context_from_json(value: str | None) -> ContextSnapshot | None:
    raw = json_loads(value, {})
    if not raw:
        return None
    return ContextSnapshot.model_validate(raw)


def row_time(row) -> str | None:
    return iso_time(getattr(row, "updated_at", None))
