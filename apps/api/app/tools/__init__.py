"""Research tools package for ResearchAgent.

This package provides real research tool integrations including:
- Web search (Tavily, Brave Search)
- Academic search (arXiv, OpenAlex, Crossref)
- Secure content retrieval
- HTML/PDF content extraction
- Source normalization and deduplication
- Evidence extraction
"""

from app.tools.academic_search import (
    AcademicSearchManager,
    ArxivOutput,
    ArxivPaper,
    ArxivQuery,
    ArxivSearchTool,
    CrossrefOutput,
    CrossrefQuery,
    CrossrefSearchTool,
    CrossrefWork,
    OpenAlexOutput,
    OpenAlexQuery,
    OpenAlexSearchTool,
    OpenAlexWork,
)
from app.tools.base import (
    BaseTool,
    ToolAuthError,
    ToolConfigError,
    ToolError,
    ToolRateLimitError,
    ToolResult,
    ToolTimeoutError,
)
from app.tools.evidence import (
    ClaimMappingOutput,
    ClaimMappingQuery,
    ClaimMappingTool,
    ClaimRecord,
    EvidenceExtractionOutput,
    EvidenceExtractionQuery,
    EvidenceExtractionTool,
    EvidenceRecord,
    EvidenceType,
    SourceVerificationOutput,
    SourceVerificationQuery,
    SourceVerificationTool,
    VerificationStatus,
)
from app.tools.extraction import (
    ExtractedContent,
    ExtractedPdfContent,
    ExtractionManager,
    HtmlExtractionOutput,
    HtmlExtractionQuery,
    HtmlExtractionTool,
    PdfExtractionOutput,
    PdfExtractionQuery,
    PdfExtractionTool,
)
from app.tools.normalization import (
    DeduplicationResult,
    ExtractionStatus,
    RetrievalStatus,
    SourceEnrichmentTool,
    SourceNormalizationTool,
    SourceRecord,
    SourceType,
    canonicalize_url,
    compute_content_hash,
    compute_simhash,
    simhash_distance,
)
from app.tools.registry import ToolRegistry, get_tool_registry
from app.tools.retrieval import (
    BatchRetrievalOutput,
    BatchRetrievalQuery,
    BatchRetrievalTool,
    RetrievalOutput,
    RetrievalQuery,
    SecureRetrievalTool,
    validate_url_security,
)
from app.tools.web_search import (
    BraveSearchTool,
    SearchOutput,
    SearchQuery,
    SearchResult,
    TavilySearchTool,
    WebSearchManager,
)

__all__ = [
    # Base
    "ToolResult",
    "ToolError",
    "ToolTimeoutError",
    "ToolRateLimitError",
    "ToolAuthError",
    "ToolConfigError",
    "BaseTool",
    "ToolRegistry",
    "get_tool_registry",
    # Web Search
    "TavilySearchTool",
    "BraveSearchTool",
    "WebSearchManager",
    "SearchQuery",
    "SearchResult",
    "SearchOutput",
    # Academic Search
    "ArxivSearchTool",
    "OpenAlexSearchTool",
    "CrossrefSearchTool",
    "AcademicSearchManager",
    "ArxivQuery",
    "ArxivPaper",
    "ArxivOutput",
    "OpenAlexQuery",
    "OpenAlexWork",
    "OpenAlexOutput",
    "CrossrefQuery",
    "CrossrefWork",
    "CrossrefOutput",
    # Retrieval
    "SecureRetrievalTool",
    "BatchRetrievalTool",
    "RetrievalQuery",
    "RetrievalOutput",
    "BatchRetrievalQuery",
    "BatchRetrievalOutput",
    "validate_url_security",
    # Extraction
    "HtmlExtractionTool",
    "PdfExtractionTool",
    "ExtractionManager",
    "HtmlExtractionQuery",
    "HtmlExtractionOutput",
    "PdfExtractionQuery",
    "PdfExtractionOutput",
    "ExtractedContent",
    "ExtractedPdfContent",
    # Normalization
    "SourceNormalizationTool",
    "SourceEnrichmentTool",
    "SourceRecord",
    "SourceType",
    "RetrievalStatus",
    "ExtractionStatus",
    "canonicalize_url",
    "compute_content_hash",
    "compute_simhash",
    "simhash_distance",
    "DeduplicationResult",
    # Evidence
    "EvidenceExtractionTool",
    "ClaimMappingTool",
    "SourceVerificationTool",
    "EvidenceRecord",
    "ClaimRecord",
    "EvidenceType",
    "VerificationStatus",
    "EvidenceExtractionQuery",
    "EvidenceExtractionOutput",
    "ClaimMappingQuery",
    "ClaimMappingOutput",
    "SourceVerificationQuery",
    "SourceVerificationOutput",
]
