"""Optional Langfuse tracing, on only when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set.

Each claim becomes one trace: a span per graph node (LangChain callback) with the model call
as a generation inside it. Question-box calls become their own traces. Works in every LLM mode.
"""

from langfuse import get_client
from pydantic import BaseModel

from app.llm.client import LLMCall, StructuredLLM, T, user_message


class TracedLLM:
    """Wraps any StructuredLLM and records each call (prompt, output, tokens, cost)."""

    def __init__(self, inner: StructuredLLM) -> None:
        self._inner = inner
        self.model = inner.model

    async def complete(
        self, *, purpose: str, prompt_version: str, system: str, facts: dict, schema: type[T]
    ) -> tuple[T | None, LLMCall]:
        with get_client().start_as_current_observation(
            as_type="generation",
            name=purpose,
            model=self.model,
            input=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_message(facts)},
            ],
            metadata={"prompt_version": prompt_version},
        ) as generation:
            result, call = await self._inner.complete(
                purpose=purpose,
                prompt_version=prompt_version,
                system=system,
                facts=facts,
                schema=schema,
            )
            failed = call.outcome not in ("ok", "replayed")
            generation.update(
                output=result.model_dump(mode="json") if isinstance(result, BaseModel) else None,
                usage_details={"input": call.input_tokens or 0, "output": call.output_tokens or 0},
                cost_details={"total": call.cost_usd} if call.cost_usd is not None else None,
                metadata={"outcome": call.outcome, "latency_ms": call.latency_ms},
                level="ERROR" if failed else "DEFAULT",
                status_message=call.error,
            )
        return result, call
