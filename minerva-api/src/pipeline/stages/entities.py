"""Entity extraction stage for extracting named entities from papers using LLM."""

from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.entity import Entity
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.logger import get_logger

logger = get_logger(__name__)


# Wrapper model for structured output
class EntitiesOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    entities: List[Entity] = Field(default_factory=list)


class EntityExtractionStage(PipelineStage):
    """Stage that extracts entities from papers using LLM structured output."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/entities_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.0,
    ):
        """
        Initialize the entity extraction stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for extraction (defaults to config model)
            temperature: LLM temperature for extraction
        """
        super().__init__("EntityExtractionStage")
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
        Process documents to extract entities using LLM.

        Args:
            documents: List of Papers to process
            context: Optional pipeline context

        Returns:
            List of processed documents (unchanged), entities stored in context
        """
        logger.info(f"Processing {len(documents)} documents for entity extraction")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.error("LLM client not found in context, skipping entity extraction")
            return documents

        llm_client = context.metadata["llm_client"]

        all_entities = []
        total_entities_found = 0

        for doc in documents:
            logger.debug(f"Processing document {doc.id}")

            # Build paper text from content, abstract, and title
            paper_text = self._build_paper_text(doc)
            if not paper_text or len(paper_text) < 100:
                logger.warning(f"No substantial content found in document {doc.id}")
                continue

            logger.debug(f"Extracting entities from document {doc.id} ({len(paper_text)} chars)")

            # Call LLM to extract structured entities
            try:
                entities = await self._extract_entities_with_llm(
                    paper_text,
                    llm_client
                )

                all_entities.extend(entities)
                total_entities_found += len(entities)

                logger.info(f"Extracted {len(entities)} entities from document {doc.id}")

            except Exception as e:
                logger.error(f"Failed to extract entities from document {doc.id}: {e}", exc_info=True)
                if context:
                    context.add_error(self.name, f"Failed to extract entities from {doc.id}: {str(e)}")

        logger.info(f"Entity extraction complete: {total_entities_found} entities from {len(documents)} documents")

        # Store all entities in context for graph ingestion
        if context:
            context.set_stage_output(self.name, {
                "entities": [e.model_dump() for e in all_entities],
                "total_entities": total_entities_found,
                "documents_processed": len(documents)
            })

        return documents

    def _build_paper_text(self, paper: Paper) -> str:
        """Build text representation of paper for entity extraction."""
        parts = []

        if paper.title:
            parts.append(f"Title: {paper.title}")

        if paper.authors:
            parts.append(f"Authors: {', '.join(paper.authors)}")

        if paper.content:
            # Limit content length to avoid token limits
            content = paper.content[:15000]  # Rough char limit
            parts.append(f"Content: {content}")

        return "\n\n".join(parts)

    async def _extract_entities_with_llm(
        self,
        paper_text: str,
        llm_client
    ) -> List[Entity]:
        """
        Extract entities from paper text using LLM structured output.

        Args:
            paper_text: The paper text to analyze
            llm_client: LLM client for making API calls

        Returns:
            List of extracted entities
        """
        # Build prompt with paper text
        prompt_text = self.prompt.format(paper_text=paper_text)

        # Create message
        messages = [Message(role="user", content=prompt_text)]

        # Configure structured output
        output_config = StructuredOutputConfig(
            schema_model=EntitiesOutput,
            strict=False,
            max_retries=2
        )

        # Configure completion
        completion_config = CompletionConfig(
            model=self.model or "gpt-4o-mini",
            temperature=self.temperature,
        )

        logger.debug(f"Calling LLM for entity extraction with model {completion_config.model}")

        # Call LLM with structured output
        try:
            result: EntitiesOutput = await llm_client.complete_structured(
                messages=messages,
                output_config=output_config,
                completion_config=completion_config
            )
            logger.debug(f"Extracted {len(result.entities)} entities")
            return result.entities
        except Exception as e:
            logger.error(f"Failed to extract entities with LLM: {e}")
            return []
