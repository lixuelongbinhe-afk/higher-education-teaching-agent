"""本机 JSON 配置存储。

配置文件只保存当前模型和少量 UI 恢复信息。API Key 不经过日志或诊断
导出；写入采用临时文件替换，避免进程中断留下半个 JSON。
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import RLock
from typing import Any

from shared.models import ContextSnapshot, ModelConfig


class JsonConfigStore:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._lock = RLock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {}
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {}
            return data if isinstance(data, dict) else {}

    def save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        with self._lock:
            fd, temp_name = tempfile.mkstemp(prefix="config-", suffix=".tmp", dir=self.path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_name, self.path)
            finally:
                try:
                    Path(temp_name).unlink(missing_ok=True)
                except OSError:
                    pass

    def load_model_config(self) -> ModelConfig:
        raw = self.load().get("model_config", {})
        return ModelConfig.model_validate(raw if isinstance(raw, dict) else {})

    def save_model_config(self, config: ModelConfig) -> None:
        data = self.load()
        data["model_config"] = config.model_dump(mode="json")
        self.save(data)

    def load_context(self) -> ContextSnapshot | None:
        raw = self.load().get("context")
        if not isinstance(raw, dict):
            return None
        try:
            return ContextSnapshot.model_validate(raw)
        except Exception:
            return None

    def save_context(self, context: ContextSnapshot) -> None:
        data = self.load()
        data["context"] = context.model_dump(mode="json")
        self.save(data)

    def get(self, key: str, default: Any = None) -> Any:
        return self.load().get(key, default)

    def set(self, key: str, value: Any) -> None:
        data = self.load()
        data[key] = value
        self.save(data)
