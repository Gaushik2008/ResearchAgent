"""State reducers for safe parallel graph updates."""

from typing import Any

from app.workflows.state import ResearchState, TaskRecord, TaskStatus


def merge_task_results(
    current: dict[str, TaskRecord],
    updates: dict[str, TaskRecord]
) -> dict[str, TaskRecord]:
    """Merge task results by stable identifier, preserving completion status."""
    result = current.copy()
    for task_id, updated_task in updates.items():
        existing = result.get(task_id)
        if existing:
            # Preserve completed/failed status
            if existing.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                # Don't overwrite completed tasks
                continue
            # Preserve started_at if already set
            if existing.started_at and not updated_task.started_at:
                updated_task.started_at = existing.started_at
        result[task_id] = updated_task
    return result


def merge_source_refs(current: list[str], new_refs: list[str]) -> list[str]:
    """Merge source references, deduplicating."""
    seen = set(current)
    result = list(current)
    for ref in new_refs:
        if ref not in seen:
            seen.add(ref)
            result.append(ref)
    return result


def merge_evidence_refs(current: list[str], new_refs: list[str]) -> list[str]:
    """Merge evidence references, deduplicating."""
    seen = set(current)
    result = list(current)
    for ref in new_refs:
        if ref not in seen:
            seen.add(ref)
            result.append(ref)
    return result


def merge_claim_refs(current: list[str], new_refs: list[str]) -> list[str]:
    """Merge claim references, deduplicating."""
    seen = set(current)
    result = list(current)
    for ref in new_refs:
        if ref not in seen:
            seen.add(ref)
            result.append(ref)
    return result


def merge_contradiction_refs(current: list[str], new_refs: list[str]) -> list[str]:
    """Merge contradiction references, deduplicating."""
    seen = set(current)
    result = list(current)
    for ref in new_refs:
        if ref not in seen:
            seen.add(ref)
            result.append(ref)
    return result


def merge_budget(current: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    """Merge budget usage, summing numeric fields."""
    result = current.copy()
    numeric_fields = {
        "model_calls", "input_tokens", "output_tokens", "tool_calls",
        "sources_found", "execution_time_seconds", "report_revisions",
        "estimated_cost_usd"
    }
    for key, value in update.items():
        if key in numeric_fields and isinstance(value, (int, float)):
            result[key] = result.get(key, 0) + value
        else:
            result[key] = value
    return result


def apply_agent_result(
    state: ResearchState,
    agent_type: str,
    task_id: str,
    result: dict[str, Any],
    sources: list[str] | None = None,
    evidence: list[str] | None = None,
    claims: list[str] | None = None,
    contradictions: list[str] | None = None,
    budget_update: dict[str, Any] | None = None,
) -> ResearchState:
    """Apply agent execution result to state."""
    # Mark task completed
    state.mark_task_completed(task_id, result)

    # Merge references
    if sources:
        state.source_refs = merge_source_refs(state.source_refs, sources)
    if evidence:
        state.evidence_refs = merge_evidence_refs(state.evidence_refs, evidence)
    if claims:
        state.claim_refs = merge_claim_refs(state.claim_refs, claims)
    if contradictions:
        state.contradiction_refs = merge_contradiction_refs(state.contradiction_refs, contradictions)

    # Update budget
    if budget_update:
        state.budget = state.budget.model_copy(update=merge_budget(
            state.budget.model_dump(), budget_update
        ))

    state.updated_at = state.updated_at  # Trigger update
    return state


def apply_agent_error(
    state: ResearchState,
    task_id: str,
    error: str,
) -> ResearchState:
    """Apply agent execution error to state."""
    state.mark_task_failed(task_id, error)
    state.updated_at = state.updated_at
    return state


def compute_progress(state: ResearchState) -> float:
    """Compute overall progress percentage."""
    if not state.tasks:
        return 0.0

    total = len(state.tasks)
    if total == 0:
        return 0.0

    completed = len([t for t in state.tasks.values() if t.status == TaskStatus.COMPLETED])
    in_progress = len([t for t in state.tasks.values() if t.status == TaskStatus.IN_PROGRESS])

    # Weight: completed=1.0, in_progress=0.5, failed=0.0
    weighted = completed + (in_progress * 0.5)
    return min(1.0, weighted / total)
