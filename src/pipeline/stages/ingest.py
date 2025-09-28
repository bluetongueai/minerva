"""Predefined pipeline stages for common document processing tasks."""

from typing import List, Optional, Dict, Any, Callable, Union
from pathlib import Path
import asyncio
import re
from datetime import datetime

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.data_repository import DataRepository
from src.types.llm.client import LLMClient
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.config import get_config, TextChunkingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class IngestStage(PipelineStage):
    """Stage that ingests documents into the storage system."""

    def __init__(
        self,
        data_repository: DataRepository,
        llm_client: Optional[LLMClient] = None,
        generate_embeddings: bool = True,
        chunk_documents: bool = True,
        name: Optional[str] = None
    ):
        """
        Initialize the ingest stage.

        Args:
            data_repository: Data repository for document persistence
            llm_client: Optional LLM client for generating embeddings
            generate_embeddings: Whether to generate embeddings
            chunk_documents: Whether to chunk documents
            name: Optional stage name
        """
        super().__init__(name or "IngestStage")
        self.data_repository = data_repository
        self.llm_client = llm_client
        self.generate_embeddings = generate_embeddings
        self.chunk_documents = chunk_documents

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Ingest documents into the storage system."""
        logger.info(f"Ingesting {len(documents)} documents into storage")

        processed_docs = []

        if self.chunk_documents:
            logger.debug("Chunking documents before ingestion")
            chunker = TextChunker(config=get_config().text_chunking)
            chunked_docs = []
            for doc in documents:
                chunks = chunker.chunk_document(doc, preserve_metadata=True)
                chunked_docs.extend(chunks)
            documents = chunked_docs
            logger.info(f"Chunked into {len(documents)} documents")

        if self.generate_embeddings:
            if not self.llm_client:
                logger.warning("Cannot generate embeddings: no LLM client provided")
            else:
                logger.debug("Generating embeddings for documents")
                embedder = DocumentEmbedder(
                    client=self.llm_client,
                    config=get_config().llm.embedding
            )
                documents = await embedder.embed_documents(documents)

        try:
            doc_ids = self.data_repository.insert(documents)
            logger.info(f"Successfully ingested {len(doc_ids)} documents")

            for i, doc in enumerate(documents):
                doc.id = doc_ids[i]
                processed_docs.append(doc)

            if context:
                context.set_stage_output(self.name, {"document_ids": doc_ids})

        except Exception as e:
            error_msg = f"Failed to ingest documents: {e}"
            logger.error(error_msg)
            if context:
                context.add_error(self.name, str(e))
            raise

        return processed_docs
