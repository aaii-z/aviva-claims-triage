from app.db.repository import ClaimRepository
from app.llm.client import StructuredLLM
from app.questions.llm import PROMPT_VERSION, SYSTEM_PROMPT
from app.questions.spec import Answer, QueryResult, QuerySpec

EXAMPLES = (
    '"Show P1 claims with an injury", "High-value claims with Hastings this morning", '
    '"How many uncertain claims per cause code?"'
)
GROUP_NAMES = {
    "band": "priority band",
    "status": "status",
    "cause_code": "cause code",
    "liability": "suggested liability",
    "tp_insurer": "third-party insurer",
    "hour": "hour received",
}


class QuestionService:
    """Free-text question -> LLM fills a QuerySpec -> our SQL runs it -> our code words it."""

    def __init__(self, repo: ClaimRepository, llm: StructuredLLM, feed_date: str) -> None:
        self._repo = repo
        self._llm = llm
        self._system = SYSTEM_PROMPT.format(feed_date=feed_date)

    async def ask(self, question: str) -> Answer:
        question = question.strip()
        spec, call = await self._llm.complete(
            purpose="question",
            prompt_version=PROMPT_VERSION,
            system=self._system,
            facts={"question": question},
            schema=QuerySpec,
        )
        self._repo.log_llm_call(call)
        if spec is None:
            return Answer(
                question=question,
                answer="Sorry, I could not interpret that question right now. "
                "Please try again or rephrase it.",
                spec=None,
                result=None,
            )
        if spec.unsupported:
            reason = (spec.unsupported_reason or "out of scope").rstrip(".")
            return Answer(
                question=question,
                answer=f"I can't answer that: {reason}. "
                f"I can search and count claims, for example: {EXAMPLES}.",
                spec=spec,
                result=None,
            )
        result = self._repo.query(spec)
        return Answer(question=question, answer=describe(spec, result), spec=spec, result=result)


def describe(spec: QuerySpec, result: QueryResult) -> str:
    """The answer text comes from the query result, never from the LLM, so numbers are real."""
    if result.total_matching == 0:
        return "No claims match."
    if result.groups:
        parts = [f"{g.key or 'not recorded'}: {_fmt(spec.metric, g.value)}" for g in result.groups]
        text = f"{_metric_name(spec.metric)} by {GROUP_NAMES[spec.group_by]}: {', '.join(parts)}."
    else:
        n = result.total_matching
        text = "1 claim matches." if n == 1 else f"{n} claims match."
        if spec.metric != "count":
            text += f" {_metric_name(spec.metric)}: {_fmt(spec.metric, result.aggregate)}."
    if spec.metric != "count":
        text += " Claims without a cost estimate are not included in cost figures."
    if not result.groups and result.total_matching > len(result.claims):
        text += f" Showing the first {len(result.claims)}."
    return text


def _metric_name(metric: str) -> str:
    return {
        "count": "Claims",
        "total_cost": "Total estimated cost",
        "avg_cost": "Average estimated cost",
    }[metric]


def _fmt(metric: str, value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.0f}" if metric == "count" else f"£{value:,.0f}"
