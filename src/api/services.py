"""Service layer for API business logic."""

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import uuid

from src.storage.chromadb_store import ChromaDBStore
from src.storage.arangodb_store import ArangoDBGraphStore
from src.storage.pdf_extractor import PDFExtractor
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.search.hybrid_search import HybridSearchService, QueryType
from src.pipeline.pipeline import Pipeline
from src.pipeline.builder import PipelineBuilder
from src.types.document import Document
from src.types.documents.paper import Paper
from src.types.pipeline.context import PipelineContext
from src.types.llm.client import LLMClient
from src.config import AppConfig
from src.api.models import (
    DocumentCreateRequest,
    DocumentUpdateRequest,
    DocumentResponse,
    PipelineConfig,
    SearchRequest,
    MetadataSearchRequest,
    SearchResult
)
from src.logger import get_logger

logger = get_logger(__name__)


class DocumentService:
    """Service for document CRUD operations."""

    def __init__(
        self,
        store: ChromaDBStore,
        pdf_extractor: PDFExtractor,
        chunker: TextChunker,
        embedder: DocumentEmbedder,
        config: AppConfig,
        llm_client: Optional['LLMClient'] = None
    ):
        self.store = store
        self.pdf_extractor = pdf_extractor
        self.chunker = chunker
        self.embedder = embedder
        self.config = config
        self.llm_client = llm_client

    async def create_document(
        self,
        request: DocumentCreateRequest,
        pipeline: Optional[Pipeline] = None
    ) -> DocumentResponse:
        """Create a new document with optional pipeline processing."""
        logger.info(f"Creating document with title: {request.title}")

        # Create base document - all documents are stored the same way
        # Paper-specific fields go into metadata
        metadata = {
            **request.metadata,
            "title": request.title,
            "source": request.source.value,
            "created_at": datetime.utcnow().isoformat()
        }

        # Add arxiv-specific metadata if provided
        if request.arxiv_id:
            metadata["arxiv_id"] = request.arxiv_id
        if request.authors:
            metadata["authors"] = request.authors
        if request.categories:
            metadata["categories"] = request.categories

        document = Document(
            id=str(uuid.uuid4()),
            content=request.content,
            metadata=metadata
        )

        # Process through pipeline if configured
        if pipeline and request.pipeline_config:
            logger.debug(f"Processing document through pipeline")
            context = PipelineContext()
            # Inject LLM client into context for AnalyzeStage
            if self.llm_client:
                context.metadata['llm_client'] = self.llm_client
            processed_docs = await pipeline.execute([document], context)

            if processed_docs:
                document = processed_docs[0]
                logger.info(f"Document processed through pipeline: {document.id}")
        else:
            # Direct storage without pipeline
            if request.pipeline_config and request.pipeline_config.chunk_documents:
                chunks = self.chunker.chunk_document(document)
                logger.debug(f"Document chunked into {len(chunks)} pieces")
            else:
                chunks = [document]

            if request.pipeline_config and request.pipeline_config.generate_embeddings:
                chunks = await self.embedder.embed_documents(chunks)
                logger.debug(f"Generated embeddings for {len(chunks)} chunks")

            doc_ids = self.store.insert(chunks)
            document.id = doc_ids[0] if doc_ids else document.id
            document.metadata["chunk_count"] = len(chunks)

        return DocumentResponse(
            id=document.id,
            content=document.content[:1000],  # Truncate for response
            metadata=document.metadata,
            created_at=datetime.fromisoformat(document.metadata.get("created_at", datetime.utcnow().isoformat())),
            chunk_count=document.metadata.get("chunk_count"),
            has_embedding=document.embedding is not None
        )

    async def get_document(self, document_id: str) -> Optional[DocumentResponse]:
        """Retrieve a document by ID."""
        logger.debug(f"Retrieving document: {document_id}")
        document = self.store.get(document_id)

        if not document:
            return None

        return DocumentResponse(
            id=document.id,
            content=document.content,
            metadata=document.metadata,
            created_at=datetime.fromisoformat(document.metadata.get("created_at", datetime.utcnow().isoformat())),
            has_embedding=document.embedding is not None
        )

    async def update_document(
        self,
        document_id: str,
        request: DocumentUpdateRequest
    ) -> Optional[DocumentResponse]:
        """Update an existing document."""
        logger.info(f"Updating document: {document_id}")

        existing = self.store.get(document_id)
        if not existing:
            return None

        # Update fields
        if request.content is not None:
            existing.content = request.content

        if request.metadata is not None:
            existing.metadata.update(request.metadata)

        existing.metadata["updated_at"] = datetime.utcnow().isoformat()

        # Regenerate embeddings if requested
        if request.regenerate_embeddings:
            [embedded] = await self.embedder.embed_documents([existing])
            existing = embedded

        success = self.store.update(document_id, existing)
        if not success:
            return None

        return await self.get_document(document_id)

    async def delete_document(self, document_id: str) -> bool:
        """Delete a document."""
        logger.info(f"Deleting document: {document_id}")
        return self.store.delete(document_id)

    async def list_documents(
        self,
        limit: int = 10,
        offset: int = 0
    ) -> Tuple[List[DocumentResponse], int]:
        """List documents with pagination."""
        logger.debug(f"Listing documents: limit={limit}, offset={offset}")

        documents = self.store.list_all(limit=limit, offset=offset)
        total = self.store.count()

        responses = [
            DocumentResponse(
                id=doc.id,
                content=doc.content[:500],  # Truncate for listing
                metadata=doc.metadata,
                created_at=datetime.fromisoformat(doc.metadata.get("created_at", datetime.utcnow().isoformat())),
                has_embedding=doc.embedding is not None
            )
            for doc in documents
        ]

        return responses, total


class SearchService:
    """Service for search operations with hybrid retrieval support."""

    def __init__(
        self,
        store: ChromaDBStore,
        embedder: DocumentEmbedder,
        graph_store: Optional[ArangoDBGraphStore] = None,
        config: Optional[AppConfig] = None
    ):
        self.store = store
        self.embedder = embedder
        self.graph_store = graph_store
        self.config = config

        # Get hybrid search configuration
        hybrid_config = config.hybrid_search if config else None

        # Initialize hybrid search service
        self.hybrid_service = HybridSearchService(
            vector_store=store,
            graph_store=graph_store if (hybrid_config and hybrid_config.enabled) else None,
            default_n_results=hybrid_config.default_n_results if hybrid_config else 10,
            fusion_method=hybrid_config.fusion_method if hybrid_config else "rrf"
        )

    async def search(self, request: SearchRequest) -> List[SearchResult]:
        """
        Perform intelligent hybrid search combining vector and graph retrieval.

        Automatically classifies queries and routes to optimal retrieval strategy.
        """
        logger.info(f"Performing hybrid search for query: {request.query[:100]}")

        # Perform hybrid search
        hybrid_results = await self.hybrid_service.search(
            query=request.query,
            n_results=request.n_results,
            metadata_filter=request.metadata_filter,
            query_type=None,  # Auto-classify
        )

        # Convert to API SearchResult format
        search_results = []
        for result in hybrid_results:
            search_results.append(SearchResult(
                document_id=result.document.id,
                content=result.document.content if request.include_content else None,
                metadata={
                    **result.document.metadata,
                    "search_source": result.source,
                    "hybrid_score": result.score,
                    "vector_rank": result.vector_rank,
                    "graph_rank": result.graph_rank,
                },
                score=result.score,
                distance=0.0  # Not applicable in hybrid search
            ))

        logger.info(
            f"Hybrid search returned {len(search_results)} results "
            f"(vector+graph fusion)"
        )
        return search_results

    async def metadata_search(self, request: MetadataSearchRequest) -> List[SearchResult]:
        """Perform metadata-based search."""
        logger.info(f"Performing metadata search with filters: {request.filters}")

        documents = self.store.search_by_metadata(
            metadata_filter=request.filters,
            n_results=request.n_results
        )

        search_results = []
        for doc in documents:
            search_results.append(SearchResult(
                document_id=doc.id,
                content=doc.content if request.include_content else None,
                metadata=doc.metadata,
                score=1.0,  # Metadata search doesn't have scores
                distance=0.0
            ))

        logger.info(f"Metadata search returned {len(search_results)} results")
        return search_results