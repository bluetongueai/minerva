import fitz
import re
from typing import Dict, Any
from pathlib import Path

from src.types.document import Document
from src.logger import get_logger

logger = get_logger(__name__)


class PDFExtractor:
    """Extract text from PDF files as plain text with minimal sanitization."""

    def __init__(self):
        logger.debug("Initializing PDFExtractor")
        logger.info("PDFExtractor initialized successfully")

    def extract_from_file(self, pdf_path: str | Path) -> Document:
        """
        Extract text and metadata from a PDF file.

        Args:
            pdf_path: Path to the PDF file

        Returns:
            Document object with extracted content and metadata
        """
        pdf_path = Path(pdf_path)
        logger.info(f"Starting extraction from PDF: {pdf_path}")
        logger.trace(f"PDF file size: {pdf_path.stat().st_size if pdf_path.exists() else 'N/A'} bytes")

        if not pdf_path.exists():
            logger.error(f"PDF file not found: {pdf_path}")
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        if not pdf_path.suffix.lower() == '.pdf':
            logger.error(f"File is not a PDF: {pdf_path}")
            raise ValueError(f"File is not a PDF: {pdf_path}")

        try:
            logger.debug(f"Opening PDF file: {pdf_path}")
            doc = fitz.open(str(pdf_path))
            logger.trace(f"PDF opened successfully, contains {len(doc)} pages")

            logger.debug("Extracting metadata")
            metadata = self._extract_metadata(doc, pdf_path)

            logger.debug("Extracting text from all pages")
            content = self._extract_text(doc)

            doc.close()
            logger.debug("PDF document closed")

            logger.info(f"Successfully extracted PDF: {pdf_path} ({len(content)} chars)")

            return Document(
                content=content,
                metadata=metadata
            )

        except Exception as e:
            logger.error(f"Error extracting PDF {pdf_path}: {e}", exc_info=True)
            raise

    def _extract_metadata(self, doc: fitz.Document, pdf_path: Path) -> Dict[str, Any]:
        """Extract metadata from PDF document."""
        logger.debug(f"Extracting metadata for: {pdf_path.name}")

        metadata = {
            "source": str(pdf_path),
            "filename": pdf_path.name,
            "page_count": len(doc),
            "format": "pdf"
        }
        logger.trace(f"Basic metadata: pages={len(doc)}, filename={pdf_path.name}")

        pdf_metadata = doc.metadata
        if pdf_metadata:
            logger.trace("PDF contains embedded metadata")
            metadata.update({
                "title": pdf_metadata.get("title", ""),
                "author": pdf_metadata.get("author", ""),
                "subject": pdf_metadata.get("subject", ""),
                "keywords": pdf_metadata.get("keywords", ""),
                "creator": pdf_metadata.get("creator", ""),
                "producer": pdf_metadata.get("producer", ""),
                "creation_date": str(pdf_metadata.get("creationDate", "")),
                "modification_date": str(pdf_metadata.get("modDate", ""))
            })
            logger.debug(f"Extracted embedded metadata - title: '{metadata.get('title', 'N/A')}', "
                        f"author: '{metadata.get('author', 'N/A')}', creator: '{metadata.get('creator', 'N/A')}'")
        else:
            logger.trace("No embedded metadata found in PDF")

        logger.info(f"Metadata extraction complete - title: '{metadata.get('title', 'N/A')}', pages: {metadata['page_count']}")
        return metadata

    def _extract_text(self, doc: fitz.Document) -> str:
        """Extract plain text from all pages with minimal sanitization."""
        logger.debug(f"Extracting text from {len(doc)} pages")
        page_texts = []

        for page_num, page in enumerate(doc, start=1):
            logger.trace(f"Processing page {page_num}/{len(doc)}")
            page_text = page.get_text()

            if page_text:
                # Basic sanitization: normalize whitespace
                sanitized_text = self._sanitize_text(page_text)
                if sanitized_text:
                    page_texts.append((page_num, sanitized_text))
                    logger.trace(f"Page {page_num} yielded {len(sanitized_text)} chars")
            else:
                logger.trace(f"Page {page_num} has no text")

        # Filter out repetitive headers/footers
        page_texts = self._filter_repetitive_content(page_texts)

        # Join pages
        full_text = "\n\n".join(text for _, text in page_texts)
        logger.info(f"Extracted {len(full_text)} chars from {len(doc)} pages")
        return full_text

    def _sanitize_text(self, text: str) -> str:
        """Apply minimal sanitization to extracted text."""
        # Remove excessive whitespace while preserving paragraph breaks
        text = re.sub(r' +', ' ', text)  # Multiple spaces to single space
        text = re.sub(r'\n{4,}', '\n\n\n', text)  # Limit consecutive newlines to 3
        text = text.strip()
        return text

    def _filter_repetitive_content(self, page_texts: list[tuple[int, str]]) -> list[tuple[int, str]]:
        """
        Filter out repetitive headers and footers from page texts.

        Headers/footers are typically:
        - Very short lines (< 200 chars)
        - Appear on multiple pages
        - Located at start or end of pages
        - Often contain page numbers, conference names, paper titles
        """
        logger.debug(f"Filtering repetitive content from {len(page_texts)} pages")

        if len(page_texts) < 3:
            logger.trace("Too few pages for header/footer filtering")
            return page_texts

        from collections import defaultdict

        # Extract first and last lines from each page
        first_lines = defaultdict(list)  # text -> [(page_num, full_page_text), ...]
        last_lines = defaultdict(list)

        for page_num, text in page_texts:
            lines = text.split('\n')
            if not lines:
                continue

            # Check first line
            first_line = lines[0].strip()
            normalized_first = self._normalize_line_for_comparison(first_line)
            if normalized_first and len(normalized_first) < 200:
                first_lines[normalized_first].append((page_num, text))

            # Check last line
            if len(lines) > 1:
                last_line = lines[-1].strip()
                normalized_last = self._normalize_line_for_comparison(last_line)
                if normalized_last and len(normalized_last) < 200:
                    last_lines[normalized_last].append((page_num, text))

        # Find repetitive lines (appearing on 3+ pages)
        repetitive_first = {line for line, occurrences in first_lines.items() if len(occurrences) >= 3}
        repetitive_last = {line for line, occurrences in last_lines.items() if len(occurrences) >= 3}

        if repetitive_first:
            logger.debug(f"Found {len(repetitive_first)} repetitive header patterns")
        if repetitive_last:
            logger.debug(f"Found {len(repetitive_last)} repetitive footer patterns")

        # Remove repetitive first/last lines from each page
        filtered_texts = []
        removed_count = 0

        for page_num, text in page_texts:
            lines = text.split('\n')
            modified = False

            # Remove repetitive first line
            if lines:
                first_line = lines[0].strip()
                normalized_first = self._normalize_line_for_comparison(first_line)
                if normalized_first in repetitive_first:
                    logger.trace(f"Removing header from page {page_num}: '{first_line[:80]}'")
                    lines = lines[1:]
                    removed_count += 1
                    modified = True

            # Remove repetitive last line
            if lines:
                last_line = lines[-1].strip()
                normalized_last = self._normalize_line_for_comparison(last_line)
                if normalized_last in repetitive_last:
                    logger.trace(f"Removing footer from page {page_num}: '{last_line[:80]}'")
                    lines = lines[:-1]
                    removed_count += 1
                    modified = True

            if modified:
                text = '\n'.join(lines).strip()

            if text:  # Only add non-empty pages
                filtered_texts.append((page_num, text))

        logger.info(f"Removed {removed_count} repetitive header/footer lines")
        return filtered_texts

    def _normalize_line_for_comparison(self, line: str) -> str:
        """Normalize a line for comparison by removing page numbers and extra whitespace."""
        # Remove page numbers (standalone digits)
        normalized = re.sub(r'^\d+\s*', '', line)  # Leading page numbers
        normalized = re.sub(r'\s*\d+$', '', normalized)  # Trailing page numbers
        # Normalize whitespace
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        return normalized

