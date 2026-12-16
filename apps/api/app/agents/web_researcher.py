"""Web researcher agent using real search and retrieval tools."""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.agents.base import AgentConfig, AgentResult, BaseAgent
from app.core.logging import get_logger
from app.tools import (
    BatchRetrievalQuery,
    BatchRetrievalTool,
    ExtractionManager,
    SecureRetrievalTool,
    SourceEnrichmentTool,
    SourceNormalizationTool,
    SourceRecord,
    WebSearchManager,
)
from app.tools.base import ToolResult
from app.tools.web_search import SearchQuery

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


class WebSource(BaseModel):
    url: str
    title: str
    snippet: str
    source_type: str = "web"
    credibility_score: float = 0.5
    retrieved_at: str


class WebResearcherInput(BaseModel):
    tasks: list[dict[str, Any]]
    config: dict[str, Any]


class WebResearcherOutput(BaseModel):
    sources: list[dict[str, Any]] = Field(default_factory=list)
    tasks: list[dict[str, Any]] = Field(default_factory=list)


class WebResearcherAgent(BaseAgent[WebResearcherInput, WebResearcherOutput]):
    """Agent responsible for web search and source retrieval."""

    SYSTEM_PROMPT = """You are a Web Researcher agent. Your job is to:
1. Execute web searches for research tasks
2. Retrieve and extract content from web pages
3. Normalize source metadata
4. Preserve canonical URLs and retrieval timestamps
5. Deduplicate equivalent sources
6. Assess source credibility using transparent, observable factors

You have access to search APIs (Tavily, Brave Search) and web fetching tools.
Never assume search snippets alone are sufficient evidence - always retrieve full content.
Output discovered sources with full metadata and assessment."""

    def __init__(self, config: AgentConfig | None = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.1)
        self._web_search = WebSearchManager(preferred_provider="tavily")
        self._retrieval = SecureRetrievalTool()
        self._batch_retrieval = BatchRetrievalTool()
        self._extraction = ExtractionManager()
        self._normalization = SourceNormalizationTool()
        self._enrichment = SourceEnrichmentTool()

    async def execute(self, input_data: WebResearcherInput) -> AgentResult[WebResearcherOutput]:
        self.logger.info("Web research started", task_count=len(input_data.tasks))

        all_sources: list[dict[str, Any]] = []
        updated_tasks: list[dict[str, Any]] = []

        for task in input_data.tasks:
            task_id = task.get("id", str(uuid4()))
            query = task.get("description", task.get("name", ""))

            # Search for sources
            search_result = await self._search_for_task(query, input_data.config)
            if not search_result.success:
                self.logger.warning("Search failed", task_id=task_id, error=search_result.error)
                updated_tasks.append({
                    **task,
                    "status": "failed",
                    "output_data": {"sources_found": 0, "error": search_result.error},
                })
                continue

            # Retrieve and extract content from search results
            source_records = await self._retrieve_and_extract(search_result.data.results, input_data.config)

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

        return AgentResult(success=True, output=WebResearcherOutput(
            sources=all_sources,
            tasks=updated_tasks,
        ))

    def _assess_source(self, source: SourceRecord) -> SourceAssessment:
        """Assess web source credibility using transparent, observable factors."""
        metadata = source.metadata
        domain = metadata.get("domain", "")
        search_score = metadata.get("search_score", 0.0)
        has_full_text = bool(metadata.get("full_text") and len(metadata.get("full_text", "")) > 100)
        extraction_quality = metadata.get("extraction_quality", 0.0)
        word_count = metadata.get("word_count", 0)

        # Determine publisher/domain authority
        publisher = domain
        authoritative_domains = {
            "gov": "government",
            "edu": "educational",
            "org": "non-profit",
            "who.int": "international-organization",
            "un.org": "international-organization",
            "europa.eu": "government",
            "nih.gov": "government",
            "cdc.gov": "government",
            "nature.com": "peer-reviewed-journal",
            "science.org": "peer-reviewed-journal",
            "arxiv.org": "preprint-server",
            "pubmed.ncbi.nlm.nih.gov": "medical-database",
            "doi.org": "doi-resolver",
        }
        publication_status = "web"
        for dom, status in authoritative_domains.items():
            if dom in domain:
                publication_status = status
                break

        # Determine methodology
        full_text = metadata.get("full_text", "").lower()
        if any(term in full_text for term in ["study", "experiment", "trial", "analysis", "data", "survey", "methodology"]):
            methodology = "empirical-report"
        elif any(term in full_text for term in ["review", "meta-analysis", "systematic review"]):
            methodology = "review"
        elif any(term in full_text for term in ["opinion", "editorial", "commentary", "perspective"]):
            methodology = "opinion"
        else:
            methodology = "unknown"

        # Authorship
        authorship = metadata.get("author", metadata.get("authors", "Unknown"))

        # Relevance score
        relevance = min(1.0, (search_score / 100.0) + (0.2 if extraction_quality > 0.7 else 0.0) + (0.1 if word_count > 1000 else 0.0))

        # Independence
        independence = not any(term in domain for term in ["blogspot", "wordpress", "medium.com", "substack", "linkedin"])

        # Retrieval completeness
        retrieval_completeness = 1.0 if has_full_text else 0.3

        # Known limitations
        limitations = []
        if publication_status == "web":
            limitations.append("Web source - may lack formal review")
        if not has_full_text:
            limitations.append("Full text not retrieved or too short")
        if extraction_quality < 0.5:
            limitations.append("Low extraction quality - content may be incomplete")
        if "blog" in domain or "opinion" in methodology:
            limitations.append("May represent opinion rather than evidence")
        if word_count < 500:
            limitations.append("Short content - may lack depth")

        return SourceAssessment(
            source_type="web",
            authorship=authorship,
            publisher=publisher,
            publication_date=metadata.get("published_date") or metadata.get("last_modified"),
            methodology=methodology,
            availability_of_evidence=has_full_text,
            relevance_score=round(relevance, 2),
            independence=independence,
            retrieval_completeness=retrieval_completeness,
            publication_status=publication_status,
            known_limitations=limitations,
        )

    async def _search_for_task(self, query: str, config: dict[str, Any]) -> ToolResult:
        """Search for sources relevant to a task."""
        search_query = SearchQuery(
            query=query,
            max_results=config.get("max_results_per_task", 10),
            search_depth=config.get("search_depth", "basic"),
            include_domains=config.get("include_domains"),
            exclude_domains=config.get("exclude_domains"),
            date_range=config.get("date_range"),
        )

        return await self._web_search.search(search_query)

    async def _retrieve_and_extract(self, search_results: list[Any], config: dict[str, Any]) -> list[SourceRecord]:
        """Retrieve and extract content from search results."""
        source_records: list[SourceRecord] = []

        # Batch retrieve content
        urls = [result.url for result in search_results]
        if not urls:
            return source_records

        batch_query = BatchRetrievalQuery(
            urls=urls,  # type: ignore[arg-type]
            max_size_bytes=config.get("max_content_size", 10_000_000),
            max_concurrent=config.get("max_concurrent_retrievals", 5),
        )
        batch_result = await self._batch_retrieval.execute(batch_query)
        if not batch_result.success:
            self.logger.warning("Batch retrieval failed", error=batch_result.error)
            return source_records

        for search_result in search_results:
            url_str = str(search_result.url)
            retrieval_output = batch_result.data.results.get(url_str)

            if isinstance(retrieval_output, str) or not hasattr(retrieval_output, "content"):
                continue

            # Extract content based on content type
            extract_result = await self._extraction.extract_from_retrieval(retrieval_output)
            if not extract_result.success:
                continue

            # Create source record
            source = SourceRecord(
                canonical_url=str(search_result.url),
                original_url=str(search_result.url),
                title=search_result.title,
                source_type="web",
                retrieval_timestamp=datetime.now(timezone.utc).isoformat(),
                metadata={
                    "search_snippet": search_result.snippet,
                    "search_score": search_result.score,
                    "domain": search_result.domain,
                },
            )

            # Populate from extraction result
            if hasattr(extract_result.data, "content"):
                content = extract_result.data.content
                if hasattr(content, "main_content"):
                    source.metadata["full_text"] = content.main_content
                    source.word_count = content.word_count
                    source.extraction_quality = content.extraction_quality
                elif hasattr(content, "full_text"):
                    source.metadata["full_text"] = content.full_text
                    source.word_count = content.word_count
                    source.extraction_quality = content.extraction_quality

            source_records.append(source)

        return source_records

    async def _normalize_sources(self, sources: list[SourceRecord]) -> ToolResult:
        """Normalize and deduplicate sources."""
        sources_data = [s.to_dict() for s in sources]
        return await self._normalization.execute({"sources": sources_data})

    async def _enrich_source(self, source: SourceRecord) -> SourceRecord:
        """Enrich a source with additional metadata."""
        from app.tools.normalization import SourceEnrichmentQuery

        result = await self._enrichment.execute(SourceEnrichmentQuery(source=source))
        if result.success and result.data.get("source"):
            enriched_data = result.data["source"]
            # Update source with enriched data
            for key, value in enriched_data.items():
                if hasattr(source, key) and value is not None:
                    setattr(source, key, value)
        return source
