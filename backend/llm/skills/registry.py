"""固定映射、只读加载的内置 Skill Registry。"""

from __future__ import annotations

from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from backend.config.paths import AppPaths
from backend.llm.skills.models import BuiltinSkill
from shared.enums import AiMode


class BuiltinSkillRegistryError(RuntimeError):
    """内置 Skill 注册或资源读取失败。"""


class UnknownBuiltinSkillError(BuiltinSkillRegistryError):
    """请求的模式没有注册内置 Skill。"""


class BuiltinSkillResourceError(BuiltinSkillRegistryError):
    """内置 Skill 资源缺失、越界或不可读取。"""


class BuiltinSkillRegistry:
    """只加载应用包内、由代码固定注册的 Skill。"""

    def __init__(
        self,
        paths: AppPaths | None = None,
        *,
        package_root: Path | None = None,
    ) -> None:
        if paths is not None and package_root is not None:
            raise ValueError("paths 与 package_root 不能同时提供。")
        root = paths.package_root if paths is not None else package_root
        if root is None:
            root = AppPaths.default().package_root
        self._builtin_root = (
            Path(root) / "backend" / "llm" / "builtin_skills"
        ).resolve()
        self._skills: Mapping[AiMode, BuiltinSkill] = MappingProxyType(
            {
                AiMode.GENERAL: BuiltinSkill(
                    mode=AiMode.GENERAL,
                    skill_id="general",
                    title="通用模式",
                    description="使用默认内置 AI 行为",
                    root=self._builtin_root / "general",
                    version="1.0.0",
                )
            }
        )

    @property
    def builtin_root(self) -> Path:
        return self._builtin_root

    def get(self, mode: AiMode) -> BuiltinSkill:
        try:
            normalized_mode = mode if isinstance(mode, AiMode) else AiMode(mode)
        except (TypeError, ValueError) as exc:
            raise UnknownBuiltinSkillError(f"未知 AI 模式：{mode!r}") from exc
        try:
            return self._skills[normalized_mode]
        except KeyError as exc:
            raise UnknownBuiltinSkillError(
                f"AI 模式未注册内置 Skill：{normalized_mode.value}"
            ) from exc

    def list_modes(self) -> list[BuiltinSkill]:
        return list(self._skills.values())

    def load_skill_text(self, mode: AiMode) -> str:
        skill = self.get(mode)
        skill_file = (skill.root / "SKILL.md").resolve()
        if not skill_file.is_relative_to(self._builtin_root):
            raise BuiltinSkillResourceError(
                f"内置 Skill 路径越界：{skill.skill_id}"
            )
        if not skill_file.is_file():
            raise BuiltinSkillResourceError(
                f"内置 Skill 文件缺失或不是普通文件：{skill_file}"
            )
        try:
            return skill_file.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise BuiltinSkillResourceError(
                f"无法读取内置 Skill 文件：{skill_file}"
            ) from exc
