from typing import Optional
from src.pipeline.builder import PipelineBuilder
from src.pipeline.pipeline import Pipeline
from src.pipeline.stage_types import ForkStage
from src.pipeline.stages import (
    ReferenceExtractionStage,
    CodeExtractionStage,
    DatasetExtractionStage,
    ConceptExtractionStage,
    EntityExtractionStage,
    GraphIngestStage,
    ChunkStage,
    EmbedStage,
    IngestStage,
    SummaryStage,
)
from src.types.llm.client import LLMClient
from src.types.data_repository import DataRepository


def create_default_pipeline(
    llm_client: LLMClient,
    data_repository: Optional[DataRepository] = None
) -> Pipeline:
    """
    Create the default document processing pipeline.

    Args:
        llm_client: LLM client for embeddings
        data_repository: Optional repository for storing documents

    Returns:
        Configured pipeline ready for use
    """
    builder = PipelineBuilder()
    builder.add(
        ForkStage([
            # Path 1: Chunk documents for detailed search
            [
                ChunkStage(),
                EmbedStage(llm_client),
                IngestStage(data_repository) if data_repository else IngestStage(),
            ],

            # Path 2: Create summary for paper-level search
            [
                SummaryStage(),
                EmbedStage(llm_client),
                IngestStage(data_repository) if data_repository else IngestStage(),
            ],

            # Path 3: Extract entities and build knowledge graph
            [
                EntityExtractionStage(),
                ConceptExtractionStage(),
                ReferenceExtractionStage(),
                DatasetExtractionStage(),
                CodeExtractionStage(),
                GraphIngestStage(),
            ],

        ])
    )
    return builder.build()
