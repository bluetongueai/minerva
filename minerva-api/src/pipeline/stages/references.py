"""Reference extraction stage for document processing pipeline using LLM."""

import re
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.reference import Reference
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.logger import get_logger

logger = get_logger(__name__)


# Wrapper model for structured output - LLM returns {"references": [...]}
class ReferencesOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    references: List[Reference] = Field(default_factory=list)


class ReferenceExtractionStage(PipelineStage):
    """Stage that extracts references from documents using LLM structured output."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/references_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.0
    ):
        """
        Initialize the reference extraction stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for extraction (defaults to config model)
            temperature: LLM temperature for extraction
        """
        super().__init__("ReferenceExtractionStage")
        self.prompt_path = prompt_path
        self.model = model
        self.temperature = temperature

        # Load prompt template
        self.prompt = Prompt.load(self.prompt_path)

        # Compile regex for finding references section
        self.ref_section_pattern = re.compile(
            r'^(?:References?|Bibliography|Works?\s+Cited|Literature\s+Cited)\s*$',
            re.IGNORECASE | re.MULTILINE
        )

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
            List of processed documents (unchanged), references stored in context
        """
        logger.info(f"Processing {len(documents)} documents for reference extraction")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.error("LLM client not found in context, skipping reference extraction")
            return documents

        llm_client = context.metadata["llm_client"]

        all_references = []
        total_refs_found = 0

        for doc in documents:
            logger.debug(f"Processing document {doc.id}")

            # Find references section
            ref_section = self._find_reference_section(doc.content)
            if not ref_section or len(ref_section) < 100:
                logger.warning(f"No substantial reference section found in document {doc.id}")
                continue

            logger.debug(f"Found reference section in document {doc.id} ({len(ref_section)} chars)")

            # Call LLM to extract structured references
            try:
                references = await self._extract_references_with_llm(
                    ref_section,
                    llm_client
                )

                # Associate each reference with the source paper
                for ref in references:
                    ref.source_paper_id = doc.id

                all_references.extend(references)
                total_refs_found += len(references)

                logger.debug(f"Extracted {len(references)} references from document {doc.id}")

            except Exception as e:
                logger.error(f"Failed to extract references from document {doc.id}: {e}")

        logger.info(f"Extracted {total_refs_found} total references from {len(documents)} documents")

        if context:
            context.set_stage_output(self.name, {
                "references": all_references,
                "total_references": total_refs_found,
                "documents_processed": len(documents)
            })

        return documents

    async def _extract_references_with_llm(
        self,
        references_text: str,
        llm_client
    ) -> List[Reference]:
        """Extract references using LLM with structured output."""

        # Build prompt
        formatted_prompt = self.prompt.format(references_text=references_text)

        # Call LLM
        try:
            # Configure structured output
            output_config = StructuredOutputConfig(
                schema_model=ReferencesOutput,
                strict=False,  # Allow optional fields
                max_retries=2
            )

            # Configure completion
            completion_config = CompletionConfig(
                model=self.model or "gpt-4o-mini",
                temperature=self.temperature,
            )

            messages = [Message(role="user", content=formatted_prompt)]

            # Get structured analysis from LLM
            result: ReferencesOutput = await llm_client.complete_structured(
                messages=messages,
                output_config=output_config,
                completion_config=completion_config
            )

            return result.references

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
