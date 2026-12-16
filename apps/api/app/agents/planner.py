"""Planner agent for creating intelligent, adaptive research plans from user questions."""

from __future__ import annotations

import re
from typing import Any, cast

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.providers import get_provider
from app.providers.base import ModelMessage

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Plan models
# ---------------------------------------------------------------------------


class ResearchSubquestion(BaseModel):
    id: str
    question: str
    rationale: str
    priority: int = 1
    required_evidence_types: list[str] = Field(default_factory=list)


class ResearchTaskPlan(BaseModel):
    id: str
    name: str
    description: str
    agent_type: str  # web_researcher, academic_researcher, data_researcher
    subquestion_ids: list[str]
    dependencies: list[str] = Field(default_factory=list)
    priority: int = 1
    estimated_sources: int = 3


class ResearchPlan(BaseModel):
    objective: str
    research_questions: list[ResearchSubquestion]
    tasks: list[ResearchTaskPlan]
    constraints: dict[str, Any] = Field(default_factory=dict)
    completion_criteria: list[str] = Field(default_factory=list)
    intent: str = "factual"
    complexity: str = "moderate"
    temporal_scope: str | None = None
    quantitative_required: bool = False
    ambiguity_notes: list[str] = Field(default_factory=list)
    source_strategy: list[str] = Field(default_factory=list)


class PlannerInput(BaseModel):
    question: str
    mode: str
    config: dict[str, Any]


# --- Structured Output Models for LLM ---


class SubquestionPlan(BaseModel):
    """LLM output for a single subquestion."""

    id: str
    question: str
    rationale: str
    priority: int
    required_evidence_types: list[str] = Field(default_factory=list)


class TaskPlan(BaseModel):
    """LLM output for a single task."""

    id: str
    name: str
    description: str
    agent_type: str
    subquestion_ids: list[str]
    dependencies: list[str] = Field(default_factory=list)
    priority: int
    estimated_sources: int


class PlanOutput(BaseModel):
    """Complete structured plan from LLM."""

    research_questions: list[SubquestionPlan]
    tasks: list[TaskPlan]
    constraints: dict[str, Any] = Field(default_factory=dict)
    completion_criteria: list[str] = Field(default_factory=list)
    intent: str = "factual"
    complexity: str = "moderate"
    temporal_scope: str | None = None
    quantitative_required: bool = False
    ambiguity_notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Deterministic intent / complexity classification
# ---------------------------------------------------------------------------

_INTENT_PATTERNS: list[tuple[str, list[str]]] = [
    ("comparative", [r"\b(vs\.?|versus|compare|comparison|better|worse|pros and cons)\b"]),
    ("causal", [r"\b(why|cause|causes|caused|lead to|result(?:s|ed)? (?:in|from)|impact|effect)\b"]),
    ("quantitative", [r"\b(how (?:many|much)|percentage|statistics|statistical|rate|number of|growth|revenue|market size)\b"]),
    ("academic", [r"\b(paper|papers|study|studies|literature|research on|peer[- ]reviewed|journal|arxiv|meta[- ]analysis)\b"]),
    ("technical", [r"\b(how (?:do|does|to)|implement|architecture|framework|library|api|benchmark|performance)\b"]),
    ("historical", [r"\b(history|historical|origin(?:s)?|evolution|timeline|when (?:did|was)|who (?:invented|created))\b"]),
    ("definitional", [r"\b(what is|what are|define|definition|meaning of)\b"]),
]

_TEMPORAL_PATTERNS: list[tuple[str, str]] = [
    (r"\b(latest|current|recent(?:ly)?|today|now|202[4-9]|202[0-9])\b", "current"),
    (r"\b(historical|past|history|in the \d{3,4}s?|before \d{4})\b", "historical"),
    (r"\b(trend|over time|evolution|change(?:d)? (?:over|since))\b", "longitudinal"),
]

_COMPLEXITY_SIGNALS = {
    "high": [r"\band\b.*\band\b", r"\bcompare\b.*\bversus\b", r"\bimpact\b.*\bon\b", r"\bmultiple\b", r"\btrade[- ]?offs?\b", r"\bm\[ulti\][- ]?disciplinary\b"],
    "low": [r"^(what|who|when|where|how many)\b.+\?$"],
}

_QUANTITATIVE_SIGNALS = [r"\d", r"\b(percent|percentage|billion|million|thousand)\b", r"\b(statistic|data|rate|growth|measure)\b"]

_AMBIGUITY_SIGNALS = [
    (r"\b(best|worst|good|bad|better|worse)\b", "Superlative/comparative term without explicit criteria"),
    (r"\b(it|this|that|they)\b", "Potential unresolved pronoun reference"),
    (r"\b(most|many|few|some|several)\b", "Vague quantifier present"),
]


def _matches_any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def classify_question(question: str) -> dict[str, Any]:
    """Deterministic, offline classification of a research question.

    Runs before the LLM planning call so the prompt can be conditioned on
    observed signals, and so the fallback plan is question-aware.
    """
    q = question.strip()
    words = len(q.split())

    # Intent: first matching pattern wins (ordered most-specific first).
    intent = "factual"
    for name, patterns in _INTENT_PATTERNS:
        if _matches_any(patterns, q):
            intent = name
            break

    # Temporal scope.
    temporal_scope = None
    for pattern, scope in _TEMPORAL_PATTERNS:
        if re.search(pattern, q, re.IGNORECASE):
            temporal_scope = scope
            break

    # Complexity: length + signal patterns.
    complexity = "moderate"
    if words <= 8 and not _matches_any(_COMPLEXITY_SIGNALS["high"], q):
        complexity = "low"
    elif words >= 20 or _matches_any(_COMPLEXITY_SIGNALS["high"], q):
        complexity = "high"

    quantitative_required = _matches_any(_QUANTITATIVE_SIGNALS, q)

    ambiguity_notes = [note for pattern, note in _AMBIGUITY_SIGNALS if re.search(pattern, q, re.IGNORECASE)]

    return {
        "intent": intent,
        "complexity": complexity,
        "temporal_scope": temporal_scope,
        "quantitative_required": quantitative_required,
        "ambiguity_notes": ambiguity_notes,
        "word_count": words,
    }


def select_source_strategy(intent: str, quantitative_required: bool, mode: str) -> list[str]:
    """Choose which researcher agents are actually needed.

    Do not invoke every agent merely because nine agents exist; skip
    specialized researchers when the question does not call for them.
    """
    strategy: list[str] = []

    # Academic questions always warrant the academic researcher (except quick mode,
    # where latency dominates and web sources usually surface papers).
    if intent in {"academic", "comparative", "causal"} or mode == "deep":
        strategy.append("academic")

    # Quantitative questions warrant the data researcher.
    if quantitative_required or intent == "quantitative":
        strategy.append("data")

    # Web researcher is the default backbone for every plan.
    strategy.append("web")

    return strategy


# ---------------------------------------------------------------------------
# Planner agent
# ---------------------------------------------------------------------------


class PlannerAgent(BaseAgent[PlannerInput, ResearchPlan]):
    """Agent responsible for creating adaptive research plans from user questions.

    Uses deterministic question classification to condition the LLM prompt,
    then validates the returned plan as a DAG before accepting it.
    """

    SYSTEM_PROMPT = """You are a Research Planner agent. Your job is to decompose a user's research question into a structured, adaptive research plan.

Given a research question, its mode (quick/standard/deep), and pre-computed
classification signals (intent, complexity, temporal scope), you must:
1. Identify the core research objective
2. Break it down into specific, answerable subquestions
3. Create research tasks with appropriate agent assignments — ONLY the agents
   the question actually needs (do not invoke every agent type by default)
4. Define task dependencies forming a valid DAG
5. Adapt depth, source types and task count to the question's intent and complexity

Research Modes:
- QUICK: 2-4 subquestions, 3-8 tasks, max 10 sources, prioritize speed
- STANDARD: 4-8 subquestions, 8-16 tasks, max 30 sources, web + academic sources
- DEEP: 8-15 subquestions, 16-32 tasks, max 50 sources, web + academic + data sources

Agent Types:
- web_researcher: General web search, news, blogs, documentation, official sites
- academic_researcher: Academic papers, preprints, peer-reviewed literature, systematic reviews
- data_researcher: Numerical data, statistics, datasets, measurements

Adaptive rules:
- Definitional/factual questions need FEWER subquestions and mostly web sources.
- Academic literature questions must route most tasks to academic_researcher.
- Quantitative questions must route numerical evidence tasks to data_researcher.
- Comparative questions must research EACH side separately before comparison.
- Historical questions must respect the temporal scope; do not chase current data.
- For contested topics, include a subquestion for counter-evidence.

Output a valid plan. Every subquestion must be covered by at least one task.
Task dependencies must reference earlier task IDs only (valid DAG)."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.2)
        self.provider = get_provider(self.config.model)

    async def execute(self, input_data: PlannerInput) -> AgentResult[ResearchPlan]:
        self.logger.info("Planning research", question=input_data.question[:100], mode=input_data.mode)

        try:
            signals = classify_question(input_data.question)
            strategy = select_source_strategy(signals["intent"], signals["quantitative_required"], input_data.mode.lower())

            self.logger.info(
                "Question classified",
                intent=signals["intent"],
                complexity=signals["complexity"],
                temporal_scope=signals["temporal_scope"],
                quantitative=signals["quantitative_required"],
                strategy=strategy,
            )

            prompt = self._build_planning_prompt(input_data, signals, strategy)

            plan_output, usage = await self.provider.complete_structured(
                messages=[
                    ModelMessage(role="system", content=self.SYSTEM_PROMPT),
                    ModelMessage(role="user", content=prompt),
                ],
                response_model=PlanOutput,
                temperature=self.config.temperature,
            )
            plan_output = cast(PlanOutput, plan_output)

            plan = self._convert_plan(plan_output, input_data, signals, strategy)
            problems = self._validate_dag(plan)
            if problems:
                self.logger.warning("LLM plan invalid; using fallback", problems=problems[:3])
                plan = self._create_fallback_plan(input_data, signals, strategy)

            self.logger.info(
                "Planning complete",
                subquestions=len(plan.research_questions),
                tasks=len(plan.tasks),
                intent=plan.intent,
                complexity=plan.complexity,
                token_usage=usage.__dict__,
            )

            return AgentResult(success=True, output=plan)

        except Exception as e:
            self.logger.exception(f"Planning failed: {e}")
            plan = self._create_fallback_plan(input_data, classify_question(input_data.question), ["web"])
            return AgentResult(success=True, output=plan)

    # -- prompt construction --------------------------------------------------

    def _build_planning_prompt(
        self,
        input_data: PlannerInput,
        signals: dict[str, Any],
        strategy: list[str],
    ) -> str:
        mode = input_data.mode.lower()
        max_sources = input_data.config.get("max_sources", 30)
        max_time = input_data.config.get("max_time_seconds", 1800)

        mode_config = {
            "quick": {"subquestions": "2-4", "tasks": "3-8", "source_types": ["web"]},
            "standard": {"subquestions": "4-8", "tasks": "8-16", "source_types": ["web", "academic"]},
            "deep": {"subquestions": "8-15", "tasks": "16-32", "source_types": ["web", "academic", "data"]},
        }.get(mode, {"subquestions": "4-8", "tasks": "8-16", "source_types": ["web", "academic"]})

        strategy_line = {
            "web": "web_researcher (general web, docs, news)",
            "academic": "academic_researcher (papers, literature, reviews)",
            "data": "data_researcher (statistics, datasets, numerical evidence)",
        }
        allowed_agents = ", ".join(strategy_line[s] for s in strategy if s in strategy_line)

        temporal_line = (
            f"Temporal scope detected: {signals['temporal_scope']}. "
            + (
                "Prioritize appropriately recent sources; do not present historical data as current."
                if signals["temporal_scope"] == "current"
                else "Respect the historical/longitudinal framing in subquestions."
            )
            if signals["temporal_scope"]
            else "No explicit temporal scope detected; treat as evergreen unless subquestions imply otherwise."
        )

        ambiguity_line = ""
        if signals["ambiguity_notes"]:
            ambiguity_line = (
                "\nAmbiguity signals detected (consider resolving via scope-clarifying subquestions):\n- "
                + "\n- ".join(signals["ambiguity_notes"])
            )

        quantitative_line = (
            "The question requires quantitative evidence: route numerical/statistical tasks to data_researcher and preserve units, denominators and sample sizes."
            if signals["quantitative_required"]
            else "The question does not require quantitative evidence; do not route tasks to data_researcher unless clearly justified."
        )

        return f"""Create a detailed research plan for the following question.

Research Question: {input_data.question}
Mode: {input_data.mode.upper()}
Max Sources: {max_sources}
Max Time: {max_time} seconds

Pre-computed classification (trust these signals):
- Intent: {signals['intent']}
- Complexity: {signals['complexity']}
- {temporal_line}
- {quantitative_line}{ambiguity_line}

Allowed agent types for this question (do NOT use others):
{allowed_agents}

Requirements:
- Generate {mode_config['subquestions']} specific, answerable subquestions adapted to the intent
- Generate {mode_config['tasks']} research tasks
- Assign each task ONLY to an allowed agent type above
- Define dependencies between tasks (later tasks can depend on earlier ones; must form a DAG)
- Ensure all subquestions are addressed by at least one task
- For comparative questions, research each side before any comparison task
- For contested topics, include a counter-evidence subquestion
- Output valid JSON matching the schema

For each subquestion, provide:
1. A unique ID (sq_1, sq_2, ...)
2. The specific question
3. Rationale for why this subquestion matters
4. Priority (1 = highest)
5. Required evidence types (e.g., empirical, expert_opinion, benchmark, statistical, case_study)

For each task, provide:
1. A unique ID (task_1, task_2, ...)
2. A descriptive name
3. Detailed description
4. Agent type (from the allowed list only)
5. Which subquestion IDs this task addresses
6. Dependency task IDs (tasks that must complete first)
7. Priority
8. Estimated number of sources to retrieve"""

    # -- conversion & validation ------------------------------------------------

    def _convert_plan(
        self,
        plan_output: PlanOutput,
        input_data: PlannerInput,
        signals: dict[str, Any],
        strategy: list[str],
    ) -> ResearchPlan:
        """Convert LLM output to internal ResearchPlan model."""
        subquestions = [
            ResearchSubquestion(
                id=sq.id,
                question=sq.question,
                rationale=sq.rationale,
                priority=max(1, sq.priority),
                required_evidence_types=sq.required_evidence_types,
            )
            for sq in plan_output.research_questions
        ]

        subquestion_ids = {sq.id for sq in subquestions}
        valid_agents = {f"{s}_researcher" for s in strategy}

        tasks: list[ResearchTaskPlan] = []
        for task in plan_output.tasks:
            # Deterministic safety: drop tasks with invalid agent types or dangling subquestion refs.
            if task.agent_type not in valid_agents:
                continue
            mapped_ids = [sid for sid in task.subquestion_ids if sid in subquestion_ids]
            if not mapped_ids:
                continue
            tasks.append(
                ResearchTaskPlan(
                    id=task.id,
                    name=task.name,
                    description=task.description,
                    agent_type=task.agent_type,
                    subquestion_ids=mapped_ids,
                    dependencies=task.dependencies,
                    priority=max(1, task.priority),
                    estimated_sources=max(1, task.estimated_sources),
                )
            )

        return ResearchPlan(
            objective=input_data.question,
            research_questions=subquestions,
            tasks=tasks,
            constraints={
                "max_sources": input_data.config.get("max_sources", 30),
                "max_time_seconds": input_data.config.get("max_time_seconds", 1800),
                "source_types": strategy,
            },
            completion_criteria=plan_output.completion_criteria
            or [
                f"At least {len(subquestions)} subquestions addressed",
                f"Minimum {input_data.config.get('max_sources', 30) // 2} verified sources",
                "All claims have supporting evidence",
                "Contradictions identified and documented",
            ],
            intent=signals["intent"],
            complexity=signals["complexity"],
            temporal_scope=signals["temporal_scope"],
            quantitative_required=signals["quantitative_required"],
            ambiguity_notes=signals["ambiguity_notes"],
            source_strategy=strategy,
        )

    @staticmethod
    def _validate_dag(plan: ResearchPlan) -> list[str]:
        """Deterministically validate a plan: DAG structure and subquestion coverage.

        Returns a list of problems; empty means the plan is valid.
        """
        problems: list[str] = []
        task_ids = {t.id for t in plan.tasks}

        if not plan.tasks:
            problems.append("Plan contains no tasks")
            return problems

        # Dependencies must reference existing, EARLIER tasks (no cycles/self-refs).
        order = {t.id: i for i, t in enumerate(plan.tasks)}
        for task in plan.tasks:
            for dep in task.dependencies:
                if dep not in task_ids:
                    problems.append(f"Task {task.id} depends on unknown task {dep}")
                elif dep == task.id:
                    problems.append(f"Task {task.id} depends on itself")
                elif order[dep] >= order[task.id]:
                    problems.append(f"Task {task.id} depends on later/equal task {dep} (cycle risk)")

        # Every subquestion must be covered by at least one task.
        covered = {sid for t in plan.tasks for sid in t.subquestion_ids}
        for sq in plan.research_questions:
            if sq.id not in covered:
                problems.append(f"Subquestion {sq.id} is not covered by any task")

        # No dangling subquestion references (already filtered in _convert_plan, but
        # validate anyway for plans constructed elsewhere).
        known_sq = {sq.id for sq in plan.research_questions}
        for t in plan.tasks:
            for sid in t.subquestion_ids:
                if sid not in known_sq:
                    problems.append(f"Task {t.id} references unknown subquestion {sid}")

        return problems

    # -- deterministic fallback ------------------------------------------------

    def _create_fallback_plan(
        self,
        input_data: PlannerInput,
        signals: dict[str, Any] | None = None,
        strategy: list[str] | None = None,
    ) -> ResearchPlan:
        """Create a deterministic, question-aware fallback plan if LLM fails."""
        self.logger.warning("Using fallback plan generation")
        if signals is None:
            signals = classify_question(input_data.question)
        if strategy is None:
            strategy = select_source_strategy(signals["intent"], signals["quantitative_required"], input_data.mode.lower())

        mode = input_data.mode.lower()
        max_sources = input_data.config.get("max_sources", 30)

        # Scale plan size to complexity and mode.
        base_subquestions = {"quick": 3, "standard": 6, "deep": 10}.get(mode, 6)
        if signals["complexity"] == "low":
            num_subquestions = max(2, base_subquestions - 2)
        elif signals["complexity"] == "high":
            num_subquestions = base_subquestions + 2
        else:
            num_subquestions = base_subquestions

        subquestions = self._generate_subquestions(input_data.question, signals, num_subquestions)
        tasks = self._generate_tasks(subquestions, strategy, max_sources)

        plan = ResearchPlan(
            objective=input_data.question,
            research_questions=subquestions,
            tasks=tasks,
            constraints={
                "max_sources": max_sources,
                "max_time_seconds": input_data.config.get("max_time_seconds", 1800),
                "source_types": strategy,
            },
            completion_criteria=[
                f"At least {len(subquestions)} subquestions addressed",
                f"Minimum {max_sources // 2} verified sources",
                "All claims have supporting evidence",
                "Contradictions identified and documented",
            ],
            intent=signals["intent"],
            complexity=signals["complexity"],
            temporal_scope=signals["temporal_scope"],
            quantitative_required=signals["quantitative_required"],
            ambiguity_notes=signals["ambiguity_notes"],
            source_strategy=strategy,
        )

        # Fallback must be internally valid; log (don't crash) if not.
        problems = self._validate_dag(plan)
        if problems:
            self.logger.error("Fallback plan invalid", problems=problems)
        return plan

    def _generate_subquestions(
        self,
        question: str,
        signals: dict[str, Any],
        count: int,
    ) -> list[ResearchSubquestion]:
        """Generate intent-aware research subquestions from the main question."""
        intent = signals["intent"]
        temporal = signals["temporal_scope"]

        pools: dict[str, list[str]] = {
            "factual": [
                "What is the current state of knowledge on this topic?",
                "What are the key facts, definitions and established findings?",
                "What credible primary sources document this?",
            ],
            "comparative": [
                "What are the defining characteristics of each option being compared?",
                "What evidence exists on the relative strengths of each option?",
                "What are the documented trade-offs and limitations of each option?",
                "Under what conditions does each option perform better?",
            ],
            "causal": [
                "What is the proposed causal relationship?",
                "What evidence supports this causal explanation?",
                "What alternative explanations or confounding factors exist?",
                "What do empirical studies conclude about this relationship?",
            ],
            "quantitative": [
                "What numerical data and statistics are available on this topic?",
                "What are the methodologies, sample sizes and measurement units behind these figures?",
                "How have these figures changed over time?",
            ],
            "academic": [
                "What peer-reviewed literature exists on this topic?",
                "What are the main findings and methodological approaches in this literature?",
                "What systematic reviews or meta-analyses synthesize this evidence?",
                "Where do studies disagree, and why?",
            ],
            "technical": [
                "What are the main technical approaches and architectures?",
                "What benchmarks or empirical evaluations exist?",
                "What are the known limitations and failure modes?",
                "What do practitioners report about real-world usage?",
            ],
            "historical": [
                "What is the origin and early development of this topic?",
                "How did it evolve over time?",
                "What were the key events and turning points?",
                "What primary historical sources document this?",
            ],
            "definitional": [
                f"What is the precise definition of the concept in: {question}",
                "What are the different interpretations or schools of thought?",
                "What authoritative sources define this concept?",
            ],
        }

        base = pools.get(intent, pools["factual"])

        # Temporal scoping: replace "current" phrasing when the question is historical.
        if temporal == "historical":
            base = [sq.replace("current state of knowledge", "historical state of knowledge") for sq in base]

        # Quantitative questions always get a data subquestion.
        if signals["quantitative_required"] and not any("statistics" in sq.lower() or "numerical" in sq.lower() for sq in base):
            base.append("What quantitative data (with units, denominators and sample sizes) is available?")

        # Ambiguity: add a scope-clarifying subquestion rather than guessing.
        if signals["ambiguity_notes"]:
            base.append("What scope interpretation of the original question is most reasonable, and what are the alternatives?")

        selected = base[:count]

        return [
            ResearchSubquestion(
                id=f"sq_{i + 1}",
                question=sq,
                rationale=f"Addresses a key aspect of: {question}",
                priority=i + 1,
                required_evidence_types=self._evidence_types_for(intent),
            )
            for i, sq in enumerate(selected)
        ]

    @staticmethod
    def _evidence_types_for(intent: str) -> list[str]:
        return {
            "quantitative": ["statistical", "primary_data", "official_statistics"],
            "academic": ["peer_reviewed", "systematic_review", "meta_analysis"],
            "comparative": ["benchmark", "empirical", "expert_opinion"],
            "causal": ["empirical", "peer_reviewed", "counter_evidence"],
            "technical": ["documentation", "benchmark", "case_study"],
            "historical": ["primary_source", "archival", "expert_opinion"],
            "definitional": ["authoritative", "expert_opinion"],
        }.get(intent, ["empirical", "expert_opinion", "documentation"])

    def _generate_tasks(
        self,
        subquestions: list[ResearchSubquestion],
        strategy: list[str],
        max_sources: int,
    ) -> list[ResearchTaskPlan]:
        """Generate research tasks across the allowed agent types only."""
        agent_types = [f"{s}_researcher" for s in strategy]
        tasks: list[ResearchTaskPlan] = []
        task_id = 1
        per_task_sources = max(1, max_sources // max(1, len(subquestions) * len(agent_types)))

        for sq in subquestions:
            for agent_type in agent_types:
                tasks.append(
                    ResearchTaskPlan(
                        id=f"task_{task_id}",
                        name=f"{agent_type}: {sq.question[:50]}...",
                        description=f"Research subquestion {sq.id} using {agent_type}",
                        agent_type=agent_type,
                        subquestion_ids=[sq.id],
                        dependencies=[],
                        priority=sq.priority,
                        estimated_sources=per_task_sources,
                    )
                )
                task_id += 1

        return tasks
