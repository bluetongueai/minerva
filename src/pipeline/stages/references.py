"""Reference extraction stage for document processing pipeline."""

import re
from typing import List, Optional, Dict, Any
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.documents.paper import Reference, ArxivDocument
from src.logger import get_logger

logger = get_logger(__name__)


class ReferenceExtractionStage(PipelineStage):
    """Stage that extracts references from documents and tracks them."""

    def __init__(
        self,
    ):
        """
        Initialize the reference extraction stage.
        """
        super().__init__("ReferenceExtractionStage")

        # Compile regex patterns for efficiency
        self.arxiv_pattern = re.compile(
            r'(?:arxiv[:\s]+|abs/|pdf/)(\d{4}\.\d{4,5}(?:v\d+)?)',
            re.IGNORECASE
        )
        self.doi_pattern = re.compile(
            r'(?:doi[:\s]+|https?://(?:dx\.)?doi\.org/)(10\.\d{4,}/[-._;()/:\w]+)',
            re.IGNORECASE
        )
        # Citation patterns for common formats
        self.citation_patterns = [
            # [Author et al., Year] format
            re.compile(r'\[([A-Z][a-zA-Z]+(?:\s+et\s+al\.?)?),?\s*(\d{4})[a-z]?\]'),
            # (Author et al., Year) format
            re.compile(r'\(([A-Z][a-zA-Z]+(?:\s+et\s+al\.?)?),?\s*(\d{4})[a-z]?\)'),
            # Author et al. (Year) format
            re.compile(r'([A-Z][a-zA-Z]+(?:\s+et\s+al\.?)?)\s*\((\d{4})[a-z]?\)'),
            # [Number] format for numbered references
            re.compile(r'\[(\d+)\]'),
        ]

        # Pattern for reference section detection
        self.ref_section_pattern = re.compile(
            r'^(?:References?|Bibliography|Works?\s+Cited|Literature\s+Cited)\s*$',
            re.IGNORECASE | re.MULTILINE
        )

    async def process(
        self,
        documents: List[ArxivDocument],
        context: Optional[PipelineContext] = None
    ) -> List[ArxivDocument]:
        """
        Process documents to extract references.

        Args:
            documents: List of ArxivDocuments to process
            context: Optional pipeline context

        Returns:
            List of processed documents with extracted references
        """
        logger.info(f"Processing {len(documents)} documents for reference extraction")

        processed_docs = []
        total_refs_found = 0

        for doc in documents:
            logger.debug(f"Processing document {doc.id}")

            # Collect all references from document
            all_references = []
            arxiv_refs = set()
            doi_refs = set()
            citations = []

            # Extract ArXiv IDs and DOIs from the entire document
            arxiv_refs.update(self._extract_arxiv_references(doc.content))
            doi_refs.update(self._extract_doi_references(doc.content))

            # Extract inline citations from the entire document
            citations.extend(self._extract_inline_citations(doc.content))

            # Try to find and extract structured references from reference section
            ref_section = self._find_reference_section(doc.content)
            if ref_section:
                logger.debug(f"Found reference section in document {doc.id}")
                structured_refs = self._extract_structured_references(ref_section)
                all_references.extend(structured_refs)
            else:
                logger.debug(f"No explicit reference section found in document {doc.id}")

            # Convert ArXiv IDs and DOIs to Reference objects (avoid duplicates)
            existing_arxiv_ids = {ref.arxiv_id for ref in all_references if ref.arxiv_id}
            existing_dois = {ref.doi for ref in all_references if ref.doi}

            for arxiv_id in arxiv_refs:
                if arxiv_id not in existing_arxiv_ids:
                    ref = Reference(
                        title=f"ArXiv paper {arxiv_id}",
                        arxiv_id=arxiv_id,
                        url=f"https://arxiv.org/abs/{arxiv_id}"
                    )
                    all_references.append(ref)

            for doi in doi_refs:
                if doi not in existing_dois:
                    ref = Reference(
                        title=f"Paper with DOI {doi}",
                        doi=doi,
                        url=f"https://doi.org/{doi}"
                    )
                    all_references.append(ref)

            # Process inline citations to create Reference objects
            citation_refs = self._process_citations(citations)
            all_references.extend(citation_refs)

            # Remove duplicate references based on title/arxiv_id/doi
            unique_refs = self._deduplicate_references(all_references)

            total_refs_found += len(unique_refs)

            doc.references = unique_refs

            logger.debug(f"Extracted {len(unique_refs)} unique references from document {doc.id}")
            processed_docs.append(doc)

        logger.info(f"Extracted {total_refs_found} total references from {len(documents)} documents")

        if context:
            context.set_stage_output(self.name, {
                "total_references": total_refs_found,
                "documents_processed": len(documents)
            })

        return processed_docs

    def _extract_arxiv_references(self, text: str) -> set:
        """Extract ArXiv IDs from text."""
        matches = self.arxiv_pattern.findall(text)
        return set(matches)

    def _extract_doi_references(self, text: str) -> set:
        """Extract DOI references from text."""
        matches = self.doi_pattern.findall(text)
        return set(matches)

    def _extract_inline_citations(self, text: str) -> List[tuple]:
        """Extract inline citations from text."""
        citations = []

        for pattern in self.citation_patterns:
            matches = pattern.findall(text)
            citations.extend(matches)

        return citations

    def _find_reference_section(self, text: str) -> Optional[str]:
        """Find and extract the reference section from the full document text."""
        # Look for reference section header
        match = self.ref_section_pattern.search(text)

        if match:
            # Extract everything after the reference section header
            start_pos = match.end()
            ref_section = text[start_pos:]

            # Try to find the end of references (usually end of document or next major section)
            # Common section headers that might follow references
            end_patterns = [
                r'^(?:Appendix|Supplementary|Acknowledgments?|Author\s+Contributions?)\s*',
                r'^[A-Z]\.\s+[A-Z][a-z]+',  # Appendix sections like "A. Additional Results"
            ]

            for pattern in end_patterns:
                end_match = re.search(pattern, ref_section, re.IGNORECASE | re.MULTILINE)
                if end_match:
                    ref_section = ref_section[:end_match.start()]
                    break

            return ref_section.strip()

        # If no explicit reference section found, try to find a block of reference-like text
        # Look for consecutive lines that look like references
        lines = text.split('\n')
        ref_blocks = []
        current_block = []

        for i, line in enumerate(lines):
            stripped = line.strip()
            # Check if line looks like a reference
            if (re.match(r'^\[\d+\]|\d+\.|^\([A-Z][a-zA-Z]+', stripped) or
                (len(stripped) > 20 and re.search(r'\(\d{4}\)', stripped))):
                current_block.append(line)
            elif current_block and len(current_block) >= 5:
                # End of reference block, save if substantial
                ref_blocks.append('\n'.join(current_block))
                current_block = []
            elif current_block and len(stripped) > 0:
                # Could be continuation of multi-line reference
                current_block.append(line)
            else:
                current_block = []

        # Add final block if exists
        if current_block and len(current_block) >= 5:
            ref_blocks.append('\n'.join(current_block))

        # Return the longest reference block found
        if ref_blocks:
            return max(ref_blocks, key=len)

        return None

    def _extract_structured_references(self, text: str) -> List[Reference]:
        """Extract structured references from a reference section."""
        references = []

        # Split by common reference delimiters
        # Pattern for numbered references: [1], 1., (1)
        numbered_pattern = re.compile(r'^(?:\[(\d+)\]|\d+\.|\(\d+\))\s*(.+?)(?=^(?:\[\d+\]|\d+\.|\(\d+\))|$)',
                                     re.MULTILINE | re.DOTALL)

        matches = numbered_pattern.findall(text)

        for match in matches:
            ref_text = match[1] if len(match) > 1 else match[0]
            ref = self._parse_reference_text(ref_text)
            if ref:
                references.append(ref)

        # If no numbered references found, try to split by double newlines
        if not references:
            ref_blocks = re.split(r'\n\s*\n', text)
            for block in ref_blocks:
                if len(block.strip()) > 20:  # Minimum length for a reference
                    ref = self._parse_reference_text(block)
                    if ref:
                        references.append(ref)

        return references

    def _parse_reference_text(self, text: str) -> Optional[Reference]:
        """Parse a single reference text into a Reference object."""
        text = text.strip()
        if not text:
            return None

        # Extract ArXiv ID if present
        arxiv_match = self.arxiv_pattern.search(text)
        arxiv_id = arxiv_match.group(1) if arxiv_match else None

        # Extract DOI if present
        doi_match = self.doi_pattern.search(text)
        doi = doi_match.group(1) if doi_match else None

        # Extract year
        year_match = re.search(r'\b(19|20)\d{2}\b', text)
        year = int(year_match.group(0)) if year_match else None

        # Extract authors (simplified - looks for names at the beginning)
        author_pattern = re.compile(r'^([A-Z][a-z]+(?:\s+[A-Z]\.?)*(?:\s+[A-Z][a-z]+)*)')
        authors = []

        # Split by common author separators
        author_section = text.split('.')[0] if '.' in text else text[:100]
        author_names = re.split(r',\s*(?:and\s+)?|\s+and\s+', author_section)

        for name in author_names[:5]:  # Limit to first 5 authors
            name = name.strip()
            if author_pattern.match(name):
                authors.append(name)

        # Extract title (usually in quotes or after authors)
        title_match = re.search(r'["\"]([^""]+)["\"]|(?:\.|\.\s+)([^.]+?)(?:\.|,|\s+In\s+|\s+Proceedings)', text)
        title = title_match.group(1) or title_match.group(2) if title_match else None

        # If we couldn't extract a title, use the first sentence after authors
        if not title and authors:
            parts = text.split('.')
            if len(parts) > 1:
                title = parts[1].strip()

        # Extract venue (conference/journal)
        venue_match = re.search(r'(?:In\s+|Proceedings\s+of\s+|Journal\s+of\s+)([^,.]+)', text, re.IGNORECASE)
        venue = venue_match.group(1).strip() if venue_match else None

        # Create reference if we have at least a title or ArXiv/DOI
        if title or arxiv_id or doi:
            return Reference(
                title=title or f"Reference {arxiv_id or doi or 'Unknown'}",
                authors=authors,
                year=year,
                venue=venue,
                arxiv_id=arxiv_id,
                doi=doi
            )

        return None

    def _process_citations(self, citations: List[tuple]) -> List[Reference]:
        """Convert inline citations to Reference objects."""
        references = []
        citation_dict = {}

        for citation in citations:
            # Handle different citation formats
            if isinstance(citation, tuple) and len(citation) >= 2:
                # Author-year format
                author = citation[0]
                year = citation[1]

                key = f"{author}_{year}"
                if key not in citation_dict:
                    citation_dict[key] = Reference(
                        title=f"Work by {author} ({year})",
                        authors=[author.replace(' et al.', '').replace(' et al', '')],
                        year=int(year) if year.isdigit() else None
                    )
            elif isinstance(citation, str) and citation.isdigit():
                # Numbered reference - create placeholder
                key = f"ref_{citation}"
                if key not in citation_dict:
                    citation_dict[key] = Reference(
                        title=f"Reference [{citation}]"
                    )

        return list(citation_dict.values())

    def _deduplicate_references(self, references: List[Reference]) -> List[Reference]:
        """Remove duplicate references based on unique identifiers."""
        seen = {}
        unique_refs = []

        for ref in references:
            # Create a unique key for the reference
            if ref.arxiv_id:
                key = f"arxiv_{ref.arxiv_id}"
            elif ref.doi:
                key = f"doi_{ref.doi}"
            elif ref.title and ref.year:
                # Use title and year for deduplication
                key = f"title_{ref.title.lower()}_{ref.year}"
            elif ref.title:
                key = f"title_{ref.title.lower()}"
            else:
                # No good key, keep the reference
                unique_refs.append(ref)
                continue

            # Keep the most complete reference
            if key not in seen:
                seen[key] = ref
                unique_refs.append(ref)
            else:
                # If we have a more complete version, replace it
                existing = seen[key]
                if self._is_more_complete(ref, existing):
                    # Replace in the list
                    idx = unique_refs.index(existing)
                    unique_refs[idx] = ref
                    seen[key] = ref

        return unique_refs

    def _is_more_complete(self, ref1: Reference, ref2: Reference) -> bool:
        """Check if ref1 is more complete than ref2."""
        score1 = sum([
            bool(ref1.title and not ref1.title.startswith("ArXiv paper") and not ref1.title.startswith("Paper with DOI")),
            bool(ref1.authors),
            bool(ref1.year),
            bool(ref1.venue),
            bool(ref1.arxiv_id),
            bool(ref1.doi),
            bool(ref1.url)
        ])
        score2 = sum([
            bool(ref2.title and not ref2.title.startswith("ArXiv paper") and not ref2.title.startswith("Paper with DOI")),
            bool(ref2.authors),
            bool(ref2.year),
            bool(ref2.venue),
            bool(ref2.arxiv_id),
            bool(ref2.doi),
            bool(ref2.url)
        ])
        return score1 > score2
