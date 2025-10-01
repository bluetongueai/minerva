from fastapi import APIRouter, HTTPException, status, Query, UploadFile, File
from typing import Annotated, Optional, List
from fastapi import Depends
from fastapi.responses import FileResponse
from datetime import datetime
from pathlib import Path
import asyncio
from src.storage.chromadb_store import ChromaDBStore
from src.storage.arangodb_store import ArangoDBGraphStore
from src.storage.pdf_extractor import PDFExtractor
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.pipeline.pipeline import Pipeline
from src.config import AppConfig
from src.api.dependencies import get_chromadb_store, get_arangodb_store, get_pdf_extractor, get_text_chunker, get_document_embedder, get_app_config, get_request_context, get_llm_client, RequestContext
from src.pipeline.default import create_default_pipeline
from src.api.services import DocumentService
from src.api.models import DocumentResponse, DocumentCreateRequest, DocumentUpdateRequest, DocumentListResponse, BatchDocumentResponse, BatchDocumentCreateRequest, SearchResponse, MetadataSearchRequest, PipelineConfig, SearchRequest
from src.types.llm.client import LLMClient
from src.api.services import SearchService
from src.logger import get_logger

logger = get_logger(__name__)

document_router = APIRouter(prefix="/api/documents", tags=["documents"])

# Document CRUD endpoints
@document_router.post("/", response_model=DocumentResponse)
async def create_document(
    request: DocumentCreateRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    context: Annotated[RequestContext, Depends(get_request_context)]
):
    """Create a new document with optional pipeline processing."""
    logger.info(f"Creating document - Request ID: {context.request_id}")

    service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)

    try:
        # Always use pipeline for document creation
        pipeline = create_default_pipeline(llm_client, store)
        document = await service.create_document(request, pipeline)

        return document
    except Exception as e:
        logger.error("Failed to create document", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@document_router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Get a document by ID."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)

    document = await service.get_document(document_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )

    return document


@document_router.put("/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: str,
    request: DocumentUpdateRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Update a document."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)

    document = await service.update_document(document_id, request)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )

    return document


@document_router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Delete a document."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)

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
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    limit: int = Query(default=10, ge=1, le=1000),
    offset: int = Query(default=0, ge=0)
):
    """
    List parent documents with pagination.

    Chunks are internal to the RAG pipeline and are never exposed via this API.
    All filtering and deduplication is handled by the service layer.

    Returns lightweight document responses with metadata and PDF URLs only.
    """
    service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)

    # Service already filters chunks and deduplicates
    doc_responses, total = await service.list_documents(limit, offset)

    # Add PDF URLs to metadata and clear content
    for doc in doc_responses:
        if doc.metadata and doc.metadata.get("pdf_path"):
            doc.metadata["pdf_url"] = f"/api/documents/{doc.id}/pdf"
        # Clear content for list endpoint - UI only needs metadata
        doc.content = ""

    return DocumentListResponse(
        documents=doc_responses,
        total=total,
        offset=offset,
        limit=limit
    )


@document_router.post("/batch", response_model=BatchDocumentResponse)
async def create_documents_batch(
    request: BatchDocumentCreateRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    context: Annotated[RequestContext, Depends(get_request_context)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Create multiple documents in batch."""
    service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)

    # Create pipeline once for all documents
    pipeline = create_default_pipeline(llm_client, store)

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
@document_router.post("/search", response_model=SearchResponse)
async def search_documents(
    request: SearchRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    context: Annotated[RequestContext, Depends(get_request_context)]
):
    """
    Perform intelligent hybrid search combining vector and graph retrieval.

    Automatically classifies queries and routes to optimal retrieval strategy,
    fusing results from both semantic embeddings and knowledge graph structure.
    """
    logger.info(f"Hybrid search - Request ID: {context.request_id}")

    service = SearchService(store, embedder, graph_store, llm_client, config)

    try:
        results = await service.search(request)

        return SearchResponse(
            results=results,
            query=request.query,
            total_results=len(results)
        )
    except Exception as e:
        logger.error("Hybrid search failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@document_router.post("/search/metadata", response_model=SearchResponse)
async def search_by_metadata(
    request: MetadataSearchRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    llm_client: Annotated[Optional[LLMClient], Depends(get_llm_client)] = None
):
    """Search documents by metadata filters."""
    service = SearchService(store, embedder, None, llm_client)

    try:
        results = await service.metadata_search(request)

        return SearchResponse(
            results=results,
            query="metadata_search",
            total_results=len(results)
        )
    except Exception as e:
        logger.error("Metadata search failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Upload endpoint for PDF files
@document_router.post("/upload", response_model=DocumentResponse)
async def upload_pdf(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    pdf_extractor: Annotated[PDFExtractor, Depends(get_pdf_extractor)],
    chunker: Annotated[TextChunker, Depends(get_text_chunker)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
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

        service = DocumentService(store, pdf_extractor, chunker, embedder, config, llm_client, graph_store)
        # Always use pipeline for uploaded PDFs to ensure proper processing
        pipeline = create_default_pipeline(llm_client, store)
        result = await service.create_document(doc_request, pipeline)

        # Add PDF URL to response
        result.metadata["pdf_url"] = f"/api/documents/{result.id}/pdf"

        return result
    finally:
        # Clean up temp file
        os.unlink(tmp_path)


@document_router.post("/arxiv/{arxiv_id}", response_model=DocumentResponse)
async def fetch_arxiv_paper(
    arxiv_id: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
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
        if process_paper:
            from src.types.pipeline.context import PipelineContext
            pipeline = create_default_pipeline(llm_client, store)
            context = PipelineContext()
            context.metadata['llm_client'] = llm_client
            if graph_store:
                context.metadata['graph_store'] = graph_store
            processed_docs = await pipeline.execute([doc], context)
            # Pipeline returns list of documents (parent + chunks), use first as main doc
            if processed_docs:
                doc = processed_docs[0]
        # Note: Pipeline already stores documents via IngestStage, no need to store again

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
        logger.error(f"Failed to fetch ArXiv paper {arxiv_id}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@document_router.post("/arxiv/search", response_model=DocumentListResponse)
async def search_arxiv_papers(
    query: str,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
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
        if process_papers:
            from src.types.pipeline.context import PipelineContext
            pipeline = create_default_pipeline(llm_client, store)
            context = PipelineContext()
            context.metadata['llm_client'] = llm_client
            if graph_store:
                context.metadata['graph_store'] = graph_store

            processed_docs = []
            for doc in docs:
                try:
                    # Pipeline returns list of documents (parent + chunks)
                    result_docs = await pipeline.execute([doc], context)
                    if result_docs:
                        processed_docs.append(result_docs[0])  # Keep parent doc for response
                    else:
                        processed_docs.append(doc)
                except Exception as e:
                    logger.warning(f"Failed to process paper {doc.arxiv_id}: {e}")
                    processed_docs.append(doc)
            docs = processed_docs
        # Note: Pipeline already stores documents via IngestStage, no manual storage needed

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


@document_router.post("/arxiv/batch", response_model=BatchDocumentResponse)
async def fetch_arxiv_batch(
    arxiv_ids: List[str],
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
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
        if process_papers:
            from src.types.pipeline.context import PipelineContext
            pipeline = create_default_pipeline(llm_client, store)
            context = PipelineContext()
            context.metadata['llm_client'] = llm_client
            if graph_store:
                context.metadata['graph_store'] = graph_store

            processed_docs = []
            for doc in docs:
                try:
                    # Pipeline returns list of documents (parent + chunks)
                    result_docs = await pipeline.execute([doc], context)
                    if result_docs:
                        processed_docs.append(result_docs[0])  # Keep parent doc for response
                    else:
                        processed_docs.append(doc)
                    success_ids.append(doc.arxiv_id)
                except Exception as e:
                    logger.warning(f"Failed to process paper {doc.arxiv_id}: {e}")
                    errors[doc.arxiv_id] = str(e)
                    failed_ids.append(doc.arxiv_id)
        else:
            success_ids = [doc.arxiv_id for doc in docs]
            processed_docs = docs
        # Note: Pipeline already stores documents via IngestStage, no manual storage needed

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
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)]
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
