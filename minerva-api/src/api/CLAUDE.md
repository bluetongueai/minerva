# CLAUDE.md - API Module Documentation

This document provides comprehensive guidance for Claude Code and future agents when working with the FastAPI-based REST API layer of the Minerva.

## Module Overview

The `src/api` module implements a production-ready REST API for the Minerva system. It provides endpoints for document management, semantic search, and conversational AI interactions with indexed academic papers.

## Architecture

### Layer Structure
```
API Layer (FastAPI)
    ↓
Service Layer (Business Logic)
    ↓
Storage Layer (ChromaDB, Embeddings)
    ↓
Pipeline Layer (Document Processing)
```

### Module Components

#### 1. Main Application (`main.py`)
- FastAPI application factory and configuration
- Middleware setup (CORS, compression, request tracking, logging)
- Global exception handling
- Lifespan management for startup/shutdown
- Root endpoint with API documentation links

Key features:
- Request ID tracking via X-Request-ID header
- Automatic GZIP compression for responses > 1KB
- Comprehensive error handling with structured responses
- Swagger UI at `/docs`, ReDoc at `/redoc`

#### 2. Routes (`routes/`)
Implements all API endpoints organized into separate router modules:

**Health Router** (`health_routes.py` - `/api`)
- `GET /api/health` - Service health check with dependency status

**Document Router** (`document_routes.py` - `/api/documents`)
Generic document operations:
- `POST /api/documents/` - Create new document with optional pipeline
- `GET /api/documents/{id}` - Retrieve document by ID
- `PUT /api/documents/{id}` - Update document
- `DELETE /api/documents/{id}` - Delete document
- `GET /api/documents/` - List documents with pagination
- `POST /api/documents/batch` - Batch create multiple documents
- `POST /api/documents/upload` - Upload and process PDF file with permanent storage
- `GET /api/documents/{id}/pdf` - Retrieve stored PDF file for rendering
- `POST /api/documents/` - Vector similarity search
- `POST /api/documents/search/metadata` - Metadata-based search

ArXiv-specific operations (all papers are documents, arxiv is just a source):
- `POST /api/documents/arxiv/{arxiv_id}` - Fetch single ArXiv paper by ID
- `POST /api/documents/arxiv/search` - Search and fetch papers from ArXiv
- `POST /api/documents/arxiv/batch` - Batch fetch multiple ArXiv papers by IDs

**Chat Router** (`chat_routes.py` - `/api/chat`)
- `POST /api/chat/` - Chat with entire index
- `POST /api/chat/filtered` - Chat with filtered documents (using metadata filters)
- `POST /api/chat/paper/{arxiv_id}` - Chat about specific paper (convenience endpoint)

#### 3. Models (`models.py`)
Pydantic models for request/response validation:

**Core Models:**
- `DocumentCreateRequest/Response` - Document CRUD operations
- `SearchRequest/Response` - Search operations
- `ConversationRequest/Response` - Chat interactions
- `PipelineConfig` - Processing pipeline configuration
- `HealthResponse` - Health check status
- `ErrorResponse` - Structured error responses

**Enums:**
- `ChunkingStrategy` - Text chunking methods (recursive, semantic, token)
- `DocumentSource` - Document origin (pdf, text, arxiv, url)

**Note:** Conversation models (`ConversationRequest`, `ConversationResponse`, etc.) are in `src.chat.models`, not in the API models module.

#### 4. Dependencies (`dependencies.py`)
Dependency injection for FastAPI:

**Core Dependencies:**
- `get_app_config()` - Application configuration (cached)
- `get_chromadb_store()` - ChromaDB vector store (singleton)
- `get_arangodb_store()` - ArangoDB graph store (singleton, optional based on config)
- `get_llm_client()` - LLM client factory (singleton)
- `get_pdf_extractor()` - PDF extraction service
- `get_text_chunker()` - Text chunking with config
- `get_document_embedder()` - Document embedding service

**Note:** There is no `get_default_pipeline()` dependency. Pipelines are created inline in route handlers using `create_default_pipeline()` from `src.pipeline.default`.

**Request Context:**
- `RequestContext` - Request tracking and metadata
- `get_request_context()` - Extract request context with tracking ID

**Removed Features:**
- API key authentication (`verify_api_key()`) - Not currently implemented
- Rate limiting (`check_rate_limit()`, `RateLimiter`) - Not currently implemented

#### 5. Services (`services.py`)
Business logic layer with two main services:

**DocumentService**
- Document CRUD operations with full lifecycle management
- Pipeline integration for processing (requires pipeline parameter)
- Batch document handling (not currently used in routes)
- **Important**: Creates Paper objects (not plain Documents) for processing compatibility with extraction stages
- Paper-specific fields (arxiv_id, authors, categories) are stored in metadata after chunking
- Supports graph store injection for entity extraction and graph ingestion
- `list_documents()` filters chunks and deduplicates by arxiv_id/filename

**SearchService**
- **Hybrid search** combining vector and graph retrieval via `HybridSearchService`
- Automatic query classification (semantic vs. relational vs. hybrid)
- Query expansion support using LLM (configurable)
- Result fusion using RRF (Reciprocal Rank Fusion) or weighted scoring
- Metadata-based filtering for precise document retrieval
- Returns enriched search results with source attribution (vector/graph/both)

**Note:** `ConversationService` is in `src.chat.service`, not in the API services module.

## Key Design Patterns

### 1. Dependency Injection
All services and configurations are injected via FastAPI's `Depends()`:
```python
async def endpoint(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    config: Annotated[AppConfig, Depends(get_app_config)]
)
```

### 2. Singleton Services
Critical services use module-level variables with initialization checks for singleton behavior:
- ChromaDB store (`_chromadb_store_instance`)
- ArangoDB graph store (`_arangodb_store_instance`)
- LLM client (`_llm_client_instance`)
- App config uses `@lru_cache()` decorator

Note: Rate limiter is not currently implemented.

### 3. Request/Response Models
All endpoints use Pydantic models for validation:
- Type safety and automatic validation
- OpenAPI schema generation
- Clear API documentation

### 4. Middleware Stack
Layered middleware for cross-cutting concerns (order matters):
1. CORS middleware (first - handles preflight requests)
2. GZIP compression middleware (1KB minimum)
3. Request ID injection middleware (generates or accepts X-Request-ID)
4. Request/response logging middleware (debug level)
5. Global exception handler (converts all exceptions to structured ErrorResponse)

### 5. Service Layer Pattern
Business logic isolated in service classes:
- Testable business logic
- Separation of concerns
- Reusable across endpoints
- Services are instantiated per-request (not singletons)
- Dependencies are singletons (stores, clients)

## Configuration

The API module relies on the global `AppConfig` which includes:

```python
api:
  host: "0.0.0.0"
  port: 8000
  cors_origins: ["*"]
  api_key: null  # Optional API key
  rate_limit: 60  # Requests per minute
  reload: false  # Auto-reload for development
```

## Security Features

### Authentication
- **Not currently implemented** - API key authentication planned but not active

### Rate Limiting
- **Not currently implemented** - Rate limiting planned but not active

### CORS
- Configurable allowed origins via `config.api.cors_origins`
- Credentials support enabled
- All methods and headers allowed by default
- X-Request-ID exposed in response headers

## Error Handling

### Global Exception Handler
Catches all unhandled exceptions and returns structured responses:
```json
{
  "error": "InternalServerError",
  "message": "An unexpected error occurred",
  "request_id": "uuid-here"
}
```

### HTTP Status Codes
- 200: Success (GET, POST search/chat operations)
- 201: Created (not currently used, most POSTs return 200)
- 400: Bad Request (validation errors)
- 404: Not Found (document/resource not found)
- 500: Internal Server Error (unhandled exceptions)

**Note:** 401 (Unauthorized) and 429 (Too Many Requests) not currently used as auth and rate limiting are not implemented.

## Document Type Hierarchy

The API operates on a unified document model:

```
Document (base type)
  ├── Paper (extends Document with arxiv-specific fields)
  └── PaperOverview (extends Document with structured analysis)
```

**Critical Design Decision**: The DocumentService creates Paper objects (not plain Documents) for pipeline compatibility, but all documents are stored uniformly in ChromaDB:

- **Creation**: `create_document()` creates Paper objects because extraction stages (references, code, datasets) expect Paper type
- **Storage**: After pipeline processing (chunking), all documents become Document instances in ChromaDB
- **Metadata**: Type-specific fields (e.g., arxiv_id, authors, categories) are stored in the metadata dictionary
- **Retrieval**: Search and retrieval operations work uniformly across all document types
- **Processing**: Pipeline stages may transform Paper → chunks → Document instances with paper metadata

This design allows:
- Seamless querying across all document sources (arxiv, uploads, etc.)
- Pipeline stages work with strongly-typed Paper objects
- Storage layer treats everything uniformly as Document
- ArXiv papers are just "documents with arxiv metadata"
- Future document sources integrate without API changes

## Pipeline Integration

Documents are processed through the default pipeline created by `create_default_pipeline()`:

**Default Pipeline Stages (in order):**
1. **Reference Extraction** - Extract bibliographic citations (Paper only)
2. **Code Extraction** - Find GitHub/code repository links (Paper only)
3. **Dataset Extraction** - Identify dataset references (Paper only)
4. **Analyze Stage** - Generate structured PaperOverview using LLM analysis (Paper → PaperOverview)
5. **Chunk Stage** - Split documents into semantic chunks (all documents)
6. **Embed Stage** - Generate vector embeddings (all documents)
7. **Ingest Stage** - Persist documents to ChromaDB (stores both parent and chunks)
8. **Entity Extraction Stage** - Extract authors, concepts, organizations (if graph_store available)
9. **Graph Ingest Stage** - Build citation network in ArangoDB (if graph_store available)

**Important Notes:**
- `PipelineConfig` in API models is defined but **not currently used** in route handlers
- All document creation uses the default pipeline via `create_default_pipeline(llm_client, store)`
- Pipeline requires LLM client and ChromaDB store to be passed in
- Graph store is injected via pipeline context metadata
- ArXiv fetching is handled separately via `ArxivFetcher`, not a pipeline stage

## Conversation/Chat System

The chat endpoints implement stateless RAG (Retrieval-Augmented Generation). Each request must include the complete conversation history as the system does not maintain any server-side state:

1. **Stateless Operation** - Client sends complete conversation history with each request
2. **Query Processing** - Extract user intent from the last message
3. **Context Retrieval** - Find relevant documents via vector search
4. **Context Building** - Construct token-budgeted context window
5. **LLM Completion** - Generate response with context and history
6. **Source Attribution** - Track and return source documents

**Important**: The system is completely stateless. There is no server-side conversation tracking, session management, or history persistence. Clients are responsible for maintaining conversation history and sending it with each request.

### Token Management
- Automatic token counting for context budget
- Tiktoken library for accurate counts
- Configurable max context tokens (default 3000)

## Batch Processing

The API supports batch operations for efficiency:
- `POST /api/documents/batch` - Batch document creation with `BatchDocumentCreateRequest`
- `POST /api/documents/arxiv/batch` - Batch ArXiv paper fetching
- Parallel document processing via `asyncio.gather()` when `parallel_processing=True`
- Individual error handling (partial success)
- Detailed failure reporting with `BatchDocumentResponse`
- Sequential fallback when `parallel_processing=False`

**Note:** The batch endpoints use inline task creation with `asyncio.gather()`, not the DocumentService batch methods.

## Monitoring & Observability

### Health Checks
The `/api/health` endpoint checks:
- ChromaDB connectivity and document count (via `store.count()`)
- LLM service availability (via `llm_client.health_check()` with configured completion model)
- Overall system status: "healthy" if both dependencies are healthy, "degraded" otherwise
- Returns `HealthResponse` with detailed status for each component

### Request Tracking
- Unique request IDs (X-Request-ID header) - generated if not provided
- Request stored in `request.state.request_id`
- Returned in response headers for client correlation
- Used in error responses for debugging

### Logging
- Structured logging via `src.logger` (Loguru)
- Request/response logging at DEBUG level (`log_requests` middleware)
- Info-level logs for major operations (document creation, search, chat)
- Error logging with full exception traces
- Performance timing in chat endpoints (service init, chat execution, total time)
- Token usage logged for chat operations

### Metrics
Currently via logs only (no dedicated metrics system):
- Document creation counts
- Search queries and result counts
- Chat token usage and timing
- Error rates and types

## Testing Considerations

When testing the API:
1. Mock external dependencies (ChromaDB, LLM clients)
2. Use `TestClient` from FastAPI for integration tests
3. Test middleware behavior (rate limiting, auth)
4. Verify error handling paths
5. Check pagination boundaries
6. Test concurrent batch operations

## Common Tasks

### Adding a New Endpoint
1. Define request/response models in `models.py`
2. Add route handler in `routes.py`
3. Implement business logic in `services.py`
4. Add any new dependencies to `dependencies.py`
5. Update tests

### Modifying Pipeline Processing
1. Update `PipelineConfig` model
2. Modify pipeline creation in `dependencies.py`
3. Update service layer to handle new stages
4. Test with various document types

### Adding Authentication
1. Implement auth dependency in `dependencies.py`
2. Apply to routes via `dependencies` parameter
3. Update middleware for token extraction
4. Add user context to `RequestContext`

## Performance Optimization

### Current Optimizations
- Singleton services to avoid recreation (stores, clients)
- Module-level singleton instances with initialization checks
- Parallel batch processing via `asyncio.gather()` when enabled
- GZIP compression for responses > 1KB
- ChromaDB internal caching and connection pooling
- Async operations throughout the stack
- Hybrid search runs vector and graph queries in parallel
- Query expansion can be disabled for faster searches

### Future Considerations
- Redis for distributed rate limiting (not currently implemented)
- Response caching for common queries
- Background job processing for large batch operations
- WebSocket support for streaming chat responses
- Connection pooling for ArangoDB
- Result pagination for large search results

## Error Recovery

The API includes several recovery mechanisms:
- Automatic retry for transient failures
- Partial success in batch operations
- Graceful degradation when services unavailable
- Detailed error messages for debugging

## API Versioning Strategy

Currently using URL-based versioning:
- All endpoints under `/api/` prefix
- Version in API title and documentation
- Breaking changes require new version prefix

## Dependencies

External packages required:
- `fastapi` - Web framework
- `uvicorn` - ASGI server
- `pydantic` - Data validation
- `tiktoken` - Token counting
- Project modules: storage, pipeline, types, config

## PDF Storage System

The API now includes a unified PDF storage system (`PDFStorage`) that:

1. **Permanent Storage**: All PDFs (uploaded and ArXiv) are stored permanently in organized subdirectories
2. **Deduplication**: SHA256 hashing prevents duplicate storage of identical PDFs
3. **Unified Access**: Single endpoint (`/api/documents/{id}/pdf`) for retrieving any stored PDF
4. **Metadata Tracking**: File hashes, paths, and original filenames preserved in document metadata

### Storage Organization
```
data/pdfs/
├── arxiv/        # ArXiv papers with sanitized IDs
├── uploads/      # Manually uploaded PDFs with timestamps
└── .hash_map.json  # Content hash to path mapping for deduplication
```

### Key Features
- Uploaded PDFs are now permanently stored (previously deleted after processing)
- ArXiv PDFs use consistent storage location with deduplication
- Content-based deduplication using SHA256 hashes
- PDF retrieval endpoint for UI rendering with proper headers
- Versioning support for ArXiv papers with same ID but different content

## Important Notes

1. **Document Type Design**: DocumentService creates Paper objects (not plain Documents) for pipeline compatibility. After chunking, everything is stored as Document instances in ChromaDB with paper metadata.
2. **ArXiv Integration**: ArXiv-specific endpoints are on the document router because arxiv is just a document source. Papers are documents with arxiv metadata.
3. **PDF Upload**: Files are permanently stored in `data/pdfs/uploads/` with SHA256-based deduplication via `PDFStorage`
4. **ArXiv Storage**: Papers stored in `data/pdfs/arxiv/` with content-based deduplication
5. **PDF Retrieval**: `GET /api/documents/{id}/pdf` returns the PDF file with proper headers for inline viewing
6. **PDF URLs**: List endpoint adds `pdf_url` to metadata and clears content for lightweight responses
7. **Pipeline Config**: `PipelineConfig` model exists but is NOT currently used - all routes use `create_default_pipeline()`
8. **Authentication**: Not implemented - no API key checks or user authentication
9. **Rate Limiting**: Not implemented - no request throttling
10. **Streaming**: Response streaming not yet implemented
11. **WebSockets**: Not currently supported but considered for chat
12. **Chat Service Location**: ConversationService is in `src.chat.service`, not in API services
13. **Graph Store**: Optional - ArangoDB graph store only initialized if `config.graph_store.enabled=True`
14. **Chunk Filtering**: `list_documents()` automatically filters out chunks (documents with `chunk_index` in metadata)
15. **Deduplication**: List endpoint deduplicates by arxiv_id or original_filename to prevent showing duplicate papers

## Recent Fixes

1. **Added missing asyncio import** - `document_routes.py` now imports asyncio for `asyncio.gather()` in batch operations
2. **Fixed search endpoint** - Added missing `llm_client` dependency to `/api/documents/search` endpoint (required by SearchService for query expansion)

## Debugging Tips

1. Check request IDs in logs for tracing (X-Request-ID header)
2. Use `/docs` for interactive API testing (Swagger UI)
3. Monitor health endpoint for service status (`/api/health`)
4. Validate request payloads against models (Pydantic validation)
5. Review middleware order for issues (CORS must be first)
6. Enable debug mode for detailed errors (`config.debug = True`)
7. Check ChromaDB connection and document count via health endpoint
8. Use structured logging output for debugging pipeline stages
9. Verify PDF paths exist before accessing via `/api/documents/{id}/pdf`
10. Check graph store initialization logs if graph features not working

## Security Best Practices

1. Always validate and sanitize inputs
2. Use environment variables for secrets
3. Apply rate limiting to prevent abuse
4. Log security events (auth failures)
5. Implement HTTPS in production
6. Regular dependency updates
7. Input size limits on uploads
