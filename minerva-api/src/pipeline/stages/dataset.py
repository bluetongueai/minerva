"""Dataset extraction stage for identifying datasets in research papers using LLM."""

from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.dataset import Dataset
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.logger import get_logger

logger = get_logger(__name__)


# Wrapper model for structured output - LLM returns {"datasets": [...]}
class DatasetsOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    datasets: List[Dataset] = Field(default_factory=list)


class DatasetExtractionStage(PipelineStage):
    """Stage that extracts dataset references from papers using LLM structured output."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/datasets_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.0,
    ):
        """
        Initialize the dataset extraction stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for extraction (defaults to config model)
            temperature: LLM temperature for extraction
        """
        super().__init__("DatasetExtractionStage")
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
        Process documents to extract datasets using LLM.

        Args:
            documents: List of Papers to process
            context: Optional pipeline context

        Returns:
            List of processed documents (unchanged), datasets stored in context
        """
        logger.info(f"Processing {len(documents)} documents for dataset extraction")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.error("LLM client not found in context, skipping dataset extraction")
            return documents

        llm_client = context.metadata["llm_client"]

        all_datasets = []
        total_datasets_found = 0

        for doc in documents:
            logger.debug(f"Processing document {doc.id}")

            # Build paper text from content, abstract, and title
            paper_text = self._build_paper_text(doc)
            if not paper_text or len(paper_text) < 100:
                logger.warning(f"No substantial content found in document {doc.id}")
                continue

            logger.debug(f"Extracting datasets from document {doc.id} ({len(paper_text)} chars)")

            # Call LLM to extract structured datasets
            try:
                datasets = await self._extract_datasets_with_llm(
                    paper_text,
                    llm_client
                )

                all_datasets.extend(datasets)
                total_datasets_found += len(datasets)

                logger.debug(f"Extracted {len(datasets)} datasets from document {doc.id}")

            except Exception as e:
                logger.error(f"Failed to extract datasets from document {doc.id}: {e}")

        logger.info(f"Extracted {total_datasets_found} total datasets from {len(documents)} documents")

        if context:
            context.set_stage_output(self.name, {
                "datasets": all_datasets,
                "total_datasets": total_datasets_found,
                "documents_processed": len(documents)
            })

        return documents

    async def _extract_datasets_with_llm(
        self,
        paper_text: str,
        llm_client
    ) -> List[Dataset]:
        """Extract datasets using LLM with structured output."""

        # Build prompt
        formatted_prompt = self.prompt.format(paper_text=paper_text)

        # Call LLM
        try:
            # Configure structured output
            output_config = StructuredOutputConfig(
                schema_model=DatasetsOutput,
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
            result: DatasetsOutput = await llm_client.complete_structured(
                messages=messages,
                output_config=output_config,
                completion_config=completion_config
            )

            return result.datasets

        except Exception as e:
            logger.error(f"LLM dataset extraction failed: {e}")
            return []

    def _build_paper_text(self, doc: Paper) -> str:
        """Build paper text from document fields for extraction."""
        parts = []

        if doc.title:
            parts.append(f"TITLE: {doc.title}")

        if doc.content:
            parts.append(f"\n\nFULL TEXT:\n{doc.content}")

        return "\n".join(parts)
