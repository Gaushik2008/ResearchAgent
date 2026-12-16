"""Source verifier agent for source validation and evidence extraction."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.providers import get_provider
from app.tools import (
    EvidenceExtractionQuery,
    EvidenceExtractionTool,
    SourceNormalizationTool,
    SourceRecord,
    SourceVerificationQuery,
    SourceVerificationTool,
)

logger = get_logger(__name__)


class SourceAssessment(BaseModel):
    """Transparent source assessment with observable factors."""
    source_type: str
    authorship: str
    publisher: str
    publication_date: str | None
    methodology: str | None
    availability_of_evidence: bool
    relevance_score: float
    independence: bool
    retrieval_completeness: float
    publication_status: str
    known_limitations: list[str] = Field(default_factory=list)
    assessment_timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class VerifiedSource(BaseModel):
    source_id: str
    canonical_url: str
    title: str
    verified: bool
    verification_notes: str
    credibility_factors: dict[str, Any] = Field(default_factory=dict)
    assessment: SourceAssessment | None = None


class ExtractedEvidence(BaseModel):
    evidence_id: str
    source_id: str
    content_excerpt: str
    location: str | None = None
    extraction_method: str
    verification_status: str = "verified"
    limitations: str | None = None
    claim_ids: list[str] = Field(default_factory=list)
    exact_quote: str | None = None
    quote_context: str | None = None


class SourceVerifierInput(BaseModel):
    sources: list[dict[str, Any]]
    config: dict[str, Any]


class SourceVerifierOutput(BaseModel):
    sources: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)


class SourceVerifierAgent(BaseAgent[SourceVerifierInput, SourceVerifierOutput]):
    """Agent responsible for source validation and evidence extraction."""

    SYSTEM_PROMPT = """You are a Source Verifier agent. Your job is to:
1. Validate source existence and accessibility
2. Confirm source metadata accuracy
3. Check evidence-to-source correspondence
4. Evaluate provenance and credibility factors
5. Detect duplicate or suspicious sources
6. Detect citation mismatches
7. Reject fabricated identifiers

Source credibility MUST be represented through transparent, observable factors, not unexplained arbitrary scores.
Every assessment must explain WHY a source is credible or not.
Output verified sources with complete assessments and extracted evidence records with exact quotes."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.1)
        provider = get_provider(self.config.model)
        self._verification = SourceVerificationTool(provider=provider)
        self._evidence_extraction = EvidenceExtractionTool(provider=provider)
        self._normalization = SourceNormalizationTool()

    async def execute(self, input_data: SourceVerifierInput) -> AgentResult[SourceVerifierOutput]:
        self.logger.info("Source verification started", source_count=len(input_data.sources))

        verified_sources: list[dict[str, Any]] = []
        all_evidence: list[dict[str, Any]] = []

        # Convert input to SourceRecord objects
        source_records = [SourceRecord.from_dict(s) for s in input_data.sources]

        # Normalize and deduplicate first
        if source_records:
            norm_result = await self._normalization.execute({"sources": input_data.sources})
            if norm_result.success:
                source_records = [SourceRecord.from_dict(s) for s in norm_result.data["sources"]]

        for source in source_records:
            # Verify source
            verified = await self._verify_source(source)
            verified_sources.append(verified)

            # Extract evidence from verified sources
            if verified.get("verified"):
                extracted = await self._extract_evidence(source, input_data.config)
                all_evidence.extend(extracted)

        return AgentResult(success=True, output=SourceVerifierOutput(
            sources=verified_sources,
            evidence=all_evidence,
        ))

    def _assess_source_transparency(self, source: SourceRecord, verification_data: dict[str, Any] | None) -> SourceAssessment:
        """Assess source credibility using transparent, observable factors."""
        metadata = source.metadata
        is_preprint = metadata.get("is_preprint", False)
        venue_type = metadata.get("venue_type", "")
        citation_count = metadata.get("citation_count", 0)
        has_abstract = bool(metadata.get("abstract") or metadata.get("full_text"))
        has_full_text = bool(metadata.get("full_text") and len(metadata.get("full_text", "")) > len(metadata.get("abstract", "")))
        has_doi = bool(source.doi)
        publisher = source.publisher or "Unknown"

        # Determine publication status
        if is_preprint:
            publication_status = "preprint"
        elif venue_type == "journal":
            publication_status = "peer-reviewed"
        elif venue_type == "conference":
            publication_status = "peer-reviewed-conference"
        elif venue_type == "book":
            publication_status = "peer-reviewed-book"
        else:
            publication_status = "unknown"

        # Determine methodology
        abstract_text = (metadata.get("abstract", "") + " " + metadata.get("full_text", "")).lower()
        if any(term in abstract_text for term in ["experiment", "randomized", "controlled trial", "empirical study", "data analysis", "statistical"]):
            methodology = "empirical"
        elif any(term in abstract_text for term in ["review", "meta-analysis", "systematic review", "literature review"]):
            methodology = "review"
        elif any(term in abstract_text for term in ["theory", "framework", "model", "formal", "proof"]):
            methodology = "theoretical"
        else:
            methodology = "unknown"

        # Determine independence (simplified heuristic)
        independence = True  # Assume independent unless known conflicts

        # Relevance score (based on citation count, venue quality, and DOI presence)
        relevance = min(1.0, (citation_count / 100.0) + (0.2 if not is_preprint else 0.0) + (0.1 if has_doi else 0.0))

        # Retrieval completeness
        retrieval_completeness = 1.0 if has_full_text else (0.5 if has_abstract else 0.1)

        # Known limitations
        limitations = []
        if is_preprint:
            limitations.append("Preprint - not peer-reviewed")
        if not has_doi:
            limitations.append("No DOI available")
        if not has_full_text:
            limitations.append("Full text not available")
        if citation_count == 0:
            limitations.append("No citations yet")
        if source.source_type == "web":
            limitations.append("Web source - may lack formal review")

        # Add verification-specific limitations
        if verification_data:
            if verification_data.get("metadata_consistency", {}).get("issues"):
                limitations.append(f"Metadata issues: {verification_data['metadata_consistency']['issues']}")
            if verification_data.get("evidence_correspondence", {}).get("issues"):
                limitations.append(f"Evidence correspondence issues: {verification_data['evidence_correspondence']['issues']}")

        return SourceAssessment(
            source_type=source.source_type,
            authorship=", ".join(source.authors) if source.authors else "Unknown",
            publisher=publisher,
            publication_date=source.publication_date,
            methodology=methodology,
            availability_of_evidence=has_full_text,
            relevance_score=round(relevance, 2),
            independence=independence,
            retrieval_completeness=retrieval_completeness,
            publication_status=publication_status,
            known_limitations=limitations,
        )

    async def _verify_source(self, source: SourceRecord) -> dict[str, Any]:
        """Verify a single source."""
        verify_input = SourceVerificationQuery(
            source=source.to_dict(),
            evidence=[],
        )
        result = await self._verification.execute(verify_input)

        if result.success:
            verification_data = result.data
            is_verified = verification_data.get("verification_status") == "verified"

            # Build transparent assessment
            assessment = self._assess_source_transparency(source, verification_data)

            return {
                **source.to_dict(),
                "verified": is_verified,
                "verification_notes": "; ".join(verification_data.get("limitations", ["Verified"])),
                "credibility_factors": {
                    "metadata_consistency": verification_data.get("metadata_consistency", {}),
                    "evidence_correspondence": verification_data.get("evidence_correspondence", {}),
                    "publication_type": verification_data.get("publication_type", ""),
                    "source_independence": verification_data.get("source_independence", True),
                    "relevance_score": verification_data.get("relevance_score", 0.0),
                },
                "assessment": assessment.model_dump(),
            }
        else:
            # Even failed verification gets a transparent assessment
            assessment = self._assess_source_transparency(source, None)
            return {
                **source.to_dict(),
                "verified": False,
                "verification_notes": f"Verification failed: {result.error}",
                "credibility_factors": {},
                "assessment": assessment.model_dump(),
            }

    async def _extract_evidence(self, source: SourceRecord, config: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract evidence from a verified source."""
        full_text = source.metadata.get("full_text", "")
        if not full_text:
            return []

        extract_input = EvidenceExtractionQuery(
            source_id=source.source_id or source.canonical_url,
            source_content=full_text,
            source_metadata=source.metadata,
            research_question=config.get("research_question", ""),
            subquestions=config.get("research_questions", []),
        )
        result = await self._evidence_extraction.execute(extract_input)

        if result.success:
            evidence_list = result.data.get("evidence", [])
            enriched_evidence = []
            for ev in evidence_list:
                ev_dict = ev.to_dict() if hasattr(ev, "to_dict") else ev
                # Add claim linkage placeholder - will be populated by evidence_analyst
                ev_dict["claim_ids"] = ev_dict.get("claim_ids", [])
                # Ensure exact quote and context are preserved
                ev_dict["exact_quote"] = ev_dict.get("exact_quote", ev_dict.get("excerpt", "")[:500])
                ev_dict["quote_context"] = ev_dict.get("quote_context", "")
                enriched_evidence.append(ev_dict)
            return enriched_evidence
        else:
            self.logger.warning("Evidence extraction failed", error=result.error)
            return []
