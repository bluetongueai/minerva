# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a FastAPI-based RAG (Retrieval-Augmented Generation) service for processing ArXiv academic papers. It provides REST APIs for document storage, management, and conversational interaction with indexed documents. The system extracts content from PDFs, chunks text, generates embeddings, and stores them in a vector database for semantic search and retrieval.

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

The system is built around multiple architectural patterns:

### 1. Storage Engine (RAG Pipeline)
```
PDF → PDFExtractor → TextChunker → DocumentEmbedder → ChromaDBStore → Vector DB
```

### 2. Processing Pipeline (Document Enrichment)
```
Documents → ReferenceExtraction → CodeExtraction → DatasetExtraction → Storage
```

### 3. Analysis Pipeline (Paper Understanding)
```
Paper → AnalyzeStage (LLM Analysis) → PaperOverview (Structured Metadata)
```

### 4. Fetching Pipeline (ArXiv Integration)
```
ArXiv API → FetchArxivStage → PDF Download → PDFStorage → Pipeline Processing
```

### 5. Knowledge Graph Pipeline (Graph Construction)
```
Paper → EntityExtractionStage → GraphIngestStage → ArangoDBGraphStore → Knowledge Graph
```

### Core Components

#### Storage Module (`src/storage/`)
- **PDFExtractor**: Extracts structured content from PDFs with section classification
- **TextChunker**: Splits documents using various strategies (recursive, semantic, token-based)
- **DocumentEmbedder**: Generates embeddings via multiple LLM providers
- **ChromaDBStore**: Manages vector storage and retrieval
- **PDFStorage**: Unified PDF storage with deduplication and hash-based organization
- **ArangoDBGraphStore**: Knowledge graph management with citation networks, author relationships, and concept associations

#### Fetchers Module (`src/fetchers/`)
- **ArxivFetcher**: Downloads papers from ArXiv API
- Supports search by ID, author, title, category, keywords
- Automatic PDF download and caching
- Rate limiting and retry logic

#### Pipeline System (`src/pipeline/`)
- **Pipeline**: Orchestrates sequential processing stages
- **PipelineStage**: Base class for processing stages
- **PipelineBuilder**: Fluent builder for pipeline construction
- **FetchArxivStage**: Downloads papers from ArXiv with PDF storage
- **ChunkStage**: Splits documents into chunks for processing
- **EmbedStage**: Generates embeddings for documents
- **IngestStage**: Stores documents in vector database (assumes documents are chunked and embedded)
- **AnalyzeStage**: Uses LLMs to generate structured PaperOverview from Paper documents
- **Specialized extraction stages**: References, code links, and dataset extraction

#### LLM Clients (`src/clients/`)
- Multi-provider support (OpenAI, Anthropic, Google, Cohere, Azure, etc.)
- Unified interface via base client abstraction
- LiteLLM integration for provider compatibility

#### API Server (`src/api/`)
- FastAPI-based REST endpoints
- Document upload and management
- Conversational query interface
- Search and retrieval operations
- Middleware for logging, CORS, and request tracking

#### Tools Module (`src/tools/`)
- **Tool Registry**: Dynamic tool discovery and registration
- **Base Tool Framework**: Abstract base for creating new tools
- **Vector Store Tools** (5): SearchTool, GetDocumentTool, ListDocumentsTool, MetadataSearchTool, UpdateDocumentTool
- **Knowledge Graph Tools** (5): GetCitationsTool, GetRelatedPapersTool, FindCitationPathTool, GetConceptPapersTool, GetPapersByAuthorTool
- **External Tools** (2): FetchPaperTool, WebSearchTool
- JSON Schema generation for LLM function calling
- **FULLY INTEGRATED** with chat service for agentic workflows
- Agent loop implementation with tool execution and result feedback
- Configurable via `config.tools.enabled` (default: disabled)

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

### Document Management
- `POST /documents/upload`: Upload PDF documents
- `GET /documents`: List all documents
- `GET /documents/{id}`: Get specific document
- `DELETE /documents/{id}`: Delete document

### ArXiv Integration
- `POST /arxiv/fetch`: Fetch single paper by ArXiv ID
- `POST /arxiv/search`: Search and fetch papers from ArXiv
- `POST /arxiv/batch`: Batch fetch multiple papers by IDs

### Search & Retrieval
- `POST /api/documents/` (with SearchRequest): Semantic search across documents

### Conversational Interface
- `POST /api/chat`: Stateless chat with documents (client manages conversation history)

## Current State

### Implemented
- Core storage and processing modules
- LLM client implementations for 15+ providers
- Configuration system with validation
- Pipeline framework with specialized stages
- Document type definitions
- Logging infrastructure with request tracking
- FastAPI server with full middleware stack
- API endpoints for document management, search, and chat
- ArXiv paper fetching via official `arxiv` Python library
- Automatic PDF download and caching from ArXiv
- Pipeline stage for fetching papers (`FetchArxivStage`)
- PDFStorage for unified PDF management
- Stateless conversational chat system (client manages history)
- AnalyzeStage for generating structured PaperOverview documents via LLM analysis
- **Knowledge Graph System**:
  - ArangoDBGraphStore for graph database management
  - EntityExtractionStage for extracting authors, concepts, organizations
  - GraphIngestStage for building citation networks and relationships
  - Graph-based query capabilities (citations, related papers, citation paths)
- **Tools Framework** (12 tools total):
  - 5 Vector store tools (search, get, list, metadata search, update)
  - 5 Knowledge graph tools (citations, related papers, paths, concepts, authors)
  - 2 External tools (ArXiv fetch, web search)
- **Agent loop with tool calling**: Full integration of tools with chat service
- Tool execution with result feedback and iterative reasoning
- Configurable tool system (enable/disable, max iterations)
