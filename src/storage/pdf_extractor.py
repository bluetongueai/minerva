import fitz
import re
from typing import List, Dict, Any
from pathlib import Path

from src.types.document import Document
from src.types.page_section import PageSection
from src.logger import get_logger

logger = get_logger(__name__)


class PDFExtractor:
    """Extract text from PDF files while preserving semantic structure."""

    def __init__(self):
        logger.debug("Initializing PDFExtractor")
        self.title_patterns = [
            re.compile(r'^[A-Z][A-Z\s]+$'),
            re.compile(r'^\d+\.?\s+[A-Z]'),
            re.compile(r'^(Abstract|Introduction|Conclusion|References|Appendix)', re.IGNORECASE)
        ]
        logger.trace(f"Initialized with {len(self.title_patterns)} title patterns")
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

            logger.debug("Extracting sections from all pages")
            sections = self._extract_sections(doc)

            logger.debug("Building structured content from sections")
            content = self._build_structured_content(sections, metadata)

            doc.close()
            logger.debug("PDF document closed")

            logger.info(f"Successfully extracted PDF: {pdf_path} ({len(content)} chars, {len(sections)} sections)")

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

        if not metadata.get("title"):
            logger.debug("Title not found in metadata, attempting to extract from content")
            metadata["title"] = self._extract_title_from_content(doc)
            logger.trace(f"Extracted title from content: '{metadata['title']}'")

        logger.info(f"Metadata extraction complete - title: '{metadata.get('title', 'N/A')}', pages: {metadata['page_count']}")
        return metadata

    def _extract_title_from_content(self, doc: fitz.Document) -> str:
        """Try to extract title from the first page content."""
        logger.debug("Attempting to extract title from first page content")

        if len(doc) == 0:
            logger.trace("Document has no pages, cannot extract title")
            return ""

        page = doc[0]
        blocks = page.get_text("dict")
        logger.trace(f"First page contains {len(blocks.get('blocks', []))} blocks")

        largest_font_size = 0
        title_text = ""
        candidates_examined = 0

        for block_idx, block in enumerate(blocks.get("blocks", [])):
            if block.get("type") == 0:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        font_size = span.get("size", 0)
                        text = span.get("text", "").strip()

                        if text and len(text) > 5:
                            candidates_examined += 1
                            logger.trace(f"Title candidate #{candidates_examined}: '{text[:50]}...' (font size: {font_size})")

                            if font_size > largest_font_size:
                                largest_font_size = font_size
                                title_text = text
                                logger.trace(f"New title candidate with larger font ({font_size}): '{text[:50]}...'")

        logger.debug(f"Examined {candidates_examined} title candidates, selected: '{title_text[:50]}...' "
                    f"with font size {largest_font_size}")
        return title_text

    def _extract_sections(self, doc: fitz.Document) -> List[PageSection]:
        """Extract text sections from all pages."""
        logger.debug(f"Extracting sections from {len(doc)} pages")
        sections = []

        for page_num, page in enumerate(doc, start=1):
            logger.trace(f"Processing page {page_num}/{len(doc)}")
            page_sections = self._extract_page_sections(page, page_num)
            logger.trace(f"Page {page_num} yielded {len(page_sections)} sections")
            sections.extend(page_sections)

        logger.info(f"Extracted {len(sections)} total sections from {len(doc)} pages")
        return sections

    def _extract_page_sections(self, page: fitz.Page, page_num: int) -> List[PageSection]:
        """Extract structured sections from a single page."""
        logger.debug(f"Extracting sections from page {page_num}")
        sections = []
        blocks = page.get_text("dict")
        block_count = len(blocks.get("blocks", []))
        logger.trace(f"Page {page_num} contains {block_count} blocks")

        for block_idx, block in enumerate(blocks.get("blocks", [])):
            if block.get("type") == 0:  # Text block
                logger.trace(f"Processing text block {block_idx+1}/{block_count} on page {page_num}")

                block_text = []
                block_bbox = block.get("bbox")
                avg_font_size = 0
                font_count = 0
                main_font = ""

                for line in block.get("lines", []):
                    line_text = []
                    for span in line.get("spans", []):
                        text = span.get("text", "")
                        line_text.append(text)
                        avg_font_size += span.get("size", 0)
                        font_count += 1
                        if not main_font:
                            main_font = span.get("font", "")

                    block_text.append("".join(line_text))

                if font_count > 0:
                    avg_font_size /= font_count

                text = "\n".join(block_text).strip()

                if text:
                    section_type = self._classify_section(text, avg_font_size)
                    logger.trace(f"Block {block_idx+1} classified as '{section_type}' "
                               f"(font size: {avg_font_size:.1f}, text length: {len(text)} chars)")

                    sections.append(PageSection(
                        text=text,
                        page_num=page_num,
                        bbox=block_bbox,
                        font_size=avg_font_size,
                        font_name=main_font,
                        section_type=section_type
                    ))
                else:
                    logger.trace(f"Block {block_idx+1} skipped (empty text)")
            else:
                logger.trace(f"Block {block_idx+1} skipped (non-text type: {block.get('type')})")

        logger.debug(f"Extracted {len(sections)} sections from page {page_num}")
        return sections

    def _classify_section(self, text: str, font_size: float) -> str:
        """Classify the type of section based on text patterns and formatting."""
        logger.trace(f"Classifying section: font_size={font_size:.1f}, text_length={len(text)}")
        text_upper = text.upper()
        preview = text[:50] + "..." if len(text) > 50 else text

        classification = None

        if "ABSTRACT" in text_upper[:100]:
            classification = "abstract"
        elif "INTRODUCTION" in text_upper[:100]:
            classification = "introduction"
        elif "CONCLUSION" in text_upper[:100]:
            classification = "conclusion"
        elif "REFERENCES" in text_upper[:100] or "BIBLIOGRAPHY" in text_upper[:100]:
            classification = "references"
        elif "APPENDIX" in text_upper[:100]:
            classification = "appendix"
        elif re.match(r'^\d+\.?\s+[A-Z]', text):
            classification = "section_header"
        elif font_size > 14:
            classification = "header"
        elif re.match(r'^\[\d+\]', text) or re.match(r'^\d+\.\s+', text):
            classification = "reference_item"
        elif len(text) < 50 and font_size > 12:
            classification = "subsection_header"
        else:
            classification = "body"

        logger.trace(f"Section classified as '{classification}': '{preview}'")
        return classification

    def _build_structured_content(self, sections: List[PageSection], metadata: Dict[str, Any]) -> str:
        """Build structured content from sections."""
        logger.debug(f"Building structured content from {len(sections)} sections")
        content_parts = []

        title = metadata.get("title", "")
        if title:
            logger.trace(f"Adding title to content: '{title}'")
            content_parts.append(f"# {title}\n")

        authors = metadata.get("author", "")
        if authors:
            logger.trace(f"Adding authors to content: '{authors}'")
            content_parts.append(f"**Authors:** {authors}\n")

        current_section = None
        section_counts = {}

        for idx, section in enumerate(sections):
            section_type = section.section_type
            section_counts[section_type] = section_counts.get(section_type, 0) + 1

            logger.trace(f"Processing section {idx+1}/{len(sections)}: type='{section_type}', "
                        f"page={section.page_num}, length={len(section.text)} chars")

            if section_type == "abstract":
                logger.debug("Adding abstract section")
                content_parts.append("\n## Abstract\n")
                content_parts.append(section.text)
            elif section_type == "introduction":
                logger.debug("Adding introduction section")
                content_parts.append("\n## Introduction\n")
                content_parts.append(section.text)
            elif section_type == "conclusion":
                logger.debug("Adding conclusion section")
                content_parts.append("\n## Conclusion\n")
                content_parts.append(section.text)
            elif section_type == "references":
                if current_section != "references":
                    logger.debug("Adding references section")
                    content_parts.append("\n## References\n")
                    current_section = "references"
                content_parts.append(section.text)
            elif section_type == "appendix":
                if current_section != "appendix":
                    logger.debug("Adding appendix section")
                    content_parts.append("\n## Appendix\n")
                    current_section = "appendix"
                content_parts.append(section.text)
            elif section_type == "section_header":
                logger.trace(f"Adding section header: '{section.text[:50]}...'")
                content_parts.append(f"\n### {section.text}\n")
            elif section_type == "subsection_header":
                logger.trace(f"Adding subsection header: '{section.text[:50]}...'")
                content_parts.append(f"\n#### {section.text}\n")
            elif section_type == "header" and len(section.text) > 5:
                logger.trace(f"Adding header: '{section.text[:50]}...'")
                content_parts.append(f"\n## {section.text}\n")
            elif section_type == "reference_item":
                logger.trace("Adding reference item")
                content_parts.append(f"\n{section.text}")
            else:
                logger.trace(f"Adding body text (page {section.page_num})")
                content_parts.append(f"\n{section.text}")

        # Log section statistics
        logger.info(f"Content structure summary: {dict(section_counts)}")
        total_length = sum(len(part) for part in content_parts)
        logger.debug(f"Built structured content with {len(content_parts)} parts, total length: {total_length} chars")

        return "\n".join(content_parts)

