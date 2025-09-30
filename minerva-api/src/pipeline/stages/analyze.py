"""Paper analysis pipeline stage for generating structured overviews."""

from typing import List, Optional, Dict, Any
from datetime import datetime
import json
import time

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.documents.paper import Paper
from src.types.documents.overview import (
    PaperOverview,
    KeyConcept,
    ResearchContribution,
    TechnicalDetail,
    RelatedWork
)
from src.types.llm.client import LLMClient
from src.types.llm.message import Message
from src.chat.prompt import Prompt
from src.config import StructuredOutputConfig, CompletionConfig
from src.logger import get_logger
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional

logger = get_logger(__name__)


# Pydantic models for structured output
class KeyConceptModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str
    description: str
    importance: str = Field(pattern="^(primary|secondary|supporting)$")


class ContributionModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str
    description: str
    contribution_type: str = Field(pattern="^(theoretical|empirical|methodological|application)$")
    novelty_score: Optional[float] = None


class TechnicalDetailModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str
    detail_type: str = Field(pattern="^(algorithm|model|framework|technique|metric|interface|architecture|system|tool|library|method)$")
    description: str
    complexity: Optional[str] = None


class RelatedWorkModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    paper_title: str
    relationship: str = Field(pattern="^(extends|improves|challenges|applies|combines)$")
    description: str
    arxiv_id: Optional[str] = None


class PaperAnalysisOutput(BaseModel):
    """Structured output model for paper analysis."""
    model_config = ConfigDict(extra='forbid')

    # Basic Information
    arxiv_id: Optional[str] = None
    title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    published_date: Optional[str] = None
    version: Optional[int] = None

    # Categorization and Topics
    primary_category: Optional[str] = None
    categories: List[str] = Field(default_factory=list)
    research_area: Optional[str] = None
    subdomain: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)

    # Summary and Analysis
    executive_summary: Optional[str] = None
    problem_statement: Optional[str] = None
    approach: Optional[str] = None
    main_results: Optional[str] = None
    limitations: Optional[str] = None

    # Structured Components
    key_concepts: List[KeyConceptModel] = Field(default_factory=list)
    contributions: List[ContributionModel] = Field(default_factory=list)
    technical_details: List[TechnicalDetailModel] = Field(default_factory=list)
    related_works: List[RelatedWorkModel] = Field(default_factory=list)

    # Impact and Metrics
    citation_count: Optional[int] = None
    influence_score: Optional[float] = None
    readability_score: Optional[float] = None
    technical_depth: Optional[str] = None

    # Practical Information
    has_code: bool = False
    has_datasets: bool = False
    has_experiments: bool = False
    reproducibility_score: Optional[float] = None
    implementation_languages: List[str] = Field(default_factory=list)
    frameworks_used: List[str] = Field(default_factory=list)

    # Applications and Use Cases
    applications: List[str] = Field(default_factory=list)
    industry_relevance: List[str] = Field(default_factory=list)


class AnalyzeStage(PipelineStage):
    """Stage that analyzes papers and generates structured overviews using LLM."""

    def __init__(
        self,
        prompt_path: str = "src/prompts/overview_prompt.txt",
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 4000,
        name: Optional[str] = None
    ):
        """
        Initialize the analyze stage.

        Args:
            prompt_path: Path to the analysis prompt template
            model: Optional model override for analysis
            temperature: Temperature for LLM generation (lower = more focused)
            max_tokens: Maximum tokens for response
            name: Optional stage name
        """
        super().__init__(name or "AnalyzeStage")
        self.prompt_path = prompt_path
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._prompt: Optional[Prompt] = None

    def _load_prompt(self) -> Prompt:
        """Load the analysis prompt template."""
        if not self._prompt:
            self._prompt = Prompt.load(self.prompt_path)
        return self._prompt

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Analyze papers and generate structured overviews."""
        stage_start = time.time()

        if not context:
            logger.warning("No pipeline context provided - cannot access LLM client")
            return documents

        # Get LLM client from context
        llm_client = context.metadata.get("llm_client")
        if not llm_client or not isinstance(llm_client, LLMClient):
            logger.error("No LLM client found in pipeline context")
            context.add_error(self.name, "LLM client not available in context")
            return documents

        logger.info(f"Analyzing {len(documents)} documents")
        processed_docs = []

        # Load prompt template
        prompt_start = time.time()
        prompt = self._load_prompt()
        prompt_time = time.time() - prompt_start
        logger.debug(f"Loaded prompt template in {prompt_time:.3f}s")

        # Track analysis statistics
        analyzed_count = 0
        skipped_count = 0
        failed_count = 0

        for doc in documents:
            # Only process Paper instances
            if not isinstance(doc, Paper):
                logger.debug(f"Skipping non-Paper: {doc.id}")
                processed_docs.append(doc)
                skipped_count += 1
                continue

            arxiv_doc: Paper = doc

            # Skip if document is already an overview
            if arxiv_doc.metadata.get("document_type") == "overview":
                logger.debug(f"Document {arxiv_doc.arxiv_id} is already an overview")
                processed_docs.append(arxiv_doc)
                skipped_count += 1
                continue

            try:
                doc_start = time.time()
                logger.debug(f"Analyzing paper: {arxiv_doc.arxiv_id or arxiv_doc.title}")

                # Prepare the paper content for analysis
                prep_start = time.time()
                paper_content = self._prepare_paper_content(arxiv_doc)
                prep_time = time.time() - prep_start
                logger.debug(f"Prepared paper content in {prep_time:.3f}s ({len(paper_content)} chars)")

                # Create messages for LLM
                messages = [
                    Message(
                        role="system",
                        content="You are an expert at analyzing academic papers and extracting structured information. Provide accurate, detailed analysis based on the paper content."
                    ),
                    Message(
                        role="user",
                        content=prompt.format() + "\n\nPaper content:\n" + paper_content
                    )
                ]

                # Configure structured output
                output_config = StructuredOutputConfig(
                    schema_model=PaperAnalysisOutput,
                    strict=False,
                    max_retries=2
                )

                # Configure completion
                completion_config = CompletionConfig(
                    model=self.model or "gpt-4o-mini",
                    temperature=self.temperature,
                    max_tokens=self.max_tokens
                )

                # Get structured analysis from LLM
                llm_start = time.time()
                analysis: PaperAnalysisOutput = await llm_client.complete_structured(
                    messages=messages,
                    output_config=output_config,
                    completion_config=completion_config
                )
                llm_time = time.time() - llm_start
                logger.debug(f"LLM analysis completed in {llm_time:.3f}s")

                # Create overview document from analysis
                overview_start = time.time()
                overview = self._create_overview_from_analysis(arxiv_doc, analysis)
                overview_time = time.time() - overview_start
                logger.debug(f"Created overview in {overview_time:.3f}s")

                # Return the overview document instead of the original
                processed_docs.append(overview)

                doc_time = time.time() - doc_start
                analyzed_count += 1
                logger.info(
                    f"Successfully analyzed {arxiv_doc.arxiv_id or arxiv_doc.title} in {doc_time:.3f}s "
                    f"(prep={prep_time:.3f}s, llm={llm_time:.3f}s, overview={overview_time:.3f}s)"
                )

            except Exception as e:
                error_msg = f"Failed to analyze document {arxiv_doc.arxiv_id}: {str(e)}"
                logger.error(error_msg, exc_info=True)
                if context:
                    context.add_error(self.name, error_msg)
                processed_docs.append(arxiv_doc)
                failed_count += 1

        # Store analysis statistics in context
        stage_time = time.time() - stage_start
        if context:
            context.set_stage_output(self.name, {
                "analyzed": analyzed_count,
                "skipped": skipped_count,
                "failed": failed_count,
                "total": len(documents),
                "total_time": stage_time
            })

        logger.info(
            f"Analysis complete in {stage_time:.3f}s: {analyzed_count} analyzed, "
            f"{skipped_count} skipped, {failed_count} failed "
            f"(avg {stage_time/max(analyzed_count, 1):.3f}s per document)"
        )

        return processed_docs

    def _prepare_paper_content(self, doc: Paper) -> str:
        """Prepare paper content for analysis."""
        sections = []

        # Add basic metadata
        if doc.arxiv_id:
            sections.append(f"ArXiv ID: {doc.arxiv_id}")
        if doc.title:
            sections.append(f"Title: {doc.title}")
        if doc.authors:
            sections.append(f"Authors: {', '.join(doc.authors)}")
        if doc.published_date:
            sections.append(f"Published: {doc.published_date}")
        if doc.categories:
            sections.append(f"Categories: {', '.join(doc.categories)}")

        # Add abstract
        if doc.abstract:
            sections.append(f"\nAbstract:\n{doc.abstract}")

        # Add main content
        if doc.content:
            sections.append(f"\nFull Paper Content:\n{doc.content}")

        # Add existing extracted information
        if doc.code_links:
            code_info = [f"- {link.url} ({link.link_type})" for link in doc.code_links]
            sections.append(f"\nCode Links Found:\n" + "\n".join(code_info))

        if doc.dataset_links:
            dataset_info = [f"- {link.name or link.url}" for link in doc.dataset_links]
            sections.append(f"\nDatasets Found:\n" + "\n".join(dataset_info))

        if doc.references:
            ref_info = [f"- {ref.title}" for ref in doc.references[:10]]  # Limit to 10
            sections.append(f"\nKey References:\n" + "\n".join(ref_info))

        return "\n".join(sections)

    def _create_overview_from_analysis(
        self,
        arxiv_doc: Paper,
        analysis: PaperAnalysisOutput
    ) -> PaperOverview:
        """Create a PaperOverview from the analysis output."""
        # Use the same ID so it replaces the original document
        overview = PaperOverview(
            id=arxiv_doc.id,
            content="",  # Will be generated
            metadata=arxiv_doc.metadata.copy()
        )

        # Copy basic information
        overview.arxiv_id = analysis.arxiv_id or arxiv_doc.arxiv_id
        overview.title = analysis.title or arxiv_doc.title
        overview.authors = analysis.authors or arxiv_doc.authors
        overview.published_date = analysis.published_date or arxiv_doc.published_date
        overview.version = analysis.version

        # Copy categorization
        overview.primary_category = analysis.primary_category
        overview.categories = analysis.categories or arxiv_doc.categories
        overview.research_area = analysis.research_area
        overview.subdomain = analysis.subdomain
        overview.topics = analysis.topics
        overview.tags = analysis.tags

        # Copy analysis - use executive_summary from analysis, fallback to original abstract
        overview.executive_summary = analysis.executive_summary or arxiv_doc.abstract
        overview.problem_statement = analysis.problem_statement
        overview.approach = analysis.approach
        overview.main_results = analysis.main_results
        overview.limitations = analysis.limitations

        # Convert structured components
        for kc in analysis.key_concepts:
            overview.add_key_concept(kc.name, kc.description, kc.importance)

        for contrib in analysis.contributions:
            overview.add_contribution(
                contrib.title,
                contrib.description,
                contrib.contribution_type,
                contrib.novelty_score
            )

        for tech in analysis.technical_details:
            overview.add_technical_detail(
                tech.name,
                tech.detail_type,
                tech.description,
                tech.complexity
            )

        for work in analysis.related_works:
            overview.add_related_work(
                work.paper_title,
                work.relationship,
                work.description,
                work.arxiv_id
            )

        # Copy metrics
        overview.citation_count = analysis.citation_count
        overview.influence_score = analysis.influence_score
        overview.readability_score = analysis.readability_score
        overview.technical_depth = analysis.technical_depth

        # Copy practical info
        overview.has_code = analysis.has_code
        overview.has_datasets = analysis.has_datasets
        overview.has_experiments = analysis.has_experiments
        overview.reproducibility_score = analysis.reproducibility_score
        overview.implementation_languages = analysis.implementation_languages
        overview.frameworks_used = analysis.frameworks_used

        # Copy applications
        overview.applications = analysis.applications
        overview.industry_relevance = analysis.industry_relevance

        # Set processing metadata
        overview.extraction_date = datetime.now().isoformat()
        overview.extraction_method = "llm_structured_analysis"
        overview.confidence_score = 0.8  # Default confidence

        # Generate summary content
        overview.update_content_from_structure()

        return overview

