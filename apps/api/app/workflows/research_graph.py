import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.logging import get_logger
from app.models.research import ResearchRun, ResearchStatus, ResearchTask, TraceEvent
from app.agents.supervisor import SupervisorAgent
from app.agents.planner import PlannerAgent
from app.agents.web_researcher import WebResearcherAgent
from app.agents.academic_researcher import AcademicResearcherAgent
from app.agents.data_researcher import DataResearcherAgent
from app.agents.source_verifier import SourceVerifierAgent
from app.agents.evidence_analyst import EvidenceAnalystAgent
from app.agents.report_writer import ReportWriterAgent
from app.agents.critic import CriticAgent

logger = get_logger(__name__)


class ResearchState(BaseModel):
    """State for the research workflow."""
    run_id: UUID
    question: str
    mode: str
    config: Dict[str, Any]
    plan: Optional[Dict[str, Any]] = None
    tasks: List[Dict[str, Any]] = Field(default_factory=list)
    current_stage: str = "planning"
    progress: float = 0.0
    budget_usage: Dict[str, Any] = Field(default_factory=dict)
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    claims: List[Dict[str, Any]] = Field(default_factory=list)
    report: Optional[Dict[str, Any]] = None
    evaluation: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    revision_count: int = 0


async def run_research_workflow(run_id: str, db) -> None:
    """Run the complete research workflow using LangGraph."""
    run_uuid = UUID(run_id)

    # Get initial run data
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_uuid)
    )
    run = result.scalar_one_or_none()

    if not run:
        logger.error(f"Run {run_id} not found")
        return

    # Initialize state
    initial_state = ResearchState(
        run_id=run_uuid,
        question=run.question,
        mode=run.mode,
        config=run.config,
    )

    # Build the workflow graph
    workflow = build_research_workflow()

    # Run the workflow
    try:
        async for event in workflow.astream(initial_state.model_dump(), config={"run_id": run_id}):
            # Process each step and update database
            await process_workflow_event(run_uuid, event, db)

    except Exception as e:
        logger.exception(f"Workflow execution failed: {e}")
        # Update run with error
        run.status = ResearchStatus.FAILED
        run.error = str(e)
        run.completed_at = datetime.now(timezone.utc)
        await db.commit()
        raise


def build_research_workflow() -> StateGraph:
    """Build the LangGraph workflow for research."""
    workflow = StateGraph(ResearchState)

    # Add nodes for each agent
    workflow.add_node("planner", planner_node)
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("web_researcher", web_researcher_node)
    workflow.add_node("academic_researcher", academic_researcher_node)
    workflow.add_node("data_researcher", data_researcher_node)
    workflow.add_node("source_verifier", source_verifier_node)
    workflow.add_node("evidence_analyst", evidence_analyst_node)
    workflow.add_node("report_writer", report_writer_node)
    workflow.add_node("critic", critic_node)
    workflow.add_node("revise", revise_node)

    # Define edges
    workflow.set_entry_point("planner")

    workflow.add_edge("planner", "supervisor")
    workflow.add_conditional_edges(
        "supervisor",
        route_research_tasks,
        {
            "web_researcher": "web_researcher",
            "academic_researcher": "academic_researcher",
            "data_researcher": "data_researcher",
            "verify": "source_verifier",
            "synthesize": "evidence_analyst",
            "write": "report_writer",
            "evaluate": "critic",
            "end": END,
        }
    )

    # Research agents loop back to supervisor
    workflow.add_edge("web_researcher", "supervisor")
    workflow.add_edge("academic_researcher", "supervisor")
    workflow.add_edge("data_researcher", "supervisor")

    # Verification and synthesis
    workflow.add_edge("source_verifier", "supervisor")
    workflow.add_edge("evidence_analyst", "supervisor")

    # Writing and evaluation
    workflow.add_edge("report_writer", "critic")
    workflow.add_conditional_edges(
        "critic",
        route_after_critic,
        {
            "revise": "revise",
            "complete": END,
        }
    )
    workflow.add_edge("revise", "report_writer")

    return workflow.compile()


async def planner_node(state: ResearchState) -> ResearchState:
    """Execute the planner agent."""
    logger.info("Executing planner agent", run_id=str(state.run_id))

    planner = PlannerAgent()
    plan = await planner.execute(
        question=state.question,
        mode=state.mode,
        config=state.config,
    )

    state.plan = plan.model_dump()
    state.current_stage = "planning"
    state.progress = 0.1

    # Create task records in database
    # This would be done via a database update

    return state


async def supervisor_node(state: ResearchState) -> ResearchState:
    """Execute the supervisor agent to coordinate workflow."""
    logger.info("Executing supervisor agent", run_id=str(state.run_id))

    supervisor = SupervisorAgent()
    decision = await supervisor.execute(
        state=state,
        plan=state.plan,
        completed_tasks=[t for t in state.tasks if t.get("status") == "completed"],
    )

    state.current_stage = decision.next_stage
    state.progress = decision.progress

    # Store the routing decision for conditional edges
    state.__dict__["_routing"] = decision

    return state


async def web_researcher_node(state: ResearchState) -> ResearchState:
    """Execute the web researcher agent."""
    logger.info("Executing web researcher agent", run_id=str(state.run_id))

    researcher = WebResearcherAgent()
    results = await researcher.execute(
        tasks=[t for t in state.tasks if t.get("agent_type") == "web_researcher" and t.get("status") == "pending"],
        config=state.config,
    )

    state.sources.extend(results.get("sources", []))
    state.tasks = results.get("tasks", state.tasks)

    return state


async def academic_researcher_node(state: ResearchState) -> ResearchState:
    """Execute the academic researcher agent."""
    logger.info("Executing academic researcher agent", run_id=str(state.run_id))

    researcher = AcademicResearcherAgent()
    results = await researcher.execute(
        tasks=[t for t in state.tasks if t.get("agent_type") == "academic_researcher" and t.get("status") == "pending"],
        config=state.config,
    )

    state.sources.extend(results.get("sources", []))
    state.tasks = results.get("tasks", state.tasks)

    return state


async def data_researcher_node(state: ResearchState) -> ResearchState:
    """Execute the data researcher agent."""
    logger.info("Executing data researcher agent", run_id=str(state.run_id))

    researcher = DataResearcherAgent()
    results = await researcher.execute(
        tasks=[t for t in state.tasks if t.get("agent_type") == "data_researcher" and t.get("status") == "pending"],
        config=state.config,
    )

    state.sources.extend(results.get("sources", []))
    state.tasks = results.get("tasks", state.tasks)

    return state


async def source_verifier_node(state: ResearchState) -> ResearchState:
    """Execute the source verifier agent."""
    logger.info("Executing source verifier agent", run_id=str(state.run_id))

    verifier = SourceVerifierAgent()
    results = await verifier.execute(
        sources=state.sources,
        config=state.config,
    )

    state.sources = results.get("sources", state.sources)
    state.evidence.extend(results.get("evidence", []))

    return state


async def evidence_analyst_node(state: ResearchState) -> ResearchState:
    """Execute the evidence analyst agent."""
    logger.info("Executing evidence analyst agent", run_id=str(state.run_id))

    analyst = EvidenceAnalystAgent()
    results = await analyst.execute(
        evidence=state.evidence,
        sources=state.sources,
        config=state.config,
    )

    state.evidence = results.get("evidence", state.evidence)
    state.claims.extend(results.get("claims", []))

    return state


async def report_writer_node(state: ResearchState) -> ResearchState:
    """Execute the report writer agent."""
    logger.info("Executing report writer agent", run_id=str(state.run_id))

    writer = ReportWriterAgent()
    report = await writer.execute(
        question=state.question,
        plan=state.plan,
        claims=state.claims,
        evidence=state.evidence,
        sources=state.sources,
        config=state.config,
    )

    state.report = report.model_dump()
    state.current_stage = "writing"
    state.progress = 0.9

    return state


async def critic_node(state: ResearchState) -> ResearchState:
    """Execute the critic/evaluator agent."""
    logger.info("Executing critic agent", run_id=str(state.run_id))

    critic = CriticAgent()
    evaluation = await critic.execute(
        question=state.question,
        plan=state.plan,
        report=state.report,
        claims=state.claims,
        evidence=state.evidence,
        sources=state.sources,
        config=state.config,
    )

    state.evaluation = evaluation.model_dump()
    state.current_stage = "evaluating"
    state.progress = 0.95

    # Store evaluation for routing
    state.__dict__["_evaluation"] = evaluation

    return state


async def revise_node(state: ResearchState) -> ResearchState:
    """Execute revision based on critic feedback."""
    logger.info("Executing revision", run_id=str(state.run_id), revision=state.revision_count + 1)

    state.revision_count += 1
    state.current_stage = "revising"

    # The actual revision would be handled by the report writer with critic feedback
    # This node just increments the counter and routes back

    return state


def route_research_tasks(state: ResearchState) -> str:
    """Route to the next research task based on supervisor decision."""
    routing = state.__dict__.get("_routing")
    if routing:
        return routing.next_agent
    return "end"


def route_after_critic(state: ResearchState) -> str:
    """Route after critic evaluation."""
    evaluation = state.__dict__.get("_evaluation")
    if evaluation and evaluation.needs_revision and state.revision_count < state.config.get("max_report_revisions", 2):
        return "revise"
    return "complete"


async def process_workflow_event(run_uuid: UUID, event: Dict[str, Any], db) -> None:
    """Process a workflow event and update the database."""
    # This would update the research run with progress, stage, etc.
    # Implementation depends on the event structure from LangGraph
    pass


# Import select for database queries
from sqlalchemy import select