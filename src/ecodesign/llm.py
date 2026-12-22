"""The language model behind an API compatible with OpenAI Chat Completions."""

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import uuid4

from openai import OpenAI

from ecodesign.config import Settings

Message = dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON written by the model, so it may be invalid


@dataclass(frozen=True)
class Reply:
    message: Message  # sent back unchanged in the next request
    calls: tuple[ToolCall, ...]
    input_tokens: int = 0
    output_tokens: int = 0


class ChatModel(Protocol):
    def complete(self, messages: list[Message], tools: list[dict[str, Any]]) -> Reply: ...


class MissingModelError(RuntimeError):
    """No language model is configured."""


class OpenAIChat:
    def __init__(self, settings: Settings) -> None:
        key = settings.llm_api_key.get_secret_value()
        if not key or not settings.llm_model:
            raise MissingModelError("Set ECODESIGN_LLM_MODEL and ECODESIGN_LLM_API_KEY")
        self.model = settings.llm_model
        headers = {"User-Agent": "ecodesign-assistant/0.1"}
        if "opencode.ai" in settings.llm_base_url:  # OpenCode asks clients for a session id
            headers["x-opencode-session"] = str(uuid4())
        self._client = OpenAI(
            api_key=key, base_url=settings.llm_base_url, timeout=90, default_headers=headers
        )

    def complete(self, messages: list[Message], tools: list[dict[str, Any]]) -> Reply:
        request: dict[str, Any] = {"model": self.model, "messages": messages, "tools": tools}
        response = self._client.chat.completions.create(**request)
        message = response.choices[0].message
        calls = tuple(
            ToolCall(call.id, call.function.name, call.function.arguments)
            for call in message.tool_calls or ()
            if call.type == "function"
        )
        usage = response.usage
        return Reply(
            # Keeps fields added by the provider: DeepSeek wants its reasoning sent back.
            message.model_dump(exclude_none=True),
            calls,
            usage.prompt_tokens if usage else 0,
            usage.completion_tokens if usage else 0,
        )
