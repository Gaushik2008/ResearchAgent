from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.agents.base import BaseAgent, AgentConfig, AgentResult
from app.core.logging import get_logger

logger = get_logger(__name__)


class Claim(BaseModel):
    claim_id: str
    claim_text: str
    claim_type: str  # factual, numerical, comparative
    confidence: float
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    opposing_evidence_ids: List[str] = Field(default_factory=list)
    citation_ids: List[str] = Field(default_factory=list)


class Contradiction(BaseModel):
    contradiction_id: str
    description: str
    claim_ids: List[str]
    evidence_ids: List[str]
    severity: str  # minor, moderate, major
    resolution: Optional[str] = None


class EvidenceAnalystInput(BaseModel):
    evidence: List[Dict[str, Any]]
    sources: List[Dict[str, Any]]
    config: Dict[str, Any]


class EvidenceAnalystOutput(BaseModel):
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    claims: List[Dict[str, Any]] = Field(default_factory=list)
    contradictions: List[Dict[str, Any]] = Field(default_factory=list)


class EvidenceAnalystAgent(BaseAgent[EvidenceAnalystInput, EvidenceAnalystOutput]):
    """Agent responsible for evidence analysis and claim generation."""

    SYSTEM_PROMPT = """You are an Evidence Analyst agent. Your job is to:
1. Aggregate research findings from multiple sources
2. Identify supporting and opposing evidence for each claim
3. Detect contradictions between sources
4. Compare methodological quality
5. Distinguish observation from inference
6. Report uncertainty and evidence gaps

Preserve disagreement instead of manufacturing consensus.
Every claim must reference specific evidence IDs.
Output claims with confidence assessments and contradiction records."""

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="strong", temperature=0.2)

    async def execute(self, input_data: EvidenceAnalystInput) -> AgentResult[EvidenceAnalystOutput]:
        self.logger.info("Evidence analysis started", evidence_count=len(input_data.evidence))

        claims = []
        contradictions = []

        # Group evidence by topic/theme (simplified)
        # Real implementation would use embeddings or LLM to cluster

        # Generate claims from evidence
        for i, ev in enumerate(input_data.evidence):
            claim = {
                "claim_id": f"claim_{i}",
                "claim_text": f"Finding derived from {ev.get('source_id', 'source')}: {ev.get('content_excerpt', '')[:100]}",
                "claim_type": "factual",
                "confidence": 0.7,
                "supporting_evidence_ids": [ev.get("evidence_id", f"ev_{i}")],
                "opposing_evidence_ids": [],
                "citation_ids": [ev.get("source_id", f"src_{i}")],
            }
            claims.append(claim)

        # Detect contradictions (simplified)
        if len(claims) > 1:
            contradictions.append({
                "contradiction_id": "contradiction_1",
                "description": "Sources differ on specific metrics or timelines",
                "claim_ids": [c["claim_id"] for c in claims[:2]],
                "evidence_ids": [c["supporting_evidence_ids"][0] for c in claims[:2] if c["supporting_evidence_ids"]],
                "severity": "moderate",
                "resolution": "Methodological differences in measurement; both perspectives presented",
            })

        return AgentResult(success=True, output=EvidenceAnalystOutput(
            evidence=input_data.evidence,
            claims=claims,
            contradictions=contradictions,
        ))