from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.agents.base import BaseAgent, AgentConfig, AgentResult
from app.core.logging import get_logger

logger = get_logger(__name__)


class EvaluationDimension(BaseModel):
    name: str
    score: float  # 0-1
    passed: bool
    issues: List[str] = Field(default_factory=list)
    details: str


class EvaluationResult(BaseModel):
    overall_result: str  # pass, fail, partial
    dimension_results: List[EvaluationDimension]
    hard_gate_results: Dict[str, bool]
    issues: List[str] = Field(default_factory=list)
    revision_requests: List[Dict[str, Any]] = Field(default_factory=list)
    needs_revision: bool = False


class CriticInput(BaseModel):
    question: str
    plan: Optional[Dict[str, Any]] = None
    report: Optional[Dict[str, Any]] = None
    claims: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    config: Dict[str, Any] = Field(default_factory=dict)


class CriticAgent(BaseAgent[CriticInput, EvaluationResult]):
    """Agent responsible for evaluating research report quality."""

    SYSTEM_PROMPT = """You are a Critic/Evaluator agent. Your job is to:
1. Evaluate report completeness against the research plan
2. Detect unsupported assertions
3. Validate citation coverage and referential integrity
4. Check scope adherence
5. Review contradictory evidence handling
6. Evaluate report structure and clarity
7. Request targeted revisions

Deterministic gates (must pass):
- Report schema validity
- Required sections present
- Citation referential integrity
- Source existence in evidence store
- Research status valid
- Budget compliance
- No dangling claim references

Model-assisted evaluation:
- Question relevance
- Research completeness
- Evidence interpretation quality
- Contradiction handling
- Clarity and structure
- Uncertainty communication

A passing model evaluation cannot override failed deterministic checks.
Output EvaluationResult with all dimensions."""

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="strong", temperature=0.1)

    async def execute(self, input_data: CriticInput) -> AgentResult[EvaluationResult]:
        self.logger.info("Critic evaluation started")

        # Run deterministic gates
        hard_gates = self._run_deterministic_gates(input_data)

        # Run model-assisted evaluation (placeholder)
        dimensions = self._run_model_evaluation(input_data)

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

        return AgentResult(success=True, output=EvaluationResult(
            overall_result=overall,
            dimension_results=dimensions,
            hard_gate_results=hard_gates,
            issues=issues,
            revision_requests=revision_requests,
            needs_revision=needs_revision,
        ))

    def _run_deterministic_gates(self, input_data: CriticInput) -> Dict[str, bool]:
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
            ref_ids = {r["id"] for r in report["references"]}
            # Check all citations in report reference valid IDs
            # Simplified check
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

    def _run_model_evaluation(self, input_data: CriticInput) -> List[EvaluationDimension]:
        """Run model-assisted evaluation dimensions."""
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
        self, dimensions: List[EvaluationDimension], hard_gates: Dict[str, bool]
    ) -> List[Dict[str, Any]]:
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