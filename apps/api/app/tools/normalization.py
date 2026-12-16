"""Source normalization, deduplication, and metadata unification."""

import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import uuid4

from pydantic import BaseModel, Field

from app.tools.base import BaseTool, ToolError, ToolResult

logger = logging.getLogger(__name__)


# --- Unified Source Record ---

class SourceType(str):
    """Source type enumeration."""
    WEB = "web"
    ACADEMIC = "academic"
    ARXIV = "arxiv"
    OPENALEX = "openalex"
    CROSSREF = "crossref"
    PDF = "pdf"
    NEWS = "news"
    BLOG = "blog"
    WIKIPEDIA = "wikipedia"
    GOVERNMENT = "government"
    OTHER = "other"


class RetrievalStatus(str):
    """Source retrieval status."""
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    NOT_FOUND = "not_found"
    RATE_LIMITED = "rate_limited"
    UNAUTHORIZED = "unauthorized"
    PAYWALL = "paywall"


class ExtractionStatus(str):
    """Content extraction status."""
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    EMPTY = "empty"
    UNSUPPORTED = "unsupported"


@dataclass
class SourceRecord:
    """Unified source record with all metadata."""
    # Identifiers (no defaults - required)
    canonical_url: str
    original_url: str

    # Identifiers (with defaults)
    source_id: str = field(default_factory=lambda: str(uuid4()))

    # Bibliographic metadata
    title: str | None = None
    authors: list[str] = field(default_factory=list)
    publisher: str | None = None
    publication_date: str | None = None
    retrieval_timestamp: str = ""
    source_type: str = SourceType.OTHER

    # Academic identifiers
    doi: str | None = None
    arxiv_id: str | None = None
    openalex_id: str | None = None
    crossref_doi: str | None = None

    # Content
    content_hash: str | None = None
    word_count: int = 0
    extraction_status: str = ExtractionStatus.SUCCESS
    extraction_quality: float = 0.0

    # Retrieval info
    retrieval_status: str = RetrievalStatus.SUCCESS
    access_limitations: list[str] = field(default_factory=list)

    # Provenance
    provider_provenance: dict[str, Any] = field(default_factory=dict)

    # Metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.retrieval_timestamp:
            from datetime import datetime, timezone
            self.retrieval_timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "source_id": self.source_id,
            "canonical_url": self.canonical_url,
            "original_url": self.original_url,
            "title": self.title,
            "authors": self.authors,
            "publisher": self.publisher,
            "publication_date": self.publication_date,
            "retrieval_timestamp": self.retrieval_timestamp,
            "source_type": self.source_type,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "openalex_id": self.openalex_id,
            "crossref_doi": self.crossref_doi,
            "content_hash": self.content_hash,
            "word_count": self.word_count,
            "extraction_status": self.extraction_status,
            "extraction_quality": self.extraction_quality,
            "retrieval_status": self.retrieval_status,
            "access_limitations": self.access_limitations,
            "provider_provenance": self.provider_provenance,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SourceRecord":
        """Create from dictionary."""
        return cls(**{k: v for k, v in data.items() if k in cls.__annotations__})


# --- URL Canonicalization ---

def canonicalize_url(url: str, remove_tracking: bool = True) -> str:
    """Canonicalize a URL conservatively."""
    try:
        parsed = urlparse(url)

        # Normalize scheme and netloc
        scheme = parsed.scheme.lower()
        netloc = parsed.netloc.lower()

        # Remove www prefix
        if netloc.startswith("www."):
            netloc = netloc[4:]

        # Remove default ports
        if (scheme == "http" and netloc.endswith(":80")) or (scheme == "https" and netloc.endswith(":443")):
            netloc = netloc.rsplit(":", 1)[0]

        # Normalize path
        path = parsed.path
        if not path:
            path = "/"
        # Remove trailing slash unless it's the root
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]

        # Handle query parameters
        query = ""
        if parsed.query:
            params = parse_qsl(parsed.query, keep_blank_values=True)
            if remove_tracking:
                # Remove common tracking parameters
                tracking_params = {
                    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
                    "fbclid", "gclid", "msclkid", "ref", "source", "campaign",
                    "_ga", "_gl", "mc_cid", "mc_eid", "fb_ref", "twclid",
                    "igshid", "dclid", "yclid", "gclsrc", "wbraid", "gbraid",
                }
                params = [(k, v) for k, v in params if k.lower() not in tracking_params]
            query = urlencode(params, doseq=True)

        # Reconstruct URL without fragment
        return urlunparse((scheme, netloc, path, parsed.params, query, ""))

    except Exception:
        return url


# --- Content Hashing ---

def compute_content_hash(content: str | bytes, algorithm: str = "sha256") -> str:
    """Compute content hash for deduplication."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    hasher = hashlib.new(algorithm)
    hasher.update(content)
    return hasher.hexdigest()


def compute_simhash(text: str, bits: int = 64) -> int:
    """Compute SimHash for near-duplicate detection."""

    # Tokenize
    tokens = re.findall(r"\w+", text.lower())

    # Hash tokens and accumulate
    vector = [0] * bits
    for token in tokens:
        # Use hash of token
        token_hash = hashlib.md5(token.encode()).hexdigest()
        token_int = int(token_hash, 16)

        for i in range(bits):
            bit = (token_int >> i) & 1
            if bit:
                vector[i] += 1
            else:
                vector[i] -= 1

    # Build fingerprint
    fingerprint = 0
    for i in range(bits):
        if vector[i] > 0:
            fingerprint |= (1 << i)

    return fingerprint


def simhash_distance(hash1: int, hash2: int) -> int:
    """Calculate Hamming distance between two SimHashes."""
    return bin(hash1 ^ hash2).count("1")


# --- Deduplication ---

@dataclass
class DeduplicationResult:
    """Result of deduplication."""
    unique_sources: list[SourceRecord]
    duplicates: list[tuple[SourceRecord, SourceRecord, str]]  # (original, duplicate, reason)
    stats: dict[str, int]


class SourceNormalizationTool(BaseTool):
    """Tool for normalizing and deduplicating source records."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(name="source_normalization", timeout=30.0, max_retries=1, **kwargs)

    async def execute(self, input_data: dict[str, Any]) -> ToolResult:
        start_time = time.time()
        request_id = f"normalize_{int(start_time * 1000)}"

        try:
            sources_data = input_data.get("sources", [])
            sources = [SourceRecord.from_dict(s) if isinstance(s, dict) else s for s in sources_data]

            # Normalize each source
            normalized = [self._normalize_source(s) for s in sources]

            # Deduplicate
            result = self._deduplicate(normalized)

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(
                {
                    "sources": [s.to_dict() for s in result.unique_sources],
                    "duplicates": [
                        {"original": orig.to_dict(), "duplicate": dup.to_dict(), "reason": reason}
                        for orig, dup, reason in result.duplicates
                    ],
                    "stats": result.stats,
                },
                self.name,
                elapsed_ms,
                {"request_id": request_id},
            )

        except Exception as e:
            logger.exception(f"Source normalization failed: {e}")
            raise ToolError(f"Source normalization failed: {e}", self.name, original_error=e) from e

    def _normalize_source(self, source: SourceRecord) -> SourceRecord:
        """Normalize a single source record."""
        # Canonicalize URLs
        source.canonical_url = canonicalize_url(source.canonical_url)
        source.original_url = canonicalize_url(source.original_url)

        # Normalize DOI
        if source.doi:
            source.doi = source.doi.lower().strip()
            if source.doi.startswith("https://doi.org/"):
                source.doi = source.doi[16:]

        # Normalize arXiv ID
        if source.arxiv_id:
            source.arxiv_id = source.arxiv_id.strip().lower()
            # Remove version suffix (v1, v2, etc.)
            source.arxiv_id = re.sub(r"v\d+$", "", source.arxiv_id)

        # Normalize authors
        source.authors = [self._normalize_author(a) for a in source.authors if a.strip()]
        # Deduplicate authors while preserving order
        seen: set[str] = set()
        unique_authors: list[str] = []
        for a in source.authors:
            if a not in seen:
                seen.add(a)
                unique_authors.append(a)
        source.authors = unique_authors

        # Set source type based on URL/identifiers
        if source.arxiv_id:
            source.source_type = SourceType.ARXIV
        elif source.openalex_id:
            source.source_type = SourceType.OPENALEX
        elif source.doi or source.crossref_doi:
            source.source_type = SourceType.ACADEMIC
        elif "arxiv.org" in source.canonical_url:
            source.source_type = SourceType.ARXIV
        elif "doi.org" in source.canonical_url:
            source.source_type = SourceType.ACADEMIC

        return source

    def _normalize_author(self, author: str) -> str:
        """Normalize author name."""
        # Remove extra whitespace
        author = re.sub(r"\s+", " ", author.strip())
        # Handle "Last, First" format
        if "," in author:
            parts = [p.strip() for p in author.split(",", 1)]
            if len(parts) == 2:
                return f"{parts[1]} {parts[0]}"
        return author

    def _deduplicate(self, sources: list[SourceRecord]) -> DeduplicationResult:
        """Deduplicate sources using multiple strategies."""
        unique: list[SourceRecord] = []
        duplicates: list[tuple[SourceRecord, SourceRecord, str]] = []
        seen_canonical: dict[str, SourceRecord] = {}
        seen_doi: dict[str, SourceRecord] = {}
        seen_arxiv: dict[str, SourceRecord] = {}
        seen_content_hash: dict[str, SourceRecord] = {}
        seen_simhash: dict[int, SourceRecord] = {}

        stats = {
            "total": len(sources),
            "unique": 0,
            "dedup_canonical_url": 0,
            "dedup_doi": 0,
            "dedup_arxiv": 0,
            "dedup_content_hash": 0,
            "dedup_simhash": 0,
        }

        for source in sources:
            is_duplicate = False
            dup_reason = ""

            # 1. Check canonical URL
            if source.canonical_url in seen_canonical:
                is_duplicate = True
                dup_reason = "canonical_url"
                stats["dedup_canonical_url"] += 1
            # 2. Check DOI
            elif source.doi and source.doi in seen_doi:
                is_duplicate = True
                dup_reason = "doi"
                stats["dedup_doi"] += 1
            # 3. Check arXiv ID
            elif source.arxiv_id and source.arxiv_id in seen_arxiv:
                is_duplicate = True
                dup_reason = "arxiv_id"
                stats["dedup_arxiv"] += 1
            # 4. Check content hash
            elif source.content_hash and source.content_hash in seen_content_hash:
                is_duplicate = True
                dup_reason = "content_hash"
                stats["dedup_content_hash"] += 1
            # 5. Check SimHash for near-duplicates
            elif source.content_hash:
                simhash = self._get_simhash(source)
                if simhash:
                    for existing_simhash, _existing_source in seen_simhash.items():
                        distance = simhash_distance(simhash, existing_simhash)
                        if distance < 3:  # Very similar
                            is_duplicate = True
                            dup_reason = f"simhash_distance_{distance}"
                            stats["dedup_simhash"] += 1
                            # We found the original source for this duplicate
                            break

            if is_duplicate:
                dup_orig: SourceRecord | None = None
                if source.canonical_url:
                    dup_orig = seen_canonical.get(source.canonical_url)
                if not dup_orig and source.doi:
                    dup_orig = seen_doi.get(source.doi)
                if not dup_orig and source.arxiv_id:
                    dup_orig = seen_arxiv.get(source.arxiv_id)
                if not dup_orig and source.content_hash:
                    dup_orig = seen_content_hash.get(source.content_hash)
                if not dup_orig:
                    simhash = self._get_simhash(source)
                    if simhash and simhash in seen_simhash:
                        dup_orig = seen_simhash[simhash]
                if dup_orig:
                    duplicates.append((dup_orig, source, dup_reason))
            else:
                unique.append(source)
                seen_canonical[source.canonical_url] = source
                if source.doi:
                    seen_doi[source.doi] = source
                if source.arxiv_id:
                    seen_arxiv[source.arxiv_id] = source
                if source.content_hash:
                    seen_content_hash[source.content_hash] = source
                if source.content_hash:
                    simhash = self._get_simhash(source)
                    if simhash:
                        seen_simhash[simhash] = source

        stats["unique"] = len(unique)
        return DeduplicationResult(unique_sources=unique, duplicates=duplicates, stats=stats)

    def _get_simhash(self, source: SourceRecord) -> int | None:
        """Get or compute SimHash for a source."""
        # Check if already computed and stored in metadata
        simhash_val = source.metadata.get("_simhash")
        if isinstance(simhash_val, int):
            return simhash_val
        full_text = source.metadata.get("full_text")
        if isinstance(full_text, str):
            simhash = compute_simhash(full_text)
            source.metadata["_simhash"] = simhash
            return simhash
        return None


# --- Source Metadata Enrichment ---

class SourceEnrichmentQuery(BaseModel):
    """Input for source metadata enrichment."""
    source: SourceRecord
    enrich_from_providers: list[str] = Field(default_factory=lambda: ["openalex", "crossref"])


class SourceEnrichmentOutput(BaseModel):
    """Output from source enrichment."""
    source: dict[str, Any]


class SourceEnrichmentTool(BaseTool[SourceEnrichmentQuery, SourceEnrichmentOutput]):
    """Enrich source metadata from external providers."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(name="source_enrichment", timeout=60.0, max_retries=2, **kwargs)
        # Import here to avoid circular imports
        from app.tools.academic_search import CrossrefSearchTool, OpenAlexSearchTool
        self._openalex = OpenAlexSearchTool()
        self._crossref = CrossrefSearchTool()

    async def execute(self, input_data: SourceEnrichmentQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"enrich_{int(start_time * 1000)}"

        source = input_data.source
        enriched = source.to_dict()

        try:
            # Import here to avoid circular imports
            from app.tools.academic_search import CrossrefQuery, OpenAlexQuery

            # Try to enrich from DOI via Crossref
            if source.doi and "crossref" in input_data.enrich_from_providers:
                crossref_query = CrossrefQuery(doi=source.doi)
                result = await self._crossref.execute(crossref_query)
                if result.success and result.data.works:
                    work = result.data.works[0]
                    enriched.update(self._enrich_from_crossref(work, enriched))

            # Try to enrich from OpenAlex
            if (source.doi or source.title) and "openalex" in input_data.enrich_from_providers:
                if source.doi:
                    openalex_query = OpenAlexQuery(filter={"doi": source.doi}, max_results=1)
                elif source.title:
                    openalex_query = OpenAlexQuery(query=source.title, max_results=1)
                else:
                    openalex_query = OpenAlexQuery(max_results=1)

                result = await self._openalex.execute(openalex_query)
                if result.success and result.data.works:
                    work = result.data.works[0]
                    enriched.update(self._enrich_from_openalex(work))

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(
                SourceEnrichmentOutput(source=enriched),
                self.name,
                elapsed_ms,
                {"request_id": request_id},
            )

        except Exception as e:
            logger.exception(f"Source enrichment failed: {e}")
            raise ToolError(f"Source enrichment failed: {e}", self.name, original_error=e) from e

    def _enrich_from_crossref(self, work: Any, enriched: dict[str, Any]) -> dict[str, Any]:
        """Enrich from Crossref work."""
        return {
            "publisher": work.publisher or enriched.get("publisher"),
            "publication_date": work.published_date or enriched.get("publication_date"),
            "journal": work.journal,
            "volume": work.volume,
            "issue": work.issue,
            "page": work.page,
            "citation_count": work.citation_count,
        }

    def _enrich_from_openalex(self, work: Any) -> dict[str, Any]:
        """Enrich from OpenAlex work."""
        return {
            "openalex_id": work.id,
            "venue": work.venue,
            "venue_type": work.venue_type,
            "is_oa": work.is_oa,
            "oa_url": work.oa_url,
            "citation_count": work.citation_count,
            "concepts": work.concepts,
        }
