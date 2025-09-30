"""Reference extraction stage for document processing pipeline using LLM."""

import re
from typing import List, Optional, Dict, Any
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.documents.paper import Reference, Paper
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.logger import get_logger

logger = get_logger(__name__)


# Pydantic models for structured output
class ReferenceItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str
    authors: List[str] = Field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None
    arxiv_id: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None


class ReferencesOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    references: List[ReferenceItem] = Field(default_factory=list)


class ReferenceExtractionStage(PipelineStage):
    """Stage that extracts references from documents using LLM structured output."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/reference_extraction_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: int = 8000,
    ):
        """
        Initialize the reference extraction stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for extraction (defaults to config model)
            temperature: LLM temperature for extraction
            max_tokens: Maximum tokens for LLM response
        """
        super().__init__("ReferenceExtractionStage")
        self.prompt_path = prompt_path
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

        # Load prompt template
        self.prompt_template = self._load_prompt()

        # Compile regex for finding references section
        self.ref_section_pattern = re.compile(
            r'^(?:References?|Bibliography|Works?\s+Cited|Literature\s+Cited)\s*$',
            re.IGNORECASE | re.MULTILINE
        )

    def _load_prompt(self) -> str:
        """Load the prompt template from file."""
        try:
            prompt_file = Path(self.prompt_path)
            if prompt_file.exists():
                return prompt_file.read_text()
            else:
                logger.warning(f"Prompt file not found: {self.prompt_path}, using default")
                return """Extract all bibliographic references from the text below.
Return a JSON array of references with fields: title, authors (array), year, venue, arxiv_id, doi, url.

{references_text}"""
        except Exception as e:
            logger.error(f"Failed to load prompt template: {e}")
            return "{references_text}"

    async def process(
        self,
        documents: List[Paper],
        context: Optional[PipelineContext] = None
    ) -> List[Paper]:
        """
        Process documents to extract references using LLM.

        Args:
            documents: List of Papers to process
            context: Optional pipeline context

        Returns:
            List of processed documents with extracted references
        """
        logger.info(f"Processing {len(documents)} documents for reference extraction")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.error("LLM client not found in context, skipping reference extraction")
            return documents

        llm_client = context.metadata["llm_client"]

        processed_docs = []
        total_refs_found = 0

        for doc in documents:
            logger.debug(f"Processing document {doc.id}")

            # Find references section
            ref_section = self._find_reference_section(doc.content)
            if not ref_section or len(ref_section) < 100:
                logger.warning(f"No substantial reference section found in document {doc.id}")
                processed_docs.append(doc)
                continue

            logger.debug(f"Found reference section in document {doc.id} ({len(ref_section)} chars)")

            # Call LLM to extract structured references
            try:
                references = await self._extract_references_with_llm(
                    ref_section,
                    llm_client
                )

                doc.references = references
                total_refs_found += len(references)

                logger.debug(f"Extracted {len(references)} references from document {doc.id}")

            except Exception as e:
                logger.error(f"Failed to extract references from document {doc.id}: {e}")
                doc.references = []

            processed_docs.append(doc)

        logger.info(f"Extracted {total_refs_found} total references from {len(documents)} documents")

        if context:
            context.set_stage_output(self.name, {
                "total_references": total_refs_found,
                "documents_processed": len(documents)
            })

        return processed_docs

    async def _extract_references_with_llm(
        self,
        references_text: str,
        llm_client
    ) -> List[Reference]:
        """Extract references using LLM with structured output."""

        # Build prompt
        prompt = self.prompt_template.format(references_text=references_text)

        # Define response format
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "references",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "references": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "title": {"type": "string"},
                                    "authors": {
                                        "type": "array",
                                        "items": {"type": "string"}
                                    },
                                    "year": {"type": ["integer", "null"]},
                                    "venue": {"type": ["string", "null"]},
                                    "arxiv_id": {"type": ["string", "null"]},
                                    "doi": {"type": ["string", "null"]},
                                    "url": {"type": ["string", "null"]}
                                },
                                "required": ["title", "authors"],
                                "additionalProperties": False
                            }
                        }
                    },
                    "required": ["references"],
                    "additionalProperties": False
                }
            }
        }

        # Call LLM
        try:
            # Configure structured output
            output_config = StructuredOutputConfig(
                schema_model=ReferencesOutput,
                strict=False,  # Allow optional fields
                max_retries=2
            )

            # Configure completion
            from src.config import get_config
            config = get_config()

            completion_config = CompletionConfig(
                model=self.model or "gpt-4o-mini",  # Default to gpt-4o-mini for structured output support
                temperature=self.temperature,
                max_tokens=self.max_tokens
            )

            messages = [Message(role="user", content=prompt)]

            # Get structured analysis from LLM
            result: ReferencesOutput = await llm_client.complete_structured(
                messages=messages,
                output_config=output_config,
                completion_config=completion_config
            )

            # Convert to Reference objects
            references = []
            for ref_item in result.references:
                ref = Reference(
                    title=ref_item.title,
                    authors=ref_item.authors,
                    year=ref_item.year,
                    venue=ref_item.venue,
                    arxiv_id=ref_item.arxiv_id,
                    doi=ref_item.doi,
                    url=ref_item.url
                )
                references.append(ref)

            return references

        except Exception as e:
            logger.error(f"LLM reference extraction failed: {e}")
            return []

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
                r'^\s*(?:Appendix|Supplementary|Acknowledgments?|Author\s+Contributions?)\s*$',
            ]

            for pattern in end_patterns:
                end_match = re.search(pattern, ref_section, re.IGNORECASE | re.MULTILINE)
                if end_match:
                    logger.debug(f"Found end of references at position {end_match.start()} with pattern: {pattern}")
                    ref_section = ref_section[:end_match.start()]
                    break

            logger.debug(f"Final reference section length: {len(ref_section)} chars")
            return ref_section.strip()

        return None