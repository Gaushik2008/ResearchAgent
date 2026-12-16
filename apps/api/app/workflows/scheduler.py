"""Dependency-aware task scheduler for research workflow."""

from collections import defaultdict
from dataclasses import dataclass

from app.workflows.state import ResearchState, TaskStatus


@dataclass
class SchedulerConfig:
    """Scheduler configuration."""
    max_concurrent_tasks: int = 5
    max_tasks_per_agent: dict[str, int] | None = None


@dataclass
class ScheduledTask:
    """A task scheduled for execution."""
    task_id: str
    agent_type: str
    priority: int


class TaskScheduler:
    """Deterministic task scheduler with dependency resolution."""

    def __init__(self, config: SchedulerConfig | None = None):
        self.config = config or SchedulerConfig()

    def get_ready_tasks(
        self,
        state: ResearchState,
        budget_ok: bool = True
    ) -> list[ScheduledTask]:
        """
        Get tasks ready for execution.

        A task is ready if:
        1. All dependencies are satisfied (completed)
        2. Task is pending
        3. Run is active (not cancelled)
        4. Budget permits execution
        5. Concurrency limits allow it
        6. Agent-specific limits allow it
        """
        if state.cancellation_requested or state.is_terminal():
            return []

        if not budget_ok:
            return []

        ready_tasks = state.get_ready_tasks()
        running_tasks = state.get_running_tasks()

        # Check concurrency limit
        if len(running_tasks) >= self.config.max_concurrent_tasks:
            return []

        # Check agent-specific limits
        agent_counts: dict[str, int] = defaultdict(int)
        for task in running_tasks:
            agent_counts[task.agent_type] += 1

        # Sort by priority (lower = higher priority)
        ready_tasks.sort(key=lambda t: t.priority)

        scheduled: list[ScheduledTask] = []
        for task in ready_tasks:
            if len(scheduled) + len(running_tasks) >= self.config.max_concurrent_tasks:
                break

            agent_limit = self.config.max_tasks_per_agent
            if agent_limit and agent_counts.get(task.agent_type, 0) >= agent_limit.get(task.agent_type, 999):
                continue

            scheduled.append(ScheduledTask(
                task_id=task.id,
                agent_type=task.agent_type,
                priority=task.priority,
            ))
            agent_counts[task.agent_type] += 1

        return scheduled

    def should_continue_research(self, state: ResearchState) -> bool:
        """Check if research phase should continue."""
        # Check for pending or running research tasks
        research_agents = {"web_researcher", "academic_researcher", "data_researcher"}
        for task in state.tasks.values():
            if task.agent_type in research_agents:
                if task.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS):
                    return True
        return False

    def all_research_complete(self, state: ResearchState) -> bool:
        """Check if all research tasks are complete (success or failure)."""
        research_agents = {"web_researcher", "academic_researcher", "data_researcher"}
        for task in state.tasks.values():
            if task.agent_type in research_agents:
                if task.status == TaskStatus.PENDING:
                    return False
        return True

    def get_next_stage(self, state: ResearchState) -> str:
        """Determine the next workflow stage deterministically."""
        from app.workflows.state import WorkflowStage

        current = state.current_stage

        # Terminal states
        if state.terminal_status:
            return current

        # Cancellation
        if state.cancellation_requested:
            return WorkflowStage.CANCELLED

        # Budget exhausted check
        budget = state.budget
        if (budget.model_calls >= budget.max_model_calls or
            budget.input_tokens >= budget.max_input_tokens or
            budget.output_tokens >= budget.max_output_tokens or
            budget.sources_found >= budget.max_sources or
            budget.execution_time_seconds >= budget.max_execution_time_seconds):
            return WorkflowStage.BUDGET_EXHAUSTED

        # Stage transitions
        if current == WorkflowStage.CREATED:
            return WorkflowStage.PLANNING

        elif current == WorkflowStage.PLANNING:
            if state.plan and state.tasks:
                return WorkflowStage.RESEARCHING
            return WorkflowStage.PLANNING

        elif current == WorkflowStage.RESEARCHING:
            if not self.should_continue_research(state):
                # All research tasks done, check if any succeeded
                if state.source_refs:
                    return WorkflowStage.VERIFYING
                else:
                    return WorkflowStage.FAILED
            return WorkflowStage.RESEARCHING

        elif current == WorkflowStage.VERIFYING:
            if state.evidence_refs:
                return WorkflowStage.SYNTHESIZING
            else:
                return WorkflowStage.FAILED

        elif current == WorkflowStage.SYNTHESIZING:
            if state.claim_refs:
                return WorkflowStage.WRITING
            else:
                return WorkflowStage.FAILED

        elif current == WorkflowStage.WRITING:
            if state.report_ref:
                return WorkflowStage.EVALUATING
            return WorkflowStage.WRITING

        elif current == WorkflowStage.EVALUATING:
            if state.evaluation_ref:
                # Check if revision needed
                eval_data = state.__dict__.get("evaluation")
                if eval_data and eval_data.get("needs_revision"):
                    if state.revision_count < state.budget.max_report_revisions:
                        return WorkflowStage.REVISING
                return WorkflowStage.COMPLETED
            return WorkflowStage.EVALUATING

        elif current == WorkflowStage.REVISING:
            return WorkflowStage.WRITING

        return WorkflowStage.COMPLETED

    def get_next_agent(self, state: ResearchState, ready_tasks: list[ScheduledTask]) -> str | None:
        """Get the next agent to execute based on ready tasks."""
        if not ready_tasks:
            return None

        # Return the highest priority task's agent
        return ready_tasks[0].agent_type
