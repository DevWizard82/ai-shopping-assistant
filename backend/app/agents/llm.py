"""Provider-isolated LLM client.

No network call happens at construction or application startup. Provider
errors are collapsed into a single sanitized exception type.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings


class AgentDisabledError(Exception):
    """Agent execution is disabled by configuration."""


class AgentConfigurationError(Exception):
    """Agent provider configuration is incomplete."""


class LlmProviderError(Exception):
    """Sanitized LLM provider failure."""

    def __init__(self):
        super().__init__("LLM provider request failed")


@dataclass(frozen=True)
class LlmToolCall:
    id: str
    name: str
    arguments: dict[str, Any] | None
    raw_arguments: str = ""


@dataclass(frozen=True)
class LlmResponse:
    content: str | None
    tool_calls: tuple[LlmToolCall, ...] = ()
    input_tokens: int | None = None
    output_tokens: int | None = None
    model_name: str | None = None


class LlmClient(Protocol):
    model: str

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
    ) -> LlmResponse: ...


class OpenAILlmClient:
    """Async OpenAI chat-completions client driven entirely by settings."""

    def __init__(self, *, api_key: str, model: str, timeout_seconds: float):
        if not api_key.strip():
            raise AgentConfigurationError("OPENAI_API_KEY is not configured")
        if not model.strip():
            raise AgentConfigurationError("OPENAI_MODEL is not configured")
        from openai import AsyncOpenAI

        self.model = model.strip()
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout_seconds)

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
    ) -> LlmResponse:
        import json

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
        }
        if tools:
            kwargs["tools"] = list(tools)

        try:
            response = await self._client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise LlmProviderError() from exc

        if not response.choices:
            return LlmResponse(content=None, model_name=self.model)

        message = response.choices[0].message
        calls: list[LlmToolCall] = []
        for call in message.tool_calls or []:
            raw = call.function.arguments or ""
            try:
                parsed = json.loads(raw) if raw else {}
                arguments = parsed if isinstance(parsed, dict) else None
            except (TypeError, ValueError):
                arguments = None
            calls.append(
                LlmToolCall(
                    id=call.id,
                    name=call.function.name,
                    arguments=arguments,
                    raw_arguments=raw if isinstance(raw, str) else "",
                )
            )

        usage = response.usage
        return LlmResponse(
            content=message.content,
            tool_calls=tuple(calls),
            input_tokens=getattr(usage, "prompt_tokens", None),
            output_tokens=getattr(usage, "completion_tokens", None),
            model_name=getattr(response, "model", None) or self.model,
        )

    async def aclose(self) -> None:
        await self._client.close()


def build_llm_client(settings: Settings) -> LlmClient:
    if not settings.agent_enabled:
        raise AgentDisabledError("Agent execution is disabled")
    if not settings.openai_api_key or not settings.openai_model:
        raise AgentConfigurationError("Agent provider is not configured")
    return OpenAILlmClient(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        timeout_seconds=settings.openai_timeout_seconds,
    )
