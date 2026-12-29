"""Typed agent tool contracts and registry.

The registry owns registration, role filtering and bounded execution. The
model only ever sees tool names, descriptions and input schemas; handlers are
never exposed to it, and every call is validated against a Pydantic contract
with extra fields forbidden.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.agents.context import AgentContext
from app.agents.policies import ToolPolicy
from app.core.roles import UserRole

MAX_RESULT_CHARS = 8000


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolErrorCode(StrEnum):
    UNKNOWN_TOOL = "unknown_tool"
    FORBIDDEN = "forbidden"
    INVALID_ARGUMENTS = "invalid_arguments"
    NOT_FOUND = "not_found"
    CONFIRMATION_REQUIRED = "confirmation_required"
    CALL_BUDGET_EXCEEDED = "call_budget_exceeded"
    TIMEOUT = "timeout"
    EXECUTION_FAILED = "execution_failed"


class ToolFailure(Exception):
    """Typed, safe failure raised by a tool handler."""

    def __init__(self, code: ToolErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ToolError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ToolErrorCode
    message: str


class ToolResult(BaseModel):
    """Safe, bounded envelope returned from any tool invocation."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    tool_name: str
    data: Any | None = None
    error: ToolError | None = None
    truncated: bool = False
    untrusted_content: bool = True

    @classmethod
    def success(cls, tool_name: str, data: Any) -> ToolResult:
        serialized = json.dumps(data, default=str, separators=(",", ":"))
        if len(serialized) <= MAX_RESULT_CHARS:
            return cls(ok=True, tool_name=tool_name, data=data)
        return cls(
            ok=True,
            tool_name=tool_name,
            data={"preview": serialized[:MAX_RESULT_CHARS]},
            truncated=True,
        )

    @classmethod
    def failure(cls, tool_name: str, code: ToolErrorCode, message: str) -> ToolResult:
        return cls(
            ok=False,
            tool_name=tool_name,
            error=ToolError(code=code, message=message),
        )


class ToolRegistrationError(ValueError):
    """Raised when a tool cannot be registered."""


ToolHandler = Callable[[BaseModel, AgentContext], Awaitable[Any]]


class ToolSpec:
    __slots__ = ("_handler", "description", "input_model", "name", "policy")

    def __init__(
        self,
        *,
        name: str,
        description: str,
        input_model: type[ToolInput],
        policy: ToolPolicy,
        handler: ToolHandler,
    ):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("tool name must be non-empty")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("tool description must be non-empty")
        if not isinstance(input_model, type) or not issubclass(input_model, ToolInput):
            raise TypeError("input_model must be a ToolInput subclass")
        if not isinstance(policy, ToolPolicy):
            raise TypeError("policy must be a ToolPolicy")
        if not callable(handler):
            raise TypeError("handler must be callable")
        self.name = name.strip()
        self.description = description.strip()
        self.input_model = input_model
        self.policy = policy
        self._handler = handler

    def public_contract(self, role: UserRole) -> dict[str, Any] | None:
        if not self.policy.allows(role):
            return None
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_model.model_json_schema(),
            "mutating": self.policy.mutating,
            "requires_confirmation": self.policy.requires_confirmation,
        }


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> ToolSpec:
        if spec.name in self._tools:
            raise ToolRegistrationError(f"tool already registered: {spec.name}")
        self._tools[spec.name] = spec
        return spec

    def get(self, name: str) -> ToolSpec:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise LookupError(f"unknown tool: {name}") from exc

    def tools_for(self, role: UserRole) -> tuple[ToolSpec, ...]:
        resolved = UserRole(role)
        return tuple(
            spec for spec in self._tools.values() if spec.policy.allows(resolved)
        )

    def contracts_for(self, role: UserRole) -> tuple[dict[str, Any], ...]:
        resolved = UserRole(role)
        contracts = (spec.public_contract(resolved) for spec in self._tools.values())
        return tuple(contract for contract in contracts if contract is not None)

    async def execute(
        self,
        name: str,
        arguments: Any,
        context: AgentContext,
        *,
        confirmed: bool = False,
    ) -> ToolResult:
        spec = self._tools.get(name)
        if spec is None:
            return ToolResult.failure(
                name, ToolErrorCode.UNKNOWN_TOOL, "Unknown tool."
            )
        if not spec.policy.allows(context.role):
            return ToolResult.failure(
                name, ToolErrorCode.FORBIDDEN, "Tool is not available for this role."
            )
        if spec.policy.requires_confirmation and not confirmed:
            return ToolResult.failure(
                name,
                ToolErrorCode.CONFIRMATION_REQUIRED,
                "User confirmation is required before running this tool.",
            )
        if not isinstance(arguments, dict):
            return ToolResult.failure(
                name,
                ToolErrorCode.INVALID_ARGUMENTS,
                "Tool arguments must be an object.",
            )

        try:
            validated = spec.input_model.model_validate(arguments)
        except ValidationError:
            return ToolResult.failure(
                name,
                ToolErrorCode.INVALID_ARGUMENTS,
                "Tool arguments failed validation.",
            )

        try:
            data = await asyncio.wait_for(
                spec._handler(validated, context),
                timeout=spec.policy.timeout_seconds,
            )
        except ToolFailure as exc:
            return ToolResult.failure(name, exc.code, exc.message)
        except TimeoutError:
            return ToolResult.failure(
                name, ToolErrorCode.TIMEOUT, "Tool execution timed out."
            )
        except Exception as exc:  # noqa: BLE001 - never leak internals to the model
            return ToolResult.failure(
                name,
                ToolErrorCode.EXECUTION_FAILED,
                f"Tool execution failed ({type(exc).__name__}).",
            )

        if isinstance(data, ToolResult):
            return data

        try:
            return ToolResult.success(name, data)
        except (TypeError, ValueError):
            return ToolResult.failure(
                name,
                ToolErrorCode.EXECUTION_FAILED,
                "Tool returned a non-serializable result.",
            )
