"""Redaction for agent audit payloads."""

from __future__ import annotations

from typing import Any

REDACTED = "[REDACTED]"

_SENSITIVE_KEY_PARTS = (
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
)
_SENSITIVE_KEY_EXCEPTIONS = frozenset({"prompt_tokens", "completion_tokens", "input_tokens", "output_tokens", "token_count"})


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    if lowered in _SENSITIVE_KEY_EXCEPTIONS:
        return False
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def redact_json(value: Any) -> Any:
    """Return a JSON-safe copy with credential-like keys redacted."""
    if isinstance(value, dict):
        return {
            key: REDACTED if _is_sensitive_key(str(key)) else redact_json(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_json(item) for item in value]
    if isinstance(value, str):
        # Authorization bearer values embedded in free text.
        return _redact_text(value)
    return value


def _redact_text(value: str) -> str:
    lowered = value.lower()
    if "bearer " in lowered or "sk-" in lowered:
        return REDACTED
    return value
