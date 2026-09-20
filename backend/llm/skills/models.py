"""内置 Skill 的不可变描述模型。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from shared.enums import AiMode


@dataclass(frozen=True, slots=True)
class BuiltinSkill:
    mode: AiMode
    skill_id: str
    title: str
    description: str
    root: Path
    version: str
    content_hash: str | None = None
