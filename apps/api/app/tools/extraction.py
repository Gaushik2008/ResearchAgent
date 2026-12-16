"""Content extraction from HTML and PDF documents."""

import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from io import BytesIO
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin

import pdfplumber
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, HttpUrl
from readability import Document  # type: ignore[import-untyped]

from app.tools.base import BaseTool, ToolError, ToolResult

if TYPE_CHECKING:
    from bs4 import Tag

logger = logging.getLogger(__name__)


# --- HTML Extraction ---

class HtmlExtractionQuery(BaseModel):
    """Input for HTML extraction."""
    html: str
    url: HttpUrl
    extract_tables: bool = True
    extract_images: bool = False


@dataclass
class ExtractedContent:
    """Extracted content from a document."""
    title: str | None = None
    authors: list[str] = field(default_factory=list)
    publisher: str | None = None
    publication_date: str | None = None
    canonical_url: str | None = None
    headings: list[dict[str, Any]] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    main_content: str = ""
    word_count: int = 0
    extraction_quality: float = 0.0  # 0-1 confidence score
    metadata: dict[str, Any] = field(default_factory=dict)


class HtmlExtractionOutput(BaseModel):
    """Output from HTML extraction."""
    content: ExtractedContent
    url: str
    content_hash: str


class HtmlExtractionTool(BaseTool[HtmlExtractionQuery, HtmlExtractionOutput]):
    """HTML content extraction using readability and BeautifulSoup."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(name="html_extraction", timeout=30.0, max_retries=1, **kwargs)

    async def execute(self, input_data: HtmlExtractionQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"html_extract_{int(start_time * 1000)}"

        try:
            content = self._extract_html(input_data.html, str(input_data.url))
            content_hash = hashlib.sha256(content.main_content.encode()).hexdigest()[:16]

            output = HtmlExtractionOutput(
                content=content,
                url=str(input_data.url),
                content_hash=content_hash,
            )

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(output, self.name, elapsed_ms, {"request_id": request_id})

        except Exception as e:
            logger.exception(f"HTML extraction failed: {e}")
            raise ToolError(f"HTML extraction failed: {e}", self.name, original_error=e) from e

    def _extract_html(self, html: str, url: str) -> ExtractedContent:
        """Extract content from HTML."""
        # Use readability for main content extraction
        doc = Document(html)
        main_html = doc.summary()
        title = doc.title()

        # Parse with BeautifulSoup for detailed extraction
        soup = BeautifulSoup(html, "lxml")
        main_soup = BeautifulSoup(main_html, "lxml")

        # Extract metadata
        metadata = self._extract_metadata(soup, url)

        # Extract headings
        headings = []
        for heading in main_soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
            headings.append({
                "level": int(heading.name[1]),
                "text": heading.get_text(strip=True),
            })

        # Extract paragraphs
        paragraphs = []
        for p in main_soup.find_all("p"):
            text = p.get_text(strip=True)
            if text and len(text) > 20:  # Filter out very short paragraphs
                paragraphs.append(text)

        # Extract tables
        tables = []
        for table in main_soup.find_all("table"):
            table_data = self._extract_table(table)
            if table_data:
                tables.append(table_data)

        # Main content text
        main_content = main_soup.get_text(separator="\n", strip=True)
        word_count = len(main_content.split())

        # Calculate extraction quality (simple heuristic)
        quality = min(1.0, word_count / 500) if word_count > 0 else 0.0

        return ExtractedContent(
            title=title or metadata.get("title"),
            authors=metadata.get("authors", []),
            publisher=metadata.get("publisher"),
            publication_date=metadata.get("publication_date"),
            canonical_url=metadata.get("canonical_url"),
            headings=headings,
            paragraphs=paragraphs,
            tables=tables,
            main_content=main_content,
            word_count=word_count,
            extraction_quality=quality,
            metadata=metadata,
        )

    def _extract_metadata(self, soup: BeautifulSoup, url: str) -> dict[str, Any]:
        """Extract metadata from HTML."""
        metadata: dict[str, Any] = {}

        # Title
        if soup.title:
            metadata["title"] = soup.title.string.strip() if soup.title.string else None

        # Meta tags
        meta_tags: dict[str, list[str]] = {
            "author": ["author", "article:author", "og:article:author"],
            "publisher": ["publisher", "og:site_name", "og:article:publisher"],
            "publication_date": ["publication_date", "article:published_time", "og:article:published_time", "datePublished"],
            "canonical_url": ["canonical", "og:url"],
            "description": ["description", "og:description"],
            "keywords": ["keywords", "news_keywords"],
        }

        for key, names in meta_tags.items():
            for name in names:
                # Try property first, then name
                tag = soup.find("meta", property=name) or soup.find("meta", attrs={"name": name})
                if tag and tag.get("content"):
                    content = tag.get("content")
                    if isinstance(content, str):
                        if key == "keywords":
                            metadata[key] = [k.strip() for k in content.split(",")]
                        else:
                            metadata[key] = content.strip()
                    break

        # Try to find canonical link
        if "canonical_url" not in metadata:
            canonical = soup.find("link", rel="canonical")
            if canonical and canonical.get("href"):
                href = canonical.get("href")
                if isinstance(href, str):
                    metadata["canonical_url"] = urljoin(url, href)

        # Extract authors from multiple possible formats
        authors: list[str] = []
        for name in ["author", "article:author", "og:article:author"]:
            for tag in soup.find_all("meta", property=name):
                content = tag.get("content")
                if isinstance(content, str):
                    authors.append(content.strip())
            for tag in soup.find_all("meta", attrs={"name": name}):
                content = tag.get("content")
                if isinstance(content, str):
                    authors.append(content.strip())
        if authors:
            metadata["authors"] = list(dict.fromkeys(authors))  # Deduplicate preserving order

        return metadata

    def _extract_table(self, table: "Tag") -> dict[str, Any] | None:
        """Extract table data."""
        from bs4 import Tag
        rows: list[list[str]] = []
        headers: list[str] = []

        for i, row in enumerate(table.find_all("tr")):
            cells = []
            for cell in row.find_all(["td", "th"]):
                text = cell.get_text(strip=True)
                cells.append(text)
            if cells:
                if i == 0 and all(isinstance(cell, Tag) and cell.name == "th" for cell in row.find_all(["td", "th"])):
                    headers = cells
                else:
                    rows.append(cells)

        if headers or rows:
            return {
                "headers": headers,
                "rows": rows,
            }
        return None


# --- PDF Extraction ---

class PdfExtractionQuery(BaseModel):
    """Input for PDF extraction."""
    pdf_content: bytes
    url: HttpUrl | None = None
    max_pages: int = Field(default=50, ge=1, le=200)
    extract_tables: bool = True


@dataclass
class PdfPageContent:
    """Content from a single PDF page."""
    page_number: int
    text: str
    tables: list[dict[str, Any]] = field(default_factory=list)
    word_count: int = 0


@dataclass
class ExtractedPdfContent:
    """Extracted content from a PDF."""
    title: str | None = None
    authors: list[str] = field(default_factory=list)
    publisher: str | None = None
    publication_date: str | None = None
    pages: list[PdfPageContent] = field(default_factory=list)
    full_text: str = ""
    total_pages: int = 0
    word_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    extraction_quality: float = 0.0


class PdfExtractionOutput(BaseModel):
    """Output from PDF extraction."""
    content: ExtractedPdfContent
    content_hash: str
    url: str | None = None


class PdfExtractionTool(BaseTool[PdfExtractionQuery, PdfExtractionOutput]):
    """PDF content extraction using pdfplumber."""

    def __init__(self, **kwargs: Any) -> None:  # type: ignore[misc]
        super().__init__(name="pdf_extraction", timeout=120.0, max_retries=1, **kwargs)

    async def execute(self, input_data: PdfExtractionQuery) -> ToolResult:
        start_time = time.time()
        request_id = f"pdf_extract_{int(start_time * 1000)}"

        try:
            content = self._extract_pdf(
                input_data.pdf_content,
                str(input_data.url) if input_data.url else None,
                input_data.max_pages,
                input_data.extract_tables,
            )
            content_hash = hashlib.sha256(content.full_text.encode()).hexdigest()[:16]

            output = PdfExtractionOutput(
                content=content,
                content_hash=content_hash,
                url=str(input_data.url) if input_data.url else None,
            )

            elapsed_ms = int((time.time() - start_time) * 1000)
            return ToolResult.success_result(output, self.name, elapsed_ms, {"request_id": request_id})

        except Exception as e:
            logger.exception(f"PDF extraction failed: {e}")
            raise ToolError(f"PDF extraction failed: {e}", self.name, original_error=e) from e

    def _extract_pdf(
        self,
        pdf_content: bytes,
        url: str | None,
        max_pages: int,
        extract_tables: bool,
    ) -> ExtractedPdfContent:
        """Extract content from PDF bytes."""
        full_text_parts: list[str] = []
        pages: list[PdfPageContent] = []
        metadata: dict[str, Any] = {}
        word_count = 0

        try:
            with pdfplumber.open(BytesIO(pdf_content)) as pdf:
                # Extract PDF metadata
                if pdf.metadata:
                    metadata.update({
                        "pdf_title": pdf.metadata.get("Title"),
                        "pdf_author": pdf.metadata.get("Author"),
                        "pdf_subject": pdf.metadata.get("Subject"),
                        "pdf_creator": pdf.metadata.get("Creator"),
                        "pdf_producer": pdf.metadata.get("Producer"),
                        "pdf_creation_date": pdf.metadata.get("CreationDate"),
                        "pdf_modification_date": pdf.metadata.get("ModDate"),
                    })

                total_pages = min(len(pdf.pages), max_pages)

                for i, page in enumerate(pdf.pages[:max_pages]):
                    page_text = page.extract_text() or ""
                    page_word_count = len(page_text.split())
                    word_count += page_word_count
                    full_text_parts.append(page_text)

                    page_content = PdfPageContent(
                        page_number=i + 1,
                        text=page_text,
                        word_count=page_word_count,
                    )

                    if extract_tables:
                        tables = page.extract_tables()
                        if tables:
                            for table in tables:
                                if table and len(table) > 1:
                                    page_content.tables.append({
                                        "headers": table[0] if table else [],
                                        "rows": table[1:] if len(table) > 1 else [],
                                    })

                    pages.append(page_content)

                full_text = "\n\n".join(full_text_parts)

                # Try to extract title from first page
                title: str | None = None
                if pages and pages[0].text:
                    first_lines = pages[0].text.strip().split("\n")
                    if first_lines:
                        title = first_lines[0][:200]

        except Exception as e:
            logger.warning(f"PDF extraction partial failure: {e}")
            full_text = ""
            pages = []
            total_pages = 0

        quality = min(1.0, word_count / 1000) if word_count > 0 else 0.0

        return ExtractedPdfContent(
            title=title or metadata.get("pdf_title"),
            authors=self._parse_pdf_authors(metadata.get("pdf_author")),
            publisher=metadata.get("pdf_publisher"),
            publication_date=metadata.get("pdf_creation_date"),
            pages=pages,
            full_text=full_text,
            total_pages=total_pages,
            word_count=word_count,
            metadata=metadata,
            extraction_quality=quality,
        )

    def _parse_pdf_authors(self, author_str: str | None) -> list[str]:
        """Parse author string from PDF metadata."""
        if not author_str:
            return []
        # Simple parsing - split by common separators
        authors = re.split(r"[;,]| and ", author_str)
        return [a.strip() for a in authors if a.strip()]


# --- Extraction Manager ---

class ExtractionManager:
    """Manager for content extraction from various formats."""

    def __init__(self) -> None:
        self._html: HtmlExtractionTool | None = None
        self._pdf: PdfExtractionTool | None = None

    @property
    def html(self) -> HtmlExtractionTool:
        if self._html is None:
            self._html = HtmlExtractionTool()
        return self._html

    @property
    def pdf(self) -> PdfExtractionTool:
        if self._pdf is None:
            self._pdf = PdfExtractionTool()
        return self._pdf

    async def extract_from_retrieval(self, retrieval_output: Any) -> Any:
        """Extract content based on retrieval result content type."""
        content_type = retrieval_output.content_type

        if "html" in content_type or "xml" in content_type or "xhtml" in content_type:
            html_query = HtmlExtractionQuery(
                html=retrieval_output.content.decode("utf-8", errors="replace"),
                url=retrieval_output.final_url,
            )
            return await self.html.execute(html_query)
        elif "pdf" in content_type:
            pdf_query = PdfExtractionQuery(
                pdf_content=retrieval_output.content,
                url=retrieval_output.final_url,
            )
            return await self.pdf.execute(pdf_query)
        else:
            # Plain text or other - return as-is
            text = retrieval_output.content.decode("utf-8", errors="replace")
            return ToolResult.success_result({
                "text": text,
                "word_count": len(text.split()),
                "content_type": content_type,
            }, "text_extraction")
