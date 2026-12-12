from langgraph.graph.state import CompiledStateGraph

from app.db.repository import ClaimRepository
from app.domain.models import Claim
from app.realtime.hub import ConnectionHub
from app.triage.graph import run_triage


class TriageService:
    """Runs the triage graph for a claim, stores the result and tells the dashboards."""

    def __init__(
        self, repo: ClaimRepository, hub: ConnectionHub, graph: CompiledStateGraph
    ) -> None:
        self._repo = repo
        self._hub = hub
        self._graph = graph

    async def triage(self, claim: Claim) -> None:
        assessment, call = await run_triage(self._graph, claim)
        self._repo.save_assessment(assessment, call)
        summary = self._repo.get_summary(claim.claim_id)
        assert summary is not None
        await self._hub.broadcast(
            {
                "type": "claim.updated",
                "claim_id": claim.claim_id,
                "data": summary.model_dump(mode="json"),
            }
        )
