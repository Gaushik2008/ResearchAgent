"""Functional LangGraph orchestration for research workflow."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph
from langgraph.pregel import Pregel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.academic_researcher import AcademicResearcherAgent, AcademicResearcherInput
from app.agents.critic import CriticAgent, CriticInput
from app.agents.data_researcher import DataResearcherAgent, DataResearcherInput
from app.agents.evidence_analyst import EvidenceAnalystAgent, EvidenceAnalystInput
from app.agents.planner import PlannerAgent, PlannerInput
from app.agents.report_writer import ReportWriterAgent, ReportWriterInput
from app.agents.source_verifier import SourceVerifierAgent, SourceVerifierInput
from app.agents.web_researcher import WebResearcherAgent, WebResearcherInput
from app.core.logging import get_logger
from app.models.research import ResearchRun, ResearchStatus, TraceEvent
from app.workflows.plan_validator import build_execution_order, validate_research_plan
from app.workflows.reducers import (
    apply_agent_error,
    apply_agent_result,
    compute_progress,
)
from app.workflows.state import (
    ContradictionAnalysis,
    ResearchState,
    TaskRecord,
    TaskStatus,
    WorkflowStage,
    create_initial_state,
)
from app.workflows.supervisor import supervisor_node

logger = get_logger(__name__)

UTC = timezone.utc


async def run_research_workflow(run_id: str, db: AsyncSession) -> None:
    """Run the complete research workflow using LangGraph with checkpoints."""
    run_uuid = UUID(run_id)

    # Get initial run data
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_uuid)
    )
    run = result.scalar_one_or_none()

    if not run:
        logger.error(f"Run {run_id} not found")
        return

    # Build initial state from run and config
    initial_state = create_initial_state(
        run_id=run_uuid,
        question=run.question,
        mode=run.mode,
        config=run.config,
        tenant_id=run.owner_id,
        user_id=run.owner_id,  # For now, same as owner
    )

    # Build the workflow graph
    workflow = build_research_workflow()

    # Run the workflow with checkpointing
    try:
        config = RunnableConfig(
            recursion_limit=100,
            configurable={
                "run_id": run_id,
                "thread_id": run_id,  # For checkpointing
            }
        )

        # Update run status to PLANNING
        run.status = ResearchStatus.PLANNING
        run.started_at = datetime.now(UTC)
        await db.commit()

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
    """Build the LangGraph workflow for research with proper state management."""
    workflow = StateGraph(ResearchState)

    # Add nodes for each agent
    workflow.add_node("initialize", initialize_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("validate_plan", validate_plan_node)
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("schedule_tasks", schedule_tasks_node)
    workflow.add_node("web_researcher", web_researcher_node)
    workflow.add_node("academic_researcher", academic_researcher_node)
    workflow.add_node("data_researcher", data_researcher_node)
    workflow.add_node("source_verifier", source_verifier_node)
    workflow.add_node("evidence_analyst", evidence_analyst_node)
    workflow.add_node("report_writer", report_writer_node)
    workflow.add_node("critic", critic_node)
    workflow.add_node("revise", revise_node)
    workflow.add_node("finalize", finalize_node)

    # Define edges
    workflow.set_entry_point("initialize")

    workflow.add_edge("initialize", "planner")
    workflow.add_edge("planner", "validate_plan")
    workflow.add_conditional_edges(
        "validate_plan",
        route_after_validation,
        {
            "supervisor": "supervisor",
            "failed": "finalize",
        }
    )

    workflow.add_edge("supervisor", "schedule_tasks")
    workflow.add_conditional_edges(
        "schedule_tasks",
        route_scheduled_tasks,
        {
            "web_researcher": "web_researcher",
            "academic_researcher": "academic_researcher",
            "data_researcher": "data_researcher",
            "verify": "source_verifier",
            "synthesize": "evidence_analyst",
            "write": "report_writer",
            "evaluate": "critic",
            "revise": "revise",
            "finalize": "finalize",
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
            "finalize": "finalize",
        }
    )
    workflow.add_edge("revise", "report_writer")

    # Finalize always goes to END
    workflow.add_edge("finalize", END)

    return workflow.compile()


async def initialize_node(state: ResearchState) -> ResearchState:
    """Initialize workflow state."""
    logger.info("Initializing workflow", run_id=str(state.run_id))
    state.current_stage = WorkflowStage.QUEUED
    state.progress = 0.05
    return state


async def planner_node(state: ResearchState) -> ResearchState:
    """Execute the planner agent with fast model."""
    logger.info("Executing planner agent", run_id=str(state.run_id))

    # Use fast model for planning
    planner = PlannerAgent()
    plan_result = await planner.execute(PlannerInput(
        question=state.question,
        mode=state.mode,
        config=state.config,
    ))

    if not plan_result.success:
        state.error_metadata = {"stage": "planning", "error": plan_result.error}
        state.terminal_status = WorkflowStage.FAILED
        return state

    plan = plan_result.output
    if plan is None:
        state.error_metadata = {"stage": "planning", "error": "Planner returned no output"}
        state.terminal_status = WorkflowStage.FAILED
        return state

    state.plan = plan.model_dump()

    # Convert tasks to TaskRecords
    for task in plan.tasks:
        task_record = TaskRecord(
            id=task.id,
            agent_type=task.agent_type,
            name=task.name,
            description=task.description,
            subquestion_ids=task.subquestion_ids,
            dependencies=task.dependencies,
            priority=task.priority,
            estimated_sources=task.estimated_sources,
            status=TaskStatus.PENDING,
        )
        state.tasks[task.id] = task_record
        state.pending_task_ids.append(task.id)

    # Build execution order
    state.task_order = build_execution_order(plan)

    # Initialize coverage map with subquestions
    if plan.research_questions:
        state.initialize_coverage([
            {"id": sq.id, "question": sq.question}
            for sq in plan.research_questions
        ])

    state.current_stage = WorkflowStage.PLANNING
    state.progress = 0.1

    return state


async def validate_plan_node(state: ResearchState) -> ResearchState:
    """Validate the research plan deterministically."""
    logger.info("Validating research plan", run_id=str(state.run_id))

    if not state.plan:
        state.error_metadata = {"stage": "validation", "error": "No plan generated"}
        state.terminal_status = WorkflowStage.FAILED
        return state

    from app.agents.planner import ResearchPlan
    plan = ResearchPlan(**state.plan)

    validation = validate_research_plan(plan, state.mode)

    if not validation.valid:
        error_msgs = [e.message for e in validation.errors]
        state.error_metadata = {
            "stage": "validation",
            "errors": error_msgs,
        }
        state.terminal_status = WorkflowStage.FAILED
        logger.error("Plan validation failed", errors=error_msgs)
        return state

    if validation.warnings:
        logger.warning("Plan validation warnings", warnings=validation.warnings)

    return state


def route_after_validation(state: ResearchState) -> str:
    """Route after plan validation."""
    if state.terminal_status == WorkflowStage.FAILED:
        return "failed"
    return "supervisor"


async def schedule_tasks_node(state: ResearchState) -> ResearchState:
    """Schedule ready tasks for execution."""
    logger.info("Scheduling tasks", run_id=str(state.run_id), stage=state.current_stage)

    # The HybridSupervisor will be called via supervisor_node
    # This node just passes through - routing is handled by conditional edges
    return state


def route_scheduled_tasks(state: ResearchState) -> str:
    """Route to the next agent based on supervisor decision."""
    from typing import cast
    routing = state.__dict__.get("routing")
    if routing is not None:
        next_agent = routing.next_agent
        allowed = {
            "web_researcher", "academic_researcher", "data_researcher",
            "verify", "synthesize", "write", "evaluate", "revise", "end", "finalize"
        }
        if next_agent == "end":
            return "finalize"
        if next_agent in allowed:
            return cast(str, next_agent)
        return "finalize"

    # Fallback: check stage
    stage = state.current_stage
    if stage == WorkflowStage.RESEARCHING:
        # Should have ready tasks
        from app.workflows.scheduler import TaskScheduler
        scheduler = TaskScheduler()
        ready = scheduler.get_ready_tasks(state, True)
        if ready:
            agent_type = ready[0].agent_type
            allowed = {"web_researcher", "academic_researcher", "data_researcher"}
            if agent_type in allowed:
                return cast(str, agent_type)
        return "verify"
    elif stage == WorkflowStage.VERIFYING:
        return "verify"
    elif stage == WorkflowStage.SYNTHESIZING:
        return "synthesize"
    elif stage == WorkflowStage.WRITING:
        return "write"
    elif stage == WorkflowStage.EVALUATING:
        return "evaluate"
    elif stage == WorkflowStage.REVISING:
        return "revise"
    elif stage in (WorkflowStage.COMPLETED, WorkflowStage.FAILED,
                   WorkflowStage.CANCELLED, WorkflowStage.INTERRUPTED,
                   WorkflowStage.BUDGET_EXHAUSTED, WorkflowStage.PARTIAL):
        return "finalize"

    return "finalize"


async def web_researcher_node(state: ResearchState) -> ResearchState:
    """Execute web researcher for pending tasks."""
    logger.info("Executing web researcher", run_id=str(state.run_id))

    # Get pending web research tasks
    pending_tasks = [
        t for t in state.tasks.values()
        if t.agent_type == "web_researcher" and t.status == TaskStatus.PENDING
    ]

    if not pending_tasks:
        return state

    # Mark first task as started
    task = pending_tasks[0]
    state.mark_task_started(task.id)

    try:
        researcher = WebResearcherAgent()
        result = await researcher.execute(WebResearcherInput(
            tasks=[{"id": t.id, "name": t.name, "description": t.description} for t in pending_tasks],
            config=state.config,
        ))

        if result.success and result.output:
            # Apply results
            state.collected_sources.extend(result.output.model_dump(mode="json")["sources"])
            sources = [s.get("content_hash", f"src_{i}") for i, s in enumerate(result.output.sources)]
            apply_agent_result(
                state,
                "web_researcher",
                task.id,
                result.output.model_dump(),
                sources=sources,
                budget_update={"tool_calls": 1, "sources_found": len(sources)},
            )
        else:
            apply_agent_error(state, task.id, result.error or "Web research failed")

    except Exception as e:
        logger.exception(f"Web researcher failed: {e}")
        apply_agent_error(state, task.id, str(e))

    state.progress = compute_progress(state)
    return state


async def academic_researcher_node(state: ResearchState) -> ResearchState:
    """Execute academic researcher for pending tasks."""
    logger.info("Executing academic researcher", run_id=str(state.run_id))

    pending_tasks = [
        t for t in state.tasks.values()
        if t.agent_type == "academic_researcher" and t.status == TaskStatus.PENDING
    ]

    if not pending_tasks:
        return state

    task = pending_tasks[0]
    state.mark_task_started(task.id)

    try:
        researcher = AcademicResearcherAgent()
        result = await researcher.execute(AcademicResearcherInput(
            tasks=[{"id": t.id, "name": t.name, "description": t.description} for t in pending_tasks],
            config=state.config,
        ))

        if result.success and result.output:
            state.collected_sources.extend(result.output.model_dump(mode="json")["sources"])
            sources = [s.get("content_hash", f"src_{i}") for i, s in enumerate(result.output.sources)]
            apply_agent_result(
                state,
                "academic_researcher",
                task.id,
                result.output.model_dump(),
                sources=sources,
                budget_update={"tool_calls": 1, "sources_found": len(sources)},
            )
        else:
            apply_agent_error(state, task.id, result.error or "Academic research failed")

    except Exception as e:
        logger.exception(f"Academic researcher failed: {e}")
        apply_agent_error(state, task.id, str(e))

    state.progress = compute_progress(state)
    return state


async def data_researcher_node(state: ResearchState) -> ResearchState:
    """Execute data researcher for pending tasks."""
    logger.info("Executing data researcher", run_id=str(state.run_id))

    pending_tasks = [
        t for t in state.tasks.values()
        if t.agent_type == "data_researcher" and t.status == TaskStatus.PENDING
    ]

    if not pending_tasks:
        return state

    task = pending_tasks[0]
    state.mark_task_started(task.id)

    try:
        researcher = DataResearcherAgent()
        result = await researcher.execute(DataResearcherInput(
            tasks=[{"id": t.id, "name": t.name, "description": t.description} for t in pending_tasks],
            config=state.config,
        ))

        if result.success and result.output:
            state.collected_sources.extend(result.output.model_dump(mode="json")["sources"])
            sources = [s.get("content_hash", f"src_{i}") for i, s in enumerate(result.output.sources)]
            apply_agent_result(
                state,
                "data_researcher",
                task.id,
                result.output.model_dump(),
                sources=sources,
                budget_update={"tool_calls": 1, "sources_found": len(sources)},
            )
        else:
            apply_agent_error(state, task.id, result.error or "Data research failed")

    except Exception as e:
        logger.exception(f"Data researcher failed: {e}")
        apply_agent_error(state, task.id, str(e))

    state.progress = compute_progress(state)
    return state


async def source_verifier_node(state: ResearchState) -> ResearchState:
    """Execute source verifier."""
    logger.info("Executing source verifier", run_id=str(state.run_id))

    if not state.source_refs:
        logger.warning("No sources to verify")
        state.current_stage = WorkflowStage.SYNTHESIZING
        return state

    try:
        verifier = SourceVerifierAgent()
        # In practice, would fetch source data by refs
        # For now, pass empty list - agent will need to fetch from DB
        result = await verifier.execute(SourceVerifierInput(
            sources=state.collected_sources,
            config=state.config,
        ))

        if result.success and result.output:
            verified = result.output.model_dump(mode="json")
            state.collected_sources = verified["sources"]
            state.verified_evidence = verified["evidence"]
            evidence = [e.get("evidence_id", f"ev_{i}") for i, e in enumerate(result.output.evidence)]

            # Update evidence graph with sources and evidence
            for src in result.output.sources:
                source_id = src.get("content_hash", src.get("canonical_url", f"src_{len(state.source_refs)}"))
                state.add_source_node(source_id, src)

            for ev in result.output.evidence:
                ev_id = ev.get("evidence_id", f"ev_{len(state.evidence_refs)}")
                state.add_evidence_node(ev_id, ev)
                # Link evidence to source
                source_id = ev.get("source_id", "")
                if source_id:
                    state.link_evidence_to_claim(ev_id, source_id, "derived_from")

            apply_agent_result(
                state,
                "verify",
                "verification",
                result.output.model_dump(),
                evidence=evidence,
                budget_update={"model_calls": 1},
            )
        else:
            logger.error("Source verification failed", error=result.error)

    except Exception as e:
        logger.exception(f"Source verifier failed: {e}")

    state.progress = compute_progress(state)
    return state


async def evidence_analyst_node(state: ResearchState) -> ResearchState:
    """Execute evidence analyst."""
    logger.info("Executing evidence analyst", run_id=str(state.run_id))

    if not state.evidence_refs:
        logger.warning("No evidence to analyze")
        state.current_stage = WorkflowStage.WRITING
        return state

    try:
        analyst = EvidenceAnalystAgent()
        result = await analyst.execute(EvidenceAnalystInput(
            evidence=state.verified_evidence,
            sources=state.collected_sources,
            config=state.config,
        ))

        if result.success and result.output:
            state.mapped_claims = result.output.model_dump(mode="json")["claims"]
            claims = [c.get("claim_id", f"cl_{i}") for i, c in enumerate(result.output.claims)]
            contradictions = [c.get("contradiction_id", f"ct_{i}") for i, c in enumerate(result.output.contradictions)]

            # Update evidence graph with claims and contradictions
            for claim in result.output.claims:
                claim_id = claim.get("claim_id", f"cl_{len(state.claim_refs)}")
                state.add_claim_node(claim_id, claim)
                # Link supporting evidence
                for ev_id in claim.get("supporting_evidence_ids", []):
                    state.link_evidence_to_claim(ev_id, claim_id, "supports")
                # Link opposing evidence
                for ev_id in claim.get("opposing_evidence_ids", []):
                    state.link_evidence_to_claim(ev_id, claim_id, "contradicts")

            # Update contradiction engine
            for contradiction in result.output.contradictions:
                contra_id = contradiction.get("contradiction_id", f"ct_{len(state.contradiction_refs)}")
                contra_type = contradiction.get("contradiction_type", "unknown")
                state.contradiction_engine.add_contradiction(
                    ContradictionAnalysis(
                        contradiction_id=contra_id,
                        description=contradiction.get("description", ""),
                        claim_ids=contradiction.get("claim_ids", []),
                        evidence_ids=contradiction.get("evidence_ids", []),
                        severity=contradiction.get("severity", "moderate"),
                        contradiction_type=contra_type,
                        explanation=contradiction.get("resolution", ""),
                        resolution=contradiction.get("resolution"),
                    )
                )

            # Update coverage map based on claims
            for claim in result.output.claims:
                # Find which subquestion this claim addresses
                for sq in state.coverage_map.subquestions:
                    # Simple heuristic: check if claim text relates to subquestion
                    if any(kw in claim.get("claim_text", "").lower() for kw in sq.question.lower().split()[:5]):
                        state.update_subquestion_coverage(
                            sq.subquestion_id,
                            supporting_evidence_count=len(claim.get("supporting_evidence_ids", [])),
                            contradicting_evidence_count=len(claim.get("opposing_evidence_ids", [])),
                            status="completed" if claim.get("supporting_evidence_ids") else "insufficient_evidence",
                        )
                        break

            apply_agent_result(
                state,
                "synthesize",
                "analysis",
                result.output.model_dump(),
                claims=claims,
                contradictions=contradictions,
                budget_update={"model_calls": 1},
            )
        else:
            logger.error("Evidence analysis failed", error=result.error)

    except Exception as e:
        logger.exception(f"Evidence analyst failed: {e}")

    state.progress = compute_progress(state)
    return state


async def report_writer_node(state: ResearchState) -> ResearchState:
    """Execute report writer."""
    logger.info("Executing report writer", run_id=str(state.run_id))

    if not state.claim_refs:
        logger.warning("No claims to write report from")
        # Still generate a report with what we have

    try:
        writer = ReportWriterAgent()
        result = await writer.execute(ReportWriterInput(
            question=state.question,
            plan=state.plan,
            claims=state.mapped_claims,
            evidence=state.verified_evidence,
            sources=state.collected_sources,
            config=state.config,
        ))

        if result.success and result.output:
            report_id = f"report_{state.run_id}_{state.revision_count}"
            state.draft_report = result.output.model_dump(mode="json")
            state.report_ref = report_id
            apply_agent_result(
                state,
                "write",
                "report",
                result.output.model_dump(),
                budget_update={"model_calls": 1},
            )
            state.current_stage = WorkflowStage.WRITING
        else:
            logger.error("Report writing failed", error=result.error)

    except Exception as e:
        logger.exception(f"Report writer failed: {e}")

    state.progress = compute_progress(state)
    return state


async def critic_node(state: ResearchState) -> ResearchState:
    """Execute critic/evaluator."""
    logger.info("Executing critic", run_id=str(state.run_id))

    if not state.report_ref:
        logger.warning("No report to evaluate")
        state.current_stage = WorkflowStage.FAILED
        state.terminal_status = WorkflowStage.FAILED
        return state

    try:
        critic = CriticAgent()
        result = await critic.execute(CriticInput(
            question=state.question,
            plan=state.plan,
            report=state.draft_report,
            claims=state.mapped_claims,
            evidence=state.verified_evidence,
            sources=state.collected_sources,
            config=state.config,
        ))

        if result.success and result.output:
            eval_id = f"eval_{state.run_id}_{state.revision_count}"
            state.evaluation_ref = eval_id
            apply_agent_result(
                state,
                "evaluate",
                "evaluation",
                result.output.model_dump(),
                budget_update={"model_calls": 1},
            )
            state.current_stage = WorkflowStage.EVALUATING

            # Store for routing
            state.__dict__["evaluation"] = result.output
        else:
            logger.error("Critic evaluation failed", error=result.error)

    except Exception as e:
        logger.exception(f"Critic failed: {e}")

    state.progress = compute_progress(state)
    return state


def route_after_critic(state: ResearchState) -> str:
    """Route after critic evaluation."""
    evaluation = state.__dict__.get("evaluation")
    if evaluation and evaluation.needs_revision and state.revision_count < state.budget.max_report_revisions:
        return "revise"
    return "finalize"


async def revise_node(state: ResearchState) -> ResearchState:
    """Prepare for revision based on critic feedback."""
    logger.info("Preparing revision", run_id=str(state.run_id), revision=state.revision_count + 1)

    state.revision_count += 1
    state.current_stage = WorkflowStage.REVISING

    # The actual revision will be handled by report_writer with critic feedback
    # This node just increments the counter and updates stage

    return state


async def finalize_node(state: ResearchState) -> ResearchState:
    """Finalize workflow and set terminal status."""
    logger.info("Finalizing workflow", run_id=str(state.run_id), stage=state.current_stage)

    if not state.terminal_status:
        if not state.report_ref and state.current_stage == WorkflowStage.COMPLETED:
            state.terminal_status = WorkflowStage.PARTIAL
        elif state.current_stage == WorkflowStage.EVALUATING:
            review = state.evaluation
            if state.draft_report and state.verified_evidence and review and not review.needs_revision:
                state.terminal_status = WorkflowStage.COMPLETED
            else:
                state.terminal_status = WorkflowStage.PARTIAL
        elif state.current_stage == WorkflowStage.COMPLETED:
            state.terminal_status = WorkflowStage.COMPLETED
        elif state.current_stage == WorkflowStage.BUDGET_EXHAUSTED:
            state.terminal_status = WorkflowStage.BUDGET_EXHAUSTED
        elif state.current_stage == WorkflowStage.CANCELLED:
            state.terminal_status = WorkflowStage.CANCELLED
        elif state.current_stage == WorkflowStage.INTERRUPTED:
            state.terminal_status = WorkflowStage.INTERRUPTED
        elif state.current_stage == WorkflowStage.PARTIAL:
            state.terminal_status = WorkflowStage.PARTIAL
        else:
            state.terminal_status = WorkflowStage.FAILED

    state.current_stage = state.terminal_status
    state.progress = 1.0 if state.terminal_status == WorkflowStage.COMPLETED else state.progress
    state.updated_at = datetime.now(UTC).isoformat()

    # Generate reproducibility manifest (Section 19)
    state.config["reproducibility_manifest"] = {
        "run_id": str(state.run_id),
        "question": state.question,
        "mode": state.mode,
        "plan": state.plan,
        "search_queries": state.config.get("search_queries", []),
        "model_identifier": state.config.get("model", "nemotron-3-nano-30b"),
        "prompt_versions": state.config.get("prompt_versions", {}),
        "source_ids": state.source_refs,
        "evidence_ids": state.evidence_refs,
        "claim_ids": state.claim_refs,
        "evaluation_criteria": state.config.get("evaluation_criteria", {}),
        "budget_config": state.budget.model_dump(),
        "actual_resource_usage": state.budget.model_dump(),
        "report_version": state.revision_count,
        "known_limitations": state.evidence_gaps,
        "generated_at": datetime.now(UTC).isoformat(),
    }

    return state


async def emit_trace_event(
    db: AsyncSession,
    run_id: UUID,
    event_type: str,
    status: str,
    agent_id: str | None = None,
    task_id: UUID | None = None,
    duration_ms: int | None = None,
    model: str | None = None,
    tool_name: str | None = None,
    token_usage: dict | None = None,
    retry_count: int = 0,
    error_category: str | None = None,
    payload: dict | None = None,
) -> None:
    """Emit a trace event for observability and SSE streaming."""
    trace_event = TraceEvent(
        run_id=run_id,
        task_id=task_id,
        agent_id=agent_id,
        event_type=event_type,
        timestamp=datetime.now(UTC),
        duration_ms=duration_ms,
        status=status,
        model=model,
        tool_name=tool_name,
        token_usage=token_usage,
        retry_count=retry_count,
        error_category=error_category,
        payload=payload,
    )
    db.add(trace_event)
    await db.commit()


async def process_workflow_event(run_uuid: UUID, event: dict[str, Any], db: AsyncSession) -> None:
    """Process a workflow event and update the database."""
    # Extract the state from the event
    for node_name, node_state in event.items():
        if not isinstance(node_state, dict):
            continue

        # Update run with current stage and progress
        result = await db.execute(
            select(ResearchRun).where(ResearchRun.id == run_uuid)
        )
        run = result.scalar_one_or_none()

        if not run:
            continue

        # Map workflow stage to ResearchStatus
        stage = node_state.get("current_stage")
        if stage:
            run.current_stage = stage
            run.progress = node_state.get("progress", 0.0)

            # Update status based on stage
            stage_to_status = {
                WorkflowStage.PLANNING: ResearchStatus.PLANNING,
                WorkflowStage.RESEARCHING: ResearchStatus.RESEARCHING,
                WorkflowStage.VERIFYING: ResearchStatus.VERIFYING,
                WorkflowStage.SYNTHESIZING: ResearchStatus.SYNTHESIZING,
                WorkflowStage.WRITING: ResearchStatus.WRITING,
                WorkflowStage.EVALUATING: ResearchStatus.EVALUATING,
                WorkflowStage.COMPLETED: ResearchStatus.COMPLETED,
                WorkflowStage.FAILED: ResearchStatus.FAILED,
                WorkflowStage.PARTIAL: ResearchStatus.PARTIAL,
                WorkflowStage.BUDGET_EXHAUSTED: ResearchStatus.BUDGET_EXHAUSTED,
                WorkflowStage.CANCELLED: ResearchStatus.CANCELLED,
                WorkflowStage.INTERRUPTED: ResearchStatus.INTERRUPTED,
            }

            if stage in stage_to_status:
                run.status = stage_to_status[stage]

            if stage in (WorkflowStage.COMPLETED, WorkflowStage.FAILED,
                        WorkflowStage.PARTIAL, WorkflowStage.BUDGET_EXHAUSTED,
                        WorkflowStage.CANCELLED, WorkflowStage.INTERRUPTED):
                run.completed_at = datetime.now(UTC)

        metadata = dict(run.source_metadata or {})
        for key in ("evidence_graph", "coverage_map", "contradiction_engine", "evaluation"):
            if node_state.get(key) is not None:
                metadata[key] = jsonable_encoder(node_state[key])
        if node_state.get("draft_report"):
            metadata["report"] = jsonable_encoder(node_state["draft_report"])
        manifest = (node_state.get("config") or {}).get("reproducibility_manifest")
        if manifest:
            metadata["reproducibility_manifest"] = jsonable_encoder(manifest)
        run.source_metadata = metadata
        if run.status == ResearchStatus.COMPLETED and not metadata.get("report"):
            run.status = ResearchStatus.PARTIAL
            run.error = "No report was generated."

        budget = node_state.get("budget")
        if budget:
            run.config = {**run.config, "budget_usage": jsonable_encoder(budget)}

        # Emit trace event for this node
        task_id = node_state.get("current_task_id")
        if isinstance(task_id, str):
            try:
                task_id = UUID(task_id)
            except Exception:
                task_id = None

        # Determine event type based on node
        event_type_map = {
            "planner": "plan.completed",
            "web_researcher": "agent.web_researcher.completed",
            "academic_researcher": "agent.academic_researcher.completed",
            "data_researcher": "agent.data_researcher.completed",
            "source_verifier": "verification.completed",
            "evidence_analyst": "analysis.completed",
            "report_writer": "report.drafted",
            "critic": "evaluation.completed",
            "revise": "revision.started",
            "finalize": "run.completed",
            "initialize": "run.started",
            "validate_plan": "plan.validated",
            "supervisor": "supervisor.decision",
            "schedule_tasks": "tasks.scheduled",
        }
        event_type = event_type_map.get(node_name, f"node.{node_name}")

        await emit_trace_event(
            db=db,
            run_id=run_uuid,
            event_type=event_type,
            status="completed",
            agent_id=node_name,
            task_id=task_id,
            payload={"stage": stage, "progress": node_state.get("progress", 0.0)},
        )

        # Emit additional events based on node output
        if node_name in ("web_researcher", "academic_researcher", "data_researcher"):
            # Check for new sources in budget update
            budget_update = node_state.get("budget_update", {})
            sources_found = budget_update.get("sources_found", 0)
            if sources_found > 0:
                await emit_trace_event(
                    db=db,
                    run_id=run_uuid,
                    event_type="source.discovered",
                    status="completed",
                    agent_id=node_name,
                    task_id=task_id,
                    payload={"count": sources_found, "node": node_name},
                )

        elif node_name == "source_verifier":
            # Check for new evidence
            evidence = node_state.get("verified_evidence", [])
            if evidence:
                await emit_trace_event(
                    db=db,
                    run_id=run_uuid,
                    event_type="evidence.verified",
                    status="completed",
                    agent_id=node_name,
                    task_id=task_id,
                    payload={"count": len(evidence)},
                )

        elif node_name == "evidence_analyst":
            # Check for contradictions
            contradictions = node_state.get("contradictions", [])
            if contradictions:
                await emit_trace_event(
                    db=db,
                    run_id=run_uuid,
                    event_type="claim.disputed",
                    status="completed",
                    agent_id=node_name,
                    task_id=task_id,
                    payload={"count": len(contradictions)},
                )

        elif node_name == "critic":
            # Check for revision needed
            evaluation = jsonable_encoder(node_state.get("evaluation"))
            if evaluation and evaluation.get("needs_revision"):
                await emit_trace_event(
                    db=db,
                    run_id=run_uuid,
                    event_type="revision.requested",
                    status="completed",
                    agent_id=node_name,
                    task_id=task_id,
                    payload={"reasons": evaluation.get("issues", [])},
                )

        await db.commit()
