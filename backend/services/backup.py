"""数据库备份、恢复到副本和脱敏诊断导出。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from uuid import uuid4


class BackupService:
    def __init__(self, database, paths, config_store):
        self._database = database
        self._paths = paths
        self._config = config_store

    def list_backups(self) -> list[Path]:
        return sorted(self._paths.backups.glob("*.sqlite3.bak"), key=lambda item: item.stat().st_mtime, reverse=True)

    def create(self) -> Path | None:
        return self._database.create_backup()

    def restore_to_copy(self, backup: Path, destination: Path) -> Path:
        backup = backup.resolve()
        if backup not in [item.resolve() for item in self.list_backups()]:
            raise ValueError("备份文件不在应用备份目录中。")
        if destination.exists():
            raise FileExistsError("恢复目标已存在。")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup, destination)
        return destination

    def export_diagnostics(self, destination: Path) -> Path:
        if destination.exists():
            raise FileExistsError("诊断文件已存在。")
        raw = self._config.load()
        model = raw.get("model_config", {}) if isinstance(raw.get("model_config"), dict) else {}
        if "api_key" in model:
            model["api_key"] = "[已脱敏]"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps({"diagnostic_id": str(uuid4()), "read_only": self._database.read_only, "migration_error": type(self._database.migration_error).__name__ if self._database.migration_error else None, "config": {"model_config": model}}, ensure_ascii=False, indent=2), encoding="utf-8")
        return destination
