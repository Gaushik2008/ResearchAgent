"""Research plan validation."""


from pydantic import BaseModel, Field

from app.agents.planner import ResearchPlan, ResearchTaskPlan


class ValidationError(BaseModel):
    """Validation error detail."""
    code: str
    message: str
    field: str | None = None
    task_id: str | None = None


class ValidationResult(BaseModel):
    """Result of plan validation."""
    valid: bool
    errors: list[ValidationError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


VALID_AGENT_TYPES = {"web_researcher", "academic_researcher", "data_researcher"}
MAX_TASKS = {"quick": 15, "standard": 30, "deep": 50}


def validate_research_plan(plan: ResearchPlan, mode: str = "standard") -> ValidationResult:
    """Validate a research plan for execution."""
    errors: list[ValidationError] = []
    warnings: list[str] = []

    # Validate tasks
    task_ids = set()
    task_map: dict[str, ResearchTaskPlan] = {}

    for task in plan.tasks:
        # Check duplicate IDs
        if task.id in task_ids:
            errors.append(ValidationError(
                code="DUPLICATE_TASK_ID",
                message=f"Duplicate task ID: {task.id}",
                field="id",
                task_id=task.id,
            ))
        task_ids.add(task.id)
        task_map[task.id] = task

        # Validate agent type
        if task.agent_type not in VALID_AGENT_TYPES:
            errors.append(ValidationError(
                code="INVALID_AGENT_TYPE",
                message=f"Invalid agent type '{task.agent_type}' for task {task.id}. Must be one of: {', '.join(VALID_AGENT_TYPES)}",
                field="agent_type",
                task_id=task.id,
            ))

        # Validate dependencies exist
        for dep_id in task.dependencies:
            if dep_id not in task_ids:
                errors.append(ValidationError(
                    code="MISSING_DEPENDENCY",
                    message=f"Task {task.id} depends on non-existent task {dep_id}",
                    field="dependencies",
                    task_id=task.id,
                ))
            if dep_id == task.id:
                errors.append(ValidationError(
                    code="SELF_DEPENDENCY",
                    message=f"Task {task.id} cannot depend on itself",
                    field="dependencies",
                    task_id=task.id,
                ))

        # Validate subquestion references
        for sq_id in task.subquestion_ids:
            if not any(sq.id == sq_id for sq in plan.research_questions):
                warnings.append(f"Task {task.id} references unknown subquestion {sq_id}")

    # Check for cycles in dependency graph
    if not errors:  # Only check cycles if no other errors
        cycle_errors = _detect_cycles(task_map)
        errors.extend(cycle_errors)

    # Validate task count limits
    max_tasks = MAX_TASKS.get(mode, MAX_TASKS["standard"])
    if len(plan.tasks) > max_tasks:
        errors.append(ValidationError(
            code="EXCESSIVE_TASKS",
            message=f"Plan has {len(plan.tasks)} tasks, exceeding limit of {max_tasks} for mode '{mode}'",
            field="tasks",
        ))

    # Validate subquestions have tasks
    subq_with_tasks = set()
    for task in plan.tasks:
        for sq_id in task.subquestion_ids:
            subq_with_tasks.add(sq_id)

    for sq in plan.research_questions:
        if sq.id not in subq_with_tasks:
            warnings.append(f"Subquestion {sq.id} has no assigned tasks")

    # Validate constraints
    if plan.constraints:
        max_sources = plan.constraints.get("max_sources")
        if max_sources and not isinstance(max_sources, int):
            errors.append(ValidationError(
                code="INVALID_CONSTRAINT",
                message="max_sources must be an integer",
                field="constraints.max_sources",
            ))

        source_types = plan.constraints.get("source_types")
        if source_types and not isinstance(source_types, list):
            errors.append(ValidationError(
                code="INVALID_CONSTRAINT",
                message="source_types must be a list",
                field="constraints.source_types",
            ))

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


def _detect_cycles(task_map: dict[str, ResearchTaskPlan]) -> list[ValidationError]:
    """Detect cycles in task dependency graph using DFS."""
    errors: list[ValidationError] = []
    visited: set[str] = set()
    rec_stack: set[str] = set()
    path: list[str] = []

    def dfs(node_id: str) -> bool:
        visited.add(node_id)
        rec_stack.add(node_id)
        path.append(node_id)

        task = task_map[node_id]
        for dep_id in task.dependencies:
            if dep_id not in task_map:
                continue  # Already validated above
            if dep_id not in visited:
                if dfs(dep_id):
                    return True
            elif dep_id in rec_stack:
                # Found cycle
                cycle_start = path.index(dep_id)
                cycle = " -> ".join(path[cycle_start:] + [dep_id])
                errors.append(ValidationError(
                    code="DEPENDENCY_CYCLE",
                    message=f"Dependency cycle detected: {cycle}",
                    field="dependencies",
                    task_id=node_id,
                ))
                return True

        rec_stack.remove(node_id)
        path.pop()
        return False

    for task_id in task_map:
        if task_id not in visited:
            dfs(task_id)

    return errors


def build_execution_order(plan: ResearchPlan) -> list[str]:
    """Build topological execution order for tasks."""
    task_map = {task.id: task for task in plan.tasks}
    visited: set[str] = set()
    temp_mark: set[str] = set()
    order: list[str] = []

    def visit(node_id: str) -> None:
        if node_id in temp_mark:
            # Cycle detected - already validated
            return
        if node_id in visited:
            return

        temp_mark.add(node_id)
        task = task_map[node_id]
        for dep_id in task.dependencies:
            if dep_id in task_map:
                visit(dep_id)
        temp_mark.remove(node_id)
        visited.add(node_id)
        order.append(node_id)

    for task_id in task_map:
        if task_id not in visited:
            visit(task_id)

    return order
