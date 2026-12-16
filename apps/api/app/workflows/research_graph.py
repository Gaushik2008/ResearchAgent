from datetime import datetime, timezone

UTC = timezone.utc
from typing import Any
from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.pregel import Pregel
from langgraph.types import RunnableConfig
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.academic_researcher import AcademicResearcherAgent, AcademicResearcherInput
from app.agents.critic import CriticAgent, CriticInput
from app.agents.data_researcher import DataResearcherAgent, DataResearcherInput
from app.agents.evidence_analyst import EvidenceAnalystAgent, EvidenceAnalystInput
from app.agents.planner import PlannerAgent, PlannerInput
from app.agents.report_writer import ReportWriterAgent, ReportWriterInput
from app.agents.source_verifier import SourceVerifierAgent, SourceVerifierInput
from app.agents.supervisor import SupervisorAgent, SupervisorInput
from app.agents.web_researcher import WebResearcherAgent, WebResearcherInput
from app.core.logging import get_logger
from app.models.research import ResearchRun, ResearchStatus

logger = get_logger(__name__)


class ResearchState(BaseModel):
    """State for the research workflow."""
    run_id: UUID
    question: str
    mode: str
    config: dict[str, Any]
    plan: dict[str, Any] | None = None
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    current_stage: str = "planning"
    progress: float = 0.0
    budget_usage: dict[str, Any] = Field(default_factory=dict)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    claims: list[dict[str, Any]] = Field(default_factory=list)
    report: dict[str, Any] | None = None
    evaluation: dict[str, Any] | None = None
    error: str | None = None
    revision_count: int = 0


async def run_research_workflow(run_id: str, db: AsyncSession) -> None:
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
        config = RunnableConfig(configurable={"run_id": run_id})
        async for event in workflow.astream(initial_state.model_dump(), config=config):
            # Process each step and update database
            await process_workflow_event(run_uuid, event, db)

    except Exception as e:
        logger.exception(f"Workflow execution failed: {e}")
        # Update run with error
        run.status = ResearchStatus.FAILED
        run.error = str(e)
        run.completed_at = datetime.now(UTC)
        await db.commit()
        raise


def build_research_workflow() -> Pregel:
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
    plan = await planner.execute(PlannerInput(
        question=state.question,
        mode=state.mode,
        config=state.config,
    ))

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
    result = await supervisor.execute(SupervisorInput(
        state=state.model_dump(),
        plan=state.plan,
        completed_tasks=[t for t in state.tasks if t.get("status") == "completed"],
    ))
    decision = result.output
    if decision is None:
        raise RuntimeError("Supervisor agent returned no output")

    state.current_stage = decision.next_stage
    state.progress = decision.progress

    # Store the routing decision for conditional edges
    state.__dict__["routing"] = decision

    return state


async def web_researcher_node(state: ResearchState) -> ResearchState:
    """Execute the web researcher agent."""
    logger.info("Executing web researcher agent", run_id=str(state.run_id))

    researcher = WebResearcherAgent()
    result = await researcher.execute(WebResearcherInput(
        tasks=[t for t in state.tasks if t.get("agent_type") == "web_researcher" and t.get("status") == "pending"],
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Web researcher agent returned no output")

    state.sources.extend(output.sources)
    state.tasks = output.tasks

    return state


async def academic_researcher_node(state: ResearchState) -> ResearchState:
    """Execute the academic researcher agent."""
    logger.info("Executing academic researcher agent", run_id=str(state.run_id))

    researcher = AcademicResearcherAgent()
    result = await researcher.execute(AcademicResearcherInput(
        tasks=[t for t in state.tasks if t.get("agent_type") == "academic_researcher" and t.get("status") == "pending"],
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Academic researcher agent returned no output")

    state.sources.extend(output.sources)
    state.tasks = output.tasks

    return state


async def data_researcher_node(state: ResearchState) -> ResearchState:
    """Execute the data researcher agent."""
    logger.info("Executing data researcher agent", run_id=str(state.run_id))

    researcher = DataResearcherAgent()
    result = await researcher.execute(DataResearcherInput(
        tasks=[t for t in state.tasks if t.get("agent_type") == "data_researcher" and t.get("status") == "pending"],
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Data researcher agent returned no output")

    state.sources.extend(output.sources)
    state.tasks = output.tasks

    return state


async def source_verifier_node(state: ResearchState) -> ResearchState:
    """Execute the source verifier agent."""
    logger.info("Executing source verifier agent", run_id=str(state.run_id))

    verifier = SourceVerifierAgent()
    result = await verifier.execute(SourceVerifierInput(
        sources=state.sources,
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Source verifier agent returned no output")

    state.sources = output.sources
    state.evidence.extend(output.evidence)

    return state


async def evidence_analyst_node(state: ResearchState) -> ResearchState:
    """Execute the evidence analyst agent."""
    logger.info("Executing evidence analyst agent", run_id=str(state.run_id))

    analyst = EvidenceAnalystAgent()
    result = await analyst.execute(EvidenceAnalystInput(
        evidence=state.evidence,
        sources=state.sources,
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Evidence analyst agent returned no output")

    state.evidence = output.evidence
    state.claims.extend(output.claims)

    return state


async def report_writer_node(state: ResearchState) -> ResearchState:
    """Execute the report writer agent."""
    logger.info("Executing report writer agent", run_id=str(state.run_id))

    writer = ReportWriterAgent()
    result = await writer.execute(ReportWriterInput(
        question=state.question,
        plan=state.plan,
        claims=state.claims,
        evidence=state.evidence,
        sources=state.sources,
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Report writer agent returned no output")

    state.report = output.model_dump()
    state.current_stage = "writing"
    state.progress = 0.9

    return state


async def critic_node(state: ResearchState) -> ResearchState:
    """Execute the critic/evaluator agent."""
    logger.info("Executing critic agent", run_id=str(state.run_id))

    critic = CriticAgent()
    result = await critic.execute(CriticInput(
        question=state.question,
        plan=state.plan,
        report=state.report,
        claims=state.claims,
        evidence=state.evidence,
        sources=state.sources,
        config=state.config,
    ))
    output = result.output
    if output is None:
        raise RuntimeError("Critic agent returned no output")

    state.evaluation = output.model_dump()
    state.current_stage = "evaluating"
    state.progress = 0.95

    # Store evaluation for routing
    state.__dict__["evaluation"] = output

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
    from app.agents.supervisor import SupervisorDecision
    routing: SupervisorDecision | None = state.__dict__.get("routing")
    if routing is not None:
        return routing.next_agent
    return "end"


def route_after_critic(state: ResearchState) -> str:
    """Route after critic evaluation."""
    evaluation = state.__dict__.get("evaluation")
    if evaluation and evaluation.needs_revision and state.revision_count < state.config.get("max_report_revisions", 2):
        return "revise"
    return "complete"


async def process_workflow_event(run_uuid: UUID, event: dict[str, Any], db: AsyncSession) -> None:
    """Process a workflow event and update the database."""
    # This would update the research run with progress, stage, etc.
    # Implementation depends on the event structure from LangGraph
    pass
