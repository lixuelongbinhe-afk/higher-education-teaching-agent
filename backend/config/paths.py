"""用户数据与只读资源路径适配。"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


APP_NAME = "HigherEducationTeachingAgent"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """应用运行时路径。

    ``root`` 可在测试中注入临时目录；生产环境按平台选择用户数据目录，
    不假设安装目录可写。
    """

    root: Path
    package_root: Path

    @classmethod
    def default(cls, package_root: Path | None = None) -> "AppPaths":
        if sys.platform == "win32":
            base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support"
        else:
            base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        return cls(base / APP_NAME, package_root or Path(__file__).resolve().parents[2])

    @classmethod
    def from_root(cls, root: Path | str, package_root: Path | None = None) -> "AppPaths":
        return cls(Path(root).expanduser().resolve(), package_root or Path(__file__).resolve().parents[2])

    @property
    def database(self) -> Path:
        return self.root / "teaching_agent.sqlite3"

    @property
    def config(self) -> Path:
        return self.root / "config.json"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def plugins(self) -> Path:
        return self.root / "plugins"

    @property
    def plugin_dependencies(self) -> Path:
        return self.root / "plugin-dependencies"

    @property
    def plugin_data(self) -> Path:
        return self.root / "plugin-data"

    @property
    def diagnostics(self) -> Path:
        return self.root / "diagnostics"

    @property
    def templates(self) -> Path:
        return self.package_root / "templates" / "word"

    @property
    def migrations(self) -> Path:
        """Read-only Alembic scripts shipped with the application."""
        return self.package_root / "backend" / "db" / "migrations"

    def ensure(self) -> None:
        for path in (
            self.root,
            self.backups,
            self.logs,
            self.plugins,
            self.plugin_dependencies,
            self.plugin_data,
            self.diagnostics,
        ):
            path.mkdir(parents=True, exist_ok=True)
