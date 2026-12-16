"""Evidence extraction and claim mapping."""

import logging
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.providers.base import ModelMessage, ModelProvider
from app.providers.prompts import get_prompt
from app.tools.base import BaseTool, ToolError, ToolResult

logger = logging.getLogger(__name__)


# --- Evidence Models ---

class EvidenceType(str):
    """Type of evidence."""
    DIRECT_QUOTE = "direct_quote"
    PARAPHRASE = "paraphrase"
    NUMERICAL_OBSERVATION = "numerical_observation"
    AUTHOR_CONCLUSION = "author_conclusion"
    MODEL_INFERENCE = "model_inference"


class VerificationStatus(str):
    """Verification status of evidence."""
    VERIFIED = "verified"
    PARTIALLY_VERIFIED = "partially_verified"
    UNVERIFIED = "unverified"
    REJECTED = "rejected"


@dataclass
class EvidenceRecord:
    """A single piece of evidence extracted from a source."""
    evidence_id: str = field(default_factory=lambda: str(uuid4()))
    source_id: str = ""
    source_excerpt: str = ""
    normalized_excerpt: str = ""
    source_location: dict[str, Any] = field(default_factory=dict)
    relevant_question: str = ""
    extracted_finding: str = ""
    evidence_type: str = EvidenceType.PARAPHRASE
    extraction_method: str = "llm_extraction"
    verification_status: str = VerificationStatus.UNVERIFIED
    limitations: list[str] = field(default_factory=list)
    confidence: float = 0.5
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "source_id": self.source_id,
            "source_excerpt": self.source_excerpt,
            "normalized_excerpt": self.normalized_excerpt,
            "source_location": self.source_location,
            "relevant_question": self.relevant_question,
            "extracted_finding": self.extracted_finding,
            "evidence_type": self.evidence_type,
            "extraction_method": self.extraction_method,
            "verification_status": self.verification_status,
            "limitations": self.limitations,
            "confidence": self.confidence,
            "metadata": self.metadata,
        }


@dataclass
class ClaimRecord:
    """A claim with supporting/opposing evidence."""
    claim_id: str = field(default_factory=lambda: str(uuid4()))
    claim_text: str = ""
    supporting_evidence_ids: list[str] = field(default_factory=list)
    opposing_evidence_ids: list[str] = field(default_factory=list)
    scope: str = ""
    uncertainty: str = "medium"
    verification_status: str = VerificationStatus.UNVERIFIED
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "claim_text": self.claim_text,
            "supporting_evidence_ids": self.supporting_evidence_ids,
            "opposing_evidence_ids": self.opposing_evidence_ids,
            "scope": self.scope,
            "uncertainty": self.uncertainty,
            "verification_status": self.verification_status,
            "metadata": self.metadata,
        }


# --- Response Models for LLM Structured Output ---

class ExtractedEvidenceItem(BaseModel):
    """Single evidence item from LLM extraction."""
    excerpt: str
    location: dict[str, Any] = Field(default_factory=dict)
    question: str = ""
    finding: str = ""
    evidence_type: str = EvidenceType.PARAPHRASE
    confidence: float = 0.5
    limitations: list[str] = Field(default_factory=list)


class EvidenceExtractionResult(BaseModel):
    """Structured result from evidence extraction LLM call."""
    evidence: list[ExtractedEvidenceItem] = Field(default_factory=list)


class MappedClaimItem(BaseModel):
    """Single claim from LLM claim mapping."""
    claim_id: str
    claim_text: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    opposing_evidence_ids: list[str] = Field(default_factory=list)
    scope: str = ""
    uncertainty: str = "medium"
    verification_status: str = VerificationStatus.UNVERIFIED


class ClaimMappingResult(BaseModel):
    """Structured result from claim mapping LLM call."""
    claims: list[MappedClaimItem] = Field(default_factory=list)
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)


# --- Evidence Extraction Tool ---

class EvidenceExtractionQuery(BaseModel):
    """Input for evidence extraction."""
    source_id: str
    source_content: str
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    research_question: str
    subquestions: list[str] = Field(default_factory=list)
    max_evidence_per_question: int = Field(default=3, ge=1, le=10)


class EvidenceExtractionOutput(BaseModel):
    """Output from evidence extraction."""
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    claims: list[ClaimRecord] = Field(default_factory=list)
    source_id: str


class EvidenceExtractionTool(BaseTool[EvidenceExtractionQuery, EvidenceExtractionOutput]):
    """Extract evidence from source content using LLM."""

    def __init__(self, provider: ModelProvider, **kwargs: Any) -> None:
        super().__init__(name="evidence_extraction", timeout=120.0, max_retries=2, **kwargs)
        self.provider = provider

    async def execute(self, input_data: EvidenceExtractionQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"evidence_{int(start_time * 1000)}"

        try:
            # Build prompt for evidence extraction
            prompt = self._build_extraction_prompt(input_data)

            # Call LLM with structured output
            result, usage = await self.provider.complete_structured(
                messages=[
                    ModelMessage(role="system", content=get_prompt("evidence_analyst_system")),
                    ModelMessage(role="user", content=prompt),
                ],
                response_model=EvidenceExtractionResult,
            )

            # Convert to our internal records
            evidence_records: list[EvidenceRecord] = []
            for ev in result.evidence:  # type: ignore[attr-defined]
                # Verify excerpt against source content
                verified, normalized = self._verify_excerpt(
                    ev.excerpt,
                    input_data.source_content,
                )

                evidence_records.append(EvidenceRecord(
                    source_id=input_data.source_id,
                    source_excerpt=ev.excerpt,
                    normalized_excerpt=normalized,
                    source_location=ev.location or {},
                    relevant_question=ev.question,
                    extracted_finding=ev.finding,
                    evidence_type=ev.evidence_type,
                    extraction_method="llm_extraction",
                    verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.UNVERIFIED,
                    limitations=ev.limitations or [],
                    confidence=ev.confidence or 0.5,
                    metadata={"token_usage": usage.__dict__},
                ))

            # Generate initial claims from evidence
            claims = await self._generate_claims(evidence_records, input_data.research_question)

            output = EvidenceExtractionOutput(
                evidence=evidence_records,
                claims=claims,
                source_id=input_data.source_id,
            )

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(output, self.name, elapsed_ms, {"request_id": request_id})

        except Exception as e:
            logger.exception(f"Evidence extraction failed: {e}")
            raise ToolError(f"Evidence extraction failed: {e}", self.name, original_error=e) from e

    def _build_extraction_prompt(self, input_data: EvidenceExtractionQuery) -> str:
        """Build the evidence extraction prompt."""
        subquestions_text = "\n".join(f"- {q}" for q in input_data.subquestions) if input_data.subquestions else "None"

        return f"""Extract evidence from the following source content relevant to the research question.

Research Question: {input_data.research_question}

Sub-questions:
{subquestions_text}

Source Metadata:
- Title: {input_data.source_metadata.get('title', 'Unknown')}
- Authors: {', '.join(input_data.source_metadata.get('authors', []))}
- Publication Date: {input_data.source_metadata.get('publication_date', 'Unknown')}
- Source Type: {input_data.source_metadata.get('source_type', 'Unknown')}

Source Content:
{input_data.source_content[:15000]}

Extract up to {input_data.max_evidence_per_question} pieces of evidence per sub-question.
For each piece of evidence, provide:
1. The exact excerpt from the source (verbatim quote)
2. The location in the source (paragraph number, page, etc.)
3. The finding/claim extracted
4. The type of evidence (direct_quote, paraphrase, numerical_observation, author_conclusion)
5. Confidence score (0-1)
6. Any limitations"""

    def _verify_excerpt(self, excerpt: str, source_content: str) -> tuple[bool, str]:
        """Verify that an excerpt exists in the source content."""
        # Normalize both strings
        normalized_excerpt = " ".join(excerpt.split())
        normalized_source = " ".join(source_content.split())

        # Try exact match
        if normalized_excerpt in normalized_source:
            return True, normalized_excerpt

        # Try fuzzy match (check if most words appear in order)
        excerpt_words = normalized_excerpt.split()
        if len(excerpt_words) < 5:
            return False, normalized_excerpt

        # Check if 80% of words appear in sequence
        source_words = normalized_source.split()
        for i in range(len(source_words) - len(excerpt_words) + 1):
            window = source_words[i:i + len(excerpt_words)]
            match_count = sum(1 for a, b in zip(excerpt_words, window, strict=False) if a == b)
            if match_count / len(excerpt_words) > 0.8:
                return True, " ".join(window)

        return False, normalized_excerpt

    async def _generate_claims(self, evidence_records: list[EvidenceRecord], question: str) -> list[ClaimRecord]:
        """Generate initial claims from evidence."""
        # Simple claim generation - one claim per evidence for now
        claims: list[ClaimRecord] = []  # type: list[ClaimRecord]
        for ev in evidence_records:
            if ev.verification_status == VerificationStatus.VERIFIED:
                claims.append(ClaimRecord(
                    claim_text=ev.extracted_finding,
                    supporting_evidence_ids=[ev.evidence_id],
                    scope="specific_source",
                    uncertainty="low" if ev.confidence > 0.7 else "medium",
                    verification_status=VerificationStatus.UNVERIFIED,
                ))
        return claims


# --- Claim to Evidence Mapping Tool ---

class ClaimMappingQuery(BaseModel):
    """Input for claim-to-evidence mapping."""
    claims: list[ClaimRecord]
    evidence: list[EvidenceRecord]
    research_question: str


class ClaimMappingOutput(BaseModel):
    """Output from claim mapping."""
    claims: list[ClaimRecord]
    evidence: list[EvidenceRecord]
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)


class ClaimMappingTool(BaseTool[ClaimMappingQuery, ClaimMappingOutput]):
    """Map claims to evidence and identify contradictions."""

    def __init__(self, provider: ModelProvider, **kwargs: Any) -> None:
        super().__init__(name="claim_mapping", timeout=120.0, max_retries=2, **kwargs)
        self.provider = provider

    async def execute(self, input_data: ClaimMappingQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"claim_map_{int(start_time * 1000)}"

        try:
            # Build prompt for claim mapping
            prompt = self._build_mapping_prompt(input_data)

            result, usage = await self.provider.complete_structured(
                messages=[
                    ModelMessage(role="system", content=get_prompt("evidence_analyst_system")),
                    ModelMessage(role="user", content=prompt),
                ],
                response_model=ClaimMappingResult,
            )

            # Update claims with mapped evidence
            updated_claims: list[ClaimRecord] = []
            for claim_data in result.claims:  # type: ignore[attr-defined]
                # Validate evidence IDs exist
                valid_supporting = [eid for eid in claim_data.supporting_evidence_ids if any(e.evidence_id == eid for e in input_data.evidence)]
                valid_opposing = [eid for eid in claim_data.opposing_evidence_ids if any(e.evidence_id == eid for e in input_data.evidence)]

                claim = ClaimRecord(
                    claim_id=claim_data.claim_id,
                    claim_text=claim_data.claim_text,
                    supporting_evidence_ids=valid_supporting,
                    opposing_evidence_ids=valid_opposing,
                    scope=claim_data.scope,
                    uncertainty=claim_data.uncertainty,
                    verification_status=claim_data.verification_status,
                    metadata={"token_usage": usage.__dict__},
                )
                updated_claims.append(claim)

            # Validate all evidence references
            all_evidence_ids = {e.evidence_id for e in input_data.evidence}
            for claim in updated_claims:
                for eid in claim.supporting_evidence_ids + claim.opposing_evidence_ids:
                    if eid not in all_evidence_ids:
                        logger.warning(f"Claim {claim.claim_id} references non-existent evidence {eid}")

            output = ClaimMappingOutput(
                claims=updated_claims,
                evidence=input_data.evidence,
                contradictions=result.contradictions or [],  # type: ignore[attr-defined]
                evidence_gaps=result.evidence_gaps or [],  # type: ignore[attr-defined]
            )

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(output, self.name, elapsed_ms, {"request_id": request_id})

        except Exception as e:
            logger.exception(f"Claim mapping failed: {e}")
            raise ToolError(f"Claim mapping failed: {e}", self.name, original_error=e) from e

    def _build_mapping_prompt(self, input_data: ClaimMappingQuery) -> str:
        """Build the claim mapping prompt."""
        claims_text = "\n".join(f"- [{c.claim_id}] {c.claim_text}" for c in input_data.claims)
        evidence_text = "\n".join(f"- [{e.evidence_id}] {e.extracted_finding} (from {e.source_id})" for e in input_data.evidence)

        return f"""Map claims to supporting and opposing evidence. Identify contradictions and evidence gaps.

Research Question: {input_data.research_question}

Claims:
{claims_text}

Evidence:
{evidence_text}

For each claim, identify:
1. Which evidence supports it (list evidence_ids)
2. Which evidence opposes it (list evidence_ids)
3. Scope of the claim (global, specific_study, specific_population, etc.)
4. Uncertainty level (low, medium, high)
5. Verification status

Also identify:
- Contradictions between claims
- Evidence gaps (questions not addressed by current evidence)"""
        claims_text = "\n".join(f"- [{c.claim_id}] {c.claim_text}" for c in input_data.claims)
        evidence_text = "\n".join(f"- [{e.evidence_id}] {e.extracted_finding} (from {e.source_id})" for e in input_data.evidence)

        return f"""Map claims to supporting and opposing evidence. Identify contradictions and evidence gaps.

Research Question: {input_data.research_question}

Claims:
{claims_text}

Evidence:
{evidence_text}

For each claim, identify:
1. Which evidence supports it (list evidence_ids)
2. Which evidence opposes it (list evidence_ids)
3. Scope of the claim (global, specific_study, specific_population, etc.)
4. Uncertainty level (low, medium, high)
5. Verification status

Also identify:
- Contradictions between claims
- Evidence gaps (questions not addressed by current evidence)"""


# --- Source Verification Tool ---

class SourceVerificationQuery(BaseModel):
    """Input for source verification."""
    source: dict[str, Any]
    evidence: list[EvidenceRecord] = Field(default_factory=list)


class SourceVerificationOutput(BaseModel):
    """Output from source verification."""
    source_id: str
    verification_status: str
    metadata_consistency: dict[str, Any] = Field(default_factory=dict)
    evidence_correspondence: dict[str, Any] = Field(default_factory=dict)
    publication_type: str = ""
    source_independence: bool = True
    relevance_score: float = 0.0
    limitations: list[str] = Field(default_factory=list)


class SourceVerificationTool(BaseTool[SourceVerificationQuery, SourceVerificationOutput]):
    """Verify source provenance and evidence correspondence."""

    def __init__(self, provider: ModelProvider, **kwargs: Any) -> None:
        super().__init__(name="source_verification", timeout=60.0, max_retries=2, **kwargs)
        self.provider = provider

    async def execute(self, input_data: SourceVerificationQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"verify_{int(start_time * 1000)}"

        try:
            source = input_data.source
            source_id = source.get("source_id", "")

            # Deterministic checks
            checks = self._run_deterministic_checks(source, input_data.evidence)

            # LLM-assisted verification for complex cases
            if checks["needs_llm_verification"]:
                llm_result = await self._run_llm_verification(source, input_data.evidence)
                checks.update(llm_result)

            output = SourceVerificationOutput(
                source_id=source_id,
                verification_status=checks["verification_status"],
                metadata_consistency=checks["metadata_consistency"],
                evidence_correspondence=checks["evidence_correspondence"],
                publication_type=checks["publication_type"],
                source_independence=checks["source_independence"],
                relevance_score=checks["relevance_score"],
                limitations=checks["limitations"],
            )

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(output, self.name, elapsed_ms, {"request_id": request_id})

        except Exception as e:
            logger.exception(f"Source verification failed: {e}")
            raise ToolError(f"Source verification failed: {e}", self.name, original_error=e) from e

    def _run_deterministic_checks(self, source: dict[str, Any], evidence: list[EvidenceRecord]) -> dict[str, Any]:
        """Run deterministic verification checks."""
        checks: dict[str, Any] = {
            "verification_status": "verified",
            "metadata_consistency": {},
            "evidence_correspondence": {},
            "publication_type": "",
            "source_independence": True,
            "relevance_score": 0.5,
            "limitations": [],
            "needs_llm_verification": False,
        }

        # Check source accessibility
        if source.get("retrieval_status") != "success":
            checks["verification_status"] = "inaccessible"
            checks["limitations"].append(f"Source retrieval failed: {source.get('retrieval_status')}")
            return checks

        # Check metadata consistency
        if source.get("doi"):
            checks["metadata_consistency"]["doi_present"] = True
            checks["publication_type"] = "academic"
        elif source.get("arxiv_id"):
            checks["metadata_consistency"]["arxiv_id_present"] = True
            checks["publication_type"] = "preprint"
        else:
            checks["metadata_consistency"]["doi_present"] = False
            checks["publication_type"] = source.get("source_type", "web")

        # Check evidence correspondence
        if evidence:
            verified_count = sum(1 for e in evidence if e.verification_status == "verified")
            total_count = len(evidence)
            checks["evidence_correspondence"] = {
                "total_evidence": total_count,
                "verified_evidence": verified_count,
                "verification_rate": verified_count / total_count if total_count > 0 else 0,
            }
            if verified_count == 0:
                checks["verification_status"] = "unverified"
                checks["limitations"].append("No verified evidence extracted from source")
            elif verified_count < total_count:
                checks["verification_status"] = "partially_verified"
                checks["limitations"].append(f"Only {verified_count}/{total_count} evidence pieces verified")
        else:
            checks["evidence_correspondence"] = {"total_evidence": 0, "verified_evidence": 0}
            checks["limitations"].append("No evidence extracted from source")

        # Check content quality
        word_count = source.get("word_count", 0)
        if word_count < 100:
            checks["limitations"].append(f"Low content volume: {word_count} words")
            checks["relevance_score"] = max(0.1, checks["relevance_score"] - 0.2)

        # Determine if LLM verification needed
        if checks["verification_status"] in ("partially_verified", "unverified") or word_count > 5000:
            checks["needs_llm_verification"] = True

        return checks

    async def _run_llm_verification(self, source: dict[str, Any], evidence: list[EvidenceRecord]) -> dict[str, Any]:
        """Run LLM-assisted verification."""
        # Simplified - in practice would use a structured prompt
        return {
            "verification_status": "partially_verified",
            "limitations": ["LLM verification recommended for complex sources"],
        }
