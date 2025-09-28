"""Dependency injection for FastAPI application."""

from typing import Optional, Annotated
from functools import lru_cache
from fastapi import Depends, HTTPException, Header, status
from pathlib import Path

from src.storage.chromadb_store import ChromaDBStore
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


@lru_cache()
def get_app_config() -> AppConfig:
    """Get application configuration (cached)."""
    config = get_config()
    logger.info("Loaded application configuration")
    return config


@lru_cache()
def get_chromadb_store(
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> ChromaDBStore:
    """Get ChromaDB store instance (singleton)."""
    logger.info(f"Initializing ChromaDB store with collection: {config.vector_store.collection_name}")

    store = ChromaDBStore(
        collection_name=config.vector_store.collection_name,
        persist_directory=config.vector_store.persist_directory,
        distance_metric="cosine"
    )

    logger.info(f"ChromaDB store initialized with {store.count()} documents")
    return store


@lru_cache()
def get_llm_client(
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> LLMClient:
    """Get LLM client instance (singleton)."""
    logger.info(f"Initializing LLM client with provider: {config.llm.client.provider}")

    client = LLMClientFactory.create_client(config=config.llm.client)

    logger.info(f"LLM client initialized: {client.get_provider()}")
    return client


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


async def verify_api_key(
    config: Annotated[AppConfig, Depends(get_app_config)],
    x_api_key: Optional[str] = Header(None)
) -> Optional[str]:
    """Verify API key if authentication is enabled."""
    if config.api.api_key:
        if not x_api_key or x_api_key != config.api.api_key:
            logger.warning(f"Invalid API key attempt")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing API key",
                headers={"WWW-Authenticate": "ApiKey"},
            )
    return x_api_key


class RateLimiter:
    """Simple in-memory rate limiter."""

    def __init__(self):
        self._requests = {}
        self._window_size = 60  # 1 minute window

    def check_rate_limit(self, key: str, limit: int) -> bool:
        """Check if request is within rate limit."""
        import time
        current_time = time.time()

        # Clean old entries
        if key in self._requests:
            self._requests[key] = [
                req_time for req_time in self._requests[key]
                if current_time - req_time < self._window_size
            ]

        # Check current rate
        if key not in self._requests:
            self._requests[key] = []

        if len(self._requests[key]) >= limit:
            return False

        self._requests[key].append(current_time)
        return True


@lru_cache()
def get_rate_limiter() -> RateLimiter:
    """Get rate limiter instance (singleton)."""
    return RateLimiter()


async def check_rate_limit(
    config: Annotated[AppConfig, Depends(get_app_config)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    x_api_key: Optional[str] = Header(None),
    x_forwarded_for: Optional[str] = Header(None),
    x_real_ip: Optional[str] = Header(None)
):
    """Check rate limit for requests."""
    if config.api.rate_limit:
        # Determine client identifier
        client_id = x_api_key or x_real_ip or x_forwarded_for or "anonymous"

        if not rate_limiter.check_rate_limit(client_id, config.api.rate_limit):
            logger.warning(f"Rate limit exceeded for client: {client_id}")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Maximum {config.api.rate_limit} requests per minute."
            )


class DatabaseSession:
    """Database session dependency (placeholder for future SQL database support)."""

    def __init__(self):
        self.store = None

    async def __aenter__(self):
        # In future, this would create a database session
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        # In future, this would close/rollback the session
        pass


async def get_db_session():
    """Get database session (for future SQL support)."""
    async with DatabaseSession() as session:
        yield session


def create_default_pipeline(
    store: ChromaDBStore,
    chunker: TextChunker,
    embedder: DocumentEmbedder,
    config: AppConfig
) -> Pipeline:
    """Create a default processing pipeline."""
    from src.pipeline.stages import (
        ReferenceExtractionStage,
        CodeExtractionStage,
        DatasetExtractionStage,
        IngestStage
    )

    builder = PipelineBuilder()

    # Add extraction stages
    builder.add(ReferenceExtractionStage())
    builder.add(CodeExtractionStage())
    builder.add(DatasetExtractionStage())

    # Add ingest stage (handles chunking and embedding internally)
    builder.add(IngestStage(
        data_repository=store,
        llm_client=embedder.client,
        generate_embeddings=True,
        chunk_documents=True
    ))

    return builder.build()


async def get_default_pipeline(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
) -> Pipeline:
    """Get default processing pipeline."""
    return create_default_pipeline(store, chunker, embedder, config)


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