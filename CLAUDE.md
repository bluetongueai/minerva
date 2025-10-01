# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with the Minerva project.

## Quick Reference (Critical Facts)

**These are the most important things to know when working with this codebase:**

### Running Commands
```bash
# Docker deployment (recommended)
docker-compose up -d                        # Start all services
docker-compose logs -f                      # View logs
docker-compose down                         # Stop services

# Local development
uv run api                                  # Run API server (localhost:8000)
cd minerva-ui && npm run dev                # Run UI dev server (localhost:5173)

# Run bins (executables in bin/ directory)
uv run bin/reprocess-all                    # Correct way
# NOT: uv run python bin/reprocess-all     # Wrong!
```

### Configuration
- **Env var prefix**: `MINERVA_` with double underscores `__` for nesting
- **ChromaDB collection name**: `arxiv_papers` (NOT "documents")
- **Config location**: `./config.json` (optional) or environment variables
- **Tools enabled by default**: `config.tools.enabled = True` (max_iterations: 10)
- **Docker services**: ArangoDB (graph), SearXNG (search), API, UI (nginx)

### API Routes
All routes are defined in `src/api/routes/` and registered in `src/api/routes/__init__.py`:
- `health_router` → prefix: `/api` (health endpoint)
- `document_router` → prefix: `/api/documents` (includes ArXiv endpoints)
- `chat_router` → prefix: `/api/chat` (stateless - client manages history)

Root endpoint `/` returns API info with links to docs.

**Key endpoints:**
- ArXiv fetch: `POST /api/documents/arxiv/{arxiv_id}`
- Chat filtered: `POST /api/chat/filtered`
- Get PDF: `GET /api/documents/{id}/pdf`
- List docs: `GET /api/documents/` (excludes chunks automatically)
- Hybrid search: `POST /api/documents/search`

### Common Mistakes to Avoid
1. ❌ Running bins with `python`: Use `uv run bin/script-name`
2. ❌ Looking for collection "documents": It's `arxiv_papers`
3. ❌ Using wrong env prefix: Must be `MINERVA_`
4. ❌ Expecting server-side chat history: It's stateless
5. ❌ Assuming tools are disabled: They're enabled by default
6. ❌ Thinking frontend is vanilla JS: It's Alpine.js with reactive state
7. ❌ Manually manipulating DOM: Use Alpine directives instead

---

## Project Overview

**Minerva** is a full-stack research intelligence system for exploring and understanding academic papers. It combines a FastAPI-based RAG (Retrieval-Augmented Generation) backend with a lightweight Alpine.js + TypeScript frontend to provide semantic search, conversational AI, and knowledge graph capabilities for academic research.

The system integrates multiple AI technologies:
- **Vector Search** (ChromaDB) for semantic similarity
- **Knowledge Graphs** (ArangoDB) for citation networks and relationships
- **LLM Integration** (15+ providers) for embeddings and chat
- **Hybrid Search** combining vector and graph retrieval
- **Agent Framework** with tool calling for complex queries
- **Pipeline System** for document processing and enrichment

## Repository Structure

```
minerva/
├── minerva-api/          # Python FastAPI backend
│   ├── src/
│   │   ├── api/         # REST API endpoints and middleware
│   │   ├── chat/        # Conversational RAG system
│   │   ├── clients/     # Multi-provider LLM clients
│   │   ├── fetchers/    # ArXiv and external data fetchers
│   │   ├── pipeline/    # Document processing pipelines
│   │   ├── search/      # Hybrid search (vector + graph)
│   │   ├── storage/     # Vector DB, graph DB, PDF storage
│   │   ├── tools/       # Agent tools (12 tools total)
│   │   └── types/       # Type definitions and data models
│   ├── data/            # Data storage directory
│   │   ├── pdfs/        # Permanent PDF storage
│   │   ├── chroma/      # ChromaDB persistence
│   │   └── processed/   # Cached processed documents
│   ├── CLAUDE.md        # Backend documentation (this file references)
│   ├── Dockerfile       # Docker image for API service
│   └── pyproject.toml   # Python dependencies (UV managed)
│
├── minerva-ui/          # Alpine.js + TypeScript Vite frontend
│   ├── src/
│   │   ├── main.ts      # Alpine.js component initialization
│   │   ├── api.ts       # API client functions
│   │   ├── types.ts     # TypeScript type definitions
│   │   ├── config.ts    # Configuration and library setup
│   │   ├── pdf.ts       # PDF rendering logic
│   │   ├── chat.ts      # Chat utilities
│   │   ├── documents.ts # Document utilities
│   │   ├── state.ts     # State utilities
│   │   ├── ui.ts        # UI utilities
│   │   └── style.css    # Global styles + Tailwind
│   ├── index.html       # HTML shell with Alpine.js directives
│   ├── CLAUDE.md        # Frontend documentation
│   ├── Dockerfile       # Docker image for UI service (nginx)
│   └── package.json     # Node dependencies
│
├── docker-compose.yml   # Orchestration for all services
├── nginx.conf           # Nginx configuration for UI service
└── CLAUDE.md            # Root project documentation (this file)
```

## Quick Start

### Docker Deployment (Recommended for Production)
```bash
# Start all services (ArangoDB, SearXNG, API, UI)
docker-compose up -d

# View logs
docker-compose logs -f

# Stop all services
docker-compose down

# Access UI: http://localhost
# Access API: http://localhost:8000
# Access ArangoDB: http://localhost:8529
# Access SearXNG: http://localhost:8080
```

### Local Development

#### Backend (API)
```bash
cd minerva-api

# Install dependencies (uses UV package manager, not pip)
uv sync

# Run API server (localhost:8000)
uv run api

# Run bin scripts (executables in bin/ directory)
uv run bin/reprocess-all                    # Reprocess all documents through pipeline
uv run bin/reprocess-all --batch-size 5     # Reprocess with smaller batches
uv run bin/reprocess-all --dry-run          # Test without writing changes

# Run tests
uv run pytest

# Code quality
uv run black .              # Format
uv run ruff check --fix .   # Lint
uv run mypy .               # Type check
```

#### Frontend (UI)
```bash
cd minerva-ui

# Install dependencies (npm)
npm install

# Run dev server (localhost:5173, proxies API to :8000)
npm run dev

# Build production
npm run build
```

## System Architecture

### High-Level Data Flow

```
User Query (UI)
    ↓
REST API (FastAPI)
    ↓
Hybrid Search Service
    ├─→ Vector Search (ChromaDB)
    └─→ Graph Search (ArangoDB)
    ↓
Result Fusion (RRF/Weighted)
    ↓
Conversational Service (Optional)
    ├─→ Context Building
    ├─→ LLM Completion
    └─→ Agent Loop (with Tools)
    ↓
Response (JSON)
    ↓
UI Rendering (TypeScript)
```

### Backend Architecture Layers

1. **API Layer** (`src/api/`)
   - FastAPI application with REST endpoints
   - Middleware: CORS, compression, logging, request tracking
   - Routes: documents, chat, health
   - Dependencies: ChromaDB, LLM clients, embedders

2. **Service Layer** (`src/api/services.py`, `src/chat/service.py`)
   - DocumentService: CRUD operations, batch processing
   - SearchService: Vector + metadata search
   - ConversationService: Stateless RAG chat with agent loop

3. **Storage Layer** (`src/storage/`)
   - ChromaDBStore: Vector database (semantic search)
   - ArangoDBGraphStore: Knowledge graph (citations, authors, concepts)
   - PDFStorage: Unified PDF management with deduplication

4. **Processing Layer** (`src/pipeline/`)
   - Modular pipeline stages for document enrichment
   - ArXiv fetching, text chunking, embedding, entity extraction
   - LLM-based analysis (Paper → PaperOverview)

5. **Intelligence Layer** (`src/search/`, `src/chat/`, `src/tools/`)
   - HybridSearchService: Vector + graph fusion
   - ConversationService: Chat with tools and context
   - ToolRegistry: 12 tools for agent-based exploration

6. **Integration Layer** (`src/clients/`, `src/fetchers/`)
   - Multi-provider LLM clients (OpenAI, Anthropic, local models, etc.)
   - ArxivFetcher: Paper retrieval with PDF download

### Frontend Architecture

- **Alpine.js SPA**: Reactive framework with single component architecture
- **Modular TypeScript**: Code split across focused modules (api, types, config, pdf, chat, etc.)
- **Web components**: Shoelace for UI elements
- **Styling**: Tailwind CSS + custom styles
- **PDF rendering**: PDF.js for in-browser viewing
- **State management**: Alpine.js reactive data (stateless chat)
- **API proxy**: Vite dev server proxies `/api` → `http://localhost:8000`
- **Production deployment**: Nginx serving static build with reverse proxy to API

## Core Concepts

### Document Types

The system works with three main document types (all stored uniformly in ChromaDB):

1. **Document** (base type)
   - `id`, `content`, `metadata`, `embedding`
   - Generic document representation

2. **Paper** (extends Document)
   - ArXiv-specific metadata: `arxiv_id`, `authors`, `abstract`, `categories`
   - Extracted metadata: `code_links`, `dataset_links`, `references`
   - `pdf_path`: Local path to downloaded PDF

3. **PaperOverview** (extends Document)
   - LLM-generated structured analysis of Paper
   - Rich metadata: concepts, contributions, methodology, results
   - Impact scores: novelty, reproducibility, applicability

**Important**: All types are stored as `Document` in ChromaDB. Type-specific fields go in `metadata`. This enables unified querying across all document sources.

### Pipeline System

Documents flow through configurable processing pipelines:

```
ArXiv API → FetchArxivStage → Paper
    ↓
ReferenceExtraction → Extract citations
CodeExtraction → Find GitHub repos
DatasetExtraction → Identify datasets
    ↓
AnalyzeStage (LLM) → PaperOverview
    ↓
ChunkStage → Split into semantic chunks
EmbedStage → Generate embeddings
    ↓
IngestStage → Store in ChromaDB
    ↓
EntityExtractionStage → Extract authors, concepts
GraphIngestStage → Store in ArangoDB
```

Pipelines are modular, composable, and support conditional/parallel execution.

### Hybrid Search

Combines two retrieval strategies:

1. **Vector Search** (ChromaDB)
   - Semantic similarity using embeddings
   - Fast, works for any content query
   - Good for "what is X?" or "papers about Y"

2. **Graph Search** (ArangoDB)
   - Citation networks, author relationships, concept associations
   - Essential for "papers citing X", "works by Y", "path from A to B"

**Query Classification**: Automatic routing based on query patterns
- Semantic queries → vector only
- Relational queries → graph only
- Hybrid queries → both, with fusion

**Fusion Algorithms**:
- **RRF (Reciprocal Rank Fusion)**: Rank-based, default
- **Weighted**: Score-based linear combination

### Conversational RAG

Stateless chat system with agent capabilities:

1. **Stateless Design**: Client sends full conversation history with each request
2. **Context Retrieval**: Hybrid search for relevant documents
3. **Token Budget**: Dynamically includes documents within token limits
4. **LLM Completion**: Generate response with context
5. **Agent Loop** (optional): Iterative tool calling for complex queries
6. **Source Attribution**: Track and return source documents

**Tool System**: 12 tools for agent-based exploration:
- **Vector Store** (5): search, get, list, metadata search, update
- **Knowledge Graph** (5): citations, related papers, paths, concepts, authors
- **External** (2): ArXiv fetch, web search

When enabled, LLM can call tools iteratively until task completion.

### Knowledge Graph

ArangoDB stores relationships between papers:

**Graph Schema**:
```
Collections (Nodes):
- papers: Paper documents
- authors: Author entities
- concepts: Technical concepts/topics

Edge Collections:
- cites: Citation relationships (paper → paper)
- authored_by: Authorship (paper → author)
- references_concept: Concept associations (paper → concept)
- related_to: Related papers (paper → paper)
```

**Capabilities**:
- Citation network traversal (depth-limited)
- Author collaboration networks
- Concept-based paper discovery
- Citation path finding between papers
- Multi-criteria related paper discovery

## Configuration

Both backend and frontend use environment-based configuration:

### Backend (`minerva-api/src/config.py`)

Configuration loads from (in precedence order):
1. Environment variables with prefix `MINERVA_` (highest)
2. JSON config file at `./config.json` (if exists)
3. Default values from Pydantic models (lowest)

**Key Configuration Areas**:
- `api`: APIConfig - Server settings (host, port, CORS, rate_limit)
- `vector_store`: VectorStoreConfig - ChromaDB settings
  - **Default collection name**: `arxiv_papers` (NOT "documents")
  - **Default persist directory**: `./data/chroma`
- `graph_store`: GraphStoreConfig - ArangoDB connection
- `llm`: LLMConfig - Provider credentials and models
  - `client`: LLMClientConfig - Connection settings
  - `completion`: CompletionConfig - Generation settings
  - `embedding`: EmbeddingConfig - Embedding settings
- `text_chunking`: TextChunkingConfig - Text splitting strategies
- `processing`: ProcessingConfig - Batch sizes, workers
- `arxiv`: ArxivConfig - ArXiv fetcher settings
- `tools`: ToolsConfig - Agent system (enabled: true by default, max_iterations: 10)
- `searx`: SearxConfig - Web search integration
- `hybrid_search`: HybridSearchConfig - Fusion method, weights, overview_boost

**Environment Variables** (use prefix MINERVA_):
```bash
# LLM Providers (supports 15+ providers)
MINERVA_LLM__CLIENT__API_KEY=sk-...
MINERVA_LLM__CLIENT__PROVIDER=openai  # or anthropic, ollama, etc.

# Database
MINERVA_VECTOR_STORE__PERSIST_DIRECTORY=./data/chroma
MINERVA_VECTOR_STORE__COLLECTION_NAME=arxiv_papers
MINERVA_GRAPH_STORE__HOST=localhost
MINERVA_GRAPH_STORE__PORT=8529
MINERVA_GRAPH_STORE__PASSWORD=changeme

# API
MINERVA_API__HOST=0.0.0.0
MINERVA_API__PORT=8000
```

**Important**: The environment variable prefix is `MINERVA_` with double underscores `__` for nested config paths.

### Frontend (`minerva-ui/`)

Configuration via Vite and environment:
- **Dev proxy**: `/api` → `http://localhost:8000` (automatic)
- **Build output**: `dist/` directory
- **Worker path**: PDF.js worker bundled to `dist/assets/`

## API Endpoints

### Document Management (all under /api/documents)
- `POST /api/documents/` - Create document with optional pipeline processing
- `GET /api/documents/` - List parent documents (excludes chunks, paginated)
- `GET /api/documents/{id}` - Retrieve document by ID
- `PUT /api/documents/{id}` - Update document
- `DELETE /api/documents/{id}` - Delete document
- `POST /api/documents/batch` - Batch create multiple documents
- `POST /api/documents/upload` - Upload PDF with permanent storage and processing
- `GET /api/documents/{id}/pdf` - Retrieve stored PDF file for rendering

### ArXiv Integration (all under /api/documents/arxiv)
- `POST /api/documents/arxiv/{arxiv_id}` - Fetch single paper by ArXiv ID
- `POST /api/documents/arxiv/search` - Search ArXiv and optionally download/process papers
- `POST /api/documents/arxiv/batch` - Batch fetch multiple papers by IDs

### Search (under /api/documents)
- `POST /api/documents/search` - Hybrid search (vector + graph fusion with automatic query classification)
- `POST /api/documents/search/metadata` - Metadata-based filtering

### Chat (all under /api/chat)
- `POST /api/chat/` - Chat with entire document index (stateless)
- `POST /api/chat/filtered` - Chat with metadata-filtered documents (stateless)
- `POST /api/chat/paper/{arxiv_id}` - Chat about specific paper (stateless)

### Health
- `GET /api/health` - Service health with dependency status

## Key Design Patterns

### Backend

1. **Repository Pattern**: `ChromaDBStore` implements `DataRepository` interface
2. **Dependency Injection**: FastAPI `Depends()` for services and config
3. **Singleton Services**: `@lru_cache()` for ChromaDB, LLM clients
4. **Pipeline Architecture**: Composable stages with clear contracts
5. **Factory Pattern**: LLM client creation and provider detection
6. **Strategy Pattern**: Query classification for retrieval routing
7. **Service Layer**: Business logic separated from API routes

### Frontend

1. **Alpine.js Component**: Single reactive component (`minervaApp`) manages entire application
2. **Declarative UI**: HTML templates use Alpine directives (`x-model`, `x-show`, `@click`, etc.)
3. **Reactive State**: Data changes automatically trigger DOM updates
4. **Modular Code**: Functionality split across focused modules (api, types, config, pdf, etc.)
5. **Progressive Enhancement**: Graceful fallbacks for missing data
6. **Event-Driven**: User interactions trigger component methods via Alpine directives

## Module Documentation

Each major module has detailed documentation in its own `CLAUDE.md`:

- **`minerva-api/CLAUDE.md`**: Backend overview, architecture, commands
- **`minerva-api/src/api/CLAUDE.md`**: API layer, endpoints, middleware
- **`minerva-api/src/chat/CLAUDE.md`**: Chat system, agents, tools
- **`minerva-api/src/clients/CLAUDE.md`**: LLM clients, providers, usage
- **`minerva-api/src/pipeline/CLAUDE.md`**: Pipeline system, stages, custom stages
- **`minerva-api/src/storage/CLAUDE.md`**: Vector DB, graph DB, PDF storage
- **`minerva-api/src/tools/CLAUDE.md`**: Tool framework, available tools, creating tools
- **`minerva-api/src/search/CLAUDE.md`**: Hybrid search, query classification, fusion
- **`minerva-ui/CLAUDE.md`**: Frontend architecture, UI components, development

**Always refer to module-specific documentation for detailed implementation guidance.**

## Important Implementation Notes

### Backend

1. **UV Package Manager**: Use `uv run` for all Python commands, not `pip`
   - Run scripts: `uv run bin/script-name` (NOT `uv run python bin/script-name`)
   - Run API server: `uv run api`
2. **Python 3.13**: Required (specified in `.python-version`)
3. **Document Storage**: All document types stored uniformly in ChromaDB
   - **Default collection name**: `arxiv_papers` (NOT "documents")
   - Access via `config.vector_store.collection_name`
4. **PDF Storage**: Permanent storage in `data/pdfs/` with deduplication
   - Organized into `arxiv/` and `uploads/` subdirectories
   - Hash-based deduplication via SHA256
5. **Stateless Chat**: No server-side conversation persistence
   - Client must send full message history with each request
6. **Agent Loop**: Tools ENABLED by default (`config.tools.enabled = True`)
   - Max iterations: 10
   - Parallel execution: false by default
7. **Async-First**: All processing stages and services use async/await

### Frontend

1. **Alpine.js Framework**: Lightweight reactive framework for state and UI management
2. **Modular Structure**: Code organized across focused modules (api, types, config, pdf, chat, etc.)
3. **Single Component**: One `minervaApp` Alpine component manages entire application
4. **Client History**: Chat conversation managed in browser, not server
5. **Proxy Required**: API calls only work through Vite dev proxy in development
6. **PDF.js Worker**: Must be copied to dist during build via `vite-plugin-static-copy`
7. **Strict TypeScript**: All type errors must be resolved

## Development Workflow

### Adding a Backend Feature

1. Check relevant module's `CLAUDE.md` for context
2. Update data models if needed (`src/types/`)
3. Implement business logic in service layer
4. Add API endpoint in appropriate router (`src/api/routes/`)
5. Update tests
6. Run `uv run black .` and `uv run ruff check --fix .`

### Adding a Frontend Feature

1. Update type definitions in `src/types.ts` if needed
2. Add API functions in `src/api.ts` if backend integration required
3. Add reactive data properties to Alpine component in `src/main.ts`
4. Write component method(s) in `src/main.ts`
5. Add UI elements to `index.html` with Alpine.js directives (`x-model`, `@click`, etc.)
6. Update styles in `src/style.css` if needed
7. Test with `npm run dev` - verify Alpine reactivity works correctly

### Adding a Pipeline Stage

1. Read `src/pipeline/CLAUDE.md` for stage patterns
2. Create stage class extending `PipelineStage`
3. Implement `process()` method
4. Register in pipeline builder
5. Add tests
6. Update documentation

### Adding a Tool

1. Read `src/tools/CLAUDE.md` for tool framework
2. Create tool class extending `Tool`
3. Define parameters with validation
4. Implement `execute()` method
5. Register in `ToolRegistry._initialize_tools()`
6. Update `src/tools/CLAUDE.md` with new tool

## Testing Strategy

### Backend Testing

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=src --cov-report=html

# Run specific module
uv run pytest tests/storage/ -v

# Run single test
uv run pytest path/to/test_file.py::test_function
```

**Testing Patterns**:
- Mock external dependencies (ChromaDB, LLM clients, ArangoDB)
- Use in-memory ChromaDB for integration tests
- Test pipeline stages independently
- Verify error handling and edge cases

### Frontend Testing

Currently manual testing via browser:
- Check browser console for errors and Alpine warnings
- Use Alpine DevTools browser extension to inspect component state
- Verify API calls in Network tab
- Test PDF rendering with various files
- Test chat with multi-turn conversations
- Verify Alpine reactivity (state changes update UI automatically)

## Common Issues & Solutions

### Backend

**Issue**: ChromaDB connection errors
- **Solution**: Check `CHROMA_PERSIST_DIRECTORY` and disk space

**Issue**: LLM API failures
- **Solution**: Verify API keys in environment variables

**Issue**: PDF extraction errors
- **Solution**: Check PDF file integrity, try different PDFs

**Issue**: Graph queries returning empty
- **Solution**: Ensure papers ingested into ArangoDB via `GraphIngestStage`

### Frontend

**Issue**: PDF not rendering
- **Solution**: Check worker path in `src/config.ts` and verify `vite-plugin-static-copy` configuration

**Issue**: API calls fail
- **Solution**: Ensure backend running on port 8000, check Vite proxy in `vite.config.ts`

**Issue**: Icons not showing
- **Solution**: Check Shoelace CDN path in `src/config.ts`

**Issue**: Chat not working
- **Solution**: Verify `chatEnabled` is `true` and document loaded, check `isThinking` state

**Issue**: Alpine reactivity not working
- **Solution**: Verify property exists in component data, check for typos in Alpine directives, ensure `x-data="minervaApp()"` on root element

**Issue**: State changes not updating UI
- **Solution**: Use Alpine DevTools to inspect component state, verify directives are correct, check browser console for Alpine warnings

## Performance Considerations

### Backend

- **Batch Processing**: Use batch endpoints for multiple documents
- **Parallel Execution**: Hybrid search runs vector + graph in parallel
- **Token Budgets**: Configure context window sizes appropriately
- **Caching**: ChromaDB and ArangoDB have internal caches
- **Connection Pooling**: Singleton services reduce overhead

### Frontend

- **Alpine.js Reactivity**: Lightweight - no virtual DOM overhead
- **Pre-rendered Content**: Assistant messages rendered once and cached
- **PDF Rendering**: Blocks UI, consider web workers for large PDFs
- **State Updates**: Alpine handles efficiently - changes automatically update only affected DOM elements
- **API Calls**: Avoid redundant calls, cache responses locally

## Security Considerations

### Backend

1. **API Key Authentication**: Optional via `X-API-Key` header
2. **Rate Limiting**: Per-client limits (60 req/min default)
3. **Input Validation**: Pydantic models validate all inputs
4. **CORS**: Configurable allowed origins
5. **Content Sanitization**: DOMPurify on frontend for XSS protection

### Frontend

1. **XSS Protection**: DOMPurify for markdown rendering
2. **Input Sanitization**: Clean user messages
3. **File Validation**: Only accept PDF files
4. **HTTPS**: Required for production deployments

## Deployment Considerations

### Docker Deployment (Recommended)

The project includes a complete Docker Compose setup for production deployment:

**Services**:
- **minerva-api**: FastAPI backend (Python 3.13)
- **minerva-ui**: Nginx serving static frontend with API reverse proxy
- **arangodb**: Graph database for knowledge graph features
- **searxng**: Web search integration for agent tools

**Docker Compose Commands**:
```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f minerva-api

# Rebuild after code changes
docker-compose up -d --build

# Stop all services
docker-compose down

# Stop and remove volumes (⚠️ deletes data)
docker-compose down -v
```

**Environment Configuration**:
- LLM API keys: Add to `docker-compose.yml` under `minerva-api.environment`
- ArangoDB password: Change `ARANGO_ROOT_PASSWORD` in `docker-compose.yml`
- Port mappings: Modify `ports` section for each service

**Persistent Data**:
- ArangoDB data: `arangodb_data` volume
- ChromaDB data: `./minerva-api/data` bind mount
- SearXNG cache: `searxng_data` volume

**Health Checks**:
- ArangoDB: Checks `/_api/version` endpoint
- API startup: Waits for ArangoDB to be healthy

### Local Development Deployment

#### Backend

```bash
# Production server
uv run api

# With reverse proxy (recommended)
# Nginx/Caddy handles SSL termination and static files
```

**Requirements**:
- Python 3.13
- ChromaDB persistence directory
- ArangoDB instance (optional, for graph features)
- SearXNG instance (optional, for web search tools)
- LLM API keys

#### Frontend

```bash
# Build production bundle
npm run build

# Serve from dist/ directory
# Use Nginx, Caddy, or any static file server
```

**Configuration**:
- Configure reverse proxy to route `/api` to backend
- Copy `dist/` contents to web server
- Use provided `nginx.conf` as reference for routing

## Monitoring & Observability

### Backend

- **Logging**: Structured logging at multiple levels (INFO, DEBUG, TRACE)
- **Request Tracking**: X-Request-ID header for correlation
- **Health Endpoint**: `/api/health` checks all dependencies
- **Token Metrics**: LLM usage tracked in responses

### Frontend

- **Console Logging**: Errors and warnings logged to browser console
- **Network Tab**: API calls visible in DevTools

## Future Enhancements

### Planned Features

1. **Backend**:
   - Streaming chat responses (WebSocket)
   - Advanced graph analytics (collaboration networks, impact metrics)
   - Multi-modal support (figures, equations)
   - Distributed rate limiting (Redis)
   - Background job processing (Celery)

2. **Frontend**:
   - Mobile responsive design
   - Document search/filter in sidebar
   - Citation highlighting in PDF with PixiJS annotation layer
   - Dark mode toggle
   - Additional keyboard shortcuts
   - Chat message editing and conversation branching

3. **System**:
   - User authentication and profiles
   - Saved searches and annotations
   - Export functionality (citations, notes)
   - Multi-language support
   - Real-time collaboration features
   - Kubernetes deployment manifests
   - SSL/TLS certificate automation (Let's Encrypt)
   - Horizontal scaling for API service

## Getting Help

1. **Module Documentation**: Check specific `CLAUDE.md` files for detailed guidance
2. **Code Comments**: Implementation details in source files
3. **Type Hints**: Python type hints and TypeScript types provide API contracts
4. **Tests**: Test files demonstrate usage patterns
5. **Logs**: Enable DEBUG logging for troubleshooting

## Contributing Guidelines

1. **Code Style**: Follow existing patterns in each module
2. **Type Safety**: Use type hints (Python) and types (TypeScript)
3. **Documentation**: Update `CLAUDE.md` files when adding features
4. **Testing**: Add tests for new functionality
5. **Linting**: Run formatters and linters before committing
6. **Git**: Use descriptive commit messages, reference issues

## Project Philosophy

Minerva is designed with these principles:

1. **Modularity**: Clear separation of concerns, composable components
2. **Simplicity**: Avoid over-engineering, prefer straightforward solutions
3. **Extensibility**: Easy to add new providers, tools, stages
4. **Performance**: Async-first, parallel execution, smart caching
5. **Developer Experience**: Clear documentation, type safety, good defaults
6. **User Experience**: Fast responses, graceful degradation, helpful errors

---

**Remember**: This is the root documentation. Always refer to module-specific `CLAUDE.md` files for detailed implementation guidance. The system is designed to be modular and extensible - understand the patterns before making changes.

**Key Architecture Notes**:
- Backend: FastAPI with async/await, modular pipeline system, multi-provider LLM support
- Frontend: Alpine.js with reactive state, modular TypeScript, declarative UI
- Deployment: Docker Compose for production, local development with hot reload
- Storage: ChromaDB (vector), ArangoDB (graph), filesystem (PDFs)
