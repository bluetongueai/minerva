"""Concept extraction stage for identifying concepts in research papers using LLM."""

from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.concept import Concept
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.logger import get_logger

logger = get_logger(__name__)


# Wrapper model for structured output - LLM returns {"concepts": [...]}
class ConceptsOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    concepts: List[Concept] = Field(default_factory=list)


class ConceptExtractionStage(PipelineStage):
    """Stage that extracts concepts from papers using LLM structured output."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/concepts_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.0
    ):
        """
        Initialize the concept extraction stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for extraction (defaults to config model)
            temperature: LLM temperature for extraction
        """
        super().__init__("ConceptExtractionStage")
        self.prompt_path = prompt_path
        self.model = model
        self.temperature = temperature

        # Load prompt template
        self.prompt = Prompt.load(self.prompt_path)

    async def process(
        self,
        documents: List[Paper],
        context: Optional[PipelineContext] = None
    ) -> List[Paper]:
        """
        Process documents to extract concepts using LLM.

        Args:
            documents: List of Papers to process
            context: Optional pipeline context

        Returns:
            List of processed documents (unchanged), concepts stored in context
        """
        logger.info(f"Processing {len(documents)} documents for concept extraction")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.error("LLM client not found in context, skipping concept extraction")
            return documents

        llm_client = context.metadata["llm_client"]

        all_concepts = []
        total_concepts_found = 0

        for doc in documents:
            logger.debug(f"Processing document {doc.id}")

            # Build paper text from content, abstract, and title
            paper_text = self._build_paper_text(doc)
            if not paper_text or len(paper_text) < 100:
                logger.warning(f"No substantial content found in document {doc.id}")
                continue

            logger.debug(f"Extracting concepts from document {doc.id} ({len(paper_text)} chars)")

            # Call LLM to extract structured concepts
            try:
                concepts = await self._extract_concepts_with_llm(
                    paper_text,
                    llm_client
                )

                all_concepts.extend(concepts)
                total_concepts_found += len(concepts)

                logger.debug(f"Extracted {len(concepts)} concepts from document {doc.id}")

            except Exception as e:
                logger.error(f"Failed to extract concepts from document {doc.id}: {e}")

        logger.info(f"Extracted {total_concepts_found} total concepts from {len(documents)} documents")

        if context:
            context.set_stage_output(self.name, {
                "concepts": all_concepts,
                "total_concepts": total_concepts_found,
                "documents_processed": len(documents)
            })

        return documents

    async def _extract_concepts_with_llm(
        self,
        paper_text: str,
        llm_client
    ) -> List[Concept]:
        """Extract concepts using LLM with structured output."""

        # Build prompt
        formatted_prompt = self.prompt.format(paper_text=paper_text)

        # Call LLM
        try:
            # Configure structured output
            output_config = StructuredOutputConfig(
                schema_model=ConceptsOutput,
                strict=False,  # Allow optional fields
                max_retries=2
            )

            # Configure completion
            completion_config = CompletionConfig(
                model=self.model or "gpt-4o-mini",  # Default to gpt-4o-mini for structured output support
                temperature=self.temperature,
            )

            messages = [Message(role="user", content=formatted_prompt)]

            # Get structured analysis from LLM
            result: ConceptsOutput = await llm_client.complete_structured(
                messages=messages,
                output_config=output_config,
                completion_config=completion_config
            )

            return result.concepts

        except Exception as e:
            logger.error(f"LLM concept extraction failed: {e}")
            return []

    def _build_paper_text(self, doc: Paper) -> str:
        """Build paper text from document fields for extraction."""
        parts = []

        if doc.title:
            parts.append(f"TITLE: {doc.title}")

        if doc.content:
            parts.append(f"\n\nFULL TEXT:\n{doc.content}")

        return "\n".join(parts)
