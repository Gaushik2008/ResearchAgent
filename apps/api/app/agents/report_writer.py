from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.agents.base import BaseAgent, AgentConfig, AgentResult
from app.core.logging import get_logger

logger = get_logger(__name__)


class ReportSection(BaseModel):
    title: str
    content: str
    citations: List[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    title: str
    research_question: str
    research_scope: str
    executive_summary: str
    methodology: str
    key_findings: List[str]
    evidence_analysis: str
    contradictory_findings: str
    limitations: str
    conclusion: str
    references: List[Dict[str, Any]]
    appendices: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ReportWriterInput(BaseModel):
    question: str
    plan: Optional[Dict[str, Any]] = None
    claims: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    config: Dict[str, Any] = Field(default_factory=dict)


class ReportWriterAgent(BaseAgent[ReportWriterInput, ResearchReport]):
    """Agent responsible for generating structured research reports."""

    SYSTEM_PROMPT = """You are a Report Writer agent. Your job is to:
1. Generate readable, well-structured research reports
2. Use validated evidence IDs for all citations
3. Produce executive summaries
4. Explain methodology
5. Present findings and limitations
6. Preserve citation mappings
7. Generate references and appendices

The writer must not create citations that do not exist in the evidence store.
Every factual claim must reference supporting evidence.
Output a complete ResearchReport with all sections populated."""

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="strong", temperature=0.3)

    async def execute(self, input_data: ReportWriterInput) -> AgentResult[ResearchReport]:
        self.logger.info("Report writing started", claim_count=len(input_data.claims))

        # Generate report sections
        report = self._generate_report(input_data)

        return AgentResult(success=True, output=report)

    def _generate_report(self, input_data: ReportWriterInput) -> ResearchReport:
        """Generate a complete research report."""
        question = input_data.question
        claims = input_data.claims
        evidence = input_data.evidence
        sources = input_data.sources
        plan = input_data.plan

        # Executive summary
        executive_summary = self._write_executive_summary(question, claims, evidence)

        # Methodology
        methodology = self._write_methodology(plan, sources)

        # Key findings
        key_findings = self._write_key_findings(claims)

        # Evidence analysis
        evidence_analysis = self._write_evidence_analysis(claims, evidence, sources)

        # Contradictory findings
        contradictory_findings = self._write_contradictions(claims)

        # Limitations
        limitations = self._write_limitations(sources, evidence)

        # Conclusion
        conclusion = self._write_conclusion(question, claims)

        # References
        references = self._generate_references(sources)

        return ResearchReport(
            title=f"Research Report: {question[:80]}",
            research_question=question,
            research_scope=plan.get("constraints", {}).get("max_sources", "Standard") if plan else "Standard",
            executive_summary=executive_summary,
            methodology=methodology,
            key_findings=key_findings,
            evidence_analysis=evidence_analysis,
            contradictory_findings=contradictory_findings,
            limitations=limitations,
            conclusion=conclusion,
            references=references,
            appendices=[],
            metadata={
                "generated_at": "2024-01-01T00:00:00Z",
                "model_used": self.config.model,
                "total_sources": len(sources),
                "total_claims": len(claims),
            },
        )

    def _write_executive_summary(
        self, question: str, claims: List[Dict[str, Any]], evidence: List[Dict[str, Any]]
    ) -> str:
        return (
            f"This report investigates: {question}. "
            f"Based on {len(evidence)} pieces of evidence from {len(set(e.get('source_id') for e in evidence))} sources, "
            f"we identified {len(claims)} key findings. "
            f"The research reveals [summary of main findings]. "
            f"Key limitations include [limitations]. "
            f"Further research is needed on [gaps]."
        )

    def _write_methodology(self, plan: Optional[Dict[str, Any]], sources: List[Dict[str, Any]]) -> str:
        source_types = {}
        for s in sources:
            st = s.get("source_type", "unknown")
            source_types[st] = source_types.get(st, 0) + 1

        return (
            f"This research followed a multi-agent approach with the following methodology:\n\n"
            f"1. **Planning**: Research question decomposed into subquestions and tasks.\n"
            f"2. **Source Discovery**: Parallel search across {', '.join(source_types.keys())} sources.\n"
            f"3. **Source Verification**: Each source validated for existence, metadata accuracy, and credibility.\n"
            f"4. **Evidence Extraction**: Relevant excerpts extracted with location tracking.\n"
            f"5. **Evidence Analysis**: Claims generated with supporting/opposing evidence mapping.\n"
            f"6. **Synthesis**: Contradictions identified, findings aggregated.\n"
            f"7. **Report Generation**: Structured report with full citation tracking.\n\n"
            f"Sources by type: {', '.join(f'{k}: {v}' for k, v in source_types.items())}.\n"
            f"Total sources: {len(sources)}."
        )

    def _write_key_findings(self, claims: List[Dict[str, Any]]) -> List[str]:
        findings = []
        for i, claim in enumerate(claims[:10]):  # Limit to top 10
            confidence = claim.get("confidence", 0.5)
            confidence_label = "High" if confidence > 0.7 else "Medium" if confidence > 0.4 else "Low"
            findings.append(
                f"{claim.get('claim_text', 'Finding')} "
                f"[Confidence: {confidence_label} ({confidence:.1f})] "
                f"[Sources: {', '.join(claim.get('citation_ids', []))}]"
            )
        return findings

    def _write_evidence_analysis(
        self, claims: List[Dict[str, Any]], evidence: List[Dict[str, Any]], sources: List[Dict[str, Any]]
    ) -> str:
        return (
            f"Evidence analysis covers {len(evidence)} evidence records from {len(sources)} sources "
            f"supporting {len(claims)} claims. "
            f"Evidence quality varies by source type. "
            f"Web sources provide timely but less peer-reviewed information. "
            f"Academic sources offer peer-reviewed findings but may lag current developments. "
            f"Data sources provide quantitative metrics with defined methodologies."
        )

    def _write_contradictions(self, claims: List[Dict[str, Any]]) -> str:
        # Check for claims with opposing evidence
        has_opposing = any(c.get("opposing_evidence_ids") for c in claims)
        if has_opposing:
            return "Contradictory evidence was found for some claims. These are presented with both supporting and opposing evidence to allow readers to evaluate the disagreement."
        return "No significant contradictions were identified among the verified evidence."

    def _write_limitations(self, sources: List[Dict[str, Any]], evidence: List[Dict[str, Any]]) -> str:
        limitations = [
            "Research limited to publicly accessible sources.",
            "Search APIs may not cover all relevant literature.",
            "Preprints included but flagged as not peer-reviewed.",
            "Evidence extraction automated; may miss nuanced context.",
            "Time constraints limited depth of analysis.",
        ]
        return "\n".join(f"- {lim}" for lim in limitations)

    def _write_conclusion(self, question: str, claims: List[Dict[str, Any]]) -> str:
        return (
            f"In conclusion, the research on '{question}' reveals multiple dimensions. "
            f"The evidence supports {len(claims)} findings with varying confidence levels. "
            f"Key gaps remain in [areas]. Future research should prioritize [directions]."
        )

    def _generate_references(self, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        references = []
        for i, source in enumerate(sources):
            ref = {
                "id": i + 1,
                "source_id": source.get("content_hash", f"src_{i}"),
                "title": source.get("title", "Untitled"),
                "authors": source.get("authors", []),
                "publisher": source.get("publisher", ""),
                "publication_date": source.get("publication_date"),
                "url": source.get("canonical_url"),
                "doi": source.get("doi"),
                "source_type": source.get("source_type"),
                "retrieved_at": source.get("retrieved_at"),
            }
            references.append(ref)
        return references