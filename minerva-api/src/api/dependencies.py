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
) -> "TextChunker":
    """Get text chunker instance."""
    from src.storage.text_chunker import TextChunker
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
