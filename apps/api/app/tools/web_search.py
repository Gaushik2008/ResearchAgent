"""Web search tool implementations (Tavily, Brave Search)."""

import asyncio
import logging
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field, HttpUrl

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


class SearchQuery(BaseModel):
    """Input for web search."""
    query: str = Field(..., min_length=1, max_length=500)
    max_results: int = Field(default=10, ge=1, le=50)
    include_domains: list[str] | None = None
    exclude_domains: list[str] | None = None
    date_range: str | None = None  # "day", "week", "month", "year"
    search_depth: str = Field(default="basic", pattern="^(basic|advanced)$")


class SearchResult(BaseModel):
    """A single search result."""
    url: HttpUrl
    title: str
    snippet: str
    score: float | None = None
    published_date: str | None = None
    domain: str


class SearchOutput(BaseModel):
    """Output from web search."""
    results: list[SearchResult] = Field(default_factory=list)
    query: str
    provider: str
    total_results: int = 0


class TavilySearchTool(BaseTool[SearchQuery, SearchOutput]):
    """Tavily Search API integration."""

    def __init__(self, api_key: str | None = None, **kwargs: Any) -> None:
        super().__init__(name="tavily_search", timeout=30.0, max_retries=3, **kwargs)
        self.api_key = api_key or settings.TAVILY_API_KEY
        if not self.api_key:
            raise ToolConfigError("Tavily API key not configured", self.name)
        self.base_url = "https://api.tavily.com/v1"

    async def execute(self, input_data: SearchQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"tavily_{int(start_time * 1000)}"

        client = httpx.AsyncClient(timeout=self.timeout)
        try:
            payload: dict[str, Any] = {
                "api_key": self.api_key,
                "query": input_data.query,
                "max_results": input_data.max_results,
                "search_depth": input_data.search_depth,
                "include_answer": False,
                "include_raw_content": False,
            }

            if input_data.include_domains:
                payload["include_domains"] = input_data.include_domains
            if input_data.exclude_domains:
                payload["exclude_domains"] = input_data.exclude_domains

            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.post(f"{self.base_url}/search", json=payload)
                    elapsed_ms = int((time.time() - start_time) * 1000)

                    if response.status_code == 429:
                        retry_after = float(response.headers.get("Retry-After", 60))
                        raise ToolRateLimitError("Tavily rate limit exceeded", self.name, retry_after=retry_after)
                    elif response.status_code == 401:
                        raise ToolAuthError("Tavily authentication failed", self.name)

                    response.raise_for_status()
                    data = response.json()

                    results = []
                    for item in data.get("results", []):
                        parsed_url = urlparse(item.get("url", ""))
                        results.append(SearchResult(
                            url=item.get("url", ""),
                            title=item.get("title", ""),
                            snippet=item.get("content", ""),
                            score=item.get("score"),
                            published_date=item.get("published_date"),
                            domain=parsed_url.netloc,
                        ))

                    return ToolResult.success_result(
                        SearchOutput(
                            results=results,
                            query=input_data.query,
                            provider="tavily",
                            total_results=len(results),
                        ),
                        self.name,
                        elapsed_ms,
                        {"request_id": request_id},
                    )

                except httpx.TimeoutException as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise ToolTimeoutError(f"Tavily search timed out: {e}", self.name, e) from e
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
                    logger.exception(f"Tavily search failed: {e}")
                    raise ToolError(f"Tavily search failed: {e}", self.name, retryable=True, original_error=e) from e

            return ToolResult.error_result("Max retries exceeded", self.name, int((time.time() - start_time) * 1000))

        finally:
            await client.aclose()


class BraveSearchTool(BaseTool[SearchQuery, SearchOutput]):
    """Brave Search API integration."""

    def __init__(self, api_key: str | None = None, **kwargs: Any) -> None:
        super().__init__(name="brave_search", timeout=30.0, max_retries=3, **kwargs)
        self.api_key = api_key or settings.BRAVE_SEARCH_API_KEY
        if not self.api_key:
            raise ToolConfigError("Brave Search API key not configured", self.name)
        self.base_url = "https://api.search.brave.com/res/v1/web/search"

    async def execute(self, input_data: SearchQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"brave_{int(start_time * 1000)}"

        client = httpx.AsyncClient(timeout=self.timeout)
        try:
            headers: dict[str, str] = {
                "Accept": "application/json",
                "X-Subscription-Token": self.api_key or "",
            }

            params: dict[str, str | int] = {
                "q": input_data.query,
                "count": min(input_data.max_results, 20),
                "search_lang": "en",
                "safesearch": "moderate",
            }

            if input_data.date_range:
                params["freshness"] = input_data.date_range

            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.get(self.base_url, headers=headers, params=params)
                    elapsed_ms = int((time.time() - start_time) * 1000)

                    if response.status_code == 429:
                        retry_after = float(response.headers.get("Retry-After", 60))
                        raise ToolRateLimitError("Brave Search rate limit exceeded", self.name, retry_after=retry_after)
                    elif response.status_code == 401:
                        raise ToolAuthError("Brave Search authentication failed", self.name)

                    response.raise_for_status()
                    data = response.json()

                    results = []
                    for item in data.get("web", {}).get("results", []):
                        parsed_url = urlparse(item.get("url", ""))
                        results.append(SearchResult(
                            url=item.get("url", ""),
                            title=item.get("title", ""),
                            snippet=item.get("description", ""),
                            score=None,
                            published_date=item.get("age"),
                            domain=parsed_url.netloc,
                        ))

                    return ToolResult.success_result(
                        SearchOutput(
                            results=results,
                            query=input_data.query,
                            provider="brave",
                            total_results=len(results),
                        ),
                        self.name,
                        elapsed_ms,
                        {"request_id": request_id},
                    )

                except httpx.TimeoutException as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise ToolTimeoutError(f"Brave search timed out: {e}", self.name, e) from e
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
                    logger.exception(f"Brave search failed: {e}")
                    raise ToolError(f"Brave search failed: {e}", self.name, retryable=True, original_error=e) from e

            return ToolResult.error_result("Max retries exceeded", self.name, int((time.time() - start_time) * 1000))

        finally:
            await client.aclose()


class WebSearchManager:
    """Manager for web search with provider fallback."""

    def __init__(self, preferred_provider: str = "tavily"):
        self.preferred_provider = preferred_provider
        self._tavily: TavilySearchTool | None = None
        self._brave: BraveSearchTool | None = None

    @property
    def tavily(self) -> TavilySearchTool | None:
        if self._tavily is None and settings.TAVILY_API_KEY:
            try:
                self._tavily = TavilySearchTool()
            except ToolConfigError:
                pass
        return self._tavily

    @property
    def brave(self) -> BraveSearchTool | None:
        if self._brave is None and settings.BRAVE_SEARCH_API_KEY:
            try:
                self._brave = BraveSearchTool()
            except ToolConfigError:
                pass
        return self._brave

    async def search(self, query: SearchQuery) -> ToolResult:
        """Execute search with fallback."""
        # Try preferred provider first
        if self.preferred_provider == "tavily" and self.tavily:
            result = await self.tavily.execute(query)
            if result.success:
                return result
            logger.warning(f"Tavily search failed, trying Brave: {result.error}")

        if self.preferred_provider == "brave" and self.brave:
            result = await self.brave.execute(query)
            if result.success:
                return result
            logger.warning(f"Brave search failed, trying Tavily: {result.error}")

        # Fallback to other provider
        if self.preferred_provider != "tavily" and self.tavily:
            return await self.tavily.execute(query)
        if self.preferred_provider != "brave" and self.brave:
            return await self.brave.execute(query)

        return ToolResult.error_result("No web search provider configured", "web_search")
