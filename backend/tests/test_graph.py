import asyncio

from app.domain.models import CauseCode, Liability, Suggestion
from app.llm.client import FakeLLM, LiveLLM, LLMCall, ReplayLLM, cache_key
from app.llm.tracing import TracedLLM
from app.triage.graph import build_graph, run_triage
from app.triage.llm import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    LLMOutput,
    classify,
    fake_classify_answer,
    llm_facts,
)
from tests.helpers import plain_claim


def triage(claim, llm=None):
    return asyncio.run(run_triage(build_graph(llm or FakeLLM(fake_classify_answer)), claim))


def answer_with(fn):
    """A FakeLLM whose classify answer is fn(facts) -> Suggestion | None."""

    def answer(prompt_version, facts):
        s = fn(facts)
        return s.model_dump() if s else None

    return FakeLLM(answer)


def test_happy_path_uses_the_llm(records):
    claim = plain_claim(records[9])  # CLM-010: vandalism, no third party
    assessment, call = triage(claim)
    assert assessment.source == "llm"
    assert assessment.suggestion.cause_code is CauseCode.MALICIOUS_HIT_AND_RUN
    assert assessment.uncertain is False
    assert call.outcome == "ok"
    assert [line.split(":")[0].split(" ")[0] for line in assessment.trace] == [
        "validate",
        "rules",
        "llm_classify",
        "cross_check",
        "score",
    ]


def test_llm_failure_falls_back_to_rules(records):
    assessment, call = triage(plain_claim(records[9]), FakeLLM())
    assert assessment.source == "rules_fallback"
    assert assessment.suggestion.cause_code is CauseCode.MALICIOUS_HIT_AND_RUN
    assert assessment.uncertain is True
    assert "LLM_FAILED" in {f.code for f in assessment.flags}
    assert call.outcome == "error"


def test_invalid_text_skips_the_llm(records):
    def must_not_be_called(facts):
        raise AssertionError("LLM called for an invalid record")

    claim = plain_claim(records[0], **{"incident.circumstances_text": "   "})
    assessment, call = triage(claim, answer_with(must_not_be_called))
    assert call is None
    assert assessment.suggestion is None and assessment.source == "none"
    assert assessment.uncertain is True
    assert assessment.priority.score == 10  # only the "uncertain" points
    assert assessment.trace[-1].startswith("score")


def test_llm_disagreeing_with_rules_is_uncertain(records):
    other = Suggestion(
        cause_code=CauseCode.SIDE_SWIPE,
        liability=Liability.SPLIT,
        confidence=0.95,
        evidence=["vandalised"],
    )
    assessment, _ = triage(plain_claim(records[9]), answer_with(lambda facts: other))
    assert assessment.uncertain is True
    assert "RULES_DISAGREE" in {f.code for f in assessment.flags}
    assert "Liability suggestion is uncertain (+10)" in assessment.priority.reasons


def test_llm_sees_no_personal_data(records):
    facts = llm_facts(plain_claim(records[0]))
    assert set(facts) == {
        "circumstances_text",
        "damage_areas",
        "third_party_present",
        "third_party_vehicles",
        "police_reported",
    }


def test_replay_reads_what_live_saved(records, tmp_path):
    facts = llm_facts(plain_claim(records[9]))
    output = {
        "cause_code": "MALICIOUS_HIT_AND_RUN",
        "liability": "NON_FAULT",
        "confidence": 0.9,
        "evidence": ["vandalised overnight"],
        "rationale": "Vandalism.",
    }
    live = LiveLLM("unused-key", "some/model", tmp_path)
    live._save(
        PROMPT_VERSION,
        SYSTEM_PROMPT,
        facts,
        output,
        LLMCall("classify", "some/model", "v", 0, "ok", 10, 5),
    )
    suggestion, call = asyncio.run(classify(ReplayLLM("some/model", tmp_path), facts))
    assert suggestion.cause_code is CauseCode.MALICIOUS_HIT_AND_RUN
    assert (call.outcome, call.input_tokens, call.cost_usd) == ("replayed", 10, 0)

    suggestion, call = asyncio.run(classify(ReplayLLM("other/model", tmp_path), facts))
    assert suggestion is None and call.outcome == "cache_miss"


def test_cache_key_changes_with_model_prompt_and_facts():
    base = cache_key("m", "v1", "system", {"a": 1})
    assert base == cache_key("m", "v1", "system", {"a": 1})
    assert (
        len(
            {
                base,
                cache_key("m2", "v1", "system", {"a": 1}),
                cache_key("m", "v1", "system!", {"a": 1}),
                cache_key("m", "v1", "system", {"a": 2}),
            }
        )
        == 4
    )


def test_out_of_range_confidence_is_invalid_output(records):
    bad = {
        "cause_code": "REAR_END",
        "liability": "NON_FAULT",
        "confidence": 7,
        "evidence": [],
        "rationale": "",
    }
    suggestion, call = asyncio.run(classify(FakeLLM(lambda v, f: bad), {"circumstances_text": "x"}))
    assert suggestion is None and call.outcome == "invalid_output"
    assert LLMOutput.model_validate(bad)  # the API schema alone would have accepted it


def test_tracing_wrapper_changes_nothing(records, monkeypatch):
    # No Langfuse keys: the client is a no-op, and the wrapped LLM must give the same result.
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    claim = plain_claim(records[9])
    plain, _ = triage(claim)
    traced, call = triage(claim, TracedLLM(FakeLLM(fake_classify_answer)))
    assert traced == plain
    assert call.outcome == "ok"
