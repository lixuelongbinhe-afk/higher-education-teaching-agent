"""数据库启动、Alembic 迁移和启动前备份。"""

from __future__ import annotations

import logging
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.config.paths import AppPaths
from backend.db.session import create_engine_for_path, create_session_factory

logger = logging.getLogger("higher_education_teaching_agent.database")


class Database:
    """每个实例拥有自己的 engine 和 session factory。

    迁移失败时不删除数据库，也不调用 ``create_all`` 兜底；调用方会以
    ``read_only=True`` 构造只读服务，保留诊断和导出能力。
    """

    def __init__(
        self,
        path: Path | str,
        *,
        backup_dir: Path | str | None = None,
        migrations_dir: Path | str | None = None,
        auto_migrate: bool = True,
    ) -> None:
        self.path = Path(path)
        self.backup_dir = Path(backup_dir) if backup_dir else self.path.parent / "backups"
        self.migrations_dir = Path(migrations_dir) if migrations_dir else Path(__file__).parent / "migrations"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.engine: Engine = create_engine_for_path(self.path)
        self.session_factory: sessionmaker[Session] = create_session_factory(self.engine)
        self.read_only = False
        self.migration_error: Exception | None = None
        if auto_migrate:
            self.initialize()

    def _alembic_config(self) -> Config:
        config = Config()
        config.set_main_option("script_location", str(self.migrations_dir))
        config.set_main_option("sqlalchemy.url", f"sqlite:///{self.path.as_posix()}")
        return config

    def create_backup(self) -> Path | None:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        destination = self.backup_dir / f"teaching_agent-{stamp}.sqlite3.bak"
        # Avoid collisions in fast repeated startup tests.
        index = 1
        while destination.exists():
            destination = self.backup_dir / f"teaching_agent-{stamp}-{index}.sqlite3.bak"
            index += 1
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        try:
            with closing(sqlite3.connect(str(self.path), timeout=30)) as source_connection:
                with closing(sqlite3.connect(str(temporary), timeout=30)) as backup_connection:
                    source_connection.backup(backup_connection)
                    backup_connection.commit()
            temporary.replace(destination)
        except sqlite3.Error:
            logger.warning("数据库在线备份失败，保留原始主文件作为诊断副本。", exc_info=True)
            temporary.unlink(missing_ok=True)
            shutil.copy2(self.path, destination)
        finally:
            temporary.unlink(missing_ok=True)
        self._prune_backups()
        return destination

    def _prune_backups(self) -> None:
        backups = sorted(self.backup_dir.glob("*.sqlite3.bak"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in backups[3:]:
            try:
                old.unlink()
            except OSError:
                logger.warning("无法清理旧数据库备份: %s", old)

    def initialize(self) -> None:
        backup = None
        try:
            backup = self.create_backup()
            command.upgrade(self._alembic_config(), "head")
        except Exception as exc:  # noqa: BLE001 - 启动必须进入可恢复只读模式
            self.read_only = True
            self.migration_error = exc
            logger.exception("数据库迁移失败，进入只读恢复模式；备份=%s", backup)

    def close(self) -> None:
        self.engine.dispose()

    def session(self) -> Session:
        """为当前调用线程创建独立 Session。调用方负责关闭。"""
        return self.session_factory()


def initialize_database(paths: AppPaths, *, auto_migrate: bool = True) -> Database:
    paths.ensure()
    return Database(
        paths.database,
        backup_dir=paths.backups,
        migrations_dir=paths.migrations,
        auto_migrate=auto_migrate,
    )
