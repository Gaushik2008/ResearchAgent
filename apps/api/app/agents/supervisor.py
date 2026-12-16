"""Enhanced Supervisor agent with adaptive research intelligence."""

from __future__ import annotations

from typing import Any, Literal, cast

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.providers import get_provider
from app.providers.base import ModelMessage

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Structured output models
# ---------------------------------------------------------------------------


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
    budget_check: dict[str, Any] = Field(default_factory=dict)
    # Adaptive intelligence fields
    adaptive_action: str | None = None  # continue, refine, change_source, request_academic, investigate_contradiction, request_quantitative, reuse_evidence, revise, finalize
    target_subquestion_ids: list[str] = Field(default_factory=list)
    stop_reason: str | None = None


class SupervisorInput(BaseModel):
    state: dict[str, Any]
    plan: dict[str, Any] | None = None
    completed_tasks: list[dict[str, Any]] = Field(default_factory=list)
    evidence_summary: dict[str, Any] = Field(default_factory=dict)
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    budget_status: dict[str, Any] = Field(default_factory=dict)
    source_quality: dict[str, Any] = Field(default_factory=dict)


# --- Structured Output Models for LLM ---


class SupervisorOutput(BaseModel):
    """LLM output for supervisor decision."""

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
    budget_check: dict[str, Any] = Field(default_factory=dict)
    adaptive_action: str | None = None
    target_subquestion_ids: list[str] = Field(default_factory=list)
    stop_reason: str | None = None


# ---------------------------------------------------------------------------
# Deterministic adaptive intelligence analysis
# ---------------------------------------------------------------------------


def analyze_research_state(
    state: dict[str, Any],
    plan: dict[str, Any] | None,
    evidence_summary: dict[str, Any],
    contradictions: list[dict[str, Any]],
    budget_status: dict[str, Any],
    source_quality: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically analyze research state for adaptive decisions.

    Returns a dict of signals that condition the LLM prompt and fallback logic.
    """
    signals: dict[str, Any] = {
        "unanswered_subquestions": [],
        "weak_evidence_subquestions": [],
        "missing_primary_sources": [],
        "contradictory_findings": [],
        "outdated_information": [],
        "unreliable_sources": [],
        "insufficient_source_diversity": [],
        "unsupported_numerical_claims": [],
        "repeated_queries": [],
        "diminishing_returns": False,
    }

    if not plan:
        return signals

    all_subquestions = plan.get("research_questions", [])
    completed_tasks = state.get("completed_tasks", [])
    all_tasks = plan.get("tasks", [])

    # 1. Unanswered subquestions: subquestions with no completed tasks
    subq_covered = set()
    for task in all_tasks:
        if any(t.get("id") == task.get("id") and t.get("status") == "completed" for t in completed_tasks):
            for sid in task.get("subquestion_ids", []):
                subq_covered.add(sid)

    for sq in all_subquestions:
        if sq.get("id") not in subq_covered:
            signals["unanswered_subquestions"].append(sq.get("id"))

    # 2. Weak evidence: subquestions where evidence confidence is low
    evidence_by_subq = evidence_summary.get("by_subquestion", {})
    for sq in all_subquestions:
        subq_id = sq.get("id")
        ev = evidence_by_subq.get(subq_id, {})
        if ev.get("avg_confidence", 1.0) < 0.5 and ev.get("count", 0) > 0:
            signals["weak_evidence_subquestions"].append(subq_id)
        elif ev.get("count", 0) == 0 and subq_id in subq_covered:
            signals["weak_evidence_subquestions"].append(subq_id)

    # 3. Missing primary sources: subquestions that need primary sources but have none
    for sq in all_subquestions:
        required_types = sq.get("required_evidence_types", [])
        if any(t in required_types for t in ["primary_source", "primary_data", "official_statistics"]):
            sources = source_quality.get("by_subquestion", {}).get(sq.get("id"), [])
            has_primary = any(s.get("source_type") in ["primary", "original_research", "official"] for s in sources)
            if not has_primary:
                signals["missing_primary_sources"].append(sq.get("id"))

    # 4. Contradictory findings
    if contradictions:
        signals["contradictory_findings"] = [c.get("id") for c in contradictions if c.get("resolution_status") == "unresolved"]

    # 5. Outdated information: sources older than threshold for time-sensitive questions
    temporal_scope = plan.get("temporal_scope") or state.get("temporal_scope")
    if temporal_scope == "current":
        for sq in all_subquestions:
            sources = source_quality.get("by_subquestion", {}).get(sq.get("id"), [])
            for s in sources:
                pub_date = s.get("publication_date")
                if pub_date and is_outdated(pub_date, years=2):
                    signals["outdated_information"].append(sq.get("id"))
                    break

    # 6. Unreliable sources: high proportion of unverified/failed sources
    for sq in all_subquestions:
        sources = source_quality.get("by_subquestion", {}).get(sq.get("id"), [])
        if sources:
            unverified = sum(1 for s in sources if s.get("verification_status") in ["unverified", "failed"])
            if unverified / len(sources) > 0.5:
                signals["unreliable_sources"].append(sq.get("id"))

    # 7. Insufficient source diversity: only one source type
    for sq in all_subquestions:
        sources = source_quality.get("by_subquestion", {}).get(sq.get("id"), [])
        types = {s.get("source_type") for s in sources}
        if len(types) <= 1 and len(sources) >= 3:
            signals["insufficient_source_diversity"].append(sq.get("id"))

    # 8. Unsupported numerical claims
    claims = evidence_summary.get("claims", [])
    for claim in claims:
        if claim.get("requires_quantitative") and not claim.get("supporting_evidence"):
            signals["unsupported_numerical_claims"].append(claim.get("id"))

    # 9. Repeated queries: same search query used multiple times
    query_log = state.get("search_query_log", [])
    query_counts: dict[str, int] = {}
    for q in query_log:
        query_counts[q] = query_counts.get(q, 0) + 1
    signals["repeated_queries"] = [q for q, c in query_counts.items() if c > 2]

    # 10. Diminishing returns: many sources, low marginal evidence gain
    total_sources = budget_status.get("sources_found", 0)
    total_evidence = evidence_summary.get("total_evidence_count", 0)
    if total_sources > 20 and total_evidence / max(1, total_sources) < 0.1:
        signals["diminishing_returns"] = True

    return signals


def is_outdated(date_str: str, years: int = 2) -> bool:
    """Check if a publication date is older than the threshold."""
    from datetime import datetime

    try:
        pub_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        cutoff = datetime.now(pub_date.tzinfo).replace(year=datetime.now().year - years)
        return pub_date < cutoff
    except Exception:
        return False


def decide_adaptive_action(
    signals: dict[str, Any],
    state: dict[str, Any],
    budget_status: dict[str, Any],
) -> tuple[str | None, list[str], str | None]:
    """Deterministically choose an adaptive action from signals.

    Returns (action, target_subquestion_ids, stop_reason).
    """
    # Budget exhaustion always stops
    if budget_status.get("model_calls", 0) >= budget_status.get("max_model_calls", 100) * 0.95:
        return "finalize", [], "budget_exhausted"
    if budget_status.get("sources_found", 0) >= budget_status.get("max_sources", 30) * 0.95:
        return "finalize", [], "source_budget_exhausted"

    # Unresolved contradictions → investigate
    if signals["contradictory_findings"]:
        return "investigate_contradiction", signals["contradictory_findings"], None

    # Missing primary sources for subquestions that require them
    if signals["missing_primary_sources"]:
        return "request_academic", signals["missing_primary_sources"][:3], None

    # Unsupported numerical claims
    if signals["unsupported_numerical_claims"]:
        return "request_quantitative", signals["unsupported_numerical_claims"][:3], None

    # Weak evidence with remaining budget
    if signals["weak_evidence_subquestions"] and not signals["diminishing_returns"]:
        return "continue", signals["weak_evidence_subquestions"][:3], None

    # Unanswered subquestions with remaining budget
    if signals["unanswered_subquestions"] and not signals["diminishing_returns"]:
        return "continue", signals["unanswered_subquestions"][:3], None

    # Insufficient source diversity
    if signals["insufficient_source_diversity"]:
        return "change_source", signals["insufficient_source_diversity"][:3], None

    # Outdated info for current questions
    if signals["outdated_information"]:
        return "refine", signals["outdated_information"][:3], None

    # Unreliable sources
    if signals["unreliable_sources"]:
        return "change_source", signals["unreliable_sources"][:3], None

    # Diminishing returns → stop
    if signals["diminishing_returns"]:
        return "finalize", [], "diminishing_returns"

    # Nothing to do → finalize
    return "finalize", [], "sufficient_evidence_collected"


# ---------------------------------------------------------------------------
# Supervisor agent
# ---------------------------------------------------------------------------


class SupervisorAgent(BaseAgent[SupervisorInput, SupervisorDecision]):
    """Agent responsible for coordinating the research workflow with adaptive intelligence.

    Uses deterministic state analysis to identify gaps, weaknesses, and
    diminishing returns before asking the LLM for a decision.
    """

    SYSTEM_PROMPT = """You are a Supervisor agent coordinating a multi-agent research workflow
with adaptive intelligence. Your job is to:

1. Track the overall research progress
2. Decide which agent should run next based on completed work AND adaptive signals
3. Enforce resource budgets (model calls, tokens, time, sources, cost)
4. Handle failures and retries
5. Determine when the workflow is complete — STOP when evidence is sufficient

Workflow Stages:
- planning: Research plan created, tasks defined
- researching: Parallel source discovery and retrieval
- verifying: Source validation and evidence extraction
- synthesizing: Evidence analysis and contradiction detection
- writing: Report generation
- evaluating: Quality evaluation and revision
- completed: Final report ready
- revising: Report revision based on evaluation

Agent Types:
- web_researcher: General web search, news, blogs, documentation
- academic_researcher: Academic papers, preprints, peer-reviewed literature
- data_researcher: Numerical data, statistics, datasets, measurements
- verify: Source verification and evidence extraction
- synthesize: Evidence analysis and contradiction detection
- write: Report generation
- evaluate: Quality evaluation

Adaptive Actions (deterministic signals provided in prompt):
- continue: More research needed for unanswered/weak subquestions
- refine: Search queries need refinement (outdated, unreliable sources)
- change_source: Switch source provider/type for diversity/reliability
- request_academic: Need primary/peer-reviewed sources
- investigate_contradiction: Conflicting findings need resolution
- request_quantitative: Numerical claims need quantitative evidence
- reuse_evidence: Reuse already-verified evidence from other subquestions
- revise: Report needs targeted revision based on evaluation
- finalize: Sufficient evidence collected, proceed to report

Adaptive Stopping Conditions:
- All subquestions answered with adequate evidence
- Contradictions resolved or documented as unresolved
- Budget limits approached (95% of any budget)
- Diminishing returns detected (many sources, little new evidence)
- Maximum revision cycles reached

Output a SupervisorDecision with next_stage, next_agent, progress (0.0-1.0),
reasoning, budget_check, adaptive_action, target_subquestion_ids, stop_reason."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.1)
        self.provider = get_provider(self.config.model)

    async def execute(self, input_data: SupervisorInput) -> AgentResult[SupervisorDecision]:
        self.logger.info("Supervisor decision", completed_tasks=len(input_data.completed_tasks))

        try:
            # Deterministic adaptive analysis
            signals = analyze_research_state(
                state=input_data.state,
                plan=input_data.plan,
                evidence_summary=input_data.evidence_summary,
                contradictions=input_data.contradictions,
                budget_status=input_data.budget_status,
                source_quality=input_data.source_quality,
            )

            adaptive_action, target_subq_ids, stop_reason = decide_adaptive_action(
                signals, input_data.state, input_data.budget_status
            )

            self.logger.info(
                "Adaptive analysis",
                unanswered=len(signals["unanswered_subquestions"]),
                weak_evidence=len(signals["weak_evidence_subquestions"]),
                contradictions=len(signals["contradictory_findings"]),
                adaptive_action=adaptive_action,
                stop_reason=stop_reason,
            )

            # Build LLM prompt with adaptive signals
            prompt = self._build_supervisor_prompt(input_data, signals, adaptive_action, target_subq_ids, stop_reason)

            decision_output, usage = await self.provider.complete_structured(
                messages=[
                    ModelMessage(role="system", content=self.SYSTEM_PROMPT),
                    ModelMessage(role="user", content=prompt),
                ],
                response_model=SupervisorOutput,
                temperature=self.config.temperature,
            )
            decision_output = cast(SupervisorOutput, decision_output)

            decision = SupervisorDecision(
                next_stage=decision_output.next_stage,
                next_agent=decision_output.next_agent,
                progress=decision_output.progress,
                reasoning=decision_output.reasoning,
                budget_check=decision_output.budget_check,
                adaptive_action=decision_output.adaptive_action or adaptive_action,
                target_subquestion_ids=decision_output.target_subquestion_ids or target_subq_ids,
                stop_reason=decision_output.stop_reason or stop_reason,
            )

            self.logger.info(
                "Supervisor decision made",
                next_stage=decision.next_stage,
                next_agent=decision.next_agent,
                progress=decision.progress,
                adaptive_action=decision.adaptive_action,
                token_usage=usage.__dict__,
            )

            return AgentResult(success=True, output=decision)

        except Exception as e:
            self.logger.exception(f"Supervisor decision failed: {e}")
            decision = self._make_fallback_decision(input_data)
            return AgentResult(success=True, output=decision)

    def _build_supervisor_prompt(
        self,
        input_data: SupervisorInput,
        signals: dict[str, Any],
        adaptive_action: str | None,
        target_subq_ids: list[str],
        stop_reason: str | None,
    ) -> str:
        """Build the supervisor decision prompt with adaptive signals."""
        state = input_data.state
        plan = input_data.plan
        completed_tasks = input_data.completed_tasks

        current_stage = state.get("current_stage", "planning")
        progress = state.get("progress", 0.0)
        revision_count = state.get("revision_count", 0)
        config = state.get("config", {})
        max_revisions = config.get("max_report_revisions", 2)
        budget_usage = state.get("budget_usage", {})

        all_tasks = plan.get("tasks", []) if plan else []
        pending_tasks = [t for t in all_tasks if t.get("status") == "pending"]
        in_progress_tasks = [t for t in all_tasks if t.get("status") == "in_progress"]

        # Budget info
        model_calls = budget_usage.get("model_calls", 0)
        max_model_calls = config.get("max_model_calls", 100)
        sources_found = budget_usage.get("sources", 0)
        max_sources = config.get("max_sources", 30)

        evaluation = state.get("evaluation")
        needs_revision = evaluation and evaluation.get("needs_revision", False)

        # Format adaptive signals for LLM
        signal_lines = []
        if signals["unanswered_subquestions"]:
            signal_lines.append(f"- Unanswered subquestions: {signals['unanswered_subquestions'][:5]}")
        if signals["weak_evidence_subquestions"]:
            signal_lines.append(f"- Weak evidence subquestions: {signals['weak_evidence_subquestions'][:5]}")
        if signals["missing_primary_sources"]:
            signal_lines.append(f"- Missing primary sources for: {signals['missing_primary_sources'][:5]}")
        if signals["contradictory_findings"]:
            signal_lines.append(f"- Unresolved contradictions: {signals['contradictory_findings'][:5]}")
        if signals["outdated_information"]:
            signal_lines.append(f"- Potentially outdated sources for: {signals['outdated_information'][:5]}")
        if signals["unreliable_sources"]:
            signal_lines.append(f"- High unreliable source ratio for: {signals['unreliable_sources'][:5]}")
        if signals["insufficient_source_diversity"]:
            signal_lines.append(f"- Insufficient source diversity for: {signals['insufficient_source_diversity'][:5]}")
        if signals["unsupported_numerical_claims"]:
            signal_lines.append(f"- Unsupported numerical claims: {signals['unsupported_numerical_claims'][:5]}")
        if signals["repeated_queries"]:
            signal_lines.append(f"- Repeated search queries: {signals['repeated_queries'][:3]}")
        if signals["diminishing_returns"]:
            signal_lines.append("- Diminishing returns detected (many sources, little new evidence)")

        adaptive_signal = (
            f"\nAdaptive signal: {(adaptive_action or 'NONE').upper()}"
            f"\nTarget subquestions: {target_subq_ids}"
            f"\nStop reason: {stop_reason or 'N/A'}"
        )

        return f"""Make a workflow routing decision with adaptive intelligence.

Current State:
- Stage: {current_stage}
- Progress: {progress:.1%}
- Revision: {revision_count}/{max_revisions}
- Budget: {model_calls}/{max_model_calls} model calls, {sources_found}/{max_sources} sources
- Needs Revision: {needs_revision}

Tasks:
- Total: {len(all_tasks)}
- Pending: {len(pending_tasks)}
- In Progress: {len(in_progress_tasks)}
- Completed: {len(completed_tasks)}

Pending Tasks:
{self._format_tasks(pending_tasks[:5])}

In Progress Tasks:
{self._format_tasks(in_progress_tasks[:5])}

Evaluation: {evaluation.get("overall_result", "N/A") if evaluation else "Not run"}

ADAPTIVE INTELLIGENCE SIGNALS:
{chr(10).join(signal_lines) if signal_lines else "  (no issues detected)"}
{adaptive_signal}

Decide the next step. Consider:
1. Are there pending research tasks to dispatch?
2. Are all research tasks complete?
3. Adaptive signals — do any require action BEFORE normal flow continues?
4. Is verification needed?
5. Is synthesis needed?
5. Is writing needed?
6. Is evaluation needed?
7. Are budget limits exceeded?
8. Is revision needed (and within limits)?
9. Should we STOP due to adaptive stopping conditions?

Prefer FINALIZE when adaptive_action is 'finalize' or stop_reason is set.
When adaptive_action is 'continue', 'refine', 'change_source', 'request_academic',
'investigate_contradiction', or 'request_quantitative', route to the appropriate
research agent for the target subquestions.
When adaptive_action is 'revise', route to write stage with revision focus."""

    def _format_tasks(self, tasks: list[dict[str, Any]]) -> str:
        """Format tasks for prompt."""
        if not tasks:
            return "  (none)"
        lines = []
        for t in tasks:
            lines.append(f"  - {t.get('id')}: {t.get('agent_type')} - {t.get('name', '')[:60]}")
        return "\n".join(lines)

    def _make_fallback_decision(self, input_data: SupervisorInput) -> SupervisorDecision:
        """Fallback deterministic decision logic if LLM fails."""
        self.logger.warning("Using fallback supervisor decision logic")

        state = input_data.state
        plan = input_data.plan

        current_stage = state.get("current_stage", "planning")
        progress = state.get("progress", 0.0)
        revision_count = state.get("revision_count", 0)
        config = state.get("config", {})
        max_revisions = config.get("max_report_revisions", 2)
        budget_usage = state.get("budget_usage", {})

        all_tasks = plan.get("tasks", []) if plan else []
        pending_tasks = [t for t in all_tasks if t.get("status") == "pending"]
        in_progress_tasks = [t for t in all_tasks if t.get("status") == "in_progress"]

        model_calls = budget_usage.get("model_calls", 0)
        max_model_calls = config.get("max_model_calls", 100)
        sources_found = budget_usage.get("sources", 0)
        max_sources = config.get("max_sources", 30)

        budget_exceeded = (
            model_calls >= max_model_calls * 0.95
            or sources_found >= max_sources * 0.95
        )

        evaluation = state.get("evaluation")
        needs_revision = evaluation and evaluation.get("needs_revision", False)

        # Run deterministic adaptive analysis
        signals = analyze_research_state(
            state=state,
            plan=plan,
            evidence_summary=input_data.evidence_summary,
            contradictions=input_data.contradictions,
            budget_status=input_data.budget_status,
            source_quality=input_data.source_quality,
        )
        adaptive_action, target_subq_ids, stop_reason = decide_adaptive_action(
            signals, state, input_data.budget_status
        )

        # If adaptive action says finalize, do so immediately
        if adaptive_action == "finalize":
            return SupervisorDecision(
                next_stage="completed",
                next_agent="end",
                progress=1.0,
                reasoning=f"Adaptive stop: {stop_reason}",
                budget_check=self._check_budget(budget_usage, config),
                adaptive_action=adaptive_action,
                target_subquestion_ids=target_subq_ids,
                stop_reason=stop_reason,
            )

        # Otherwise follow normal stage-based logic, but consider adaptive signals
        if current_stage == "planning":
            if not pending_tasks:
                return SupervisorDecision(
                    next_stage="researching",
                    next_agent="web_researcher" if self._has_web_tasks(pending_tasks) else "verify",
                    progress=0.15,
                    reasoning="Planning complete, starting research phase",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action=adaptive_action,
                    target_subquestion_ids=target_subq_ids,
                )
            next_task = pending_tasks[0]
            return SupervisorDecision(
                next_stage="researching",
                next_agent=next_task.get("agent_type", "web_researcher"),
                progress=0.15,
                reasoning=f"Executing research task: {next_task.get('name')}",
                budget_check=self._check_budget(budget_usage, config),
                adaptive_action=adaptive_action,
                target_subquestion_ids=target_subq_ids,
            )

        elif current_stage == "researching":
            if pending_tasks:
                next_task = pending_tasks[0]
                return SupervisorDecision(
                    next_stage="researching",
                    next_agent=next_task.get("agent_type", "web_researcher"),
                    progress=min(0.5, progress + 0.05),
                    reasoning=f"Continuing research: {next_task.get('name')}",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action=adaptive_action,
                    target_subquestion_ids=target_subq_ids,
                )
            elif in_progress_tasks:
                return SupervisorDecision(
                    next_stage="researching",
                    next_agent="verify",
                    progress=0.5,
                    reasoning="All research tasks dispatched, waiting for completion",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action=adaptive_action,
                    target_subquestion_ids=target_subq_ids,
                )
            else:
                return SupervisorDecision(
                    next_stage="verifying",
                    next_agent="verify",
                    progress=0.55,
                    reasoning="Research complete, starting verification",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action=adaptive_action,
                    target_subquestion_ids=target_subq_ids,
                )

        elif current_stage == "verifying":
            if budget_exceeded:
                return SupervisorDecision(
                    next_stage="completed",
                    next_agent="end",
                    progress=1.0,
                    reasoning="Budget limit reached, ending workflow",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action="finalize",
                    stop_reason="budget_exhausted",
                )
            return SupervisorDecision(
                next_stage="synthesizing",
                next_agent="synthesize",
                progress=0.65,
                reasoning="Verification complete, starting synthesis",
                budget_check=self._check_budget(budget_usage, config),
                adaptive_action=adaptive_action,
                target_subquestion_ids=target_subq_ids,
            )

        elif current_stage == "synthesizing":
            if budget_exceeded:
                return SupervisorDecision(
                    next_stage="completed",
                    next_agent="end",
                    progress=1.0,
                    reasoning="Budget limit reached, ending workflow",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action="finalize",
                    stop_reason="budget_exhausted",
                )
            return SupervisorDecision(
                next_stage="writing",
                next_agent="write",
                progress=0.8,
                reasoning="Synthesis complete, starting report writing",
                budget_check=self._check_budget(budget_usage, config),
                adaptive_action=adaptive_action,
                target_subquestion_ids=target_subq_ids,
            )

        elif current_stage == "writing":
            if budget_exceeded:
                return SupervisorDecision(
                    next_stage="completed",
                    next_agent="end",
                    progress=1.0,
                    reasoning="Budget limit reached, ending workflow",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action="finalize",
                    stop_reason="budget_exhausted",
                )
            return SupervisorDecision(
                next_stage="evaluating",
                next_agent="evaluate",
                progress=0.9,
                reasoning="Report drafted, starting evaluation",
                budget_check=self._check_budget(budget_usage, config),
                adaptive_action=adaptive_action,
                target_subquestion_ids=target_subq_ids,
            )

        elif current_stage == "evaluating":
            if budget_exceeded:
                return SupervisorDecision(
                    next_stage="completed",
                    next_agent="end",
                    progress=1.0,
                    reasoning="Budget limit reached, ending workflow",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action="finalize",
                    stop_reason="budget_exhausted",
                )
            if needs_revision and revision_count < max_revisions:
                return SupervisorDecision(
                    next_stage="revising",
                    next_agent="write",
                    progress=0.95,
                    reasoning=f"Revision {revision_count + 1} needed",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action="revise",
                )
            else:
                return SupervisorDecision(
                    next_stage="completed",
                    next_agent="end",
                    progress=1.0,
                    reasoning="Evaluation passed, research complete",
                    budget_check=self._check_budget(budget_usage, config),
                    adaptive_action="finalize",
                    stop_reason="sufficient_evidence_collected",
                )

        elif current_stage == "revising":
            return SupervisorDecision(
                next_stage="writing",
                next_agent="write",
                progress=0.9,
                reasoning="Revision in progress",
                budget_check=self._check_budget(budget_usage, config),
                adaptive_action=adaptive_action,
                target_subquestion_ids=target_subq_ids,
            )

        # Default: end
        return SupervisorDecision(
            next_stage="completed",
            next_agent="end",
            progress=1.0,
            reasoning="Workflow complete",
            budget_check=self._check_budget(budget_usage, config),
            adaptive_action="finalize",
            stop_reason="workflow_complete",
        )

    def _has_web_tasks(self, tasks: list[dict[str, Any]]) -> bool:
        return any(t.get("agent_type") == "web_researcher" for t in tasks)

    def _check_budget(self, budget_usage: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        """Check if budget limits are approached or exceeded."""
        warnings = []
        if budget_usage.get("model_calls", 0) >= config.get("max_model_calls", 100) * 0.9:
            warnings.append("model_calls_near_limit")
        if budget_usage.get("sources", 0) >= config.get("max_sources", 30) * 0.9:
            warnings.append("sources_near_limit")
        if budget_usage.get("input_tokens", 0) >= config.get("max_input_tokens", 100000) * 0.9:
            warnings.append("input_tokens_near_limit")
        if budget_usage.get("output_tokens", 0) >= config.get("max_output_tokens", 50000) * 0.9:
            warnings.append("output_tokens_near_limit")
        return {"warnings": warnings}
