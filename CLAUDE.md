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

The system is built around two main architectural patterns:

### 1. Storage Engine (RAG Pipeline)
```
PDF → PDFExtractor → TextChunker → DocumentEmbedder → ChromaDBStore → Vector DB
```

### 2. Processing Pipeline (Document Enrichment)
```
Documents → ReferenceExtraction → CodeExtraction → DatasetExtraction → Storage
```

### 3. Fetching Pipeline (ArXiv Integration)
```
ArXiv API → FetchArxivStage → PDF Download → PDFStorage → Pipeline Processing
```

### Core Components

#### Storage Module (`src/storage/`)
- **PDFExtractor**: Extracts structured content from PDFs with section classification
- **TextChunker**: Splits documents using various strategies (recursive, semantic, token-based)
- **DocumentEmbedder**: Generates embeddings via multiple LLM providers
- **ChromaDBStore**: Manages vector storage and retrieval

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
- Specialized stages for extracting references, code links, and datasets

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

### Data Flow

1. ArXiv papers can be fetched directly via API or PDFs uploaded manually
2. Fetched/uploaded PDFs are stored in `data/pdfs/`
3. Processed documents cached in `data/processed/`
4. ChromaDB persists embeddings (configurable location)
5. Pipeline stages enrich documents with metadata
6. API endpoints expose functionality to clients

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

### ArxivDocument (extends Document)
- `arxiv_id`: ArXiv paper identifier
- `title`, `authors`, `abstract`: Paper metadata
- `categories`: Subject classifications
- `code_links`: Extracted code repositories
- `dataset_links`: Referenced datasets
- `references`: Bibliographic citations
- `pdf_path`: Local path to downloaded PDF (when fetched)

## Configuration Structure

Key configuration areas:
- **TextChunkingConfig**: Chunking strategies, sizes, overlaps
- **VectorStoreConfig**: ChromaDB settings, collection names
- **EmbeddingConfig**: Model selection, batch sizes
- **LLMClientConfig**: Provider credentials and endpoints
- **APIConfig**: Server settings, CORS, authentication
- **ArxivConfig**: ArXiv fetcher settings, cache directories, rate limits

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
- `POST /search`: Semantic search across documents
- `GET /chunks/{id}`: Get specific chunk

### Conversational Interface
- `POST /chat`: Chat with documents
- `GET /conversations`: List conversations
- `GET /conversations/{id}/messages`: Get conversation history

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
