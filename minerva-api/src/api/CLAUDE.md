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
- `get_chromadb_store()` - ChromaDB vector store (singleton)
- `get_llm_client()` - LLM client factory (singleton)
- `get_pdf_extractor()` - PDF extraction service
- `get_text_chunker()` - Text chunking with config
- `get_document_embedder()` - Document embedding service
- `get_default_pipeline()` - Default processing pipeline

**Security & Rate Limiting:**
- `verify_api_key()` - API key authentication
- `check_rate_limit()` - Request rate limiting (per minute)
- `RateLimiter` - In-memory rate limit implementation

**Request Context:**
- `RequestContext` - Request tracking and metadata
- `get_request_context()` - Extract request context

#### 5. Services (`services.py`)
Business logic layer with two main services:

**DocumentService**
- Document CRUD operations
- Pipeline integration for processing
- Batch document handling
- Automatic chunking and embedding
- **Important**: Treats all documents uniformly - Paper, PaperOverview, and Document are all stored as Document instances in ChromaDB
- Paper-specific fields (arxiv_id, authors, categories) are stored in metadata, not as separate types

**SearchService**
- Vector similarity search via ChromaDB
- Metadata-based filtering
- Result ranking and scoring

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
Critical services use `@lru_cache()` for singleton behavior:
- ChromaDB store
- LLM client
- Rate limiter

### 3. Request/Response Models
All endpoints use Pydantic models for validation:
- Type safety and automatic validation
- OpenAPI schema generation
- Clear API documentation

### 4. Middleware Stack
Layered middleware for cross-cutting concerns:
1. Request ID injection
2. Request/response logging
3. GZIP compression
4. CORS handling

### 5. Service Layer Pattern
Business logic isolated in service classes:
- Testable business logic
- Separation of concerns
- Reusable across endpoints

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
- Optional API key authentication via `X-API-Key` header
- Applied to write operations (create, update, delete)

### Rate Limiting
- Per-client rate limiting (60 requests/minute default)
- Client identification via API key or IP address
- In-memory sliding window implementation

### CORS
- Configurable allowed origins
- Credentials support
- All methods and headers allowed by default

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
- 200: Success
- 201: Created
- 400: Bad Request
- 401: Unauthorized (invalid API key)
- 404: Not Found
- 429: Too Many Requests (rate limit)
- 500: Internal Server Error

## Document Type Hierarchy

The API operates on a unified document model:

```
Document (base type)
  ├── Paper (extends Document with arxiv-specific fields)
  └── PaperOverview (extends Document with structured analysis)
```

**Critical Design Decision**: All document types are stored uniformly in ChromaDB as `Document` instances. The API layer does NOT differentiate between Paper, PaperOverview, and plain Documents:

- **Storage**: All types share the same ChromaDB collection
- **Metadata**: Type-specific fields (e.g., arxiv_id, authors) are stored in the metadata dictionary
- **Retrieval**: Search and retrieval operations work across all document types
- **Processing**: Pipeline stages may transform Document → Paper → PaperOverview, but storage remains uniform

This design allows:
- Seamless querying across all document sources (arxiv, uploads, etc.)
- No special-casing in API endpoints for different document types
- ArXiv papers are just "documents with arxiv metadata"
- Future document sources integrate without API changes

## Pipeline Integration

Documents can be processed through the pipeline system:

1. **Fetch ArXiv Stage** - Download papers from ArXiv (external source)
2. **Reference Extraction** - Extract bibliographic citations (Paper only)
3. **Code Extraction** - Find GitHub/code repository links (Paper only)
4. **Dataset Extraction** - Identify dataset references (Paper only)
5. **Analyze Stage** - Generate structured PaperOverview using LLM analysis (Paper → PaperOverview)
6. **Chunk Stage** - Split documents into semantic chunks (all documents)
7. **Embed Stage** - Generate vector embeddings (all documents)
8. **Ingest Stage** - Persist documents to ChromaDB (assumes documents are already chunked and embedded)

Controlled via `PipelineConfig` in requests. Pipeline stages handle type checking internally.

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
- Parallel document processing
- Configurable parallelism
- Individual error handling (partial success)
- Detailed failure reporting

## Monitoring & Observability

### Health Checks
The `/api/health` endpoint checks:
- ChromaDB connectivity and document count
- LLM service availability
- Overall system status (healthy/degraded)

### Request Tracking
- Unique request IDs (X-Request-ID header)
- Request/response logging
- Error correlation via request ID

### Metrics (via logs)
- Document creation/update counts
- Search query patterns
- Token usage statistics
- Response times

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
- Singleton services to avoid recreation
- Batch processing for multiple documents
- GZIP compression for large responses
- Connection pooling in ChromaDB
- Async operations throughout

### Future Considerations
- Redis for distributed rate limiting
- Database connection pooling
- Response caching for common queries
- Background job processing with Celery
- WebSocket support for streaming chat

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

1. **Document Type Design**: All documents (Paper, PaperOverview, plain Document) are stored uniformly in ChromaDB. Type-specific fields go in metadata. The API does NOT create Paper objects - it creates Documents with paper metadata.
2. **ArXiv Integration**: ArXiv-specific endpoints are on the document router because arxiv is just a document source. Papers are documents with arxiv metadata.
3. **PDF Upload**: Files are permanently stored in `data/pdfs/uploads/` with deduplication
4. **ArXiv Storage**: Papers stored in `data/pdfs/arxiv/` with content-based deduplication
5. **PDF Retrieval**: Documents with PDFs have a `pdf_url` in metadata for UI access
6. **Rate Limiting**: In-memory only, resets on restart
7. **Database Sessions**: Placeholder for future SQL support
8. **Streaming**: Response streaming not yet implemented
9. **WebSockets**: Not currently supported but considered for chat
10. **Chat Service Location**: ConversationService is in `src.chat.service`, not in API services

## Debugging Tips

1. Check request IDs in logs for tracing
2. Use `/docs` for interactive API testing
3. Monitor health endpoint for service status
4. Check rate limit headers in responses
5. Validate request payloads against models
6. Review middleware order for issues
7. Enable debug mode for detailed errors

## Security Best Practices

1. Always validate and sanitize inputs
2. Use environment variables for secrets
3. Apply rate limiting to prevent abuse
4. Log security events (auth failures)
5. Implement HTTPS in production
6. Regular dependency updates
7. Input size limits on uploads
