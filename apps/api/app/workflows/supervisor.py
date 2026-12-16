"""Hybrid supervisor: deterministic orchestration with LLM recommendations."""

from dataclasses import dataclass, field
from typing import Any

from app.agents.supervisor import SupervisorAgent, SupervisorDecision
from app.providers import get_provider
from app.workflows.scheduler import SchedulerConfig, TaskScheduler
from app.workflows.state import ResearchState, TaskStatus, WorkflowStage


@dataclass
class SupervisorRecommendation:
    """LLM recommendation for research direction."""
    prioritize_tasks: list[str] = field(default_factory=list)
    additional_questions: list[str] = field(default_factory=list)
    evidence_gaps: list[str] = field(default_factory=list)
    revision_focus: list[str] = field(default_factory=list)
    reasoning: str = ""


class HybridSupervisor:
    """
    Hybrid supervisor combining deterministic workflow control
    with LLM-assisted research recommendations.
    """

    def __init__(self, scheduler_config: SchedulerConfig | None = None):
        self.scheduler = TaskScheduler(scheduler_config)
        self._llm_supervisor = SupervisorAgent()
        self._provider = get_provider("fast")
        self._use_llm = True  # Can be disabled for testing

    def make_decision(self, state: ResearchState) -> SupervisorDecision:
        """
        Make a workflow decision using deterministic logic.

        The LLM is only consulted for recommendations, not for
        controlling workflow transitions.
        """
        # Deterministic stage transition
        next_stage = self.scheduler.get_next_stage(state)

        # Get ready tasks
        budget_ok = self._check_budget(state)
        ready_tasks = self.scheduler.get_ready_tasks(state, budget_ok)

        # Determine next agent
        next_agent = self._determine_next_agent(state, next_stage, ready_tasks)

        # Compute progress
        progress = self._compute_stage_progress(state, next_stage)

        # Get LLM recommendation (non-blocking, best-effort)
        recommendation = self._get_recommendation(state) if self._use_llm else None

        # Build reasoning
        reasoning = self._build_reasoning(state, next_stage, next_agent, ready_tasks, recommendation)

        # Budget check info
        budget_check = self._get_budget_status(state)

        # Validate next_agent is a valid literal
        allowed_agents = {
            "web_researcher", "academic_researcher", "data_researcher",
            "verify", "synthesize", "write", "evaluate", "end"
        }
        if next_agent not in allowed_agents:
            next_agent = "end"

        return SupervisorDecision(
            next_stage=next_stage,
            next_agent=next_agent,  # type: ignore[arg-type]
            progress=progress,
            reasoning=reasoning,
            budget_check=budget_check,
        )

    def _determine_next_agent(
        self,
        state: ResearchState,
        next_stage: str,
        ready_tasks: list
    ) -> str:
        """Deterministically determine the next agent."""
        from typing import cast

        from app.workflows.state import WorkflowStage

        # If we have ready research tasks, dispatch them
        if ready_tasks:
            agent_type = ready_tasks[0].agent_type
            # Validate against allowed agents
            allowed: set[str] = {
                "web_researcher", "academic_researcher", "data_researcher",
                "verify", "synthesize", "write", "evaluate", "end"
            }
            if agent_type in allowed:
                return cast(str, agent_type)
            return "end"

        # Stage-based agent mapping
        stage_agent_map: dict[str, str] = {
            WorkflowStage.PLANNING: "planner",
            WorkflowStage.RESEARCHING: "verify",
            WorkflowStage.VERIFYING: "verify",
            WorkflowStage.SYNTHESIZING: "synthesize",
            WorkflowStage.WRITING: "write",
            WorkflowStage.EVALUATING: "evaluate",
            WorkflowStage.REVISING: "write",
        }

        if next_stage in stage_agent_map:
            return cast(str, stage_agent_map[next_stage])

        # Terminal stages
        if next_stage in (WorkflowStage.COMPLETED, WorkflowStage.FAILED,
                         WorkflowStage.CANCELLED, WorkflowStage.INTERRUPTED,
                         WorkflowStage.BUDGET_EXHAUSTED, WorkflowStage.PARTIAL):
            return "end"

        return "end"

    def _compute_stage_progress(self, state: ResearchState, next_stage: str) -> float:
        """Compute progress based on stage."""
        from app.workflows.state import WorkflowStage

        stage_progress = {
            WorkflowStage.CREATED: 0.0,
            WorkflowStage.QUEUED: 0.05,
            WorkflowStage.PLANNING: 0.1,
            WorkflowStage.RESEARCHING: 0.3,
            WorkflowStage.VERIFYING: 0.5,
            WorkflowStage.SYNTHESIZING: 0.65,
            WorkflowStage.WRITING: 0.8,
            WorkflowStage.EVALUATING: 0.9,
            WorkflowStage.REVISING: 0.85,
            WorkflowStage.COMPLETED: 1.0,
            WorkflowStage.PARTIAL: 0.7,
            WorkflowStage.FAILED: 0.0,
            WorkflowStage.CANCELLED: 0.0,
            WorkflowStage.INTERRUPTED: state.progress,
            WorkflowStage.BUDGET_EXHAUSTED: min(0.8, state.progress),
        }

        base = stage_progress.get(next_stage, state.progress)
        # Add task-based progress for research stage
        if next_stage == WorkflowStage.RESEARCHING and state.tasks:
            task_progress = len([t for t in state.tasks.values() if t.status == TaskStatus.COMPLETED])
            total_research = len([t for t in state.tasks.values() if t.agent_type in
                                  {"web_researcher", "academic_researcher", "data_researcher"}])
            if total_research > 0:
                base = 0.2 + (0.3 * task_progress / total_research)

        return min(1.0, max(0.0, base))

    def _check_budget(self, state: ResearchState) -> bool:
        """Check if budget allows continued execution."""
        b = state.budget
        if b.model_calls >= b.max_model_calls:
            return False
        if b.input_tokens >= b.max_input_tokens:
            return False
        if b.output_tokens >= b.max_output_tokens:
            return False
        if b.tool_calls >= b.max_tool_calls:
            return False
        if b.sources_found >= b.max_sources:
            return False
        if b.execution_time_seconds >= b.max_execution_time_seconds:
            return False
        return True

    def _get_budget_status(self, state: ResearchState) -> dict[str, Any]:
        """Get budget status for decision."""
        b = state.budget
        return {
            "model_calls_pct": (b.model_calls / b.max_model_calls * 100) if b.max_model_calls else 0,
            "input_tokens_pct": (b.input_tokens / b.max_input_tokens * 100) if b.max_input_tokens else 0,
            "output_tokens_pct": (b.output_tokens / b.max_output_tokens * 100) if b.max_output_tokens else 0,
            "sources_pct": (b.sources_found / b.max_sources * 100) if b.max_sources else 0,
            "time_pct": (b.execution_time_seconds / b.max_execution_time_seconds * 100) if b.max_execution_time_seconds else 0,
            "warnings": self._get_budget_warnings(state),
        }

    def _get_budget_warnings(self, state: ResearchState) -> list[str]:
        """Get budget warnings."""
        warnings = []
        b = state.budget
        if b.model_calls >= b.max_model_calls * 0.9:
            warnings.append("model_calls_near_limit")
        if b.input_tokens >= b.max_input_tokens * 0.9:
            warnings.append("input_tokens_near_limit")
        if b.output_tokens >= b.max_output_tokens * 0.9:
            warnings.append("output_tokens_near_limit")
        if b.sources_found >= b.max_sources * 0.9:
            warnings.append("sources_near_limit")
        if b.execution_time_seconds >= b.max_execution_time_seconds * 0.9:
            warnings.append("time_near_limit")
        return warnings

    def _build_reasoning(
        self,
        state: ResearchState,
        next_stage: str,
        next_agent: str,
        ready_tasks: list,
        recommendation: Any
    ) -> str:
        """Build human-readable reasoning."""
        parts = []

        if ready_tasks:
            task_names = [t.task_id for t in ready_tasks[:3]]
            parts.append(f"Dispatching {len(ready_tasks)} ready task(s): {', '.join(task_names)}")
        else:
            parts.append(f"Transitioning to {next_stage} stage")

        if next_agent != "end":
            parts.append(f"Next agent: {next_agent}")

        # Add LLM recommendation if available
        if recommendation and hasattr(recommendation, 'reasoning') and recommendation.reasoning:
            parts.append(f"LLM recommendation: {recommendation.reasoning}")

        # Add budget warnings
        warnings = self._get_budget_warnings(state)
        if warnings:
            parts.append(f"Budget warnings: {', '.join(warnings)}")

        return " | ".join(parts)

    def _get_recommendation(self, state: ResearchState) -> SupervisorRecommendation | None:
        """Get LLM recommendation for research direction (best-effort)."""
        try:
            # Only get recommendation at key decision points
            if state.current_stage not in (WorkflowStage.RESEARCHING, WorkflowStage.SYNTHESIZING,
                                           WorkflowStage.EVALUATING, WorkflowStage.REVISING):
                return None

            _prompt = self._build_recommendation_prompt(state)

            # Use structured output for recommendation
            # For now, return None to avoid blocking - can be enhanced later
            return None

        except Exception:
            # Never let recommendation failure affect workflow
            return None

    def _build_recommendation_prompt(self, state: ResearchState) -> str:
        """Build prompt for LLM recommendation."""
        # This would be used if we implement LLM recommendations
        return ""


# Backward compatibility function
async def supervisor_node(state: ResearchState) -> ResearchState:
    """Execute supervisor decision (compatible with existing workflow)."""
    from app.core.logging import get_logger
    logger = get_logger(__name__)

    logger.info("Executing hybrid supervisor", run_id=str(state.run_id))

    hybrid = HybridSupervisor()
    decision = hybrid.make_decision(state)

    state.current_stage = decision.next_stage
    state.progress = decision.progress

    # Store routing for conditional edges
    state.__dict__["routing"] = decision

    return state
