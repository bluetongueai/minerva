# Minerva API

An AI-powered research tool API for processing, analyzing, and querying academic papers. Built with FastAPI, Minerva provides intelligent document retrieval, semantic search, and conversational interfaces for exploring research literature. Supports both direct PDF uploads and fetching papers from external sources like ArXiv.

## Features

- **Flexible Document Ingestion**: Upload PDFs directly or fetch papers from ArXiv
- **Semantic Search**: Vector-based document retrieval with ChromaDB
- **Knowledge Graph**: Citation networks and author relationships via ArangoDB
- **LLM Analysis**: Automated paper analysis with structured metadata extraction
- **Conversational Interface**: Chat with your research corpus using RAG
- **Multi-Provider LLM Support**: 15+ providers (OpenAI, Anthropic, Google, Cohere, Azure, Ollama, and more)
- **Hybrid Search**: Combines vector similarity with knowledge graph relationships
- **Query Expansion**: LLM-powered multi-query generation for better retrieval
- **Tool System**: 15 integrated tools for exploration and discovery
- **Pipeline Architecture**: Modular processing stages for document enrichment
- **Stateless Chat**: Client-managed conversation history with agent loop support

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

Create a `config.json` file (or use environment variables with `MINERVA_` prefix):

```json
{
  "llm": {
    "client": {
      "provider": "openai",
      "api_key": "your-api-key"
    },
    "completion": {
      "model": "gpt-4"
    }
  },
  "vector_store": {
    "persist_directory": "./data/chroma",
    "collection_name": "arxiv_papers"
  },
  "pdf_storage": {
    "base_path": "./data/pdfs"
  }
}
```

Or use environment variables:
```bash
export MINERVA_LLM__CLIENT__API_KEY="your-api-key"
export MINERVA_LLM__CLIENT__PROVIDER="openai"
export MINERVA_VECTOR_STORE__PERSIST_DIRECTORY="./data/chroma"
```

### Running the Server

```bash
# Start the API server
uv run api

# Or with uvicorn directly
uv run uvicorn src.api.main:app --reload
```

API will be available at `http://localhost:8000`

Documentation available at:
- Interactive docs: `http://localhost:8000/docs`
- OpenAPI spec: `http://localhost:8000/openapi.json`

## API Endpoints

All endpoints are under the `/api` prefix.

### Document Management (`/api/documents`)

- `POST /api/documents/` - Create document with optional pipeline processing
- `POST /api/documents/upload` - Upload PDF with permanent storage
- `POST /api/documents/batch` - Batch create multiple documents
- `GET /api/documents/` - List parent documents (excludes chunks)
- `GET /api/documents/{id}` - Get specific document
- `GET /api/documents/{id}/pdf` - Retrieve stored PDF file
- `PUT /api/documents/{id}` - Update document
- `DELETE /api/documents/{id}` - Delete document

### ArXiv Integration (`/api/documents/arxiv`)

- `POST /api/documents/arxiv/{arxiv_id}` - Fetch single paper by ArXiv ID
- `POST /api/documents/arxiv/search` - Search ArXiv and optionally fetch papers
- `POST /api/documents/arxiv/batch` - Batch fetch multiple papers by IDs

### Search & Retrieval (`/api/documents`)

- `POST /api/documents/search` - Hybrid search (vector + graph with query expansion)
- `POST /api/documents/search/metadata` - Metadata-based filtering

### Conversational Interface (`/api/chat`)

- `POST /api/chat/` - Chat with entire document index (stateless)
- `POST /api/chat/filtered` - Chat with metadata-filtered documents
- `POST /api/chat/paper/{arxiv_id}` - Chat about specific paper

### Health

- `GET /api/health` - System health check with dependency status

## Architecture

```
PDF/ArXiv → Extraction → Pipeline (3 parallel paths):
    ├─→ Chunking → Embedding → Vector DB (detailed search)
    ├─→ Summary → Embedding → Vector DB (paper-level search)
    └─→ Entity/Concept Extraction → Knowledge Graph

User Query → Query Expansion → Hybrid Search:
    ├─→ Vector Search (ChromaDB)
    └─→ Graph Search (ArangoDB)
         ↓
    Result Fusion (RRF/Weighted)
         ↓
    Chat Service → Agent Loop (optional) → Response
```

### Core Components

- **Storage Engine**: PDF extraction, text chunking, embeddings, SHA256 deduplication
- **Vector Store**: ChromaDB for semantic search (collection: `arxiv_papers`)
- **Knowledge Graph**: ArangoDB for citations, concepts, and author relationships
- **Hybrid Search**: Query expansion + parallel vector/graph search + result fusion
- **Pipeline System**: Modular processing stages with fork/parallel/conditional support
- **LLM Clients**: Multi-provider abstraction (15+ providers via LiteLLM)
- **Chat Service**: Stateless RAG with token-budgeted context and agent loop
- **Tools Framework**: 15 tools for agent-based exploration (5 vector + 8 graph + 2 external)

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

Minerva includes 15 integrated tools for intelligent exploration (enabled by default):

**Vector Store Tools (5)**:
- SearchTool: Hybrid search with vector + graph fusion
- GetDocumentTool: Retrieve specific documents
- ListDocumentsTool: List and filter documents
- MetadataSearchTool: Query by metadata fields
- UpdateDocumentTool: Modify document metadata

**Knowledge Graph Tools (8)**:
- GetCitationsTool: Find papers citing or cited by a paper
- GetRelatedPapersTool: Discover related papers via citations/concepts
- FindCitationPathTool: Trace citation paths between papers
- GetConceptPapersTool: Find papers by concept/topic
- GetPapersByAuthorTool: Query papers by author
- GetConceptGraphTool: Explore concept relationships
- GetPaperResourcesTool: Get code repositories and datasets
- GetDatasetPapersTool: Find papers using specific datasets

**External Tools (2)**:
- FetchPaperTool: Fetch papers from ArXiv
- WebSearchTool: Search the web for additional context

Configure in `config.json` (default shown):
```json
{
  "tools": {
    "enabled": true,
    "max_iterations": 10,
    "parallel_execution": false
  }
}
```

## Configuration

Configuration priority (highest to lowest):
1. Environment variables (with `MINERVA_` prefix)
2. `config.json` file
3. Default values

Key configuration areas:
- **LLM**: Provider credentials (15+ supported), model selection, temperature
- **Vector Store**: ChromaDB paths, collection name (`arxiv_papers` default)
- **Graph Store**: ArangoDB connection settings
- **Text Chunking**: Strategies (recursive/semantic/token-based), sizes, overlaps
- **ArXiv Fetcher**: Rate limits, cache directories
- **Tools**: Enable/disable, max iterations, parallel execution
- **API Server**: Host, port, CORS, rate limiting
- **Hybrid Search**: Fusion method (RRF/weighted), weights, query expansion

Environment variable format uses double underscores for nesting:
```bash
MINERVA_LLM__CLIENT__API_KEY="sk-..."
MINERVA_VECTOR_STORE__COLLECTION_NAME="arxiv_papers"
```

## Use Cases

- **Literature Review**: Quickly explore and summarize research areas with hybrid search
- **Citation Analysis**: Trace paper relationships and influence through knowledge graph
- **Research Discovery**: Find relevant papers through semantic similarity and concept relationships
- **Paper Understanding**: Get structured LLM-generated analysis of complex papers
- **Code & Dataset Tracking**: Extract and query implementation resources
- **Conversational Querying**: Chat with your corpus using stateless RAG with agent tools
- **Concept Exploration**: Discover papers by technical concepts and author networks

## License

[Add your license here]

## Contributing

[Add contribution guidelines here]