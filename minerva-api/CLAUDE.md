# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a FastAPI-based RAG (Retrieval-Augmented Generation) service for processing ArXiv academic papers with advanced knowledge graph and hybrid search capabilities. It provides REST APIs for document storage, management, and conversational interaction with indexed documents. The system extracts content from PDFs, chunks text, generates embeddings, stores them in a vector database, builds citation networks in a knowledge graph, and enables intelligent hybrid search combining semantic similarity with graph relationships.

**For detailed module-specific documentation, see:**
- Storage: `src/storage/CLAUDE.md` - Vector DB, graph DB, PDF storage, extraction
- Pipeline: `src/pipeline/CLAUDE.md` - Processing stages, pipelines, entity extraction
- Search: `src/search/CLAUDE.md` - Hybrid search, query expansion, fusion algorithms
- Clients: `src/clients/CLAUDE.md` - LLM providers, embeddings, structured output
- Chat: `src/chat/CLAUDE.md` - Conversational RAG, agent loop, tool execution
- Tools: `src/tools/CLAUDE.md` - 15 tools for vector store, graph, and external operations
- API: `src/api/CLAUDE.md` - REST endpoints, middleware, services

## Development Commands

```bash
# Install dependencies
uv sync

# Run the FastAPI server
uv run uvicorn src.api.main:app --reload

# Run tests
uv run pytest

# Code formatting
uv run black .

# Linting
uv run ruff check .
uv run ruff check --fix .  # Auto-fix issues

# Type checking
uv run mypy .

# Run individual test (when tests exist)
uv run pytest path/to/test_file.py::test_function

# Run tests with coverage
uv run pytest --cov=src --cov-report=html

# Run tests for specific module
uv run pytest tests/storage/ -v
```

## Architecture

The system is built around multiple integrated architectural patterns:

### 1. Storage Engine (RAG Pipeline)
```
PDF → PDFExtractor → TextChunker → DocumentEmbedder → ChromaDBStore → Vector DB
                                                           ↓
                                                    ArangoDBGraphStore → Knowledge Graph
```

### 2. Hybrid Search System (Intelligent Retrieval)
```
User Query
    ↓
QueryExpansionService (LLM-based multi-query generation)
    ↓
QueryClassifier (semantic/relational/hybrid routing)
    ↓
Parallel Execution:
    ├─→ Vector Search (ChromaDB)
    └─→ Graph Search (ArangoDB - citations, concepts, authors)
    ↓
ResultFusion (RRF or Weighted)
    ↓
Quality Filtering (bibliography detection)
    ↓
Ranked Results with Source Attribution
```

### 3. Processing Pipeline (Document Enrichment)
```
Paper → ForkStage (3 parallel paths):
    ├─→ Path 1: Chunk → Embed → Ingest (detailed search)
    ├─→ Path 2: Summary → Embed → Ingest (paper-level search)
    └─→ Path 3: Entity/Concept/Reference/Dataset/Code Extraction → GraphIngest
```

### 4. Analysis Pipeline (Paper Understanding)
```
Paper → SummaryStage (LLM Analysis) → Summary (Structured Metadata)
```

### 5. Fetching Pipeline (ArXiv Integration)
```
ArXiv API → FetchArxivStage → PDF Download → PDFStorage → Default Pipeline Processing
```

### 6. Conversational AI (Agent-Based Chat)
```
User Query → ConversationService
    ↓
Hybrid Search for Context Retrieval
    ↓
Token-Budgeted Context Window Construction
    ↓
Agent Loop (if tools enabled):
    ├─→ LLM with Tool Schemas
    ├─→ Tool Execution via ToolRegistry (15 tools)
    ├─→ Result Feedback to LLM
    └─→ Iterate until completion or max iterations
    ↓
Final Response with Sources and Token Stats
```

### Core Components

#### Storage Module (`src/storage/`) - See `src/storage/CLAUDE.md`
- **PDFExtractor**: Plain text extraction from PDFs with metadata
- **TextChunker**: 3 strategies (recursive, semantic, token-based) with configurable sizes/overlaps
- **DocumentEmbedder**: Multi-provider embeddings with batch processing and token tracking
- **ChromaDBStore**: Vector DB with repository pattern, multiple distance metrics, metadata filtering
- **PDFStorage**: Content-based deduplication (SHA256), organized subdirectories (arxiv/, uploads/)
- **ArangoDBGraphStore**: Knowledge graph with 6 node types, 11 edge types, citation networks, concept relationships

#### Search Module (`src/search/`) - See `src/search/CLAUDE.md`
- **HybridSearchService**: Main service combining vector + graph with query expansion and fusion
- **QueryExpansionService**: LLM-powered multi-query generation with weights and reasoning
- **QueryClassifier**: Automatic routing (semantic/relational/hybrid) via keyword and pattern matching
- **ResultFusion**: RRF (Reciprocal Rank Fusion) and weighted fusion algorithms
- **Quality Filtering**: Bibliography detection, substantive content checks, reference density analysis
- **Title Matching**: Graph search supports paper identification by quoted titles and paper mentions

#### Pipeline System (`src/pipeline/`) - See `src/pipeline/CLAUDE.md`
- **Pipeline**: Sequential stage orchestration with context sharing
- **Stage Types**: ConditionalStage, ParallelStage, ForkStage, LambdaStage for complex workflows
- **Processing Stages**: ChunkStage, EmbedStage, IngestStage (idempotent upsert), SummaryStage
- **Extraction Stages**: ReferenceExtractionStage, CodeExtractionStage, DatasetExtractionStage, ConceptExtractionStage, EntityExtractionStage (all LLM-powered with structured output)
- **Graph Stages**: GraphIngestStage builds citation networks, concept graphs, author relationships
- **Default Pipeline**: ForkStage with 3 parallel paths (chunks, summaries, knowledge graph)

#### LLM Clients (`src/clients/`) - See `src/clients/CLAUDE.md`
- **BaseLLMClient**: LiteLLM-based foundation with complete(), complete_structured(), embed()
- **Provider Support**: 15+ providers (OpenAI, Anthropic, Google, Cohere, Azure, Bedrock, Vertex, Groq, DeepSeek, Mistral, Together, Replicate, HuggingFace, Ollama, LMStudio, LlamaCpp, OpenAI Compatible)
- **Structured Output**: Pydantic schema-based with automatic retry on validation errors (max 3 retries)
- **Tool Calling**: Extracts tool_calls from responses with id, type, function details
- **Factory Pattern**: Automatic provider detection from URLs, environment variables, or explicit config
- **LocalLLMClient**: Dynamic model discovery for Ollama with list_available_models()

#### Chat Module (`src/chat/`) - See `src/chat/CLAUDE.md`
- **ConversationService**: Stateless RAG with hybrid search integration and optional agent loop
- **Stateless Architecture**: Client manages full conversation history, no server-side persistence
- **Agent Loop**: Iterative tool execution with ToolRegistry (max 10 iterations default)
- **Focus Document**: Optional 1.3x relevance boost for chunks from specific paper
- **Token Management**: Token-budgeted context window with tiktoken, configurable max (3000 default)
- **Context Builder**: Multi-strategy context formatting with document truncation
- **Source Attribution**: Tracks vector rank, graph rank, fusion source, relevance scores

#### Tools Module (`src/tools/`) - See `src/tools/CLAUDE.md`
- **Tool Registry**: Central management with automatic initialization and dynamic tool execution
- **15 Tools Total**:
  - Vector Store (5): SearchTool (hybrid search integration), GetDocumentTool, ListDocumentsTool, MetadataSearchTool, UpdateDocumentTool
  - Knowledge Graph (8): GetCitationsTool, GetRelatedPapersTool, FindCitationPathTool, GetConceptPapersTool, GetPapersByAuthorTool, GetConceptGraphTool, GetPaperResourcesTool, GetDatasetPapersTool
  - External (2): FetchPaperTool, WebSearchTool
- **Parameter Validation**: Type checking, range validation, length validation, enum validation
- **JSON Schema**: OpenAI function calling compatible schemas for all tools
- **Paper ID Normalization**: Automatic handling of _summary suffix for graph queries
- **Configurable**: `config.tools.enabled = True` (default), `max_iterations = 10`, `parallel_execution = False`

#### API Server (`src/api/`) - See `src/api/CLAUDE.md`
- **REST Endpoints**: Document CRUD, ArXiv fetching, search, chat (all under `/api/`)
- **Middleware Stack**: CORS, GZIP compression, request ID tracking, logging, global exception handling
- **Services**: DocumentService (CRUD + pipeline), SearchService (hybrid search wrapper)
- **PDF Storage Integration**: Upload with permanent storage, deduplication, PDF retrieval endpoint
- **Stateless Chat**: All chat endpoints require full conversation history from client
- **Health Checks**: `/api/health` checks ChromaDB and LLM connectivity
- **Batch Operations**: Parallel processing via asyncio.gather() for multiple documents/papers

### Data Flow

1. ArXiv papers can be fetched directly via API or PDFs uploaded manually
2. Fetched/uploaded PDFs are stored in `data/pdfs/`
3. Processed documents cached in `data/processed/`
4. ChromaDB persists embeddings (configurable location)
5. ArangoDB stores knowledge graph (papers, citations, authors, concepts)
6. Pipeline stages enrich documents with metadata and extract entities
7. API endpoints expose functionality to clients
8. Tools enable agent-based exploration of both vector store and graph

## Key Design Patterns

1. **Repository Pattern**: ChromaDBStore implements DataRepository interface
2. **Dependency Injection**: FastAPI dependency system with singletons
3. **Pipeline Architecture**: Modular stages with clear contracts
4. **Configuration-Driven**: Extensive use of config objects for flexibility
5. **Async-First**: All processing stages support async operations
6. **Factory Pattern**: LLM client creation and provider detection
7. **Fetcher Pattern**: Dedicated fetcher classes for external data sources (ArxivFetcher)

## Important Implementation Notes

- The project uses **UV package manager** (not pip) - always use `uv run` for commands
- **Python 3.13** is required (specified in `.python-version`)
- Storage module has comprehensive documentation in `src/storage/CLAUDE.md`
- Pipeline system has detailed documentation in `src/pipeline/CLAUDE.md`
- API module has documentation in `src/api/CLAUDE.md`
- Clients module has documentation in `src/clients/CLAUDE.md`
- Chat module has documentation in `src/chat/CLAUDE.md`
- Tools module has documentation in `src/tools/CLAUDE.md`
- Batch processing is implemented for efficiency with large document sets
- Multiple chunking strategies can be configured based on use case
- ChromaDB is used as the vector database with metadata filtering support
- PDFStorage provides unified storage for all PDFs in `data/pdfs/`

## Document Types

### Base Document
- `id`: Unique identifier
- `content`: Text content
- `metadata`: Flexible metadata dictionary
- `embedding`: Vector representation

### Paper (extends Document)
Located in `src/types/documents/paper.py`. Represents an academic paper with metadata.
- `arxiv_id`: ArXiv paper identifier
- `title`, `authors`, `abstract`: Paper metadata
- `categories`: Subject classifications
- `code_links`: Extracted code repositories
- `dataset_links`: Referenced datasets
- `references`: Bibliographic citations
- `pdf_path`: Local path to downloaded PDF (when fetched)

### PaperOverview (extends Document)
Located in `src/types/documents/overview.py`. Structured analysis generated by AnalyzeStage from Paper documents.
- **Core Metadata**: `title`, `authors`, `publication_date`, `arxiv_id`, `doi`, `categories`
- **Content Analysis**: `abstract`, `tldr`, `key_concepts`, `main_contributions`
- **Technical Details**: `methodology`, `datasets_used`, `models_architectures`, `evaluation_metrics`, `results_summary`
- **Relationships**: `related_works`, `citations_to`, `builds_upon`
- **Resources**: `code_repositories`, `supplementary_materials`
- **Impact**: `novelty_score`, `reproducibility_score`, `practical_applicability`
- **Quality Indicators**: `confidence_score`, `clarity_score`
- **Extraction Metadata**: `extraction_timestamp`, `llm_model_used`, `prompt_version`

## Configuration Structure

Key configuration areas:
- **TextChunkingConfig**: Chunking strategies, sizes, overlaps
- **VectorStoreConfig**: ChromaDB settings, collection names
- **EmbeddingConfig**: Model selection, batch sizes
- **LLMClientConfig**: Provider credentials and endpoints
- **APIConfig**: Server settings, CORS, authentication
- **ArxivConfig**: ArXiv fetcher settings, cache directories, rate limits
- **ToolsConfig**: Tool system configuration (enabled, max_iterations, parallel_execution)

Configuration loads from (in precedence order):
1. Environment variables (highest)
2. JSON config files
3. Default values (lowest)

## API Endpoints

All endpoints are under `/api/` prefix. See `src/api/CLAUDE.md` for complete details.

### Document Management (`/api/documents`)
- `POST /api/documents/` - Create document with optional pipeline processing
- `GET /api/documents/` - List documents (filters chunks, deduplicates by arxiv_id/filename)
- `GET /api/documents/{id}` - Retrieve specific document
- `PUT /api/documents/{id}` - Update document
- `DELETE /api/documents/{id}` - Delete document
- `POST /api/documents/batch` - Batch create multiple documents
- `POST /api/documents/upload` - Upload PDF with permanent storage and processing
- `GET /api/documents/{id}/pdf` - Retrieve stored PDF file for rendering

### ArXiv Integration (`/api/documents/arxiv`)
- `POST /api/documents/arxiv/{arxiv_id}` - Fetch single paper by ArXiv ID
- `POST /api/documents/arxiv/search` - Search and fetch papers from ArXiv
- `POST /api/documents/arxiv/batch` - Batch fetch multiple papers by IDs

### Search & Retrieval (`/api/documents`)
- `POST /api/documents/search` - Hybrid search (vector + graph fusion with automatic query classification)
- `POST /api/documents/search/metadata` - Metadata-based filtering

### Conversational Interface (`/api/chat`)
- `POST /api/chat/` - Chat with entire index (stateless, hybrid search, optional agent loop)
- `POST /api/chat/filtered` - Chat with metadata-filtered documents
- `POST /api/chat/paper/{arxiv_id}` - Chat about specific paper

### Health
- `GET /api/health` - Service health with dependency status (ChromaDB, LLM)

## Current State & Key Features

### Fully Implemented Systems

**Storage & Retrieval**:
- ✅ ChromaDB vector store with multiple distance metrics and metadata filtering
- ✅ ArangoDB knowledge graph with 6 node types and 11 edge types
- ✅ PDFStorage with SHA256 deduplication and organized subdirectories
- ✅ Plain text PDF extraction with metadata
- ✅ 3 chunking strategies (recursive, semantic, token-based)
- ✅ Multi-provider embeddings (15+ LLM providers via LiteLLM)

**Hybrid Search System**:
- ✅ HybridSearchService combining vector + graph retrieval
- ✅ QueryExpansionService with LLM-based multi-query generation
- ✅ Automatic query classification (semantic/relational/hybrid)
- ✅ Result fusion algorithms (RRF, weighted)
- ✅ Quality filtering (bibliography detection, substantive content checks)
- ✅ Title matching in graph queries (not just ArXiv IDs)
- ✅ Parallel execution of vector and graph searches

**Processing Pipeline**:
- ✅ Pipeline framework with 4 stage types (Conditional, Parallel, Fork, Lambda)
- ✅ Default 3-path fork: chunks, summaries, knowledge graph
- ✅ 8 processing stages (Chunk, Embed, Ingest, Summary, 5 extraction stages)
- ✅ LLM-powered extraction with structured output (references, code, datasets, concepts, entities)
- ✅ GraphIngestStage for building citation networks and concept relationships
- ✅ Idempotent upsert in IngestStage for safe reprocessing

**LLM Integration**:
- ✅ BaseLLMClient with complete(), complete_structured(), embed()
- ✅ 15+ provider support (OpenAI, Anthropic, Google, Cohere, Azure, Bedrock, Vertex, Groq, DeepSeek, Mistral, Together, Replicate, HuggingFace, Ollama, LMStudio, LlamaCpp, OpenAI Compatible)
- ✅ Structured output with Pydantic schemas and auto-retry on validation errors
- ✅ Tool calling extraction from LLM responses
- ✅ Factory pattern with automatic provider detection
- ✅ Dynamic model discovery for Ollama

**Conversational AI**:
- ✅ Stateless ConversationService (client manages history)
- ✅ Hybrid search integration for context retrieval
- ✅ Token-budgeted context windows with tiktoken
- ✅ Agent loop with iterative tool execution (max 10 iterations)
- ✅ Focus document feature with 1.3x relevance boost
- ✅ Source attribution (vector rank, graph rank, fusion source)

**Tools Framework** (15 tools):
- ✅ Vector Store (5): SearchTool, GetDocumentTool, ListDocumentsTool, MetadataSearchTool, UpdateDocumentTool
- ✅ Knowledge Graph (8): GetCitationsTool, GetRelatedPapersTool, FindCitationPathTool, GetConceptPapersTool, GetPapersByAuthorTool, GetConceptGraphTool, GetPaperResourcesTool, GetDatasetPapersTool
- ✅ External (2): FetchPaperTool, WebSearchTool
- ✅ JSON schema generation for OpenAI function calling
- ✅ Parameter validation (type, range, length, enum)
- ✅ Full integration with chat service agent loop

**REST API**:
- ✅ FastAPI with complete middleware stack (CORS, compression, logging, request tracking)
- ✅ Document CRUD operations with pipeline integration
- ✅ ArXiv fetching endpoints (single, batch, search)
- ✅ Hybrid search endpoint
- ✅ Stateless chat endpoints (index, filtered, paper-specific)
- ✅ PDF upload with permanent storage
- ✅ PDF retrieval endpoint for rendering
- ✅ Health checks for ChromaDB and LLM
- ✅ Batch operations with parallel processing

### Configuration
- ✅ Pydantic-based configuration with validation
- ✅ Environment variable support with `MINERVA_` prefix
- ✅ JSON config file support
- ✅ Multi-level precedence (env vars → config files → defaults)

### Testing & Quality
- ✅ Structured logging (INFO, DEBUG, TRACE) via Loguru
- ✅ Request tracking with X-Request-ID
- ✅ Global exception handling with structured ErrorResponse
- ✅ Token usage tracking across all LLM operations

## Important Implementation Notes & Gotchas

### Critical Facts
1. **UV Package Manager**: Use `uv run` for all commands, NOT `pip` or `python`
   - Run bins: `uv run bin/script-name` (NOT `uv run python bin/script-name`)
   - Run API: `uv run api`

2. **Python Version**: Python 3.13 required (specified in `.python-version`)

3. **ChromaDB Collection**: Default collection name is `arxiv_papers` (NOT "documents")
   - Access via `config.vector_store.collection_name`

4. **Environment Variables**: Prefix is `MINERVA_` with double underscores for nesting
   - Example: `MINERVA_LLM__CLIENT__API_KEY`

5. **Stateless Chat**: No server-side conversation history
   - Client must send complete conversation history with each request
   - Each request is independent

6. **Tools Enabled by Default**: `config.tools.enabled = True` (max_iterations: 10)
   - Agent loop runs when tools are enabled
   - 15 tools available across vector store, graph, and external operations

7. **PDF Storage**: Permanent storage in `data/pdfs/` with deduplication
   - Organized into `arxiv/` and `uploads/` subdirectories
   - SHA256 hashing prevents duplicates

8. **Document Types**: All stored uniformly in ChromaDB as `Document`
   - Paper-specific fields (arxiv_id, authors, categories) in metadata
   - DocumentService creates Paper objects for pipeline compatibility
   - After chunking, everything becomes Document with paper metadata

### Common Mistakes to Avoid
1. ❌ Running bins with `python`: Use `uv run bin/script-name`
2. ❌ Looking for collection "documents": It's `arxiv_papers`
3. ❌ Using wrong env prefix: Must be `MINERVA_`
4. ❌ Expecting server-side chat history: It's stateless
5. ❌ Assuming tools are disabled: They're enabled by default
6. ❌ Not passing LLM client to pipeline: Required for extraction stages
7. ❌ Forgetting graph_store in context: Required for graph stages

### Module Documentation Map
- **Storage**: `src/storage/CLAUDE.md` - Vector DB, graph DB, PDF storage, extraction (428 lines)
- **Search**: `src/search/CLAUDE.md` - Hybrid search, query expansion, fusion (769 lines)
- **Pipeline**: `src/pipeline/CLAUDE.md` - Processing stages, pipelines, entities (506 lines)
- **Clients**: `src/clients/CLAUDE.md` - LLM providers, embeddings, structured output (351 lines)
- **Chat**: `src/chat/CLAUDE.md` - Conversational RAG, agent loop, tools (543 lines)
- **Tools**: `src/tools/CLAUDE.md` - 15 tools, registry, schemas (528 lines)
- **API**: `src/api/CLAUDE.md` - REST endpoints, middleware, services (469 lines)

### Performance Characteristics
- **Vector Search**: ~50-200ms (index size dependent)
- **Graph Search**: ~100-500ms (traversal depth dependent)
- **Query Expansion**: ~200-500ms (LLM call)
- **Hybrid Search**: ~500-1000ms (expansion + parallel searches + fusion)
- **Agent Loop**: Variable (depends on tool execution and iterations)

### Default Configuration Values
- Max context tokens: 3000 (range: 100-10000)
- Max context documents: 5 (range: 1-20)
- Temperature: 0.7 (range: 0.0-2.0)
- Fusion method: "rrf" (Reciprocal Rank Fusion)
- Vector weight: 0.6, Graph weight: 0.4
- Query expansion enabled: True
- Max expanded queries: 5
- Tool max iterations: 10
- Focus boost multiplier: 1.3x
