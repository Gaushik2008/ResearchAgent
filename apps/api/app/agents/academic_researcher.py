"""Academic researcher agent using real academic search tools."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.tools import (
    SourceNormalizationTool,
    SourceRecord,
)
from app.tools.academic_search import (
    AcademicSearchManager,
    ArxivQuery,
    CrossrefQuery,
    OpenAlexQuery,
)
from app.tools.base import ToolResult

logger = get_logger(__name__)


class AcademicSource(BaseModel):
    title: str
    authors: list[str]
    venue: str | None = None
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    abstract: str
    url: str | None = None
    source_type: str = "academic"
    is_preprint: bool = False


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


class AcademicResearcherInput(BaseModel):
    tasks: list[dict[str, Any]]
    config: dict[str, Any]


class AcademicResearcherOutput(BaseModel):
    sources: list[dict[str, Any]] = Field(default_factory=list)
    tasks: list[dict[str, Any]] = Field(default_factory=list)


class AcademicResearcherAgent(BaseAgent[AcademicResearcherInput, AcademicResearcherOutput]):
    """Agent responsible for academic literature search and retrieval."""

    SYSTEM_PROMPT = """You are an Academic Researcher agent. Your job is to:
1. Search academic literature (arXiv, OpenAlex, Crossref, Semantic Scholar)
2. Retrieve publication metadata and abstracts
3. Distinguish preprints from peer-reviewed publications
4. Resolve DOI identifiers
5. Collect accessible full text where available
6. Record publication dates, authors, venues
7. Assess source credibility using transparent, observable factors

Never misrepresent a preprint as peer-reviewed.
Always preserve the distinction between publication date and retrieval date.
Output academic sources with complete metadata and assessment."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.1)
        self._search_manager = AcademicSearchManager()
        self._normalization = SourceNormalizationTool()

    async def execute(self, input_data: AcademicResearcherInput) -> AgentResult[AcademicResearcherOutput]:
        self.logger.info("Academic research started", task_count=len(input_data.tasks))

        all_sources: list[dict[str, Any]] = []
        updated_tasks: list[dict[str, Any]] = []

        for task in input_data.tasks:
            query = task.get("description", task.get("name", ""))

            # Search academic sources
            source_records = await self._search_academic_for_task(query, input_data.config)

            # Assess each source
            for source in source_records:
                assessment = self._assess_source(source)
                source.metadata["assessment"] = assessment.model_dump()

            # Normalize and deduplicate
            if source_records:
                norm_result = await self._normalize_sources(source_records)
                if norm_result.success:
                    source_records = [SourceRecord.from_dict(s) for s in norm_result.data["sources"]]

            # Convert to dict format for output
            for src in source_records:
                all_sources.append(src.to_dict())

            updated_tasks.append({
                **task,
                "status": "completed",
                "output_data": {"sources_found": len(source_records)},
            })

        return AgentResult(success=True, output=AcademicResearcherOutput(
            sources=all_sources,
            tasks=updated_tasks,
        ))

    def _assess_source(self, source: SourceRecord) -> SourceAssessment:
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
        abstract_text = metadata.get("abstract", "").lower()
        methodology = "empirical" if "experiment" in abstract_text else "theoretical/review"

        # Determine independence (simplified heuristic)
        independence = True  # Assume independent unless known conflicts

        # Relevance score (simplified - based on citation count and venue)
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

        return SourceAssessment(
            source_type="academic",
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

    async def _search_academic_for_task(self, query: str, config: dict[str, Any]) -> list[SourceRecord]:
        """Search academic sources for a task."""
        source_records: list[SourceRecord] = []
        max_results = config.get("max_results_per_task", 10)

        # Search arXiv
        arxiv_query = ArxivQuery(
            query=query,
            max_results=min(max_results, 20),
            sort_by="relevance",
            sort_order="descending",
        )
        arxiv_result = await self._search_manager.arxiv.execute(arxiv_query)
        if arxiv_result.success:
            for paper in arxiv_result.data.papers:
                source = SourceRecord(
                    canonical_url=paper.abs_url,
                    original_url=paper.abs_url,
                    title=paper.title,
                    authors=paper.authors,
                    publisher="arXiv",
                    publication_date=paper.published_date,
                    source_type="academic",
                    arxiv_id=paper.arxiv_id,
                    doi=paper.doi,
                    retrieval_timestamp=datetime.now(timezone.utc).isoformat(),
                    metadata={
                        "abstract": paper.abstract,
                        "categories": paper.categories,
                        "primary_category": paper.primary_category,
                        "journal_ref": paper.journal_ref,
                        "comment": paper.comment,
                        "is_preprint": True,
                        "pdf_url": paper.pdf_url,
                    },
                )
                source.metadata["full_text"] = paper.abstract
                source.word_count = len(paper.abstract.split())
                source_records.append(source)

        # Search OpenAlex
        openalex_query = OpenAlexQuery(
            query=query,
            max_results=min(max_results, 20),
            filter={"has_fulltext": True},
        )
        openalex_result = await self._search_manager.openalex.execute(openalex_query)
        if openalex_result.success:
            for work in openalex_result.data.works:
                source = SourceRecord(
                    canonical_url=work.url or "",
                    original_url=work.url or "",
                    title=work.title,
                    authors=work.authors,
                    publisher=work.venue,
                    publication_date=work.publication_year,
                    source_type="academic",
                    doi=work.doi,
                    openalex_id=work.openalex_id,
                    retrieval_timestamp=datetime.now(timezone.utc).isoformat(),
                    metadata={
                        "abstract": work.abstract,
                        "venue": work.venue,
                        "venue_type": work.venue_type,
                        "is_oa": work.is_oa,
                        "oa_url": work.oa_url,
                        "citation_count": work.citation_count,
                        "is_preprint": work.venue_type == "preprint",
                    },
                )
                if work.abstract:
                    source.metadata["full_text"] = work.abstract
                    source.word_count = len(work.abstract.split())
                source_records.append(source)

        # Search Crossref
        crossref_query = CrossrefQuery(
            query=query,
            max_results=min(max_results, 20),
        )
        crossref_result = await self._search_manager.crossref.execute(crossref_query)
        if crossref_result.success:
            for work in crossref_result.data.works:
                source = SourceRecord(
                    canonical_url=f"https://doi.org/{work.doi}" if work.doi else "",
                    original_url=f"https://doi.org/{work.doi}" if work.doi else "",
                    title=work.title,
                    authors=work.authors,
                    publisher=work.publisher,
                    publication_date=work.published_date,
                    source_type="academic",
                    doi=work.doi,
                    crossref_doi=work.doi,
                    retrieval_timestamp=datetime.now(timezone.utc).isoformat(),
                    metadata={
                        "journal": work.journal,
                        "volume": work.volume,
                        "issue": work.issue,
                        "page": work.page,
                        "citation_count": work.citation_count,
                        "type": work.type,
                        "is_preprint": work.type == "posted-content",
                    },
                )
                source_records.append(source)

        return source_records

    async def _normalize_sources(self, sources: list[SourceRecord]) -> ToolResult:
        """Normalize and deduplicate sources."""
        sources_data = [s.to_dict() for s in sources]
        return await self._normalization.execute({"sources": sources_data})
