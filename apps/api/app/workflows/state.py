"""Typed research state for LangGraph workflow."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

UTC = timezone.utc


class TaskStatus(str):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class WorkflowStage(str):
    CREATED = "created"
    QUEUED = "queued"
    PLANNING = "planning"
    RESEARCHING = "researching"
    VERIFYING = "verifying"
    SYNTHESIZING = "synthesizing"
    WRITING = "writing"
    EVALUATING = "evaluating"
    REVISING = "revising"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"
    BUDGET_EXHAUSTED = "budget_exhausted"


class TaskRecord(BaseModel):
    """Task record in workflow state."""
    id: str
    agent_type: str
    name: str
    description: str
    subquestion_ids: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    priority: int = 1
    estimated_sources: int = 3
    status: str = TaskStatus.PENDING
    result: dict[str, Any] | None = None
    error: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


class BudgetRef(BaseModel):
    """Budget reference in workflow state."""
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    sources_found: int = 0
    execution_time_seconds: float = 0.0
    report_revisions: int = 0
    estimated_cost_usd: float = 0.0
    max_model_calls: int = 100
    max_input_tokens: int = 500000
    max_output_tokens: int = 100000
    max_tool_calls: int = 50
    max_sources: int = 30
    max_execution_time_seconds: int = 1800
    max_report_revisions: int = 2
    max_estimated_cost_usd: float = 5.00


# --- Evidence Intelligence Graph (Section 15) ---

class EvidenceRelationship(BaseModel):
    """Relationship between evidence and claims in the intelligence graph."""
    relationship_id: str
    source_node_id: str  # evidence_id, claim_id, or source_id
    target_node_id: str
    relationship_type: str  # supports, contradicts, related_to, derived_from, cites
    strength: float = 1.0  # 0-1 confidence in relationship
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceGraph(BaseModel):
    """Evidence Intelligence Graph: Research Question → Subquestion → Source → Evidence → Claim → Finding → Report Section."""
    nodes: dict[str, dict[str, Any]] = Field(default_factory=dict)  # node_id -> {type, label, data}
    edges: list[EvidenceRelationship] = Field(default_factory=list)

    def add_node(self, node_id: str, node_type: str, label: str, data: dict[str, Any]) -> None:
        self.nodes[node_id] = {"type": node_type, "label": label, "data": data}

    def add_edge(self, source_id: str, target_id: str, rel_type: str, strength: float = 1.0, metadata: dict[str, Any] | None = None) -> None:
        self.edges.append(EvidenceRelationship(
            relationship_id=f"{source_id}->{target_id}:{rel_type}",
            source_node_id=source_id,
            target_node_id=target_id,
            relationship_type=rel_type,
            strength=strength,
            metadata=metadata or {},
        ))

    def get_supporting_evidence(self, claim_id: str) -> list[str]:
        return [e.source_node_id for e in self.edges
                if e.target_node_id == claim_id and e.relationship_type == "supports"]

    def get_contradicting_evidence(self, claim_id: str) -> list[str]:
        return [e.source_node_id for e in self.edges
                if e.target_node_id == claim_id and e.relationship_type == "contradicts"]


# --- Research Coverage Map (Section 16) ---

class SubquestionCoverage(BaseModel):
    """Coverage status for a single research subquestion."""
    subquestion_id: str
    question: str
    status: str  # not_started, in_progress, completed, insufficient_evidence
    assigned_agents: list[str] = Field(default_factory=list)
    sources_collected: int = 0
    supporting_evidence_count: int = 0
    contradicting_evidence_count: int = 0
    unanswered_aspects: list[str] = Field(default_factory=list)
    coverage_score: float = 0.0  # 0-1
    limitations: list[str] = Field(default_factory=list)


class ResearchCoverageMap(BaseModel):
    """Research coverage view showing status of each subquestion."""
    subquestions: list[SubquestionCoverage] = Field(default_factory=list)
    overall_coverage: float = 0.0
    evidence_gaps: list[str] = Field(default_factory=list)
    unanswered_questions: list[str] = Field(default_factory=list)

    def update_coverage(self, subquestion_id: str, **kwargs: Any) -> None:
        for sq in self.subquestions:
            if sq.subquestion_id == subquestion_id:
                for k, v in kwargs.items():
                    if hasattr(sq, k):
                        setattr(sq, k, v)
                # Recalculate coverage score
                if sq.sources_collected > 0:
                    sq.coverage_score = min(1.0, (sq.supporting_evidence_count / 3.0) +
                        (0.2 if sq.contradicting_evidence_count == 0 else 0.1) +
                        (0.3 if sq.status == "completed" else 0.0))
                break
        self._recalculate_overall()

    def _recalculate_overall(self) -> None:
        if self.subquestions:
            self.overall_coverage = sum(sq.coverage_score for sq in self.subquestions) / len(self.subquestions)
        else:
            self.overall_coverage = 0.0


# --- Contradiction Intelligence Engine (Section 17) ---

class ContradictionAnalysis(BaseModel):
    """Detailed analysis of a contradiction."""
    contradiction_id: str
    description: str
    claim_ids: list[str]
    evidence_ids: list[str]
    severity: str  # minor, moderate, major
    contradiction_type: str  # methodological, dataset, population, temporal, definitional, unit, assumption, genuine
    explanation: str
    resolution: str | None = None
    unresolved_reason: str | None = None


class ContradictionEngine(BaseModel):
    """Advanced contradiction analysis capability."""
    contradictions: list[ContradictionAnalysis] = Field(default_factory=list)

    def add_contradiction(self, analysis: ContradictionAnalysis) -> None:
        self.contradictions.append(analysis)

    def get_unresolved(self) -> list[ContradictionAnalysis]:
        return [c for c in self.contradictions if c.resolution is None]

    def get_by_type(self, ctype: str) -> list[ContradictionAnalysis]:
        return [c for c in self.contradictions if c.contradiction_type == ctype]


class ResearchState(BaseModel):
    """Complete typed state for the research workflow."""
    # Schema version for migration support
    schema_version: int = 1

    # Run identification
    run_id: UUID
    tenant_id: UUID | None = None
    user_id: UUID | None = None

    # Research parameters
    question: str
    mode: str
    config: dict[str, Any] = Field(default_factory=dict)

    # Plan and tasks
    plan: dict[str, Any] | None = None
    tasks: dict[str, TaskRecord] = Field(default_factory=dict)
    task_order: list[str] = Field(default_factory=list)

    # Task status tracking
    completed_task_ids: list[str] = Field(default_factory=list)
    failed_task_ids: list[str] = Field(default_factory=list)
    pending_task_ids: list[str] = Field(default_factory=list)

    # Research artifacts (stored by reference ID, not embedded)
    collected_sources: list[dict[str, Any]] = Field(default_factory=list)
    verified_evidence: list[dict[str, Any]] = Field(default_factory=list)
    mapped_claims: list[dict[str, Any]] = Field(default_factory=list)
    draft_report: dict[str, Any] = Field(default_factory=dict)
    source_refs: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    claim_refs: list[str] = Field(default_factory=list)
    contradiction_refs: list[str] = Field(default_factory=list)

    # --- Innovation Features (Sections 15-18) ---
    evidence_graph: EvidenceGraph = Field(default_factory=EvidenceGraph)
    coverage_map: ResearchCoverageMap = Field(default_factory=ResearchCoverageMap)
    contradiction_engine: ContradictionEngine = Field(default_factory=ContradictionEngine)
    evidence_gaps: list[str] = Field(default_factory=list)
    revision_history: list[dict[str, Any]] = Field(default_factory=list)

    # Report and evaluation references
    report_ref: str | None = None
    evaluation_ref: str | None = None

    # Budget tracking
    budget: BudgetRef = Field(default_factory=BudgetRef)

    # Execution state
    revision_count: int = 0
    cancellation_requested: bool = False
    current_stage: str = WorkflowStage.CREATED
    terminal_status: str | None = None
    error_metadata: dict[str, Any] | None = None

    # Progress
    progress: float = 0.0

    # Timing
    started_at: str | None = None
    updated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())

    # Internal routing (not persisted)
    routing: Any = Field(default=None, exclude=True)
    evaluation: Any = Field(default=None, exclude=True)

    def get_pending_tasks(self) -> list[TaskRecord]:
        """Get all pending tasks."""
        return [self.tasks[tid] for tid in self.pending_task_ids if tid in self.tasks]

    def get_ready_tasks(self) -> list[TaskRecord]:
        """Get tasks ready for execution (dependencies satisfied)."""
        ready = []
        for tid in self.pending_task_ids:
            task = self.tasks.get(tid)
            if not task:
                continue
            deps_satisfied = all(
                dep_id in self.completed_task_ids
                for dep_id in task.dependencies
            )
            if deps_satisfied:
                ready.append(task)
        return ready

    def get_running_tasks(self) -> list[TaskRecord]:
        """Get currently running tasks."""
        return [
            self.tasks[tid] for tid in self.tasks
            if self.tasks[tid].status == TaskStatus.IN_PROGRESS
        ]

    def mark_task_started(self, task_id: str) -> None:
        """Mark a task as started."""
        if task_id in self.tasks:
            self.tasks[task_id].status = TaskStatus.IN_PROGRESS
            self.tasks[task_id].started_at = datetime.now(UTC).isoformat()
            if task_id in self.pending_task_ids:
                self.pending_task_ids.remove(task_id)
            self.updated_at = datetime.now(UTC).isoformat()

    def mark_task_completed(self, task_id: str, result: dict[str, Any] | None = None) -> None:
        """Mark a task as completed."""
        if task_id in self.tasks:
            self.tasks[task_id].status = TaskStatus.COMPLETED
            self.tasks[task_id].completed_at = datetime.now(UTC).isoformat()
            if result:
                self.tasks[task_id].result = result
            if task_id not in self.completed_task_ids:
                self.completed_task_ids.append(task_id)
            self.updated_at = datetime.now(UTC).isoformat()

    def mark_task_failed(self, task_id: str, error: str) -> None:
        """Mark a task as failed."""
        if task_id in self.tasks:
            self.tasks[task_id].status = TaskStatus.FAILED
            self.tasks[task_id].error = error
            self.tasks[task_id].completed_at = datetime.now(UTC).isoformat()
            if task_id not in self.failed_task_ids:
                self.failed_task_ids.append(task_id)
            if task_id in self.pending_task_ids:
                self.pending_task_ids.remove(task_id)
            self.updated_at = datetime.now(UTC).isoformat()

    def add_source_ref(self, ref: str) -> None:
        """Add a source reference."""
        if ref not in self.source_refs:
            self.source_refs.append(ref)

    def add_evidence_ref(self, ref: str) -> None:
        """Add an evidence reference."""
        if ref not in self.evidence_refs:
            self.evidence_refs.append(ref)

    def add_claim_ref(self, ref: str) -> None:
        """Add a claim reference."""
        if ref not in self.claim_refs:
            self.claim_refs.append(ref)

    def add_contradiction_ref(self, ref: str) -> None:
        """Add a contradiction reference."""
        if ref not in self.contradiction_refs:
            self.contradiction_refs.append(ref)

    def is_terminal(self) -> bool:
        """Check if workflow is in a terminal state."""
        return self.terminal_status is not None

    def can_resume(self) -> bool:
        """Check if workflow can be resumed."""
        if self.is_terminal():
            return self.terminal_status in (
                WorkflowStage.INTERRUPTED,
                WorkflowStage.CANCELLED,
                WorkflowStage.BUDGET_EXHAUSTED,
                WorkflowStage.PARTIAL,
                WorkflowStage.FAILED
            )
        return True

    # --- Evidence Graph Helpers ---
    def add_evidence_node(self, evidence_id: str, data: dict[str, Any]) -> None:
        self.evidence_graph.add_node(evidence_id, "evidence", f"Evidence {evidence_id[:8]}", data)

    def add_claim_node(self, claim_id: str, data: dict[str, Any]) -> None:
        self.evidence_graph.add_node(claim_id, "claim", f"Claim {claim_id[:8]}", data)

    def add_source_node(self, source_id: str, data: dict[str, Any]) -> None:
        self.evidence_graph.add_node(source_id, "source", f"Source {source_id[:8]}", data)

    def link_evidence_to_claim(self, evidence_id: str, claim_id: str, rel_type: str, strength: float = 1.0) -> None:
        self.evidence_graph.add_edge(evidence_id, claim_id, rel_type, strength)
        # Also update coverage map
        if rel_type == "supports":
            pass  # coverage updated elsewhere

    # --- Coverage Map Helpers ---
    def initialize_coverage(self, subquestions: list[dict[str, Any]]) -> None:
        self.coverage_map.subquestions = [
            SubquestionCoverage(
                subquestion_id=sq.get("id", f"sq_{i}"),
                question=sq.get("question", ""),
                status="not_started",
            )
            for i, sq in enumerate(subquestions)
        ]
        self.coverage_map._recalculate_overall()

    def update_subquestion_coverage(self, subquestion_id: str, **kwargs: Any) -> None:
        self.coverage_map.update_coverage(subquestion_id, **kwargs)


def create_initial_state(
    run_id: UUID,
    question: str,
    mode: str,
    config: dict[str, Any],
    tenant_id: UUID | None = None,
    user_id: UUID | None = None,
) -> ResearchState:
    """Create initial research state."""
    budget_config = config.get("budget", {})
    return ResearchState(
        run_id=run_id,
        tenant_id=tenant_id,
        user_id=user_id,
        question=question,
        mode=mode,
        config=config,
        current_stage=WorkflowStage.CREATED,
        budget=BudgetRef(
            max_model_calls=budget_config.get("max_model_calls", 100),
            max_input_tokens=budget_config.get("max_input_tokens", 500000),
            max_output_tokens=budget_config.get("max_output_tokens", 100000),
            max_tool_calls=budget_config.get("max_tool_calls", 50),
            max_sources=budget_config.get("max_sources", 30),
            max_execution_time_seconds=budget_config.get("max_execution_time_seconds", 1800),
            max_report_revisions=budget_config.get("max_report_revisions", 2),
            max_estimated_cost_usd=budget_config.get("max_estimated_cost_usd", 5.00),
        ),
    )
