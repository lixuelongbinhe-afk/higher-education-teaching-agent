"""把可信内置 Skill 与不可信请求消息组合为 Chat Completions 消息。"""

from __future__ import annotations

from backend.llm.skills.registry import BuiltinSkillRegistry
from shared.enums import AiMode
from shared.models import ChatMessage


class SkillPromptComposer:
    """生成首条为可信 Skill system 消息的最终消息列表。"""

    _PASSTHROUGH_ROLES = frozenset({"user", "assistant"})

    def __init__(self, registry: BuiltinSkillRegistry) -> None:
        self._registry = registry

    def compose(
        self,
        *,
        mode: AiMode,
        task_type: str,
        request_messages: list[ChatMessage],
    ) -> list[dict[str, str]]:
        # task_type 保留在接口中供未来受控任务提示使用；本轮不注入额外内容。
        del task_type
        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": self._registry.load_skill_text(mode),
            }
        ]
        for message in request_messages:
            if message.role == "system":
                # 外部 system 消息是不可信输入，不能覆盖内置 Skill。
                continue
            if message.role not in self._PASSTHROUGH_ROLES:
                raise ValueError(f"不支持的消息角色：{message.role!r}")
            messages.append({"role": message.role, "content": message.content})
        return messages
