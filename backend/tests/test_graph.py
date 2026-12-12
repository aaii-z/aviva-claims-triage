import asyncio

from app.domain.models import CauseCode, Liability, Suggestion
from app.triage.graph import build_graph, run_triage
from app.triage.llm import (
    FakeClassifier,
    LiveClassifier,
    LLMCall,
    ReplayClassifier,
    cache_key,
    llm_facts,
)
from tests.helpers import plain_claim


def triage(claim, classifier=None):
    return asyncio.run(run_triage(build_graph(classifier or FakeClassifier()), claim))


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
    assessment, call = triage(plain_claim(records[9]), FakeClassifier(lambda facts: None))
    assert assessment.source == "rules_fallback"
    assert assessment.suggestion.cause_code is CauseCode.MALICIOUS_HIT_AND_RUN
    assert assessment.uncertain is True
    assert "LLM_FAILED" in {f.code for f in assessment.flags}
    assert call.outcome == "error"


def test_invalid_text_skips_the_llm(records):
    def must_not_be_called(facts):
        raise AssertionError("LLM called for an invalid record")

    claim = plain_claim(records[0], **{"incident.circumstances_text": "   "})
    assessment, call = triage(claim, FakeClassifier(must_not_be_called))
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
    assessment, _ = triage(plain_claim(records[9]), FakeClassifier(lambda facts: other))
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
    live = LiveClassifier("unused-key", "some/model", tmp_path)
    live._save(facts, output, LLMCall("some/model", "v", 0, "ok", 10, 5))
    suggestion, call = asyncio.run(ReplayClassifier("some/model", tmp_path).classify(facts))
    assert suggestion.cause_code is CauseCode.MALICIOUS_HIT_AND_RUN
    assert (call.outcome, call.input_tokens, call.cost_usd) == ("replayed", 10, 0)

    other_model = ReplayClassifier("other/model", tmp_path)
    suggestion, call = asyncio.run(other_model.classify(facts))
    assert suggestion is None and call.outcome == "cache_miss"
    assert cache_key("some/model", facts) != cache_key("other/model", facts)
