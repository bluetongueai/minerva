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

### Core Components

#### Storage Module (`src/storage/`)
- **PDFExtractor**: Extracts structured content from PDFs with section classification
- **TextChunker**: Splits documents using various strategies (recursive, semantic, token-based)
- **DocumentEmbedder**: Generates embeddings via multiple LLM providers
- **ChromaDBStore**: Manages vector storage and retrieval

#### Pipeline System (`src/pipeline/`)
- **Pipeline**: Orchestrates sequential processing stages
- **PipelineStage**: Base class for processing stages
- **PipelineBuilder**: Fluent builder for pipeline construction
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

1. PDFs are stored in `data/pdfs/`
2. Processed documents cached in `data/processed/`
3. ChromaDB persists embeddings (configurable location)
4. Pipeline stages enrich documents with metadata
5. API endpoints expose functionality to clients

## Key Design Patterns

1. **Repository Pattern**: ChromaDBStore implements DataRepository interface
2. **Dependency Injection**: FastAPI dependency system with singletons
3. **Pipeline Architecture**: Modular stages with clear contracts
4. **Configuration-Driven**: Extensive use of config objects for flexibility
5. **Async-First**: All processing stages support async operations
6. **Factory Pattern**: LLM client creation and provider detection

## Important Implementation Notes

- The project uses **UV package manager** (not pip) - always use `uv run` for commands
- **Python 3.13** is required (specified in `.python-version`)
- Storage module has comprehensive documentation in `src/storage/CLAUDE.md`
- Pipeline system has detailed documentation in `src/pipeline/CLAUDE.md`
- API module has documentation in `src/api/CLAUDE.md`
- Clients module has documentation in `src/clients/CLAUDE.md`
- Batch processing is implemented for efficiency with large document sets
- Multiple chunking strategies can be configured based on use case
- ChromaDB is used as the vector database with metadata filtering support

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

## Configuration Structure

Key configuration areas:
- **TextChunkingConfig**: Chunking strategies, sizes, overlaps
- **VectorStoreConfig**: ChromaDB settings, collection names
- **EmbeddingConfig**: Model selection, batch sizes
- **LLMClientConfig**: Provider credentials and endpoints
- **APIConfig**: Server settings, CORS, authentication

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

### To Be Implemented
- Test coverage for all modules
- WebSocket support for streaming chat
- API client SDK
- Full authentication and authorization

## Testing Strategy

When writing tests:
- Mock LLM clients for embedding tests
- Use in-memory ChromaDB for integration tests
- Test async operations with pytest-asyncio
- Verify pipeline stage isolation
- Test configuration loading and validation