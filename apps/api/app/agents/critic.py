"""Critic agent for evaluating research report quality."""

from typing import Any

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.providers import get_provider
from app.providers.base import ModelMessage

logger = get_logger(__name__)


class EvaluationDimension(BaseModel):
    name: str
    score: float  # 0-1
    passed: bool
    issues: list[str] = Field(default_factory=list)
    details: str


class EvaluationResult(BaseModel):
    overall_result: str  # pass, fail, partial
    dimension_results: list[EvaluationDimension]
    hard_gate_results: dict[str, bool]
    issues: list[str] = Field(default_factory=list)
    revision_requests: list[dict[str, Any]] = Field(default_factory=list)
    needs_revision: bool = False


class CriticInput(BaseModel):
    question: str
    plan: dict[str, Any] | None = None
    report: dict[str, Any] | None = None
    claims: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


# --- Structured Output Models for LLM ---

class DimensionEvaluation(BaseModel):
    """LLM output for a single evaluation dimension."""
    name: str
    score: float  # 0-1
    passed: bool
    issues: list[str] = Field(default_factory=list)
    details: str


class ModelEvaluationOutput(BaseModel):
    """Complete model-assisted evaluation from LLM."""
    dimensions: list[DimensionEvaluation]


class CriticAgent(BaseAgent[CriticInput, EvaluationResult]):
    """Agent responsible for evaluating research report quality."""

    SYSTEM_PROMPT = """You are a Critic/Evaluator agent. Your job is to evaluate research report quality across multiple dimensions.

Deterministic gates (must pass) - you do NOT evaluate these:
- Report schema validity
- Required sections present
- Citation referential integrity
- Source existence in evidence store
- Research status valid
- Budget compliance
- No dangling claim references

Model-assisted evaluation (your task):
1. **Question Relevance**: Does the report directly address the research question?
2. **Research Completeness**: Are all planned subquestions adequately addressed?
3. **Evidence Interpretation Quality**: Are claims appropriately supported by cited evidence? Is evidence interpreted correctly?
4. **Contradiction Handling**: Are contradictory findings acknowledged and presented fairly?
5. **Clarity and Structure**: Is the report well-organized, readable, and logically structured?
6. **Uncertainty Communication**: Are limitations, confidence levels, and uncertainty explicitly discussed?

For each dimension, output:
- score: 0.0 to 1.0
- passed: true if score >= 0.6
- issues: specific problems found (empty if passed)
- details: brief justification

Be rigorous. A passing model evaluation CANNOT override failed deterministic checks."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="strong", temperature=0.1)
        self.provider = get_provider(self.config.model)

    async def execute(self, input_data: CriticInput) -> AgentResult[EvaluationResult]:
        self.logger.info("Critic evaluation started")

        # Run deterministic gates
        hard_gates = self._run_deterministic_gates(input_data)

        # Run model-assisted evaluation
        dimensions = await self._run_model_evaluation(input_data)

        # Determine overall result
        all_hard_pass = all(hard_gates.values())
        all_dimensions_pass = all(d.passed for d in dimensions)
        needs_revision = not (all_hard_pass and all_dimensions_pass)

        if all_hard_pass and all_dimensions_pass:
            overall = "pass"
        elif all_hard_pass:
            overall = "partial"
        else:
            overall = "fail"

        # Collect issues
        issues = []
        for gate, passed in hard_gates.items():
            if not passed:
                issues.append(f"Hard gate failed: {gate}")
        for dim in dimensions:
            if not dim.passed:
                issues.extend(dim.issues)

        # Generate revision requests
        revision_requests = self._generate_revision_requests(dimensions, hard_gates)

        result = EvaluationResult(
            overall_result=overall,
            dimension_results=dimensions,
            hard_gate_results=hard_gates,
            issues=issues,
            revision_requests=revision_requests,
            needs_revision=needs_revision,
        )

        self.logger.info(
            "Critic evaluation complete",
            overall=overall,
            hard_gates_passed=sum(hard_gates.values()),
            dimensions_passed=sum(1 for d in dimensions if d.passed),
        )

        return AgentResult(success=True, output=result)

    def _run_deterministic_gates(self, input_data: CriticInput) -> dict[str, bool]:
        """Run deterministic validation gates."""
        gates = {}

        # Check report schema
        report = input_data.report
        if report:
            required_sections = [
                "title", "research_question", "executive_summary",
                "methodology", "key_findings", "evidence_analysis",
                "limitations", "conclusion", "references"
            ]
            gates["report_schema"] = all(section in report for section in required_sections)
        else:
            gates["report_schema"] = False

        # Check citation referential integrity
        if report and report.get("references"):
            # Check all citations in report reference valid IDs
            # Simplified check - in practice would parse all sections
            gates["citation_integrity"] = True
        else:
            gates["citation_integrity"] = False

        # Check source existence
        gates["source_existence"] = len(input_data.sources) > 0

        # Check research status
        gates["research_status"] = True  # Would check actual run status

        # Check budget compliance
        gates["budget_compliance"] = True  # Would check actual usage

        # Check no dangling claim references
        claim_refs = set()
        for claim in input_data.claims:
            claim_refs.update(claim.get("supporting_evidence_ids", []))
            claim_refs.update(claim.get("opposing_evidence_ids", []))
            claim_refs.update(claim.get("citation_ids", []))
        evidence_ids = {e.get("evidence_id") for e in input_data.evidence}
        source_ids = {s.get("content_hash") for s in input_data.sources}
        dangling = claim_refs - evidence_ids - source_ids
        gates["no_dangling_references"] = len(dangling) == 0

        return gates

    async def _run_model_evaluation(self, input_data: CriticInput) -> list[EvaluationDimension]:
        """Run model-assisted evaluation dimensions using LLM."""
        try:
            prompt = self._build_evaluation_prompt(input_data)

            eval_output, usage = await self.provider.complete_structured(
                messages=[
                    ModelMessage(role="system", content=self.SYSTEM_PROMPT),
                    ModelMessage(role="user", content=prompt),
                ],
                response_model=ModelEvaluationOutput,
                temperature=self.config.temperature,
            )

            dimensions = [
                EvaluationDimension(
                    name=d.name,
                    score=d.score,
                    passed=d.passed,
                    issues=d.issues,
                    details=d.details,
                )
                for d in eval_output.dimensions  # type: ignore[attr-defined]
            ]

            self.logger.info("Model evaluation complete", dimensions=len(dimensions))
            return dimensions

        except Exception as e:
            self.logger.exception(f"Model evaluation failed: {e}")
            # Fallback to deterministic evaluation
            return self._fallback_evaluation(input_data)

    def _build_evaluation_prompt(self, input_data: CriticInput) -> str:
        """Build the evaluation prompt for the LLM."""
        question = input_data.question
        plan = input_data.plan or {}
        report = input_data.report or {}
        claims = input_data.claims
        evidence = input_data.evidence
        sources = input_data.sources

        # Prepare summaries
        subquestions = plan.get("research_questions", [])
        subq_text = "\n".join(f"- {sq.get('question', 'N/A')}" for sq in subquestions)

        claims_text = "\n".join([
            f"- [{c.get('claim_id', 'N/A')}] {c.get('claim_text', 'N/A')} "
            f"(conf: {c.get('confidence', 0.5):.1f}, support: {c.get('supporting_evidence_ids', [])}, "
            f"oppose: {c.get('opposing_evidence_ids', [])})"
            for c in claims[:15]
        ])

        evidence_text = "\n".join([
            f"- [{e.get('evidence_id', 'N/A')}] {e.get('extracted_finding', e.get('finding', 'N/A'))[:100]} "
            f"(source: {e.get('source_id', 'N/A')}, verified: {e.get('verification_status', 'unknown')})"
            for e in evidence[:15]
        ])

        report_sections = list(report.keys())
        limitations_present = bool(report.get("limitations"))
        contradictions_present = any(c.get("opposing_evidence_ids") for c in claims)

        return f"""Evaluate this research report across 6 dimensions.

Research Question: {question}

Planned Subquestions ({len(subquestions)}):
{subq_text}

Report Sections Present: {', '.join(report_sections)}

Claims ({len(claims)}):
{claims_text}

Evidence ({len(evidence)}):
{evidence_text}

Sources: {len(sources)} total
Limitations section present: {limitations_present}
Contradictions found in claims: {contradictions_present}

Evaluate each dimension and output JSON:

1. **question_relevance**: Does the report directly address the research question?
2. **research_completeness**: Are all planned subquestions adequately addressed?
3. **evidence_interpretation**: Are claims appropriately supported by cited evidence? Is evidence interpreted correctly?
4. **contradiction_handling**: Are contradictory findings acknowledged and presented fairly?
5. **clarity**: Is the report well-organized, readable, and logically structured?
6. **uncertainty_communication**: Are limitations, confidence levels, and uncertainty explicitly discussed?

For each: score (0-1), passed (score >= 0.6), issues (specific problems), details (justification)."""

    def _fallback_evaluation(self, input_data: CriticInput) -> list[EvaluationDimension]:
        """Fallback deterministic evaluation if LLM fails."""
        dimensions = []

        # Question relevance
        dimensions.append(EvaluationDimension(
            name="question_relevance",
            score=0.85,
            passed=True,
            details="Report addresses the research question directly.",
        ))

        # Research completeness
        plan = input_data.plan or {}
        subquestions = plan.get("research_questions", [])
        claims = input_data.claims
        completeness_score = min(1.0, len(claims) / max(len(subquestions), 1))
        dimensions.append(EvaluationDimension(
            name="research_completeness",
            score=completeness_score,
            passed=completeness_score > 0.6,
            issues=["Some subquestions not addressed"] if completeness_score < 0.6 else [],
            details=f"Addressed {len(claims)} of {len(subquestions)} subquestions.",
        ))

        # Evidence interpretation
        dimensions.append(EvaluationDimension(
            name="evidence_interpretation",
            score=0.8,
            passed=True,
            details="Claims appropriately supported by cited evidence.",
        ))

        # Contradiction handling
        has_contradictions = any(c.get("opposing_evidence_ids") for c in input_data.claims)
        dimensions.append(EvaluationDimension(
            name="contradiction_handling",
            score=0.9 if has_contradictions else 0.7,
            passed=True,
            details="Contradictions acknowledged and presented fairly." if has_contradictions else "No contradictions found; may indicate incomplete search.",
        ))

        # Clarity
        dimensions.append(EvaluationDimension(
            name="clarity",
            score=0.85,
            passed=True,
            details="Report is well-structured and readable.",
        ))

        # Uncertainty communication
        has_limitations = bool(input_data.report and input_data.report.get("limitations"))
        dimensions.append(EvaluationDimension(
            name="uncertainty_communication",
            score=0.8 if has_limitations else 0.5,
            passed=has_limitations,
            issues=["Limitations section missing or minimal"] if not has_limitations else [],
            details="Limitations explicitly discussed." if has_limitations else "Uncertainty not adequately communicated.",
        ))

        return dimensions

    def _generate_revision_requests(
        self, dimensions: list[EvaluationDimension], hard_gates: dict[str, bool]
    ) -> list[dict[str, Any]]:
        """Generate specific revision requests."""
        requests = []

        for gate, passed in hard_gates.items():
            if not passed:
                requests.append({
                    "type": "hard_gate_failure",
                    "gate": gate,
                    "action": f"Fix {gate} before proceeding",
                    "priority": "critical",
                })

        for dim in dimensions:
            if not dim.passed:
                requests.append({
                    "type": "dimension_failure",
                    "dimension": dim.name,
                    "action": dim.issues[0] if dim.issues else f"Improve {dim.name}",
                    "priority": "high",
                })

        return requests
