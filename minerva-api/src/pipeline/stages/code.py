"""Code extraction stage for identifying and extracting code references from academic papers using LLM."""

from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.source_code import SourceCode
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.logger import get_logger

logger = get_logger(__name__)


# Wrapper model for structured output
class CodeReferencesOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    code_references: List[SourceCode] = Field(default_factory=list)


class CodeExtractionStage(PipelineStage):
    """Stage that extracts code implementation references from papers using LLM."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/code_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.0,
    ):
        """
        Initialize the code extraction stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for extraction (defaults to config model)
            temperature: LLM temperature for extraction
        """
        super().__init__("CodeExtractionStage")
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
        Process papers to extract code references using LLM.

        Args:
            documents: List of Paper instances
            context: Optional pipeline context

        Returns:
            Updated documents with extracted code references
        """
        logger.info(f"Extracting code references from {len(documents)} documents")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.error("LLM client not found in context, skipping code extraction")
            return documents

        llm_client = context.metadata["llm_client"]

        all_code_references = []
        total_code_links = 0

        for doc in documents:
            if not isinstance(doc, Paper):
                logger.warning(f"Skipping non-Paper: {type(doc).__name__}")
                continue

            logger.debug(f"Processing document {doc.id}")

            # Build paper text from content
            paper_text = self._build_paper_text(doc)
            if not paper_text or len(paper_text) < 100:
                logger.warning(f"No substantial content found in document {doc.id}")
                continue

            logger.debug(f"Extracting code references from document {doc.id} ({len(paper_text)} chars)")

            # Call LLM to extract structured code references
            try:
                code_references = await self._extract_code_with_llm(
                    paper_text,
                    llm_client
                )

                all_code_references.extend(code_references)
                total_code_links += len(code_references)

                logger.info(f"Extracted {len(code_references)} code references from document {doc.id}")

            except Exception as e:
                logger.error(f"Failed to extract code references from document {doc.id}: {e}", exc_info=True)
                if context:
                    context.add_error(self.name, f"Failed to extract code from {doc.id}: {str(e)}")

        logger.info(f"Code extraction complete: {total_code_links} code references from {len(documents)} documents")

        # Store all code references in context
        if context:
            context.set_stage_output(self.name, {
                "code_references": [c.model_dump() for c in all_code_references],
                "total_code_links": total_code_links,
                "documents_processed": len(documents)
            })

        return documents

    def _build_paper_text(self, paper: Paper) -> str:
        """Build text representation of paper for code extraction."""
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

    async def _extract_code_with_llm(
        self,
        paper_text: str,
        llm_client
    ) -> List[SourceCode]:
        """
        Extract code references from paper text using LLM structured output.

        Args:
            paper_text: The paper text to analyze
            llm_client: LLM client for making API calls

        Returns:
            List of extracted code references
        """
        # Build prompt with paper text
        prompt_text = self.prompt.format(paper_text=paper_text)

        # Create message
        messages = [Message(role="user", content=prompt_text)]

        # Configure structured output
        output_config = StructuredOutputConfig(
            schema_model=CodeReferencesOutput,
            strict=False,
            max_retries=2
        )

        # Configure completion
        completion_config = CompletionConfig(
            model=self.model or "gpt-4o-mini",
            temperature=self.temperature,
        )

        logger.debug(f"Calling LLM for code extraction with model {completion_config.model}")

        # Call LLM with structured output
        try:
            result: CodeReferencesOutput = await llm_client.complete_structured(
                messages=messages,
                output_config=output_config,
                completion_config=completion_config
            )
            logger.debug(f"Extracted {len(result.code_references)} code references")
            return result.code_references
        except Exception as e:
            logger.error(f"Failed to extract code references with LLM: {e}")
            return []
