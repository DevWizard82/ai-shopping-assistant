"""Bounded LangGraph consumer agent."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.context import AgentContext
from app.agents.llm import LlmClient, LlmProviderError
from app.agents.prompts import SYSTEM_PROMPT
from app.agents.redaction import redact_json
from app.agents.tools.registry import (
    ToolErrorCode,
    ToolRegistry,
    ToolResult,
)

StepCallback = Callable[..., Awaitable[None]]


class AgentState(TypedDict):
    messages: list[dict[str, Any]]
    pending_calls: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    steps: int
    tool_counts: dict[str, int]
    answer: str | None
    limitations: list[str]
    input_tokens: int | None
    output_tokens: int | None
    model_name: str | None


@dataclass(frozen=True)
class GraphOutcome:
    answer: str
    evidence: list[dict[str, Any]]
    product_ids: list[str]
    limitations: list[str]
    input_tokens: int | None
    output_tokens: int | None
    model_name: str | None


@dataclass(frozen=True)
class GraphLimits:
    max_steps: int = 8
    total_timeout_seconds: float = 60.0


def _tool_definitions(registry: ToolRegistry, context: AgentContext) -> list[dict]:
    definitions = []
    for spec in registry.tools_for(context.role):
        if spec.name == "discover_products":
            continue
        contract = spec.public_contract(context.role)
        if contract is None:
            continue
        definitions.append({
            "type": "function",
            "function": {
                "name": contract["name"],
                "description": contract["description"],
                "parameters": contract["input_schema"],
            },
        })
    return definitions


def _add_tokens(current: int | None, added: int | None) -> int | None:
    if added is None:
        return current
    return added if current is None else current + added


def _extract_product_ids(evidence: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value not in found:
            found.append(value)

    for item in evidence:
        name = item.get("tool_name")
        data = item.get("result")
        if name == "search_catalogue" and isinstance(data, dict):
            for product in data.get("items", []):
                if isinstance(product, dict):
                    add(product.get("id"))
        elif name in {"get_product", "get_normalized_product"} and isinstance(
            data, dict
        ):
            add(data.get("id"))
        elif name == "search_listings" and isinstance(data, list):
            for listing in data:
                if isinstance(listing, dict):
                    add(listing.get("product_id"))
        elif name == "discover_products" and isinstance(data, dict):
            for result in data.get("results", []):
                if isinstance(result, dict):
                    add(result.get("product_id"))
        elif name == "get_product_offers" and isinstance(item.get("arguments"), dict):
            add(item["arguments"].get("product_id"))
        elif name == "match_products" and isinstance(item.get("arguments"), dict):
            add(item["arguments"].get("left_product_id"))
            add(item["arguments"].get("right_product_id"))
        elif name in {
            "get_price_statistics",
            "compare_product_offers",
            "evaluate_product_deal",
            "get_landed_cost_estimate",
            "get_landed_cost_insight",
        } and isinstance(data, dict):
            add(data.get("product_id"))
    return found


def build_agent_graph(
    *,
    llm: LlmClient,
    registry: ToolRegistry,
    context: AgentContext,
    record_step: StepCallback,
    limits: GraphLimits,
    history: list[dict[str, Any]] | None = None,
):
    tool_defs = _tool_definitions(registry, context)

    async def call_llm(state: AgentState) -> dict[str, Any]:
        steps = state["steps"] + 1
        messages = list(state["messages"])
        started = time.perf_counter()
        try:
            response = await llm.complete(messages, tool_defs)
        except Exception as exc:
            await record_step(
                kind="llm",
                status="failed",
                tool_name=None,
                tool_call_id=None,
                arguments={
                    "model": llm.model,
                    "message_count": len(messages),
                    "tool_count": len(tool_defs),
                },
                result_summary=None,
                error={"code": "provider_error", "message": "LLM request failed."},
                latency_ms=int((time.perf_counter() - started) * 1000),
                input_tokens=None,
                output_tokens=None,
            )
            raise LlmProviderError() from exc

        latency_ms = int((time.perf_counter() - started) * 1000)
        pending = [
            {
                "id": call.id,
                "name": call.name,
                "arguments": call.arguments,
                "raw_arguments": call.raw_arguments,
            }
            for call in response.tool_calls
        ]
        assistant_message: dict[str, Any] = {
            "role": "assistant",
            "content": response.content,
        }
        if pending:
            assistant_message["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": call["name"],
                        "arguments": call["raw_arguments"]
                        or json.dumps(call["arguments"] or {}),
                    },
                }
                for call in pending
            ]
        messages.append(assistant_message)

        limitations = list(state["limitations"])
        answer = response.content
        if pending and steps >= limits.max_steps:
            limitations.append("step_limit_reached")
            if not answer:
                answer = (
                    "I could not finish this research within the allowed steps. "
                    "Please narrow the request."
                )
            pending = []

        await record_step(
            kind="llm",
            status="completed",
            tool_name=None,
            tool_call_id=None,
            arguments={
                "model": llm.model,
                "message_count": len(messages) - 1,
                "tool_count": len(tool_defs),
            },
            result_summary={
                "has_content": bool(response.content),
                "tool_calls": [call["name"] for call in pending],
            },
            error=None,
            latency_ms=latency_ms,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
        )

        return {
            "messages": messages,
            "pending_calls": pending,
            "steps": steps,
            "answer": answer if not pending else None,
            "limitations": limitations,
            "input_tokens": _add_tokens(
                state["input_tokens"], response.input_tokens
            ),
            "output_tokens": _add_tokens(
                state["output_tokens"], response.output_tokens
            ),
            "model_name": response.model_name or llm.model,
        }

    async def dispatch_tools(state: AgentState) -> dict[str, Any]:
        messages = list(state["messages"])
        evidence = list(state["evidence"])
        counts = dict(state["tool_counts"])

        for call in state["pending_calls"]:
            name = call["name"]
            call_id = call["id"]
            arguments = call["arguments"]
            raw_arguments = call["raw_arguments"]
            started = time.perf_counter()
            try:
                spec = registry.get(name)
            except LookupError:
                spec = None

            if spec is not None and counts.get(name, 0) >= spec.policy.max_calls_per_run:
                result = ToolResult.failure(
                    name,
                    ToolErrorCode.CALL_BUDGET_EXCEEDED,
                    "Tool call budget for this run has been reached.",
                )
            else:
                if spec is not None:
                    counts[name] = counts.get(name, 0) + 1
                raw_result = await registry.execute(
                    name,
                    arguments if isinstance(arguments, dict) else raw_arguments,
                    context,
                    confirmed=(
                        name == "discover_products"
                        and context.retailer_discovery_authorized
                    ),
                )
                result = (
                    raw_result
                    if isinstance(raw_result, ToolResult)
                    else ToolResult.model_validate(raw_result)
                )
            latency_ms = int((time.perf_counter() - started) * 1000)

            summary = result.model_dump(mode="json")
            safe_arguments = (
                redact_json(arguments)
                if isinstance(arguments, dict)
                else {"raw_arguments": raw_arguments[:500]}
            )
            await record_step(
                kind="tool",
                status="completed" if result.ok else "failed",
                tool_name=name,
                tool_call_id=call_id,
                arguments=safe_arguments,
                result_summary=summary,
                error=result.error.model_dump(mode="json")
                if result.error is not None
                else None,
                latency_ms=latency_ms,
                input_tokens=None,
                output_tokens=None,
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(summary, default=str),
                }
            )
            evidence.append(
                {
                    "tool_name": name,
                    "tool_call_id": call_id,
                    "ok": result.ok,
                    "arguments": safe_arguments
                    if isinstance(arguments, dict)
                    else None,
                    "result": result.data,
                    "error_code": result.error.code.value
                    if result.error is not None
                    else None,
                }
            )

        return {
            "messages": messages,
            "pending_calls": [],
            "evidence": evidence,
            "tool_counts": counts,
        }

    def route_after_llm(state: AgentState) -> str:
        return "dispatch" if state["pending_calls"] else END

    builder = StateGraph(AgentState)
    builder.add_node("llm", call_llm)
    builder.add_node("dispatch", dispatch_tools)
    builder.add_conditional_edges(
        START,
        lambda state: "dispatch" if state["pending_calls"] else "llm",
        {"dispatch": "dispatch", "llm": "llm"},
    )
    builder.add_conditional_edges("llm", route_after_llm, {"dispatch": "dispatch", END: END})
    builder.add_edge("dispatch", "llm")
    graph = builder.compile()

    async def run(query: str) -> GraphOutcome:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
        ]
        if history:
            for item in history:
                role = item.get("role")
                content = item.get("content")
                if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
                    messages.append({"role": role, "content": content[:4000]})
        messages.append({"role": "user", "content": query})
        pending_calls: list[dict[str, Any]] = []
        if (
            context.retailer_discovery_authorized
            and any(
                spec.name == "discover_products"
                for spec in registry.tools_for(context.role)
            )
        ):
            call_id = f"server-discovery-{context.run_id}"
            messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": "discover_products",
                                "arguments": "{}",
                            },
                        }
                    ],
                }
            )
            pending_calls.append(
                {
                    "id": call_id,
                    "name": "discover_products",
                    "arguments": {},
                    "raw_arguments": "{}",
                }
            )
        initial: AgentState = {
            "messages": messages,
            "pending_calls": pending_calls,
            "evidence": [],
            "steps": 0,
            "tool_counts": {},
            "answer": None,
            "limitations": [],
            "input_tokens": None,
            "output_tokens": None,
            "model_name": None,
        }
        final = await asyncio.wait_for(
            graph.ainvoke(
                initial,
                config={"recursion_limit": limits.max_steps * 3 + 5},
            ),
            timeout=limits.total_timeout_seconds,
        )
        answer = final.get("answer") or ""
        return GraphOutcome(
            answer=answer,
            evidence=final.get("evidence", []),
            product_ids=_extract_product_ids(final.get("evidence", [])),
            limitations=final.get("limitations", []),
            input_tokens=final.get("input_tokens"),
            output_tokens=final.get("output_tokens"),
            model_name=final.get("model_name"),
        )

    return run
