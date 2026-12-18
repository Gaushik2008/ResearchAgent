from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.main import app
from app.workflows.research_graph_v2 import build_research_workflow, finalize_node
from app.workflows.state import WorkflowStage, create_initial_state


def test_release_routes_and_graph() -> None:
    paths = app.openapi()["paths"]
    assert "/api/v1/settings/research" in paths
    assert paths["/api/v1/research"]["get"]["operationId"].startswith("list_research")
    assert "/api/v1/research/{run_id}/stream" in paths
    assert "/api/v1/readiness" in paths
    assert build_research_workflow() is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("evidence", "revision", "expected"),
    [(False, False, "partial"), (True, True, "partial"), (True, False, "completed")],
)
async def test_finalize_review(evidence: bool, revision: bool, expected: str) -> None:
    state = create_initial_state(uuid4(), "Test", "quick", {})
    state.current_stage = WorkflowStage.EVALUATING
    state.evaluation = SimpleNamespace(needs_revision=revision)
    state.draft_report = {"title": "Test"}
    state.report_ref = "test"
    state.verified_evidence = [{"id": "a"}] if evidence else []
    result = await finalize_node(state)
    assert result.current_stage == result.terminal_status == expected
