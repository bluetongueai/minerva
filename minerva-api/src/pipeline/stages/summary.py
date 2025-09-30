"""Summary generation stage for creating searchable paper summaries."""

from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.summary import Summary
from src.types.llm.message import Message
from src.config import StructuredOutputConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.logger import get_logger

logger = get_logger(__name__)


# Wrapper for structured output
class SummaryFields(BaseModel):
    """Fields for paper summary."""
    model_config = ConfigDict(extra='forbid')

    abstract: str = Field(description="Paper abstract or brief overview")
    problem_statement: str = Field(description="The problem the paper addresses")
    approach: str = Field(description="The approach or methodology used")
    main_results: str = Field(description="Key results and findings")
    limitations: str = Field(description="Limitations and future work")


class SummaryStage(PipelineStage):
    """
    Stage that creates Summary documents from Paper documents.

    Summary documents contain essential metadata and LLM-generated summaries
    for paper-level search and reconstruction. They are stored in ChromaDB
    alongside chunks.
    """

    def __init__(
        self,
        prompt_path: str = "src/prompts/summary_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.3
    ):
        """
        Initialize the summary generation stage.

        Args:
            prompt_path: Path to the prompt template file
            model: Model to use for summary generation (defaults to config model)
            temperature: LLM temperature for generation
        """
        super().__init__("SummaryStage")
        self.prompt_path = prompt_path
        self.model = model
        self.temperature = temperature

        # Load prompt template
        self.prompt = Prompt.load(self.prompt_path)

    async def process(
        self,
        documents: List[Paper],
        context: Optional[PipelineContext] = None
    ) -> List[Summary]:
        """
        Process Paper documents to create Summary documents.

        Args:
            documents: List of Papers to process
            context: Optional pipeline context

        Returns:
            List of Summary documents
        """
        logger.info(f"Generating summaries for {len(documents)} papers")

        # Get LLM client from context
        if not context or "llm_client" not in context.metadata:
            logger.warning("LLM client not found in context, creating summaries without LLM analysis")
            return self._create_summaries_without_llm(documents)

        llm_client = context.metadata["llm_client"]
        summaries = []

        for doc in documents:
            if not isinstance(doc, Paper):
                logger.warning(f"Document {doc.id} is not a Paper, skipping")
                continue

            # Check if this document is already a summary - if so, update it instead of creating new
            is_existing_summary = "_summary" in doc.id or doc.metadata.get("type") == "summary"

            if is_existing_summary:
                logger.debug(f"Document {doc.id} is already a summary, updating in place")
                # Keep the existing summary ID instead of appending another _summary
                summary_id = doc.id
                parent_id = doc.metadata.get("parent_id", doc.id.replace("_summary", ""))
            else:
                logger.debug(f"Generating summary for paper {doc.id}")
                summary_id = f"{doc.id}_summary"
                parent_id = doc.id

            try:
                # Extract summary fields using LLM
                summary_fields = await self._extract_summary_with_llm(doc, llm_client)

                # Create/update Summary document
                summary = Summary(
                    id=summary_id,  # Use existing ID if already a summary
                    content="",  # Will be built below
                    metadata={
                        "parent_id": parent_id,
                        "type": "summary",
                        "source": "llm_generated"
                    },
                    # Paper metadata
                    title=doc.title,
                    authors=doc.authors,
                    categories=doc.categories,
                    arxiv_id=doc.arxiv_id,
                    url=doc.url,
                    published_date=doc.published_date,
                    pdf_path=doc.metadata.get("pdf_path"),
                    # Summary fields
                    abstract=summary_fields.abstract,
                    problem_statement=summary_fields.problem_statement,
                    approach=summary_fields.approach,
                    main_results=summary_fields.main_results,
                    limitations=summary_fields.limitations,
                )

                # Build content for embedding
                summary.content = summary._build_content()

                summaries.append(summary)
                action = "Updated" if is_existing_summary else "Created"
                logger.debug(f"{action} summary for paper {parent_id}: {doc.title}")

            except Exception as e:
                logger.error(f"Failed to generate summary for paper {doc.id}: {e}")
                # Create basic summary without LLM (preserving ID if already a summary)
                summaries.append(self._create_basic_summary(doc, summary_id=summary_id))

        logger.info(f"Generated {len(summaries)} summaries")
        return summaries

    async def _extract_summary_with_llm(
        self,
        paper: Paper,
        llm_client
    ) -> SummaryFields:
        """Extract summary fields using LLM structured output."""

        # Prepare prompt
        prompt_text = self.prompt.format(
            paper_content=paper.content[:8000]  # Limit content length
        )

        # Create message
        message = Message(role="user", content=prompt_text)

        # LLM completion with structured output
        structured_config = StructuredOutputConfig(
            schema_model=SummaryFields,
            strict=False
        )

        # Build completion config - only pass model if explicitly set
        config_kwargs = {
            "temperature": self.temperature,
        }
        if self.model is not None:
            config_kwargs["model"] = self.model

        completion_config = CompletionConfig(**config_kwargs)

        result = await llm_client.complete_structured(
            messages=[message],
            output_config=structured_config,
            completion_config=completion_config
        )

        return result

    def _create_basic_summary(self, paper: Paper, summary_id: Optional[str] = None) -> Summary:
        """Create a basic summary without LLM (fallback)."""
        # Use provided summary_id or generate default
        if summary_id is None:
            summary_id = f"{paper.id}_summary"

        # Extract abstract from content if available
        abstract = ""
        if paper.content:
            # Try to find abstract section
            content_lower = paper.content.lower()
            if "abstract" in content_lower:
                start = content_lower.index("abstract")
                # Get next 500 chars after "abstract"
                abstract = paper.content[start:start+500].strip()

        summary = Summary(
            id=summary_id,
            content="",
            metadata={
                "parent_id": paper.id,
                "type": "summary",
                "source": "basic"
            },
            title=paper.title,
            authors=paper.authors,
            categories=paper.categories,
            arxiv_id=paper.arxiv_id,
            url=paper.url,
            published_date=paper.published_date,
            pdf_path=paper.metadata.get("pdf_path"),
            abstract=abstract,
            problem_statement="",
            approach="",
            main_results="",
            limitations="",
        )

        # Build content for embedding
        summary.content = summary._build_content()
        return summary

    def _create_summaries_without_llm(self, documents: List[Paper]) -> List[Summary]:
        """Create basic summaries for all papers without LLM."""
        return [self._create_basic_summary(doc) for doc in documents if isinstance(doc, Paper)]
