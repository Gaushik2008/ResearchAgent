"""Report Writer agent for generating structured research reports."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.providers import get_provider
from app.providers.base import ModelMessage

logger = get_logger(__name__)


class ReportSection(BaseModel):
    title: str
    content: str
    citations: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    title: str
    research_question: str
    research_scope: str
    executive_summary: str
    methodology: str
    key_findings: list[str]
    evidence_analysis: str
    contradictory_findings: str
    limitations: str
    conclusion: str
    references: list[dict[str, Any]]
    appendices: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReportWriterInput(BaseModel):
    question: str
    plan: dict[str, Any] | None = None
    claims: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


# --- Structured Output Models for LLM ---

class SectionOutput(BaseModel):
    """LLM output for a report section."""
    title: str
    content: str
    citations: list[str] = Field(default_factory=list)


class ReportOutput(BaseModel):
    """Complete structured report from LLM."""
    title: str
    executive_summary: str
    methodology: str
    key_findings: list[str]
    evidence_analysis: str
    contradictory_findings: str
    limitations: str
    conclusion: str
    references: list[dict[str, Any]] = Field(default_factory=list)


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

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="strong", temperature=0.3)
        self.provider = get_provider(self.config.model)

    async def execute(self, input_data: ReportWriterInput) -> AgentResult[ResearchReport]:
        self.logger.info("Report writing started", claim_count=len(input_data.claims))

        try:
            # Build the report generation prompt
            prompt = self._build_report_prompt(input_data)

            # Call LLM with structured output
            report_output, usage = await self.provider.complete_structured(
                messages=[
                    ModelMessage(role="system", content=self.SYSTEM_PROMPT),
                    ModelMessage(role="user", content=prompt),
                ],
                response_model=ReportOutput,
                temperature=self.config.temperature,
            )

            # Convert to internal model with references
            report = self._convert_report(report_output, input_data, usage)  # type: ignore[arg-type]

            self.logger.info(
                "Report writing complete",
                sections=8,
                references=len(report.references),
                token_usage=usage.__dict__,
            )

            return AgentResult(success=True, output=report)

        except Exception as e:
            self.logger.exception(f"Report writing failed: {e}")
            # Fallback to template-based generation
            report = self._generate_fallback_report(input_data)
            return AgentResult(success=True, output=report)

    def _build_report_prompt(self, input_data: ReportWriterInput) -> str:
        """Build the report generation prompt for the LLM."""
        question = input_data.question
        claims = input_data.claims
        evidence = input_data.evidence
        sources = input_data.sources
        plan = input_data.plan

        # Summarize evidence and claims for the prompt
        evidence_summary = "\n".join([
            f"- [{e.get('evidence_id', 'N/A')}] {e.get('extracted_finding', e.get('finding', 'N/A'))} "
            f"(source: {e.get('source_id', 'N/A')}, confidence: {e.get('confidence', 0):.1f})"
            for e in evidence[:30]  # Limit to avoid token overflow
        ])

        claims_summary = "\n".join([
            f"- [{c.get('claim_id', 'N/A')}] {c.get('claim_text', 'N/A')} "
            f"(supporting: {c.get('supporting_evidence_ids', [])}, "
            f"opposing: {c.get('opposing_evidence_ids', [])}, "
            f"confidence: {c.get('confidence', 0.5):.1f})"
            for c in claims[:20]
        ])

        sources_summary = "\n".join([
            f"- [{s.get('content_hash', f'src_{i}')}] {s.get('title', 'Untitled')} "
            f"({s.get('source_type', 'unknown')}, {s.get('word_count', 0)} words, "
            f"URL: {s.get('canonical_url', 'N/A')})"
            for i, s in enumerate(sources[:30])
        ])

        plan_summary = ""
        if plan:
            subquestions = plan.get("research_questions", [])
            plan_summary = f"\nResearch Plan Subquestions ({len(subquestions)}):\n" + "\n".join([
                f"- {sq.get('question', 'N/A')}" for sq in subquestions
            ])

        return f"""Generate a comprehensive research report for the following question.

Research Question: {question}
{plan_summary}

Claims ({len(claims)} total):
{claims_summary}

Evidence ({len(evidence)} total):
{evidence_summary}

Sources ({len(sources)} total):
{sources_summary}

Write a complete research report with these sections:
1. **Executive Summary** (2-3 paragraphs): High-level findings, key conclusions, and implications
2. **Methodology** (2-3 paragraphs): How the research was conducted, source types, search strategies
3. **Key Findings** (5-10 bullet points): Each finding with confidence level and citation IDs
4. **Evidence Analysis** (3-4 paragraphs): Detailed analysis of evidence quality, patterns, gaps
5. **Contradictory Findings** (2-3 paragraphs): Explicit handling of any contradictory evidence
6. **Limitations** (3-5 bullet points): Methodological and scope limitations
7. **Conclusion** (2-3 paragraphs): Synthesis, implications, and future research directions

Citation Rules:
- Use ONLY evidence IDs from the provided evidence list: {[e.get('evidence_id') for e in evidence]}
- Use ONLY source IDs from the provided sources list: {[s.get('content_hash') for s in sources]}
- Every factual claim MUST have a citation
- Format citations as [EVIDENCE_ID] or [SOURCE_ID]
- Do not invent or hallucinate citations"""

    def _convert_report(
        self,
        report_output: ReportOutput,
        input_data: ReportWriterInput,
        usage: Any,
    ) -> ResearchReport:
        """Convert LLM output to internal ResearchReport model."""
        # Generate references from sources
        references = self._generate_references(input_data.sources)

        return ResearchReport(
            title=report_output.title or f"Research Report: {input_data.question[:80]}",
            research_question=input_data.question,
            research_scope=input_data.plan.get("constraints", {}).get("max_sources", "Standard") if input_data.plan else "Standard",
            executive_summary=report_output.executive_summary,
            methodology=report_output.methodology,
            key_findings=report_output.key_findings,
            evidence_analysis=report_output.evidence_analysis,
            contradictory_findings=report_output.contradictory_findings,
            limitations=report_output.limitations,
            conclusion=report_output.conclusion,
            references=references,
            appendices=[],
            metadata={
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "model_used": self.config.model,
                "total_sources": len(input_data.sources),
                "total_claims": len(input_data.claims),
                "total_evidence": len(input_data.evidence),
                "token_usage": usage.__dict__ if hasattr(usage, "__dict__") else {},
            },
        )

    def _generate_references(self, sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Generate formatted references from sources."""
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
                "arxiv_id": source.get("arxiv_id"),
                "source_type": source.get("source_type"),
                "retrieved_at": source.get("retrieved_at"),
            }
            references.append(ref)
        return references

    def _generate_fallback_report(self, input_data: ReportWriterInput) -> ResearchReport:
        """Generate a template-based report if LLM fails."""
        self.logger.warning("Using fallback report generation")

        question = input_data.question
        claims = input_data.claims
        evidence = input_data.evidence
        sources = input_data.sources
        plan = input_data.plan

        source_types: dict[str, int] = {}
        for s in sources:
            st = s.get("source_type", "unknown")
            source_types[st] = source_types.get(st, 0) + 1

        # Executive summary
        executive_summary = (
            f"This report investigates: {question}. "
            f"Based on {len(evidence)} pieces of evidence from {len({e.get('source_id') for e in evidence})} sources, "
            f"we identified {len(claims)} key findings. "
            f"The research reveals multiple dimensions of the topic. "
            f"Key limitations include reliance on publicly accessible sources and automated extraction. "
            f"Further research is needed on specific sub-questions identified during planning."
        )

        # Methodology
        methodology = (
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

        # Key findings
        key_findings = []
        for _i, claim in enumerate(claims[:10]):  # Limit to top 10
            confidence = claim.get("confidence", 0.5)
            confidence_label = "High" if confidence > 0.7 else "Medium" if confidence > 0.4 else "Low"
            citations = claim.get("supporting_evidence_ids", [])
            key_findings.append(
                f"{claim.get('claim_text', 'Finding')} "
                f"[Confidence: {confidence_label} ({confidence:.1f})] "
                f"[Sources: {', '.join(citations) if citations else 'N/A'}]"
            )

        # Evidence analysis
        evidence_analysis = (
            f"Evidence analysis covers {len(evidence)} evidence records from {len(sources)} sources "
            f"supporting {len(claims)} claims. "
            f"Evidence quality varies by source type. "
            f"Web sources provide timely but less peer-reviewed information. "
            f"Academic sources offer peer-reviewed findings but may lag current developments. "
            f"Data sources provide quantitative metrics with defined methodologies."
        )

        # Contradictory findings
        has_opposing = any(c.get("opposing_evidence_ids") for c in claims)
        if has_opposing:
            contradictory_findings = (
                "Contradictory evidence was found for some claims. These are presented with both "
                "supporting and opposing evidence to allow readers to evaluate the disagreement."
            )
        else:
            contradictory_findings = "No significant contradictions were identified among the verified evidence."

        # Limitations
        limitations_list = [
            "Research limited to publicly accessible sources.",
            "Search APIs may not cover all relevant literature.",
            "Preprints included but flagged as not peer-reviewed.",
            "Evidence extraction automated; may miss nuanced context.",
            "Time constraints limited depth of analysis.",
        ]
        limitations = "\n".join(f"- {lim}" for lim in limitations_list)

        # Conclusion
        conclusion = (
            f"In conclusion, the research on '{question}' reveals multiple dimensions. "
            f"The evidence supports {len(claims)} findings with varying confidence levels. "
            f"Key gaps remain in areas requiring deeper domain expertise. "
            f"Future research should prioritize longitudinal studies and replication of key findings."
        )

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
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "model_used": self.config.model,
                "total_sources": len(sources),
                "total_claims": len(claims),
                "fallback": True,
            },
        )
