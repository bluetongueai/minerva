# CLAUDE.md - API Module Documentation

This document provides comprehensive guidance for Claude Code and future agents when working with the FastAPI-based REST API layer of the ArXiv RAG Processor.

## Module Overview

The `src/api` module implements a production-ready REST API for the ArXiv RAG processor system. It provides endpoints for document management, semantic search, and conversational AI interactions with indexed academic papers.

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

#### 2. Routes (`routes.py`)
Implements all API endpoints organized into routers:

**Health Router** (`/api`)
- `/api/health` - Service health check with dependency status

**Document Router** (`/api/documents`)
- `POST /api/documents/` - Create new document with optional pipeline
- `GET /api/documents/{id}` - Retrieve document by ID
- `PUT /api/documents/{id}` - Update document
- `DELETE /api/documents/{id}` - Delete document
- `GET /api/documents/` - List documents with pagination
- `POST /api/documents/batch` - Batch create multiple documents
- `POST /api/documents/upload` - Upload and process PDF file with permanent storage
- `GET /api/documents/{id}/pdf` - Retrieve stored PDF file for rendering

**Search Router** (`/api/search`)
- `POST /api/search/` - Vector similarity search
- `POST /api/search/metadata` - Metadata-based search

**Chat Router** (`/api/chat`)
- `POST /api/chat/` - Chat with entire index
- `POST /api/chat/filtered` - Chat with filtered documents
- `POST /api/chat/paper/{arxiv_id}` - Chat about specific paper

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
- `ConversationRole` - Message roles (system, user, assistant)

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
Business logic layer with three main services:

**DocumentService**
- Document CRUD operations
- Pipeline integration for processing
- Batch document handling
- Automatic chunking and embedding

**SearchService**
- Vector similarity search via ChromaDB
- Metadata-based filtering
- Result ranking and scoring

**ConversationService**
- RAG-based chat with context retrieval
- Token-budgeted context windows
- Source citation tracking
- Support for filtered/targeted conversations

**Helper Classes:**
- `ContextBuilder` - Token-aware context window construction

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

## Pipeline Integration

Documents can be processed through the pipeline system:

1. **Reference Extraction** - Extract bibliographic citations
2. **Code Extraction** - Find GitHub/code repository links
3. **Dataset Extraction** - Identify dataset references
4. **Chunking** - Split into semantic chunks
5. **Embedding** - Generate vector embeddings
6. **Storage** - Persist to ChromaDB

Controlled via `PipelineConfig` in requests.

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

1. **PDF Upload**: Files are permanently stored in `data/pdfs/uploads/` with deduplication
2. **ArXiv Storage**: Papers stored in `data/pdfs/arxiv/` with content-based deduplication
3. **PDF Retrieval**: Documents with PDFs have a `pdf_url` in metadata for UI access
4. **Rate Limiting**: In-memory only, resets on restart
5. **Database Sessions**: Placeholder for future SQL support
6. **Streaming**: Response streaming not yet implemented
7. **WebSockets**: Not currently supported but considered for chat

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