"""Academic search tool implementations (arXiv, OpenAlex, Crossref)."""

import asyncio
import logging
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote_plus

import httpx
from pydantic import BaseModel, Field

from app.core.config import settings
from app.tools.base import (
    BaseTool,
    ToolAuthError,
    ToolConfigError,
    ToolError,
    ToolRateLimitError,
    ToolResult,
    ToolTimeoutError,
)

logger = logging.getLogger(__name__)


# --- arXiv ---

class ArxivQuery(BaseModel):
    """Input for arXiv search."""
    query: str = Field(..., min_length=1, max_length=500)
    max_results: int = Field(default=20, ge=1, le=100)
    sort_by: str = Field(default="relevance", pattern="^(relevance|lastUpdatedDate|submittedDate)$")
    sort_order: str = Field(default="descending", pattern="^(ascending|descending)$")
    start: int = Field(default=0, ge=0)


@dataclass
class ArxivPaper:
    """arXiv paper metadata."""
    arxiv_id: str
    title: str
    authors: list[str]
    abstract: str
    published_date: str
    updated_date: str
    categories: list[str]
    primary_category: str
    pdf_url: str
    abs_url: str
    doi: str | None = None
    journal_ref: str | None = None
    comment: str | None = None


class ArxivOutput(BaseModel):
    """Output from arXiv search."""
    papers: list[ArxivPaper] = Field(default_factory=list)
    query: str
    total_results: int = 0


class ArxivSearchTool(BaseTool[ArxivQuery, ArxivOutput]):
    """arXiv API integration (no API key required, public API)."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(name="arxiv_search", timeout=30.0, max_retries=3, **kwargs)
        self.base_url = "http://export.arxiv.org/api/query"

    async def execute(self, input_data: ArxivQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"arxiv_{int(start_time * 1000)}"

        client = httpx.AsyncClient(timeout=self.timeout)
        try:
            params: dict[str, str | int] = {
                "search_query": input_data.query,
                "start": input_data.start,
                "max_results": input_data.max_results,
                "sortBy": input_data.sort_by,
                "sortOrder": input_data.sort_order,
            }

            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.get(self.base_url, params=params)
                    elapsed_ms = int((time.time() - start_time) * 1000)

                    if response.status_code == 429:
                        retry_after = float(response.headers.get("Retry-After", 60))
                        raise ToolRateLimitError("arXiv rate limit exceeded", self.name, retry_after=retry_after)

                    response.raise_for_status()
                    papers = self._parse_arxiv_response(response.text)

                    return ToolResult.success_result(
                        ArxivOutput(
                            papers=papers,
                            query=input_data.query,
                            total_results=len(papers),
                        ),
                        self.name,
                        elapsed_ms,
                        {"request_id": request_id},
                    )

                except httpx.TimeoutException as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise ToolTimeoutError(f"arXiv search timed out: {e}", self.name, e) from e
                except ToolRateLimitError:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise
                except Exception as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    logger.exception(f"arXiv search failed: {e}")
                    raise ToolError(f"arXiv search failed: {e}", self.name, retryable=True, original_error=e) from e

            return ToolResult.error_result("Max retries exceeded", self.name, int((time.time() - start_time) * 1000))

        finally:
            await client.aclose()

    def _parse_arxiv_response(self, xml_text: str) -> list[ArxivPaper]:
        """Parse arXiv Atom/XML response."""
        papers: list[ArxivPaper] = []
        try:
            root = ET.fromstring(xml_text)
            ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}

            for entry in root.findall("atom:entry", ns):
                id_elem = entry.find("atom:id", ns)
                arxiv_id = id_elem.text.split("/")[-1] if id_elem is not None and id_elem.text else ""

                title_elem = entry.find("atom:title", ns)
                title = title_elem.text.strip() if title_elem is not None and title_elem.text else ""

                summary_elem = entry.find("atom:summary", ns)
                summary = summary_elem.text.strip() if summary_elem is not None and summary_elem.text else ""

                published_elem = entry.find("atom:published", ns)
                published = published_elem.text if published_elem is not None else ""

                updated_elem = entry.find("atom:updated", ns)
                updated = updated_elem.text if updated_elem is not None else ""

                authors: list[str] = []
                for author in entry.findall("atom:author", ns):
                    name = author.find("atom:name", ns)
                    if name is not None and name.text:
                        authors.append(name.text)

                categories: list[str] = []
                primary_category = ""
                for cat in entry.findall("atom:category", ns):
                    term = cat.get("term")
                    if term:
                        categories.append(term)
                        if not primary_category:
                            primary_category = term

                pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
                abs_url = f"https://arxiv.org/abs/{arxiv_id}"

                doi: str | None = None
                journal_ref: str | None = None
                comment: str | None = None

                for link in entry.findall("atom:link", ns):
                    if link.get("title") == "pdf":
                        href = link.get("href")
                        if href:
                            pdf_url = href

                # Check for arXiv namespace elements
                arxiv_doi = entry.find("arxiv:doi", ns)
                if arxiv_doi is not None and arxiv_doi.text:
                    doi = arxiv_doi.text

                arxiv_journal = entry.find("arxiv:journal_ref", ns)
                if arxiv_journal is not None and arxiv_journal.text:
                    journal_ref = arxiv_journal.text

                arxiv_comment = entry.find("arxiv:comment", ns)
                if arxiv_comment is not None and arxiv_comment.text:
                    comment = arxiv_comment.text

                papers.append(ArxivPaper(
                    arxiv_id=arxiv_id,
                    title=title,
                    authors=authors,
                    abstract=summary,
                    published_date=published or "",
                    updated_date=updated or "",
                    categories=categories,
                    primary_category=primary_category,
                    pdf_url=pdf_url,
                    abs_url=abs_url,
                    doi=doi,
                    journal_ref=journal_ref,
                    comment=comment,
                ))

        except ET.ParseError as e:
            logger.error(f"Failed to parse arXiv response: {e}")
        except Exception as e:
            logger.exception(f"Error parsing arXiv: {e}")

        return papers


# --- OpenAlex ---

class OpenAlexQuery(BaseModel):
    """Input for OpenAlex search."""
    query: str | None = None
    filter: dict[str, Any] = Field(default_factory=dict)
    max_results: int = Field(default=20, ge=1, le=200)
    sort: str | None = None  # e.g., "cited_by_count:desc"
    cursor: str | None = None


@dataclass
class OpenAlexWork:
    """OpenAlex work metadata."""
    id: str
    doi: str | None
    title: str
    authors: list[str]
    publication_year: int | None
    publication_date: str | None
    venue: str | None
    venue_type: str | None
    is_oa: bool
    oa_url: str | None
    citation_count: int
    referenced_works: list[str]
    related_works: list[str]
    concepts: list[dict[str, Any]]
    abstract: str | None = None


class OpenAlexOutput(BaseModel):
    """Output from OpenAlex search."""
    works: list[OpenAlexWork] = Field(default_factory=list)
    query: str
    total_results: int = 0


class OpenAlexSearchTool(BaseTool[OpenAlexQuery, OpenAlexOutput]):
    """OpenAlex API integration (public API, optional API key for higher rate limits)."""

    def __init__(self, api_key: str | None = None, **kwargs: Any) -> None:
        super().__init__(name="openalex_search", timeout=30.0, max_retries=3, **kwargs)
        self.api_key = api_key or settings.OPENALEX_API_KEY
        self.base_url = "https://api.openalex.org"

    async def execute(self, input_data: OpenAlexQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"openalex_{int(start_time * 1000)}"

        client = httpx.AsyncClient(timeout=self.timeout)
        try:
            params: dict[str, str | int] = {
                "per_page": min(input_data.max_results, 200),
            }

            if input_data.cursor:
                params["cursor"] = input_data.cursor
            if input_data.sort:
                params["sort"] = input_data.sort

            # Build filter string
            filter_parts: list[str] = []
            for key, value in input_data.filter.items():
                if isinstance(value, list):
                    filter_parts.append(f"{key}:{','.join(str(v) for v in value)}")
                else:
                    filter_parts.append(f"{key}:{value}")

            if input_data.query:
                filter_parts.append(f"default.search:{input_data.query}")

            if filter_parts:
                params["filter"] = ",".join(filter_parts)

            headers: dict[str, str] = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"

            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.get(f"{self.base_url}/works", params=params, headers=headers)
                    elapsed_ms = int((time.time() - start_time) * 1000)

                    if response.status_code == 429:
                        retry_after = float(response.headers.get("Retry-After", 60))
                        raise ToolRateLimitError("OpenAlex rate limit exceeded", self.name, retry_after=retry_after)
                    elif response.status_code == 401:
                        raise ToolAuthError("OpenAlex authentication failed", self.name)

                    response.raise_for_status()
                    data = response.json()
                    works = self._parse_openalex_response(data.get("results", []))

                    return ToolResult.success_result(
                        OpenAlexOutput(
                            works=works,
                            query=input_data.query or "",
                            total_results=data.get("meta", {}).get("count", len(works)),
                        ),
                        self.name,
                        elapsed_ms,
                        {"request_id": request_id, "cursor": data.get("meta", {}).get("next_cursor")},
                    )

                except httpx.TimeoutException as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise ToolTimeoutError(f"OpenAlex search timed out: {e}", self.name, e) from e
                except ToolRateLimitError:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise
                except (ToolAuthError, ToolConfigError):
                    raise
                except Exception as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    logger.exception(f"OpenAlex search failed: {e}")
                    raise ToolError(f"OpenAlex search failed: {e}", self.name, retryable=True, original_error=e) from e

            return ToolResult.error_result("Max retries exceeded", self.name, int((time.time() - start_time) * 1000))

        finally:
            await client.aclose()

    def _parse_openalex_response(self, results: list[dict]) -> list[OpenAlexWork]:
        """Parse OpenAlex API response."""
        works = []
        for item in results:
            try:
                authors = []
                for authorship in item.get("authorships", []):
                    author_name = authorship.get("author", {}).get("display_name")
                    if author_name:
                        authors.append(author_name)

                concepts = []
                for concept in item.get("concepts", []):
                    concepts.append({
                        "id": concept.get("id"),
                        "display_name": concept.get("display_name"),
                        "level": concept.get("level"),
                        "score": concept.get("score"),
                    })

                works.append(OpenAlexWork(
                    id=item.get("id", ""),
                    doi=item.get("doi"),
                    title=item.get("display_name", ""),
                    authors=authors,
                    publication_year=item.get("publication_year"),
                    publication_date=item.get("publication_date"),
                    venue=item.get("host_venue", {}).get("display_name"),
                    venue_type=item.get("host_venue", {}).get("type"),
                    is_oa=item.get("open_access", {}).get("is_oa", False),
                    oa_url=item.get("open_access", {}).get("oa_url"),
                    citation_count=item.get("cited_by_count", 0),
                    referenced_works=item.get("referenced_works", []),
                    related_works=item.get("related_works", []),
                    concepts=concepts,
                    abstract=item.get("abstract"),
                ))
            except Exception as e:
                logger.warning(f"Failed to parse OpenAlex work: {e}")
                continue

        return works


# --- Crossref ---

class CrossrefQuery(BaseModel):
    """Input for Crossref DOI lookup."""
    doi: str | None = None
    query: str | None = None
    title: str | None = None
    author: str | None = None
    max_results: int = Field(default=20, ge=1, le=100)


@dataclass
class CrossrefWork:
    """Crossref work metadata."""
    doi: str
    title: str
    authors: list[str]
    publisher: str | None
    published_date: str | None
    publication_type: str | None
    journal: str | None
    volume: str | None
    issue: str | None
    page: str | None
    url: str | None
    citation_count: int
    references: list[str]
    abstract: str | None = None


class CrossrefOutput(BaseModel):
    """Output from Crossref search."""
    works: list[CrossrefWork] = Field(default_factory=list)
    query: str
    total_results: int = 0


class CrossrefSearchTool(BaseTool[CrossrefQuery, CrossrefOutput]):
    """Crossref API integration (public API)."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(name="crossref_search", timeout=30.0, max_retries=3, **kwargs)
        self.base_url = "https://api.crossref.org"

    async def execute(self, input_data: CrossrefQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"crossref_{int(start_time * 1000)}"

        client = httpx.AsyncClient(timeout=self.timeout)
        try:
            if input_data.doi:
                # DOI lookup
                return await self._lookup_doi(client, input_data.doi, start_time, request_id)
            else:
                # Search
                return await self._search(client, input_data, start_time, request_id)

        except httpx.TimeoutException as e:
            raise ToolTimeoutError(f"Crossref request timed out: {e}", self.name, e) from e
        except ToolRateLimitError:
            raise
        except Exception as e:
            logger.exception(f"Crossref request failed: {e}")
            raise ToolError(f"Crossref request failed: {e}", self.name, retryable=True, original_error=e) from e
        finally:
            await client.aclose()

    async def _lookup_doi(self, client: httpx.AsyncClient, doi: str, start_time: float, request_id: str) -> ToolResult:
        """Look up a single DOI."""
        clean_doi = doi.replace("https://doi.org/", "").strip()
        response = await client.get(f"{self.base_url}/works/{quote_plus(clean_doi)}")
        elapsed_ms = int((time.time() - start_time) * 1000)

        if response.status_code == 404:
            return ToolResult.error_result(f"DOI not found: {doi}", self.name, elapsed_ms)
        if response.status_code == 429:
            retry_after = float(response.headers.get("Retry-After", 60))
            raise ToolRateLimitError("Crossref rate limit exceeded", self.name, retry_after=retry_after)

        response.raise_for_status()
        data = response.json()
        work = self._parse_crossref_item(data.get("message", {}))

        return ToolResult.success_result(
            CrossrefOutput(works=[work] if work else [], query=doi, total_results=1 if work else 0),
            self.name,
            elapsed_ms,
            {"request_id": request_id},
        )

    async def _search(self, client: httpx.AsyncClient, input_data: CrossrefQuery, start_time: float, request_id: str) -> ToolResult:
        """Search Crossref."""
        params: dict[str, str | int] = {
            "rows": min(input_data.max_results, 100),
        }

        query_parts = []
        if input_data.query:
            query_parts.append(input_data.query)
        if input_data.title:
            query_parts.append(f"title:{input_data.title}")
        if input_data.author:
            query_parts.append(f"author:{input_data.author}")

        if query_parts:
            params["query"] = " ".join(query_parts)

        for attempt in range(self.max_retries + 1):
            try:
                response = await client.get(f"{self.base_url}/works", params=params)
                elapsed_ms = int((time.time() - start_time) * 1000)

                if response.status_code == 429:
                    retry_after = float(response.headers.get("Retry-After", 60))
                    raise ToolRateLimitError("Crossref rate limit exceeded", self.name, retry_after=retry_after)

                response.raise_for_status()
                data = response.json()
                items = data.get("message", {}).get("items", [])

                works = [self._parse_crossref_item(item) for item in items]
                works = [w for w in works if w is not None]

                return ToolResult.success_result(
                    CrossrefOutput(
                        works=works,  # type: ignore[arg-type]
                        query=input_data.query or input_data.title or input_data.author or "",
                        total_results=data.get("message", {}).get("total-results", len(works)),
                    ),
                    self.name,
                    elapsed_ms,
                    {"request_id": request_id},
                )

            except httpx.TimeoutException as e:
                if attempt < self.max_retries:
                    await asyncio.sleep(self.get_retry_delay(attempt))
                    continue
                raise ToolTimeoutError(f"Crossref search timed out: {e}", self.name, e) from e
            except ToolRateLimitError:
                if attempt < self.max_retries:
                    await asyncio.sleep(self.get_retry_delay(attempt))
                raise
            except Exception as e:
                if attempt < self.max_retries:
                    await asyncio.sleep(self.get_retry_delay(attempt))
                    continue
                logger.exception(f"Crossref search failed: {e}")
                raise ToolError(f"Crossref search failed: {e}", self.name, retryable=True, original_error=e) from e

        return ToolResult.error_result("Max retries exceeded", self.name, int((time.time() - start_time) * 1000))

    def _parse_crossref_item(self, item: dict) -> CrossrefWork | None:
        """Parse a Crossref item."""
        try:
            doi = item.get("DOI", "")
            if not doi:
                return None

            title = item.get("title", [""])[0] if item.get("title") else ""

            authors = []
            for author in item.get("author", []):
                given = author.get("given", "")
                family = author.get("family", "")
                name = f"{given} {family}".strip()
                if name:
                    authors.append(name)

            published_date = None
            if "published-print" in item:
                date_parts = item["published-print"].get("date-parts", [[]])[0]
                if date_parts:
                    published_date = "-".join(str(p) for p in date_parts)
            elif "published-online" in item:
                date_parts = item["published-online"].get("date-parts", [[]])[0]
                if date_parts:
                    published_date = "-".join(str(p) for p in date_parts)

            return CrossrefWork(
                doi=doi,
                title=title,
                authors=authors,
                publisher=item.get("publisher"),
                published_date=published_date,
                publication_type=item.get("type"),
                journal=item.get("container-title", [""])[0] if item.get("container-title") else None,
                volume=item.get("volume"),
                issue=item.get("issue"),
                page=item.get("page"),
                url=item.get("URL"),
                citation_count=item.get("is-referenced-by-count", 0),
                references=[ref.get("DOI", "") for ref in item.get("reference", []) if ref.get("DOI")],
                abstract=item.get("abstract"),
            )
        except Exception as e:
            logger.warning(f"Failed to parse Crossref item: {e}")
            return None


# --- Academic Search Manager ---

class AcademicSearchManager:
    """Manager for academic search across multiple providers."""

    def __init__(self) -> None:
        self._arxiv: ArxivSearchTool | None = None
        self._openalex: OpenAlexSearchTool | None = None
        self._crossref: CrossrefSearchTool | None = None

    @property
    def arxiv(self) -> ArxivSearchTool:
        if self._arxiv is None:
            self._arxiv = ArxivSearchTool()
        return self._arxiv

    @property
    def openalex(self) -> OpenAlexSearchTool:
        if self._openalex is None:
            self._openalex = OpenAlexSearchTool()
        return self._openalex

    @property
    def crossref(self) -> CrossrefSearchTool:
        if self._crossref is None:
            self._crossref = CrossrefSearchTool()
        return self._crossref

    async def search_all(self, query: str, max_per_provider: int = 10) -> dict[str, Any]:
        """Search all academic sources in parallel."""
        arxiv_query = ArxivQuery(query=query, max_results=max_per_provider)
        openalex_query = OpenAlexQuery(query=query, max_results=max_per_provider)
        crossref_query = CrossrefQuery(query=query, max_results=max_per_provider)

        results = await asyncio.gather(
            self.arxiv.execute(arxiv_query),
            self.openalex.execute(openalex_query),
            self.crossref.execute(crossref_query),
            return_exceptions=True,
        )

        return {
            "arxiv": results[0] if not isinstance(results[0], Exception) else ToolResult.error_result(str(results[0]), "arxiv"),
            "openalex": results[1] if not isinstance(results[1], Exception) else ToolResult.error_result(str(results[1]), "openalex"),
            "crossref": results[2] if not isinstance(results[2], Exception) else ToolResult.error_result(str(results[2]), "crossref"),
        }
