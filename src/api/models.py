"""Pydantic models for API requests and responses."""

from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class ChunkingStrategy(str, Enum):
    """Available text chunking strategies."""
    RECURSIVE = "recursive"
    SEMANTIC = "semantic"
    TOKEN = "token"


class DocumentSource(str, Enum):
    """Document source types."""
    PDF = "pdf"
    TEXT = "text"
    ARXIV = "arxiv"
    URL = "url"


# Conversation-related models moved to src.chat.models
# Import them from there when needed


class PipelineConfig(BaseModel):
    """Configuration for document processing pipeline."""

    extract_references: bool = Field(default=True, description="Extract bibliographic references")
    extract_code_links: bool = Field(default=True, description="Extract code repository links")
    extract_dataset_links: bool = Field(default=True, description="Extract dataset links")
    chunk_documents: bool = Field(default=True, description="Chunk documents for storage")
    generate_embeddings: bool = Field(default=True, description="Generate embeddings for documents")
    chunking_strategy: ChunkingStrategy = Field(default=ChunkingStrategy.RECURSIVE, description="Text chunking strategy")
    chunk_size: int = Field(default=1000, ge=100, le=10000, description="Target chunk size")
    chunk_overlap: int = Field(default=200, ge=0, le=500, description="Overlap between chunks")


class DocumentCreateRequest(BaseModel):
    """Request model for document creation."""

    content: str = Field(..., description="Document text content")
    title: Optional[str] = Field(None, description="Document title")
    source: DocumentSource = Field(default=DocumentSource.TEXT, description="Document source type")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    pipeline_config: Optional[PipelineConfig] = Field(None, description="Pipeline processing configuration")
    arxiv_id: Optional[str] = Field(None, pattern=r"^\d{4}\.\d{4,5}$", description="ArXiv ID if applicable")
    authors: Optional[List[str]] = Field(None, description="Document authors")
    categories: Optional[List[str]] = Field(None, description="Document categories")


class DocumentUpdateRequest(BaseModel):
    """Request model for document update."""

    content: Optional[str] = Field(None, description="Updated content")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Updated metadata")
    regenerate_embeddings: bool = Field(default=False, description="Regenerate embeddings after update")


class DocumentResponse(BaseModel):
    """Response model for document operations."""
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(..., description="Document ID")
    content: str = Field(..., description="Document content")
    metadata: Dict[str, Any] = Field(..., description="Document metadata")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    chunk_count: Optional[int] = Field(None, description="Number of chunks if chunked")
    has_embedding: bool = Field(..., description="Whether document has embeddings")


class DocumentListResponse(BaseModel):
    """Response model for document listing."""

    documents: List[DocumentResponse] = Field(..., description="List of documents")
    total: int = Field(..., description="Total number of documents")
    offset: int = Field(..., description="Offset for pagination")
    limit: int = Field(..., description="Limit for pagination")


class SearchRequest(BaseModel):
    """Request model for vector search."""

    query: str = Field(..., description="Search query text")
    n_results: int = Field(default=10, ge=1, le=100, description="Number of results to return")
    metadata_filter: Optional[Dict[str, Any]] = Field(None, description="Metadata filters")
    include_content: bool = Field(default=True, description="Include document content in response")
    rerank: bool = Field(default=False, description="Apply reranking to results")


class MetadataSearchRequest(BaseModel):
    """Request model for metadata-based search."""

    filters: Dict[str, Any] = Field(..., description="Metadata filter conditions")
    n_results: int = Field(default=10, ge=1, le=100, description="Number of results to return")
    include_content: bool = Field(default=True, description="Include document content in response")


class SearchResult(BaseModel):
    """Individual search result."""
    model_config = ConfigDict(from_attributes=True)

    document_id: str = Field(..., description="Document ID")
    content: Optional[str] = Field(None, description="Document content (if requested)")
    metadata: Dict[str, Any] = Field(..., description="Document metadata")
    score: float = Field(..., description="Similarity score")
    distance: Optional[float] = Field(None, description="Vector distance")


class SearchResponse(BaseModel):
    """Response model for search operations."""

    results: List[SearchResult] = Field(..., description="Search results")
    query: str = Field(..., description="Original query")
    total_results: int = Field(..., description="Total number of results")
















class HealthResponse(BaseModel):
    """Health check response."""

    status: str = Field(..., description="Service status")
    version: str = Field(..., description="API version")
    chromadb_status: str = Field(..., description="ChromaDB connection status")
    llm_status: str = Field(..., description="LLM service status")
    document_count: int = Field(..., description="Total documents in database")


class ErrorResponse(BaseModel):
    """Error response model."""

    error: str = Field(..., description="Error type")
    message: str = Field(..., description="Error message")
    details: Optional[Dict[str, Any]] = Field(None, description="Additional error details")
    request_id: Optional[str] = Field(None, description="Request ID for debugging")


class BatchDocumentCreateRequest(BaseModel):
    """Request model for batch document creation."""

    documents: List[DocumentCreateRequest] = Field(..., description="List of documents to create")
    pipeline_config: Optional[PipelineConfig] = Field(None, description="Shared pipeline configuration")
    parallel_processing: bool = Field(default=True, description="Process documents in parallel")


class BatchDocumentResponse(BaseModel):
    """Response model for batch document operations."""

    successful: List[DocumentResponse] = Field(..., description="Successfully processed documents")
    failed: List[Dict[str, Any]] = Field(..., description="Failed documents with error details")
    total_processed: int = Field(..., description="Total documents processed")
    total_failed: int = Field(..., description="Total documents that failed")