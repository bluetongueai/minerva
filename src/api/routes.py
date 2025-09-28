"""API routes for the FastAPI application."""

import asyncio
import uuid
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, BackgroundTasks
from fastapi.responses import StreamingResponse

from src.api.models import (
    DocumentCreateRequest,
    DocumentUpdateRequest,
    DocumentResponse,
    DocumentListResponse,
    BatchDocumentCreateRequest,
    BatchDocumentResponse,
    SearchRequest,
    SearchResponse,
    MetadataSearchRequest,
    HealthResponse,
    ErrorResponse,
    PipelineConfig
)
from src.api.services import (
    DocumentService,
    SearchService
)
from src.chat import (
    ConversationService,
    ConversationRequest,
    ConversationResponse,
    FilteredConversationRequest,
    PaperConversationRequest,
    StreamingConversationChunk
)
from src.api.dependencies import (
    get_chromadb_store,
    get_llm_client,
    get_pdf_extractor,
    get_text_chunker,
    get_document_embedder,
    get_app_config,
    get_default_pipeline,
    verify_api_key,
    check_rate_limit,
    get_request_context,
    RequestContext
)
from src.storage.chromadb_store import ChromaDBStore
from src.storage.pdf_extractor import PDFExtractor
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.pipeline.pipeline import Pipeline
from src.types.llm.client import LLMClient
from src.config import AppConfig
from src.logger import get_logger

logger = get_logger(__name__)

# Create routers
document_router = APIRouter(prefix="/api/documents", tags=["documents"])
search_router = APIRouter(prefix="/api/search", tags=["search"])
chat_router = APIRouter(prefix="/api/chat", tags=["conversation"])
health_router = APIRouter(prefix="/api", tags=["health"])


# Health check endpoint
@health_router.get("/health", response_model=HealthResponse)
async def health_check(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)]
):
    """Check health status of the API and its dependencies."""
    try:
        # Check ChromaDB
        doc_count = store.count()
        chromadb_status = "healthy"
    except Exception as e:
        logger.error(f"ChromaDB health check failed: {e}")
        chromadb_status = "unhealthy"
        doc_count = 0

    try:
        # Check LLM service
        llm_healthy = await llm_client.health_check()
        llm_status = "healthy" if llm_healthy else "unhealthy"
    except Exception as e:
        logger.error(f"LLM health check failed: {e}")
        llm_status = "unhealthy"

    return HealthResponse(
        status="healthy" if chromadb_status == "healthy" and llm_status == "healthy" else "degraded",
        version="1.0.0",
        chromadb_status=chromadb_status,
        llm_status=llm_status,
        document_count=doc_count
    )


# Document CRUD endpoints
@document_router.post("/", response_model=DocumentResponse, dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
async def create_document(
    request: DocumentCreateRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    pipeline: Annotated[Pipeline, Depends(get_default_pipeline)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    context: Annotated[RequestContext, Depends(get_request_context)]
):
    """Create a new document with optional pipeline processing."""
    logger.info(f"Creating document - Request ID: {context.request_id}")

    service = DocumentService(store, pdf_extractor, chunker, embedder, config)

    try:
        # Use pipeline if configured
        if request.pipeline_config:
            document = await service.create_document(request, pipeline)
        else:
            document = await service.create_document(request)

        return document
    except Exception as e:
        logger.error(f"Failed to create document: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@document_router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Get a document by ID."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config)

    document = await service.get_document(document_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )

    return document


@document_router.put("/{document_id}", response_model=DocumentResponse, dependencies=[Depends(verify_api_key)])
async def update_document(
    document_id: str,
    request: DocumentUpdateRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Update a document."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config)

    document = await service.update_document(document_id, request)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )

    return document


@document_router.delete("/{document_id}", dependencies=[Depends(verify_api_key)])
async def delete_document(
    document_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Delete a document."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config)

    success = await service.delete_document(document_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )

    return {"message": f"Document {document_id} deleted successfully"}


@document_router.get("/", response_model=DocumentListResponse)
async def list_documents(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):
    """List documents with pagination."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config)

    documents, total = await service.list_documents(limit, offset)

    return DocumentListResponse(
        documents=documents,
        total=total,
        offset=offset,
        limit=limit
    )


@document_router.post("/batch", response_model=BatchDocumentResponse, dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
async def create_documents_batch(
    request: BatchDocumentCreateRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    pipeline: Annotated[Pipeline, Depends(get_default_pipeline)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Create multiple documents in batch."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config)

    successful = []
    failed = []

    # Process documents
    tasks = []
    for doc_request in request.documents:
        # Override with shared pipeline config if provided
        if request.pipeline_config:
            doc_request.pipeline_config = request.pipeline_config

        if request.parallel_processing:
            tasks.append(service.create_document(doc_request, pipeline))
        else:
            try:
                result = await service.create_document(doc_request, pipeline)
                successful.append(result)
            except Exception as e:
                failed.append({
                    "document": doc_request.dict(),
                    "error": str(e)
                })

    # Wait for parallel tasks
    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                failed.append({
                    "document": request.documents[i].dict(),
                    "error": str(result)
                })
            else:
                successful.append(result)

    return BatchDocumentResponse(
        successful=successful,
        failed=failed,
        total_processed=len(successful),
        total_failed=len(failed)
    )


# Search endpoints
@search_router.post("/", response_model=SearchResponse)
async def search_documents(
    request: SearchRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    context: Annotated[RequestContext, Depends(get_request_context)]
):
    """Perform vector similarity search."""
    logger.info(f"Vector search - Request ID: {context.request_id}")

    service = SearchService(store, embedder)

    try:
        results = await service.vector_search(request)

        return SearchResponse(
            results=results,
            query=request.query,
            total_results=len(results)
        )
    except Exception as e:
        logger.error(f"Search failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@search_router.post("/metadata", response_model=SearchResponse)
async def search_by_metadata(
    request: MetadataSearchRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)]
):
    """Search documents by metadata filters."""
    service = SearchService(store, embedder)

    try:
        results = await service.metadata_search(request)

        return SearchResponse(
            results=results,
            query="metadata_search",
            total_results=len(results)
        )
    except Exception as e:
        logger.error(f"Metadata search failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Conversation endpoints
@chat_router.post("/", response_model=ConversationResponse, dependencies=[Depends(check_rate_limit)])
async def chat_with_index(
    request: ConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    context: Annotated[RequestContext, Depends(get_request_context)]
):
    """Chat with the entire document index."""
    logger.info(f"Chat with index - Request ID: {context.request_id}")

    service = ConversationService(store, llm_client, embedder, config)

    try:
        response, sources, tokens = await service.chat_with_index(request)

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        logger.error(f"Chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@chat_router.post("/filtered", response_model=ConversationResponse, dependencies=[Depends(check_rate_limit)])
async def chat_with_filters(
    request: FilteredConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Chat with filtered subset of documents."""
    service = ConversationService(store, llm_client, embedder, config)

    try:
        response, sources, tokens = await service.chat_with_index(
            request,
            metadata_filter=request.metadata_filter
        )

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        logger.error(f"Filtered chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@chat_router.post("/paper/{arxiv_id}", response_model=ConversationResponse, dependencies=[Depends(check_rate_limit)])
async def chat_with_paper(
    arxiv_id: str,
    request: ConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Chat about a specific paper."""
    service = ConversationService(store, llm_client, embedder, config)

    try:
        response, sources, tokens = await service.chat_with_paper(arxiv_id, request)

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        logger.error(f"Paper chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Upload endpoint for PDF files
@document_router.post("/upload", response_model=DocumentResponse, dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
async def upload_pdf(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    pipeline: Annotated[Pipeline, Depends(get_default_pipeline)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    file: UploadFile = File(...),
    pipeline_config: Optional[PipelineConfig] = None
):
    """Upload and process a PDF file."""
    if not file.filename.endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a PDF"
        )

    # Save uploaded file temporarily
    import tempfile
    import os

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
        content = await file.read()
        tmp_file.write(content)
        tmp_path = tmp_file.name

    try:
        # Extract text from PDF
        document = pdf_extractor.extract_from_file(tmp_path)
        document.metadata["original_filename"] = file.filename

        # Create document request
        doc_request = DocumentCreateRequest(
            content=document.content,
            title=document.metadata.get("title", file.filename),
            source="pdf",
            metadata=document.metadata,
            pipeline_config=pipeline_config
        )

        service = DocumentService(store, pdf_extractor, chunker, embedder, config)
        result = await service.create_document(doc_request, pipeline if pipeline_config else None)

        return result
    finally:
        # Clean up temp file
        os.unlink(tmp_path)


# Export all routers
routers = [health_router, document_router, search_router, chat_router]