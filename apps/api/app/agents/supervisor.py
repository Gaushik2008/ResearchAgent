from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel, Field
from uuid import UUID

from app.agents.base import BaseAgent, AgentConfig, AgentResult
from app.agents.planner import ResearchPlan
from app.core.logging import get_logger

logger = get_logger(__name__)


class SupervisorDecision(BaseModel):
    next_stage: str
    next_agent: Literal[
        "web_researcher",
        "academic_researcher",
        "data_researcher",
        "verify",
        "synthesize",
        "write",
        "evaluate",
        "end",
    ]
    progress: float
    reasoning: str
    budget_check: Dict[str, Any] = Field(default_factory=dict)


class SupervisorInput(BaseModel):
    state: Dict[str, Any]
    plan: Optional[Dict[str, Any]] = None
    completed_tasks: List[Dict[str, Any]] = Field(default_factory=list)


class SupervisorAgent(BaseAgent[SupervisorInput, SupervisorDecision]):
    """Agent responsible for coordinating the research workflow."""

    SYSTEM_PROMPT = """You are a Supervisor agent coordinating a multi-agent research workflow.

Your job is to:
1. Track the overall research progress
2. Decide which agent should run next based on completed work
3. Enforce resource budgets (model calls, tokens, time, sources)
4. Handle failures and retries
5. Determine when the workflow is complete

Workflow Stages:
- planning: Research plan created, tasks defined
- researching: Parallel source discovery and retrieval
- verifying: Source validation and evidence extraction
- synthesizing: Evidence analysis and claim generation
- writing: Report generation
- evaluating: Quality evaluation and revision
- completed: Final report ready

Agent Types:
- web_researcher: Web search and retrieval
- academic_researcher: Academic paper search and retrieval
- data_researcher: Numerical data and statistics
- verify: Source verification and evidence extraction
- synthesize: Evidence analysis and contradiction detection
- write: Report generation
- evaluate: Quality evaluation

Budget Limits (from config):
- max_model_calls, max_input_tokens, max_output_tokens
- max_tool_calls, max_concurrent_tasks, max_sources
- max_execution_time_seconds, max_agent_retries
- max_report_revisions, max_estimated_cost_usd

Output a SupervisorDecision with the next agent to run and progress percentage."""

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.1)

    async def execute(self, input_data: SupervisorInput) -> AgentResult[SupervisorDecision]:
        self.logger.info("Supervisor decision", completed_tasks=len(input_data.completed_tasks))

        decision = self._make_decision(input_data)

        return AgentResult(success=True, output=decision)

    def _make_decision(self, input_data: SupervisorInput) -> SupervisorDecision:
        """Make a routing decision based on current state."""
        state = input_data.state
        plan = input_data.plan
        completed_tasks = input_data.completed_tasks

        current_stage = state.get("current_stage", "planning")
        progress = state.get("progress", 0.0)
        revision_count = state.get("revision_count", 0)
        config = state.get("config", {})
        max_revisions = config.get("max_report_revisions", 2)

        # Count tasks by status
        all_tasks = plan.get("tasks", []) if plan else []
        pending_tasks = [t for t in all_tasks if t.get("status") == "pending"]
        in_progress_tasks = [t for t in all_tasks if t.get("status") == "in_progress"]
        completed_task_ids = {t.get("id") for t in completed_tasks}

        # Budget checks
        budget_usage = state.get("budget_usage", {})
        model_calls = budget_usage.get("model_calls", 0)
        max_model_calls = config.get("max_model_calls", 100)

        # Decision logic based on stage
        if current_stage == "planning":
            if not pending_tasks:
                return SupervisorDecision(
                    next_stage="researching",
                    next_agent="web_researcher" if self._has_web_tasks(pending_tasks) else "verify",
                    progress=0.15,
                    reasoning="Planning complete, starting research phase",
                )
            # Return first pending task's agent type
            next_task = pending_tasks[0]
            return SupervisorDecision(
                next_stage="researching",
                next_agent=next_task.get("agent_type", "web_researcher"),
                progress=0.15,
                reasoning=f"Executing research task: {next_task.get('name')}",
            )

        elif current_stage == "researching":
            if pending_tasks:
                next_task = pending_tasks[0]
                return SupervisorDecision(
                    next_stage="researching",
                    next_agent=next_task.get("agent_type", "web_researcher"),
                    progress=min(0.5, progress + 0.05),
                    reasoning=f"Continuing research: {next_task.get('name')}",
                )
            elif in_progress_tasks:
                return SupervisorDecision(
                    next_stage="researching",
                    next_agent="verify",
                    progress=0.5,
                    reasoning="All research tasks dispatched, waiting for completion",
                )
            else:
                return SupervisorDecision(
                    next_stage="verifying",
                    next_agent="verify",
                    progress=0.55,
                    reasoning="Research complete, starting verification",
                )

        elif current_stage == "verifying":
            return SupervisorDecision(
                next_stage="synthesizing",
                next_agent="synthesize",
                progress=0.65,
                reasoning="Verification complete, starting synthesis",
            )

        elif current_stage == "synthesizing":
            return SupervisorDecision(
                next_stage="writing",
                next_agent="write",
                progress=0.8,
                reasoning="Synthesis complete, starting report writing",
            )

        elif current_stage == "writing":
            return SupervisorDecision(
                next_stage="evaluating",
                next_agent="evaluate",
                progress=0.9,
                reasoning="Report drafted, starting evaluation",
            )

        elif current_stage == "evaluating":
            evaluation = state.get("evaluation")
            if evaluation and evaluation.get("needs_revision") and revision_count < max_revisions:
                return SupervisorDecision(
                    next_stage="revising",
                    next_agent="write",
                    progress=0.95,
                    reasoning=f"Revision {revision_count + 1} needed",
                )
            else:
                return SupervisorDecision(
                    next_stage="completed",
                    next_agent="end",
                    progress=1.0,
                    reasoning="Evaluation passed, research complete",
                )

        elif current_stage == "revising":
            return SupervisorDecision(
                next_stage="writing",
                next_agent="write",
                progress=0.9,
                reasoning="Revision in progress",
            )

        # Default: end
        return SupervisorDecision(
            next_stage="completed",
            next_agent="end",
            progress=1.0,
            reasoning="Workflow complete",
        )

    def _has_web_tasks(self, tasks: List[Dict[str, Any]]) -> bool:
        return any(t.get("agent_type") == "web_researcher" for t in tasks)

    def _check_budget(self, budget_usage: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
        """Check if budget limits are approached or exceeded."""
        warnings = []
        if budget_usage.get("model_calls", 0) >= config.get("max_model_calls", 100) * 0.9:
            warnings.append("model_calls_near_limit")
        if budget_usage.get("sources", 0) >= config.get("max_sources", 30) * 0.9:
            warnings.append("sources_near_limit")
        return {"warnings": warnings}