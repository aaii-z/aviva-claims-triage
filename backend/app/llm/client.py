"""One structured-output LLM client, shared by triage and the question box.

Callers own their prompt and output schema; this module owns calling the model, logging
cost and latency, and the replay cache. Three interchangeable implementations:
- LiveLLM calls the model through OpenRouter and saves each reply to a cache.
- ReplayLLM answers from that cache, so a demo works with no network.
- FakeLLM is deterministic, for tests.
"""

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

from openai import APIError, AsyncOpenAI
from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMCall:
    purpose: str  # 'classify' or 'question'
    model: str
    prompt_version: str
    latency_ms: int
    outcome: str  # 'ok', 'invalid_output', 'error', 'replayed', 'cache_miss'
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None


class StructuredLLM(Protocol):
    model: str

    async def complete(
        self, *, purpose: str, prompt_version: str, system: str, facts: dict, schema: type[T]
    ) -> tuple[T | None, LLMCall]: ...


def user_message(facts: dict) -> str:
    return "Input (JSON):\n" + json.dumps(facts, indent=1)


def cache_key(model: str, prompt_version: str, system: str, facts: dict) -> str:
    # The whole prompt is in the key, so any prompt change is a cache miss, not a stale answer.
    raw = json.dumps([model, prompt_version, system, facts], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


class LiveLLM:
    def __init__(self, api_key: str, model: str, cache_dir: Path, timeout_s: float = 30) -> None:
        self.model = model
        self._cache_dir = cache_dir
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            timeout=timeout_s,
            max_retries=1,
        )

    async def complete(
        self, *, purpose: str, prompt_version: str, system: str, facts: dict, schema: type[T]
    ) -> tuple[T | None, LLMCall]:
        start = time.perf_counter()
        call = LLMCall(purpose, self.model, prompt_version, latency_ms=0, outcome="ok")
        parsed = None
        try:
            response = await self._client.chat.completions.parse(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_message(facts)},
                ],
                response_format=schema,
                temperature=0,
                max_tokens=800,
            )
            if response.usage:
                call.input_tokens = response.usage.prompt_tokens
                call.output_tokens = response.usage.completion_tokens
                call.cost_usd = (response.usage.model_extra or {}).get("cost")
            parsed = response.choices[0].message.parsed
            if parsed is None:
                raise ValueError(response.choices[0].message.refusal or "no structured output")
            self._save(prompt_version, system, facts, parsed.model_dump(mode="json"), call)
        except APIError as err:
            call.outcome, call.error = "error", str(err)[:500]
        except (ValidationError, ValueError) as err:
            call.outcome, call.error = "invalid_output", str(err)[:500]
        except Exception as err:  # timeouts, network: callers must still get an answer
            log.exception("LLM call failed")
            call.outcome, call.error = "error", repr(err)[:500]
        call.latency_ms = int((time.perf_counter() - start) * 1000)
        return (parsed if call.outcome == "ok" else None), call

    def _save(
        self, prompt_version: str, system: str, facts: dict, output: dict, call: LLMCall
    ) -> None:
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "model": self.model,
            "prompt_version": prompt_version,
            "facts": facts,
            "output": output,
            "input_tokens": call.input_tokens,
            "output_tokens": call.output_tokens,
        }
        path = self._cache_dir / f"{cache_key(self.model, prompt_version, system, facts)}.json"
        path.write_text(json.dumps(entry, indent=1))


class ReplayLLM:
    def __init__(self, model: str, cache_dir: Path) -> None:
        self.model = model
        self._cache_dir = cache_dir

    async def complete(
        self, *, purpose: str, prompt_version: str, system: str, facts: dict, schema: type[T]
    ) -> tuple[T | None, LLMCall]:
        call = LLMCall(purpose, self.model, prompt_version, 0, "replayed", cost_usd=0)
        path = self._cache_dir / f"{cache_key(self.model, prompt_version, system, facts)}.json"
        if not path.exists():
            call.outcome, call.error = "cache_miss", "no saved reply for this input"
            return None, call
        entry = json.loads(path.read_text())
        call.input_tokens, call.output_tokens = entry["input_tokens"], entry["output_tokens"]
        try:
            return schema.model_validate(entry["output"]), call
        except ValidationError as err:
            call.outcome, call.error = "invalid_output", str(err)[:500]
            return None, call


class FakeLLM:
    """Deterministic stand-in. `answer(prompt_version, facts)` returns the output dict or None."""

    model = "fake"

    def __init__(self, answer: Callable[[str, dict], dict | None] | None = None) -> None:
        self._answer = answer or (lambda prompt_version, facts: None)

    async def complete(
        self, *, purpose: str, prompt_version: str, system: str, facts: dict, schema: type[T]
    ) -> tuple[T | None, LLMCall]:
        output = self._answer(prompt_version, facts)
        call = LLMCall(purpose, self.model, prompt_version, 0, "ok" if output else "error")
        return (schema.model_validate(output) if output else None), call
