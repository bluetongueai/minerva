"""API routes for the FastAPI application."""

import asyncio
import uuid
from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, BackgroundTasks
from datetime import datetime
from pathlib import Path
from fastapi.responses import StreamingResponse, FileResponse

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
    """Upload and process a PDF file with permanent storage."""
    if not file.filename.endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a PDF"
        )

    # Save uploaded file temporarily
    import tempfile
    import os
    from src.storage.pdf_storage import PDFStorage

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
        content = await file.read()
        tmp_file.write(content)
        tmp_path = tmp_file.name

    try:
        # Initialize unified PDF storage
        pdf_storage = PDFStorage(config.arxiv.pdf_dir if hasattr(config, 'arxiv') else "./data/pdfs")

        # Store PDF permanently with deduplication
        stored_path, file_hash, is_duplicate = pdf_storage.store_uploaded_pdf(Path(tmp_path), file.filename)

        # Extract text from stored PDF (not temp file)
        document = pdf_extractor.extract_from_file(stored_path)

        # Add storage metadata
        document.metadata.update({
            "original_filename": file.filename,
            "pdf_path": str(stored_path),
            "file_hash": file_hash,
            "is_duplicate": is_duplicate,
            "stored_at": datetime.utcnow().isoformat()
        })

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

        # Add PDF URL to response
        result.metadata["pdf_url"] = f"/api/documents/{result.id}/pdf"

        return result
    finally:
        # Clean up temp file
        os.unlink(tmp_path)


# Create ArXiv router
arxiv_router = APIRouter(prefix="/arxiv", tags=["arxiv"])


@arxiv_router.post("/fetch", response_model=DocumentResponse, dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
async def fetch_arxiv_paper(
    arxiv_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pipeline: Annotated[Pipeline, Depends(get_default_pipeline)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    download_pdf: bool = True,
    process_paper: bool = True
):
    """Fetch a single ArXiv paper by ID and optionally process it through the pipeline."""
    from src.fetchers.arxiv_fetcher import ArxivFetcher
    from src.config import ArxivConfig as FetcherArxivConfig

    # Create fetcher with config
    fetcher_config = FetcherArxivConfig(
        cache_dir=config.arxiv.cache_dir,
        pdf_dir=config.arxiv.pdf_dir,
        rate_limit_delay=config.arxiv.rate_limit_delay,
        max_results=config.arxiv.max_results,
        page_size=config.arxiv.page_size,
        num_retries=config.arxiv.num_retries
    )
    fetcher = ArxivFetcher(fetcher_config)

    try:
        # Fetch the paper
        doc = await fetcher.fetch_by_id_async(arxiv_id, download_pdf=download_pdf)

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"ArXiv paper {arxiv_id} not found"
            )

        # Process through pipeline if requested
        if process_paper and pipeline:
            doc = await pipeline.process(doc)

        # Store in vector database
        if store:
            await store.add_document(doc)

        # Add PDF URL if PDF was downloaded
        if doc.metadata.get("pdf_path"):
            doc.metadata["pdf_url"] = f"/api/documents/{doc.id}/pdf"

        return DocumentResponse(
            id=doc.id,
            content=doc.content[:500] + "..." if len(doc.content) > 500 else doc.content,
            metadata=doc.metadata,
            created_at=datetime.utcnow().isoformat(),
            updated_at=datetime.utcnow().isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch ArXiv paper {arxiv_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@arxiv_router.post("/search", response_model=DocumentListResponse, dependencies=[Depends(check_rate_limit)])
async def search_arxiv_papers(
    query: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pipeline: Annotated[Pipeline, Depends(get_default_pipeline)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    max_results: int = Query(default=10, le=100),
    download_pdfs: bool = False,
    process_papers: bool = False
):
    """Search ArXiv for papers and optionally download/process them."""
    from src.fetchers.arxiv_fetcher import ArxivFetcher
    from src.config import ArxivConfig as FetcherArxivConfig

    # Create fetcher with config
    fetcher_config = FetcherArxivConfig(
        cache_dir=config.arxiv.cache_dir,
        pdf_dir=config.arxiv.pdf_dir,
        rate_limit_delay=config.arxiv.rate_limit_delay,
        max_results=config.arxiv.max_results,
        page_size=config.arxiv.page_size,
        num_retries=config.arxiv.num_retries
    )
    fetcher = ArxivFetcher(fetcher_config)

    try:
        # Search papers
        docs = await fetcher.search_async(
            query=query,
            max_results=max_results,
            download_pdfs=download_pdfs
        )

        if not docs:
            return DocumentListResponse(
                documents=[],
                total=0,
                page=1,
                page_size=max_results
            )

        # Process through pipeline if requested
        if process_papers and pipeline:
            processed_docs = []
            for doc in docs:
                try:
                    processed_doc = await pipeline.process(doc)
                    processed_docs.append(processed_doc)
                except Exception as e:
                    logger.warning(f"Failed to process paper {doc.arxiv_id}: {e}")
                    processed_docs.append(doc)
            docs = processed_docs

        # Store in vector database if requested
        if process_papers and store:
            for doc in docs:
                try:
                    await store.add_document(doc)
                except Exception as e:
                    logger.warning(f"Failed to store paper {doc.arxiv_id}: {e}")

        # Convert to response format
        doc_responses = [
            DocumentResponse(
                id=doc.id,
                content=doc.content[:500] + "..." if len(doc.content) > 500 else doc.content,
                metadata=doc.metadata,
                created_at=datetime.utcnow().isoformat(),
                updated_at=datetime.utcnow().isoformat()
            )
            for doc in docs
        ]

        return DocumentListResponse(
            documents=doc_responses,
            total=len(docs),
            page=1,
            page_size=max_results
        )

    except Exception as e:
        logger.error(f"ArXiv search failed for query '{query}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@arxiv_router.post("/batch", response_model=BatchDocumentResponse, dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
async def fetch_arxiv_batch(
    arxiv_ids: List[str],
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    pipeline: Annotated[Pipeline, Depends(get_default_pipeline)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    download_pdfs: bool = True,
    process_papers: bool = True
):
    """Fetch multiple ArXiv papers by their IDs."""
    from src.fetchers.arxiv_fetcher import ArxivFetcher
    from src.config import ArxivConfig as FetcherArxivConfig

    # Create fetcher with config
    fetcher_config = FetcherArxivConfig(
        cache_dir=config.arxiv.cache_dir,
        pdf_dir=config.arxiv.pdf_dir,
        rate_limit_delay=config.arxiv.rate_limit_delay,
        max_results=config.arxiv.max_results,
        page_size=config.arxiv.page_size,
        num_retries=config.arxiv.num_retries
    )
    fetcher = ArxivFetcher(fetcher_config)

    success_ids = []
    failed_ids = []
    errors = {}

    try:
        # Fetch all papers
        docs = await fetcher.fetch_batch_async(arxiv_ids, download_pdfs=download_pdfs)

        # Track which ones succeeded
        fetched_ids = {doc.arxiv_id for doc in docs}
        failed_ids = [aid for aid in arxiv_ids if aid not in fetched_ids]

        # Process through pipeline if requested
        if process_papers and pipeline:
            processed_docs = []
            for doc in docs:
                try:
                    processed_doc = await pipeline.process(doc)
                    processed_docs.append(processed_doc)
                    success_ids.append(doc.arxiv_id)
                except Exception as e:
                    logger.warning(f"Failed to process paper {doc.arxiv_id}: {e}")
                    errors[doc.arxiv_id] = str(e)
                    failed_ids.append(doc.arxiv_id)
        else:
            success_ids = [doc.arxiv_id for doc in docs]
            processed_docs = docs

        # Store in vector database
        if store and processed_docs:
            for doc in processed_docs:
                try:
                    await store.add_document(doc)
                except Exception as e:
                    logger.warning(f"Failed to store paper {doc.arxiv_id}: {e}")

        return BatchDocumentResponse(
            success_count=len(success_ids),
            failed_count=len(failed_ids),
            success_ids=success_ids,
            failed_ids=failed_ids,
            errors=errors if errors else None
        )

    except Exception as e:
        logger.error(f"Batch ArXiv fetch failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# PDF retrieval endpoint
@document_router.get("/{document_id}/pdf")
async def get_document_pdf(
    document_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)]
):
    """Retrieve the PDF file for a document."""
    document = store.get(document_id)

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )

    pdf_path = document.metadata.get("pdf_path")
    if not pdf_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No PDF associated with document {document_id}"
        )

    pdf_file = Path(pdf_path)
    if not pdf_file.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"PDF file not found for document {document_id}"
        )

    # Return PDF file with appropriate headers
    filename = document.metadata.get("original_filename", f"{document_id}.pdf")
    return FileResponse(
        path=str(pdf_file),
        media_type="application/pdf",
        filename=filename,
        headers={
            "Content-Disposition": f'inline; filename="{filename}"'
        }
    )


# Export all routers
routers = [health_router, document_router, search_router, chat_router, arxiv_router]