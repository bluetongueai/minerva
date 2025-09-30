"""Dependency injection for FastAPI application."""

from typing import Optional, Annotated
from functools import lru_cache
from fastapi import Depends, HTTPException, Header, status
from pathlib import Path

from src.storage.chromadb_store import ChromaDBStore
from src.storage.arangodb_store import ArangoDBGraphStore
from src.storage.pdf_extractor import PDFExtractor
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.clients.factory import LLMClientFactory
from src.pipeline.builder import PipelineBuilder
from src.pipeline.pipeline import Pipeline
from src.config import get_config, AppConfig
from src.types.llm.client import LLMClient
from src.logger import get_logger

logger = get_logger(__name__)

# Singleton instances
_chromadb_store_instance = None
_llm_client_instance = None
_arangodb_store_instance = None


@lru_cache()
def get_app_config() -> AppConfig:
    """Get application configuration (cached)."""
    config = get_config()
    logger.info("Loaded application configuration")
    return config


def get_chromadb_store(
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> ChromaDBStore:
    """Get ChromaDB store instance (singleton)."""
    global _chromadb_store_instance

    if _chromadb_store_instance is None:
        logger.info(f"Initializing ChromaDB store with collection: {config.vector_store.collection_name}")

        _chromadb_store_instance = ChromaDBStore(
            collection_name=config.vector_store.collection_name,
            persist_directory=config.vector_store.persist_directory,
            distance_metric="cosine"
        )

        logger.info(f"ChromaDB store initialized with {_chromadb_store_instance.count()} documents")

    return _chromadb_store_instance


def get_arangodb_store(
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> Optional[ArangoDBGraphStore]:
    """Get ArangoDB graph store instance (singleton)."""
    global _arangodb_store_instance

    # Only initialize if graph store is enabled in config
    if not config.graph_store.enabled:
        logger.info("ArangoDB graph store is disabled in configuration")
        return None

    if _arangodb_store_instance is None:
        try:
            logger.info(
                f"Initializing ArangoDB graph store: "
                f"{config.graph_store.host}:{config.graph_store.port}/{config.graph_store.database}"
            )

            _arangodb_store_instance = ArangoDBGraphStore(config.graph_store)

            logger.info(
                f"ArangoDB graph store initialized with graph: {config.graph_store.graph_name}"
            )
        except Exception as e:
            logger.error(f"Failed to initialize ArangoDB graph store: {e}")
            logger.warning("Continuing without graph functionality")
            return None

    return _arangodb_store_instance


def get_llm_client(
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> LLMClient:
    """Get LLM client instance (singleton)."""
    global _llm_client_instance

    if _llm_client_instance is None:
        logger.info(f"Initializing LLM client with provider: {config.llm.client.provider}")

        _llm_client_instance = LLMClientFactory.create_client(config=config.llm.client)

        logger.info(f"LLM client initialized: {_llm_client_instance.get_provider()}")

    return _llm_client_instance


def get_pdf_extractor() -> PDFExtractor:
    """Get PDF extractor instance."""
    return PDFExtractor()


def get_text_chunker(
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> TextChunker:
    """Get text chunker with configuration."""
    return TextChunker(config.text_chunking)


def get_document_embedder(
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> DocumentEmbedder:
    """Get document embedder instance."""
    return DocumentEmbedder(
        client=llm_client,
        config=config.llm.embedding
    )


def get_pipeline_builder() -> PipelineBuilder:
    """Get pipeline builder instance."""
    return PipelineBuilder()


def create_default_pipeline(
    store: ChromaDBStore,
    chunker: TextChunker,
    embedder: DocumentEmbedder,
    llm_client: LLMClient,
    config: AppConfig,
    graph_store: Optional[ArangoDBGraphStore] = None
) -> Pipeline:
    """Create a default processing pipeline."""
    from src.pipeline.stages import (
        ReferenceExtractionStage,
        CodeExtractionStage,
        DatasetExtractionStage,
        EntityExtractionStage,
        GraphIngestStage,
        IngestStage
    )
    from src.pipeline.stages.analyze import AnalyzeStage

    builder = PipelineBuilder()

    # Add extraction stages
    builder.add(ReferenceExtractionStage())
    builder.add(CodeExtractionStage())
    builder.add(DatasetExtractionStage())

    # Add entity extraction for knowledge graph
    builder.add(EntityExtractionStage())

    # Add analysis stage for generating structured overviews
    builder.add(AnalyzeStage(
        prompt_path="src/prompts/overview_prompt.txt",
        temperature=0.3,
        max_tokens=4000
    ))

    # Add graph ingestion if graph store is available
    if graph_store is not None:
        builder.add(GraphIngestStage(graph_store=graph_store))

    # Embed and store the parent document with all rich metadata (before chunking)
    from src.pipeline.stages import ChunkStage, EmbedStage
    builder.add(EmbedStage(llm_client=llm_client, config=config.llm.embedding))
    builder.add(IngestStage(data_repository=store))

    # Chunk, embed, and store chunks for semantic search
    builder.add(ChunkStage(config=config.text_chunking))
    builder.add(EmbedStage(llm_client=llm_client, config=config.llm.embedding))
    builder.add(IngestStage(data_repository=store))

    return builder.build()


async def get_default_pipeline(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)]
) -> Pipeline:
    """Get default processing pipeline."""
    return create_default_pipeline(store, chunker, embedder, llm_client, config, graph_store)


class RequestContext:
    """Request context for tracking and debugging."""

    def __init__(self, request_id: str):
        self.request_id = request_id
        self.start_time = None
        self.metadata = {}

    def add_metadata(self, key: str, value: any):
        """Add metadata to request context."""
        self.metadata[key] = value


def get_request_context(
    x_request_id: Optional[str] = Header(None)
) -> RequestContext:
    """Get request context with tracking ID."""
    import uuid
    request_id = x_request_id or str(uuid.uuid4())
    return RequestContext(request_id)
