"""Model interface. Local (Ollama) and frontier models sit behind the same API.

Tests use ScriptedModel, so CI never calls a paid API.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Action:
    """One proposed step: either a tool call or a final answer."""

    tool: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    final: str | None = None

    @property
    def is_final(self) -> bool:
        return self.tool is None

    def key(self) -> str:
        """Canonical form, used to compare proposals (e.g. sample agreement)."""
        if self.is_final:
            return "FINAL"
        return f"{self.tool}:{json.dumps(self.args, sort_keys=True)}"


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    latency_ms: float = 0.0


@dataclass(frozen=True)
class Proposal:
    action: Action
    usage: Usage = Usage()
    logprob: float | None = None  # mean token log-prob if the backend exposes it


class Model(Protocol):
    name: str

    def propose(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Proposal: ...


class ScriptedModel:
    """Returns a fixed sequence of actions. For tests and demos."""

    def __init__(self, actions: list[Action], name: str = "scripted", cost_per_call: float = 0.0):
        self._actions = list(actions)
        self.name = name
        self.cost_per_call = cost_per_call
        self.calls = 0

    def propose(self, messages, tools) -> Proposal:
        action = self._actions[self.calls] if self.calls < len(self._actions) else Action(final="")
        self.calls += 1
        return Proposal(action, Usage(cost=self.cost_per_call))


class LiteLLMModel:
    """Any model LiteLLM supports, e.g. "ollama_chat/qwen2.5:7b" or a frontier API model.

    Requires: pip install -e ".[llm]"  and API keys in .env (never in git).
    """

    def __init__(self, model: str, temperature: float = 0.0, **kwargs: Any):
        self.name = model
        self.temperature = temperature
        self.kwargs = kwargs

    def propose(self, messages, tools) -> Proposal:
        import litellm  # optional dependency

        t0 = time.perf_counter()
        resp = litellm.completion(
            model=self.name,
            messages=messages,
            tools=tools,
            **({} if self.name.startswith("anthropic/") else {"temperature": self.temperature}),
            **self.kwargs,
        )
        latency = (time.perf_counter() - t0) * 1000
        msg = resp.choices[0].message
        calls = getattr(msg, "tool_calls", None) or []
        if calls:
            call = calls[0]
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"__unparseable__": call.function.arguments}
            action = Action(tool=call.function.name, args=args)
        else:
            action = Action(final=msg.content or "")
        try:
            cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
        except Exception:  # local models have no price; treat as free
            cost = 0.0
        usage = getattr(resp, "usage", None)
        return Proposal(
            action,
            Usage(
                input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                cost=cost,
                latency_ms=latency,
            ),
        )
