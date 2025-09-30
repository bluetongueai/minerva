# Minerva API

An AI-powered research tool API for processing, analyzing, and querying academic papers. Built with FastAPI, Minerva provides intelligent document retrieval, semantic search, and conversational interfaces for exploring research literature. Supports both direct PDF uploads and fetching papers from external sources like ArXiv.

## Features

- **Flexible Document Ingestion**: Upload PDFs directly or fetch papers from ArXiv
- **Semantic Search**: Vector-based document retrieval with ChromaDB
- **Knowledge Graph**: Citation networks and author relationships via ArangoDB
- **LLM Analysis**: Automated paper analysis with structured metadata extraction
- **Conversational Interface**: Chat with your research corpus using RAG
- **Multi-Provider LLM Support**: OpenAI, Anthropic, Google, Cohere, Azure, and more
- **Tool System**: 12 integrated tools for exploration and discovery
- **Pipeline Architecture**: Modular processing stages for document enrichment

## Quick Start

### Prerequisites

- Python 3.13
- [UV package manager](https://github.com/astral-sh/uv)
- ChromaDB (vector storage)
- ArangoDB (optional, for knowledge graph features)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd minerva-api

# Install dependencies
uv sync
```

### Configuration

Create a `config.json` file (or use environment variables):

```json
{
  "llm": {
    "provider": "openai",
    "api_key": "your-api-key",
    "model": "gpt-4"
  },
  "storage": {
    "chroma_path": "./data/chroma",
    "pdf_storage_path": "./data/pdfs"
  }
}
```

### Running the Server

```bash
uv run uvicorn src.api.main:app --reload
```

API will be available at `http://localhost:8000`

## API Endpoints

### Document Management

- `POST /documents/upload` - Upload PDF documents
- `GET /documents` - List all documents
- `GET /documents/{id}` - Get specific document
- `DELETE /documents/{id}` - Delete document

### ArXiv Integration

- `POST /arxiv/fetch` - Fetch paper by ArXiv ID
- `POST /arxiv/search` - Search and fetch papers
- `POST /arxiv/batch` - Batch fetch multiple papers

### Search & Query

- `POST /api/documents/` - Semantic search with filters
- `POST /api/chat` - Conversational interface

### Health

- `GET /health` - System health check

## Architecture

```
PDF/ArXiv → Extraction → Chunking → Embedding → Vector DB
                ↓
         Entity Extraction → Knowledge Graph
                ↓
         LLM Analysis → Structured Metadata
```

### Core Components

- **Storage Engine**: PDF extraction, text chunking, embeddings
- **Vector Store**: ChromaDB for semantic search
- **Knowledge Graph**: ArangoDB for citations and relationships
- **Pipeline System**: Modular processing stages
- **LLM Clients**: Multi-provider abstraction layer
- **Tools Framework**: 12 tools for agent-based exploration

## Development

```bash
# Run tests
uv run pytest

# Code formatting
uv run black .

# Linting
uv run ruff check .

# Type checking
uv run mypy .

# Tests with coverage
uv run pytest --cov=src --cov-report=html
```

## Document Processing Pipeline

1. **Ingest**: Upload PDFs directly or fetch from sources like ArXiv
2. **Extract**: Parse PDF content with section classification
3. **Chunk**: Split text using configurable strategies
4. **Embed**: Generate vector embeddings
5. **Analyze**: LLM-based paper analysis
6. **Store**: Save in vector DB and knowledge graph
7. **Enrich**: Extract references, code links, datasets

## Tool System

Minerva includes 12 integrated tools for intelligent exploration:

**Vector Store Tools**:
- Search documents by semantic similarity
- Get/update document metadata
- List and filter documents

**Knowledge Graph Tools**:
- Find citation networks
- Discover related papers
- Trace citation paths
- Query papers by concept or author

**External Tools**:
- Fetch papers from ArXiv
- Web search for additional context

Enable tools in `config.json`:
```json
{
  "tools": {
    "enabled": true,
    "max_iterations": 10
  }
}
```

## Configuration

Configuration priority (highest to lowest):
1. Environment variables
2. `config.json` file
3. Default values

Key configuration areas:
- LLM provider credentials and models
- Vector store paths and settings
- Text chunking strategies
- ArXiv fetcher options
- Tool system settings
- API server configuration

## Use Cases

- **Literature Review**: Quickly explore and summarize research areas
- **Citation Analysis**: Trace paper relationships and influence
- **Research Discovery**: Find relevant papers through semantic search
- **Paper Understanding**: Get structured analysis of complex papers
- **Code & Dataset Tracking**: Extract implementation resources
- **Conversational Querying**: Ask questions about your research corpus

## License

[Add your license here]

## Contributing

[Add contribution guidelines here]