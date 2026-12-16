"""Secure content retrieval with SSRF protection."""

import asyncio
import ipaddress
import logging
import socket
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field, HttpUrl

from app.tools.base import BaseTool, ToolError, ToolRateLimitError, ToolResult, ToolTimeoutError

logger = logging.getLogger(__name__)


# --- SSRF Protection ---

# Private IP ranges to block
PRIVATE_IP_RANGES = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local
    ipaddress.ip_network("::1/128"),  # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),  # IPv6 unique local
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
]

# Cloud metadata endpoints to block
CLOUD_METADATA_HOSTS = {
    "169.254.169.254",  # AWS, GCP, Azure, DigitalOcean
    "metadata.google.internal",
    "metadata.azure.com",
    "metadata.aliyun.com",
    "metadata.baidubce.com",
    "metadata.tencentyun.com",
    "metadata.huaweicloud.com",
    "100.100.100.200",  # Alibaba Cloud
}


def is_private_ip(ip: str) -> bool:
    """Check if an IP address is in a private range."""
    try:
        ip_obj = ipaddress.ip_address(ip)
        return any(ip_obj in network for network in PRIVATE_IP_RANGES)
    except ValueError:
        return False


def is_cloud_metadata_host(host: str) -> bool:
    """Check if a host is a cloud metadata endpoint."""
    host_lower = host.lower()
    return any(meta in host_lower for meta in CLOUD_METADATA_HOSTS)


async def resolve_hostname(hostname: str) -> list[str]:
    """Resolve hostname to IP addresses."""
    try:
        loop = asyncio.get_event_loop()
        infos = await loop.getaddrinfo(hostname, None, family=socket.AF_UNSPEC)
        ips: set[str] = {info[4][0] for info in infos if isinstance(info[4][0], str)}
        return list(ips)
    except socket.gaierror:
        return []


def validate_url_security(url: str) -> tuple[bool, str]:
    """Validate URL for SSRF protection."""
    try:
        parsed = urlparse(url)

        # Only allow HTTP/HTTPS
        if parsed.scheme not in ("http", "https"):
            return False, f"Unsupported scheme: {parsed.scheme}"

        hostname = parsed.hostname or ""
        if not hostname:
            return False, "No hostname in URL"

        # Check for cloud metadata hosts
        if is_cloud_metadata_host(hostname):
            return False, f"Blocked cloud metadata host: {hostname}"

        # Resolve and check IPs
        ips = asyncio.run(resolve_hostname(hostname))
        for ip in ips:
            if is_private_ip(ip):
                return False, f"Blocked private IP: {ip}"

        return True, "OK"

    except Exception as e:
        return False, f"URL validation error: {e}"


# --- Content Retrieval ---

class RetrievalQuery(BaseModel):
    """Input for content retrieval."""
    url: HttpUrl
    max_size_bytes: int = Field(default=10_000_000, ge=1024, le=50_000_000)  # 10MB default
    timeout: float = Field(default=30.0, ge=5.0, le=120.0)
    follow_redirects: bool = True
    max_redirects: int = Field(default=5, ge=0, le=20)
    allowed_content_types: list[str] | None = None
    headers: dict[str, str] = Field(default_factory=dict)


class RetrievalOutput(BaseModel):
    """Output from content retrieval."""
    url: str
    final_url: str
    content_type: str
    content: bytes
    content_length: int
    status_code: int
    headers: dict[str, str]
    redirected: bool
    redirect_chain: list[str] = Field(default_factory=list)


class SecureRetrievalTool(BaseTool[RetrievalQuery, RetrievalOutput]):
    """Secure HTTP/HTTPS content retrieval with SSRF protection."""

    def __init__(self, **kwargs: Any) -> None:  # type: ignore[misc]
        super().__init__(name="secure_retrieval", timeout=60.0, max_retries=2, **kwargs)
        # Default allowed content types
        self.default_allowed_types = [
            "text/html",
            "text/plain",
            "text/xml",
            "application/xml",
            "application/xhtml+xml",
            "application/pdf",
            "application/json",
        ]

    async def execute(self, input_data: RetrievalQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"retrieve_{int(start_time * 1000)}"

        # Validate URL security
        url_str = str(input_data.url)
        is_safe, reason = validate_url_security(url_str)
        if not is_safe:
            return ToolResult.error_result(f"URL blocked by SSRF protection: {reason}", self.name, 0, {"request_id": request_id})

        allowed_types = input_data.allowed_content_types or self.default_allowed_types
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(input_data.timeout, connect=10.0),
            follow_redirects=input_data.follow_redirects,
            max_redirects=input_data.max_redirects,
        )

        try:
            headers = {
                "User-Agent": "ResearchAgent/1.0 (+https://researchforge.ai/bot)",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf;q=0.8,*/*;q=0.7",
                **input_data.headers,
            }

            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.get(url_str, headers=headers)
                    elapsed_ms = int((time.time() - start_time) * 1000)

                    if response.status_code == 429:
                        retry_after = float(response.headers.get("Retry-After", 60))
                        raise ToolRateLimitError("Rate limited by remote server", self.name, retry_after=retry_after)

                    # Check content type
                    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    if content_type not in allowed_types:
                        return ToolResult.error_result(
                            f"Content type not allowed: {content_type}",
                            self.name,
                            elapsed_ms,
                            {"request_id": request_id, "content_type": content_type},
                        )

                    # Check content length
                    content_length = len(response.content)
                    if content_length > input_data.max_size_bytes:
                        return ToolResult.error_result(
                            f"Content too large: {content_length} bytes (max: {input_data.max_size_bytes})",
                            self.name,
                            elapsed_ms,
                            {"request_id": request_id, "content_length": content_length},
                        )

                    # Build redirect chain
                    redirect_chain = []
                    if hasattr(response, "history"):
                        for resp in response.history:
                            redirect_chain.append(str(resp.url))
                    redirect_chain.append(str(response.url))

                    return ToolResult.success_result(
                        RetrievalOutput(
                            url=url_str,
                            final_url=str(response.url),
                            content_type=content_type,
                            content=response.content,
                            content_length=content_length,
                            status_code=response.status_code,
                            headers=dict(response.headers),
                            redirected=len(response.history) > 0,
                            redirect_chain=redirect_chain,
                        ),
                        self.name,
                        elapsed_ms,
                        {"request_id": request_id},
                    )

                except httpx.TimeoutException as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise ToolTimeoutError(f"Retrieval timed out: {e}", self.name, e) from e
                except ToolRateLimitError:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    raise
                except httpx.TooManyRedirects as e:
                    return ToolResult.error_result(f"Too many redirects: {e}", self.name, int((time.time() - start_time) * 1000))
                except Exception as e:
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.get_retry_delay(attempt))
                        continue
                    logger.exception(f"Retrieval failed: {e}")
                    raise ToolError(f"Retrieval failed: {e}", self.name, retryable=True, original_error=e) from e

            return ToolResult.error_result("Max retries exceeded", self.name, int((time.time() - start_time) * 1000))

        finally:
            await client.aclose()


# --- Batch Retrieval ---

class BatchRetrievalQuery(BaseModel):
    """Input for batch content retrieval."""
    urls: list[HttpUrl] = Field(..., min_length=1, max_length=20)
    max_size_bytes: int = Field(default=10_000_000, ge=1024, le=50_000_000)
    timeout: float = Field(default=30.0, ge=5.0, le=120.0)
    max_concurrent: int = Field(default=5, ge=1, le=10)


class BatchRetrievalOutput(BaseModel):
    """Output from batch retrieval."""
    results: dict[str, RetrievalOutput | str]  # url -> result or error


class BatchRetrievalTool(BaseTool[BatchRetrievalQuery, BatchRetrievalOutput]):
    """Batch content retrieval with concurrency control."""

    def __init__(self, **kwargs: Any) -> None:  # type: ignore[misc]
        super().__init__(name="batch_retrieval", timeout=120.0, max_retries=1, **kwargs)
        self.retrieval_tool = SecureRetrievalTool()

    async def execute(self, input_data: BatchRetrievalQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"batch_retrieve_{int(start_time * 1000)}"

        semaphore = asyncio.Semaphore(input_data.max_concurrent)

        async def retrieve_one(url: HttpUrl) -> tuple[str, RetrievalOutput | str]:
            async with semaphore:
                query = RetrievalQuery(
                    url=url,
                    max_size_bytes=input_data.max_size_bytes,
                    timeout=input_data.timeout,
                )
                result = await self.retrieval_tool.execute(query)
                if result.success:
                    return str(url), result.data
                return str(url), result.error or "Unknown error"

        try:
            tasks = [retrieve_one(url) for url in input_data.urls]
            results_list = await asyncio.gather(*tasks, return_exceptions=True)

            results: dict[str, RetrievalOutput | str] = {}
            for i, result in enumerate(results_list):
                url = str(input_data.urls[i])
                if isinstance(result, Exception):
                    results[url] = f"Exception: {result}"
                else:
                    results[url] = result[1]  # type: ignore[index]

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(
                BatchRetrievalOutput(results=results),
                self.name,
                elapsed_ms,
                {"request_id": request_id, "successful": sum(1 for v in results.values() if not isinstance(v, str))},
            )

        except Exception as e:
            logger.exception(f"Batch retrieval failed: {e}")
            raise ToolError(f"Batch retrieval failed: {e}", self.name, retryable=True, original_error=e) from e
