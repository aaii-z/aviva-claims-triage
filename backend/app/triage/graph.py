"""The triage workflow as a LangGraph graph.

START -> validate -ok-> rules -> llm_classify -ok-> cross_check -> score -> END
            |                          '-failed-> fallback -'        ^
            '-invalid (no usable text) -------------------------------'

A workflow, not an agent: the path is fixed, so every claim is handled the same,
auditable way. The LLM does one job inside one node.
"""

import asyncio
import operator
from typing import Annotated, Literal, TypedDict

from langfuse import propagate_attributes
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.domain.models import Assessment, Claim, Flag, Priority, Suggestion
from app.llm.client import LLMCall, StructuredLLM
from app.triage.checks import cross_checks, data_checks, is_uncertain, text_problem
from app.triage.llm import PROMPT_VERSION, classify, llm_facts
from app.triage.priority import score_priority
from app.triage.rules import rules_suggestion


class TriageState(TypedDict, total=False):
    claim: Claim
    rules_guess: Suggestion | None
    suggestion: Suggestion | None
    source: Literal["llm", "rules_fallback", "none"]
    llm_call: LLMCall | None
    uncertain: bool
    priority: Priority
    # Reducers: each node appends; nothing a previous node wrote is lost.
    flags: Annotated[list[Flag], operator.add]
    trace: Annotated[list[str], operator.add]


def validate_node(state: TriageState) -> dict:
    claim = state["claim"]
    flags = data_checks(claim)
    problem = text_problem(claim)
    if problem:
        flags.append(problem)
    codes = ", ".join(f.code for f in flags) or "none"
    return {"flags": flags, "trace": [f"validate: flags {codes}"]}


def after_validate(state: TriageState) -> str:
    return "invalid" if any(f.code == "INVALID_TEXT" for f in state["flags"]) else "ok"


def rules_node(state: TriageState) -> dict:
    guess = rules_suggestion(state["claim"].incident.circumstances_text)
    line = f"rules: {guess.cause_code} / {guess.liability}" if guess else "rules: no keyword match"
    return {"rules_guess": guess, "trace": [line]}


def make_llm_node(llm: StructuredLLM):
    async def llm_classify_node(state: TriageState) -> dict:
        suggestion, call = await classify(llm, llm_facts(state["claim"]))
        if suggestion:
            line = (
                f"llm_classify ({call.model}): {suggestion.cause_code} / {suggestion.liability}"
                f", confidence {suggestion.confidence:.2f}"
            )
            return {"suggestion": suggestion, "source": "llm", "llm_call": call, "trace": [line]}
        return {"llm_call": call, "trace": [f"llm_classify: {call.outcome} {call.error or ''}"]}

    return llm_classify_node


def after_llm(state: TriageState) -> str:
    return "ok" if state.get("suggestion") else "failed"


def fallback_node(state: TriageState) -> dict:
    guess = state.get("rules_guess")
    flag = Flag(code="LLM_FAILED", message="Model unavailable or invalid: keyword rules used.")
    return {
        "suggestion": guess,
        "source": "rules_fallback" if guess else "none",
        "flags": [flag],
        "trace": ["fallback: using keyword rules" if guess else "fallback: no suggestion"],
    }


def cross_check_node(state: TriageState) -> dict:
    suggestion = state.get("suggestion")
    new_flags = []
    if suggestion:
        new_flags = cross_checks(
            state["claim"], suggestion, state.get("rules_guess"), state.get("source") == "llm"
        )
    uncertain = suggestion is None or is_uncertain(state["flags"] + new_flags)
    codes = ", ".join(f.code for f in new_flags) or "none"
    return {
        "flags": new_flags,
        "uncertain": uncertain,
        "trace": [f"cross_check: flags {codes}; uncertain={uncertain}"],
    }


def score_node(state: TriageState) -> dict:
    suggestion = state.get("suggestion")
    uncertain = state.get("uncertain", True)  # the invalid path skips cross_check
    priority = score_priority(
        state["claim"], suggestion.cause_code if suggestion else None, uncertain
    )
    return {
        "uncertain": uncertain,
        "priority": priority,
        "trace": [f"score: {priority.score} -> {priority.band}"],
    }


def build_graph(llm: StructuredLLM) -> CompiledStateGraph:
    g = StateGraph(TriageState)
    g.add_node("validate", validate_node)
    g.add_node("rules", rules_node)
    g.add_node("llm_classify", make_llm_node(llm))
    g.add_node("fallback", fallback_node)
    g.add_node("cross_check", cross_check_node)
    g.add_node("score", score_node)

    g.add_edge(START, "validate")
    g.add_conditional_edges("validate", after_validate, {"ok": "rules", "invalid": "score"})
    g.add_edge("rules", "llm_classify")
    g.add_conditional_edges("llm_classify", after_llm, {"ok": "cross_check", "failed": "fallback"})
    g.add_edge("fallback", "cross_check")
    g.add_edge("cross_check", "score")
    g.add_edge("score", END)
    return g.compile()


async def run_triage(graph: CompiledStateGraph, claim: Claim) -> tuple[Assessment, LLMCall | None]:
    async def invoke() -> dict:
        # Langfuse: name and claim id on every span, not only the root (a no-op without keys).
        with propagate_attributes(trace_name="triage", metadata={"claim_id": claim.claim_id}):
            return await graph.ainvoke({"claim": claim, "flags": [], "trace": []})

    # Own task = own context copy, so tracing context never leaks from one claim into the next.
    state = await asyncio.create_task(invoke())
    call = state.get("llm_call")
    assessment = Assessment(
        claim_id=claim.claim_id,
        suggestion=state.get("suggestion"),
        source=state.get("source", "none"),
        uncertain=state["uncertain"],
        flags=state["flags"],
        priority=state["priority"],
        model=call.model if call else None,
        prompt_version=PROMPT_VERSION if call else None,
        trace=state["trace"],
    )
    return assessment, call
