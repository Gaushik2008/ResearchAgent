"""Evidence analyst agent for evidence analysis and claim generation."""

from typing import Any

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.providers import get_provider
from app.tools import (
    ClaimMappingQuery,
    ClaimMappingTool,
    SourceNormalizationTool,
)
from app.tools.base import ToolResult
from app.tools.evidence import ClaimRecord, EvidenceRecord

logger = get_logger(__name__)


class Claim(BaseModel):
    claim_id: str
    claim_text: str
    claim_type: str  # factual, numerical, comparative
    confidence: float
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    opposing_evidence_ids: list[str] = Field(default_factory=list)
    citation_ids: list[str] = Field(default_factory=list)
    uncertainty_classification: str = "unknown"  # well_supported, partially_supported, weakly_supported, contradicted
    evidence_gaps: list[str] = Field(default_factory=list)


class Contradiction(BaseModel):
    contradiction_id: str
    description: str
    claim_ids: list[str]
    evidence_ids: list[str]
    severity: str  # minor, moderate, major
    resolution: str | None = None
    contradiction_type: str | None = None  # methodological, dataset, population, temporal, definitional, unit, assumption, genuine


class EvidenceGap(BaseModel):
    gap_id: str
    description: str
    related_claim_ids: list[str]
    gap_type: str  # missing_evidence, insufficient_sources, conflicting_methods, temporal_gap
    suggested_action: str


class EvidenceAnalystInput(BaseModel):
    evidence: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    config: dict[str, Any]


class EvidenceAnalystOutput(BaseModel):
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    claims: list[dict[str, Any]] = Field(default_factory=list)
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    evidence_gaps: list[dict[str, Any]] = Field(default_factory=list)


class EvidenceAnalystAgent(BaseAgent[EvidenceAnalystInput, EvidenceAnalystOutput]):
    """Agent responsible for evidence analysis and claim generation."""

    SYSTEM_PROMPT = """You are an Evidence Analyst agent. Your job is to:
1. Aggregate research findings from multiple sources
2. Identify supporting and opposing evidence for each claim
3. Detect contradictions between sources and classify their type
4. Compare methodological quality
5. Distinguish observation from inference
6. Report uncertainty and evidence gaps with specific remediation actions

Preserve disagreement instead of manufacturing consensus.
Every claim MUST reference specific evidence IDs with exact quotes where available.
Classify contradictions by type: methodological, dataset, population, temporal, definitional, unit, assumption, genuine.
Output claims with confidence assessments, uncertainty classifications, and contradiction records."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="strong", temperature=0.2)
        provider = get_provider(self.config.model)
        self._claim_mapping = ClaimMappingTool(provider=provider)
        self._normalization = SourceNormalizationTool()

    async def execute(self, input_data: EvidenceAnalystInput) -> AgentResult[EvidenceAnalystOutput]:
        self.logger.info("Evidence analysis started", evidence_count=len(input_data.evidence))

        # Convert dict evidence to ClaimRecord/EvidenceRecord objects
        evidence_records = [EvidenceRecord(**e) if isinstance(e, dict) else e for e in input_data.evidence]
        source_records = input_data.sources

        # Create source lookup for assessment data
        source_lookup = {s.get("canonical_url", s.get("source_id", "")): s for s in source_records}

        # Extract claims from evidence dict format
        claim_records = []
        for ev in evidence_records:
            if ev.verification_status == "verified" and ev.extracted_finding:
                claim_records.append(ClaimRecord(
                    claim_text=ev.extracted_finding,
                    supporting_evidence_ids=[ev.evidence_id],
                    scope="specific_source",
                    uncertainty="low" if ev.confidence > 0.7 else "medium",
                ))

        # Map claims from evidence
        claims_result = await self._map_claims(claim_records, evidence_records, input_data.config)

        claims: list[dict[str, Any]] = []
        contradictions: list[dict[str, Any]] = []
        evidence_gaps: list[dict[str, Any]] = []

        if claims_result.success:
            claim_data = claims_result.data
            claims = [c.to_dict() for c in claim_data.get("claims", [])]
            contradictions = claim_data.get("contradictions", [])
            evidence_gaps = claim_data.get("evidence_gaps", [])

            # Enrich claims with evidence linkage and uncertainty classification
            for claim in claims:
                claim["uncertainty_classification"] = self._classify_uncertainty(claim, evidence_records)
                claim["evidence_gaps"] = self._identify_evidence_gaps(claim, evidence_records, source_lookup)

            # Enrich contradictions with type classification
            for contradiction in contradictions:
                contradiction["contradiction_type"] = self._classify_contradiction_type(
                    contradiction, evidence_records, source_lookup
                )

        return AgentResult(success=True, output=EvidenceAnalystOutput(
            evidence=input_data.evidence,
            claims=claims,
            contradictions=contradictions,
            evidence_gaps=evidence_gaps,
        ))

    def _classify_uncertainty(self, claim: dict[str, Any], evidence_records: list[EvidenceRecord]) -> str:
        """Classify the uncertainty level of a claim based on evidence."""
        supporting_ids = claim.get("supporting_evidence_ids", [])
        opposing_ids = claim.get("opposing_evidence_ids", [])
        confidence = claim.get("confidence", 0.5)

        # Count verified supporting evidence
        supporting_verified = sum(
            1 for eid in supporting_ids
            for er in evidence_records
            if er.evidence_id == eid and er.verification_status == "verified"
        )
        opposing_verified = sum(
            1 for eid in opposing_ids
            for er in evidence_records
            if er.evidence_id == eid and er.verification_status == "verified"
        )

        if opposing_verified > 0:
            return "contradicted"
        elif supporting_verified >= 3 and confidence > 0.8:
            return "well_supported"
        elif supporting_verified >= 2 and confidence > 0.6:
            return "partially_supported"
        elif supporting_verified >= 1:
            return "weakly_supported"
        else:
            return "unsupported"

    def _identify_evidence_gaps(self, claim: dict[str, Any], evidence_records: list[EvidenceRecord],
                                source_lookup: dict[str, Any]) -> list[str]:
        """Identify specific evidence gaps for a claim."""
        gaps = []
        supporting_ids = claim.get("supporting_evidence_ids", [])

        if not supporting_ids:
            gaps.append("No supporting evidence found")
            return gaps

        # Check for source diversity
        source_types = set()
        source_domains = set()
        for eid in supporting_ids:
            for er in evidence_records:
                if er.evidence_id == eid:
                    source = source_lookup.get(er.source_id, {})
                    source_types.add(source.get("source_type", "unknown"))
                    if source.get("canonical_url"):
                        from urllib.parse import urlparse
                        source_domains.add(urlparse(source["canonical_url"]).netloc)

        if len(source_types) == 1:
            gaps.append(f"Single source type ({list(source_types)[0]}) - lacks diversity")

        if len(source_domains) == 1:
            gaps.append("All evidence from single domain - potential bias")

        # Check for primary sources
        has_primary = any(
            source_lookup.get(er.source_id, {}).get("source_type") in ("primary", "academic")
            for er in evidence_records if er.evidence_id in supporting_ids
        )
        if not has_primary:
            gaps.append("No primary or academic sources - reliance on secondary sources")

        # Check for recent sources
        from datetime import datetime, timezone
        current_year = datetime.now(timezone.utc).year
        recent_sources = 0
        for eid in supporting_ids:
            for er in evidence_records:
                if er.evidence_id == eid:
                    source = source_lookup.get(er.source_id, {})
                    pub_date = source.get("publication_date")
                    if pub_date:
                        try:
                            year = int(str(pub_date)[:4])
                            if current_year - year <= 3:
                                recent_sources += 1
                        except (ValueError, TypeError):
                            pass

        if recent_sources == 0 and len(supporting_ids) > 0:
            gaps.append("No recent sources (last 3 years) - potential temporal gap")

        return gaps

    def _classify_contradiction_type(self, contradiction: dict[str, Any], evidence_records: list[EvidenceRecord],
                                     source_lookup: dict[str, Any]) -> str:
        """Classify the type of contradiction based on evidence characteristics."""
        evidence_ids = contradiction.get("evidence_ids", [])
        _ = contradiction.get("claim_ids", [])  # unused but available for future

        if not evidence_ids:
            return "unknown"

        # Get source metadata for conflicting evidence
        sources = []
        for eid in evidence_ids:
            for er in evidence_records:
                if er.evidence_id == eid:
                    source = source_lookup.get(er.source_id, {})
                    sources.append(source)

        if len(sources) < 2:
            return "unknown"

        # Check for methodological differences
        methodologies = {s.get("metadata", {}).get("methodology", "") for s in sources}
        if len(methodologies) > 1 and any(m for m in methodologies):
            return "methodological"

        # Check for dataset differences
        datasets = {s.get("metadata", {}).get("dataset", "") for s in sources}
        if len(datasets) > 1 and any(d for d in datasets):
            return "dataset"

        # Check for population differences
        populations = {s.get("metadata", {}).get("population", "") for s in sources}
        if len(populations) > 1 and any(p for p in populations):
            return "population"

        # Check for temporal differences
        years = set()
        for s in sources:
            pub_date = s.get("publication_date")
            if pub_date:
                try:
                    years.add(int(str(pub_date)[:4]))
                except (ValueError, TypeError):
                    pass
        if len(years) > 1 and (max(years) - min(years)) > 5:
            return "temporal"

        # Check for definitional differences
        definitions = {s.get("metadata", {}).get("definition", "") for s in sources}
        if len(definitions) > 1 and any(d for d in definitions):
            return "definitional"

        # Check for unit differences
        units = {s.get("metadata", {}).get("units", "") for s in sources}
        if len(units) > 1 and any(u for u in units):
            return "unit"

        # Check for assumption differences
        assumptions = {s.get("metadata", {}).get("assumptions", "") for s in sources}
        if len(assumptions) > 1 and any(a for a in assumptions):
            return "assumption"

        # Default to genuine disagreement
        return "genuine"

    async def _map_claims(
        self,
        claims: list[ClaimRecord],
        evidence: list[EvidenceRecord],
        config: dict[str, Any]
    ) -> ToolResult:
        """Map claims from evidence."""
        map_input = ClaimMappingQuery(
            claims=claims,
            evidence=evidence,
            research_question=config.get("research_question", ""),
        )
        return await self._claim_mapping.execute(map_input)
