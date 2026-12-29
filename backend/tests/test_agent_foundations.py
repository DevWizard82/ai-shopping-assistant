import asyncio
from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest
from pydantic import Field

from app.agents.context import AgentContext
from app.agents.policies import ToolPolicy
from app.agents.tools import (
    ToolErrorCode,
    ToolInput,
    ToolRegistrationError,
    ToolRegistry,
    ToolResult,
    ToolSpec,
)
from app.core.roles import UserRole


def _context(session_factory, role: UserRole = UserRole.USER) -> AgentContext:
    return AgentContext(
        user_id=uuid4(),
        role=role,
        session_id=uuid4(),
        run_id=uuid4(),
        request_id="req-1",
        session_factory=session_factory,
    )


class _SearchInput(ToolInput):
    query: str = Field(min_length=1, max_length=100)
    limit: int = Field(default=5, ge=1, le=20)


class _WriteInput(ToolInput):
    note: str


def _spec(
    name: str = "search",
    *,
    policy: ToolPolicy | None = None,
    handler=None,
) -> ToolSpec:
    async def default_handler(arguments, context):
        if isinstance(arguments, _SearchInput):
            return {"query": arguments.query, "limit": arguments.limit}
        return {"ok": True}

    return ToolSpec(
        name=name,
        description="Search things.",
        input_model=_SearchInput,
        policy=policy or ToolPolicy(),
        handler=handler or default_handler,
    )


# --- Context -----------------------------------------------------------------


def test_context_is_immutable_and_normalizes_role(session_factory):
    context = _context(session_factory, role="curator")

    assert context.role is UserRole.CURATOR
    with pytest.raises(FrozenInstanceError):
        context.user_id = uuid4()


def test_context_rejects_invalid_values(session_factory):
    with pytest.raises(ValueError):
        AgentContext(
            user_id=uuid4(),
            role="superadmin",
            session_id=uuid4(),
            run_id=uuid4(),
            request_id="req-1",
            session_factory=session_factory,
        )

    with pytest.raises(ValueError):
        AgentContext(
            user_id=uuid4(),
            role=UserRole.USER,
            session_id=uuid4(),
            run_id=uuid4(),
            request_id=" ",
            session_factory=session_factory,
        )


# --- Policies ----------------------------------------------------------------


def test_policy_minimum_role_hierarchy():
    policy = ToolPolicy(minimum_role=UserRole.CURATOR)

    assert not policy.allows(UserRole.USER)
    assert policy.allows(UserRole.CURATOR)
    assert policy.allows(UserRole.ADMIN)


def test_policy_metadata_and_validation():
    policy = ToolPolicy(
        owner_scoped=True,
        mutating=True,
        requires_confirmation=True,
        timeout_seconds=2.5,
        max_calls_per_run=1,
    )

    assert policy.owner_scoped and policy.mutating and policy.requires_confirmation

    with pytest.raises(ValueError):
        ToolPolicy(mutating=True, requires_confirmation=False)
    with pytest.raises(ValueError):
        ToolPolicy(timeout_seconds=0)
    with pytest.raises(ValueError):
        ToolPolicy(max_calls_per_run=0)
    with pytest.raises(ValueError):
        ToolPolicy(minimum_role="superadmin")


# --- Registry ----------------------------------------------------------------


def test_register_and_duplicate_rejection():
    registry = ToolRegistry()
    spec = _spec()

    assert registry.register(spec) is spec
    assert registry.get("search") is spec
    with pytest.raises(ToolRegistrationError):
        registry.register(_spec())
    with pytest.raises(LookupError):
        registry.get("missing")


def test_role_based_filtering():
    registry = ToolRegistry()
    registry.register(_spec("search"))
    registry.register(
        _spec(
            "curate",
            policy=ToolPolicy(minimum_role=UserRole.CURATOR),
        )
    )

    user_tools = {spec.name for spec in registry.tools_for(UserRole.USER)}
    curator_tools = {spec.name for spec in registry.tools_for(UserRole.CURATOR)}

    assert user_tools == {"search"}
    assert curator_tools == {"search", "curate"}
    assert [c["name"] for c in registry.contracts_for(UserRole.USER)] == ["search"]


def test_public_contract_exposes_schema_not_handler():
    registry = ToolRegistry()
    registry.register(_spec())

    contract = registry.contracts_for(UserRole.USER)[0]

    assert contract["input_schema"]["additionalProperties"] is False
    assert "handler" not in contract


async def test_valid_invocation_returns_success_envelope(
    session_factory,
):
    registry = ToolRegistry()
    registry.register(_spec())

    result = await registry.execute(
        "search", {"query": "phone"}, _context(session_factory)
    )

    assert isinstance(result, ToolResult)
    assert result.ok is True
    assert result.data == {"query": "phone", "limit": 5}
    assert result.error is None
    assert result.untrusted_content is True


async def test_handler_result_envelope_is_not_nested(session_factory):
    expected = ToolResult.success("search", {"items": ["ssd"]})
    registry = ToolRegistry()
    registry.register(
        _spec(handler=lambda args, ctx: asyncio.sleep(0, result=expected))
    )

    result = await registry.execute(
        "search", {"query": "ssd"}, _context(session_factory)
    )

    assert result is expected
    assert result.data == {"items": ["ssd"]}


async def test_handler_failure_envelope_is_not_nested(session_factory):
    expected = ToolResult.failure(
        "search", ToolErrorCode.INVALID_ARGUMENTS, "invalid search"
    )
    registry = ToolRegistry()
    registry.register(
        _spec(handler=lambda args, ctx: asyncio.sleep(0, result=expected))
    )

    result = await registry.execute(
        "search", {"query": "ssd"}, _context(session_factory)
    )

    assert result is expected
    assert result.ok is False
    assert result.error.code is ToolErrorCode.INVALID_ARGUMENTS


async def test_invalid_and_extra_arguments_are_rejected(session_factory):
    registry = ToolRegistry()
    registry.register(_spec())
    context = _context(session_factory)

    missing = await registry.execute("search", {}, context)
    extra = await registry.execute(
        "search", {"query": "phone", "user_id": str(uuid4())}, context
    )
    wrong_type = await registry.execute(
        "search", {"query": "phone", "limit": "many"}, context
    )
    not_object = await registry.execute("search", "phone", context)

    for result in (missing, extra, wrong_type, not_object):
        assert result.ok is False
        assert result.error is not None
        assert result.error.code is ToolErrorCode.INVALID_ARGUMENTS
        assert result.data is None


async def test_unknown_tool_and_role_denial_return_error_envelopes(session_factory):
    registry = ToolRegistry()
    registry.register(
        _spec("curate", policy=ToolPolicy(minimum_role=UserRole.CURATOR))
    )
    context = _context(session_factory, UserRole.USER)

    unknown = await registry.execute("missing", {}, context)
    forbidden = await registry.execute("curate", {}, context)

    assert unknown.error.code is ToolErrorCode.UNKNOWN_TOOL
    assert forbidden.error.code is ToolErrorCode.FORBIDDEN


async def test_mutating_tool_requires_confirmation(session_factory):
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="save_note",
            description="Save a note.",
            input_model=_WriteInput,
            policy=ToolPolicy(
                owner_scoped=True,
                mutating=True,
                requires_confirmation=True,
            ),
            handler=lambda args, ctx: asyncio.sleep(0, result={"saved": args.note}),
        )
    )
    context = _context(session_factory)

    denied = await registry.execute("save_note", {"note": "hi"}, context)
    allowed = await registry.execute(
        "save_note", {"note": "hi"}, context, confirmed=True
    )

    assert denied.ok is False
    assert denied.error.code is ToolErrorCode.CONFIRMATION_REQUIRED
    assert allowed.ok is True
    assert allowed.data == {"saved": "hi"}


async def test_handler_errors_do_not_leak_internals(session_factory):
    async def boom(arguments, context):
        raise RuntimeError("secret database password")

    registry = ToolRegistry()
    registry.register(_spec("broken", handler=boom))

    result = await registry.execute(
        "broken", {"query": "phone"}, _context(session_factory)
    )

    assert result.ok is False
    assert result.error is not None
    assert result.error.code is ToolErrorCode.EXECUTION_FAILED
    assert "secret" not in result.error.message
    assert "password" not in result.error.message


async def test_tool_timeout_is_bounded(session_factory):
    async def slow(arguments, context):
        await asyncio.sleep(1)
        return {"late": True}

    registry = ToolRegistry()
    registry.register(
        _spec("slow", policy=ToolPolicy(timeout_seconds=0.01), handler=slow)
    )

    result = await registry.execute(
        "slow", {"query": "phone"}, _context(session_factory)
    )

    assert result.ok is False
    assert result.error.code is ToolErrorCode.TIMEOUT


async def test_oversized_result_is_truncated(session_factory):
    long_value = "x" * 10000
    registry = ToolRegistry()
    registry.register(
        _spec("big", handler=lambda args, ctx: asyncio.sleep(0, result=long_value))
    )

    result = await registry.execute(
        "big", {"query": "phone"}, _context(session_factory)
    )

    assert result.ok is True
    assert result.truncated is True
    assert len(result.data["preview"]) == 8000


def test_agent_disabled_by_default(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-that-is-at-least-32-chars")
    monkeypatch.delenv("AGENT_ENABLED", raising=False)

    assert Settings(_env_file=None).agent_enabled is False
