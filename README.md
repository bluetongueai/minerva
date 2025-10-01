# Minerva

A full-stack research intelligence system for exploring and understanding academic papers through semantic search, conversational AI, and knowledge graphs.

## Features

- **Semantic Search**: Vector-based similarity search using ChromaDB
- **Knowledge Graphs**: Citation networks and relationships via ArangoDB
- **Hybrid Search**: Combines vector and graph retrieval with automatic query classification
- **Conversational RAG**: Chat with your research corpus using 15+ LLM providers
- **Agent System**: 12 tools for complex queries (citations, authors, concepts, web search)
- **ArXiv Integration**: Fetch, process, and analyze papers from ArXiv
- **PDF Management**: Permanent storage with deduplication and in-browser viewing
- **Document Pipeline**: Modular processing stages (chunking, embedding, entity extraction)

## Quick Start

### Docker Deployment (Recommended)

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Access the application
# UI: http://localhost
# API: http://localhost:8000
# ArangoDB: http://localhost:8529
```

### Local Development

**Prerequisites:**
- Python 3.13+
- Node.js 18+
- UV package manager

**Backend:**
```bash
cd minerva-api
uv sync
uv run api
```

**Frontend:**
```bash
cd minerva-ui
npm install
npm run dev
```

## Architecture

```
User Query → REST API → Hybrid Search (Vector + Graph) → RAG + Agents → Response
```

### Tech Stack

**Backend:**
- FastAPI (Python 3.13)
- ChromaDB (vector storage)
- ArangoDB (knowledge graph)
- Multi-provider LLM support (OpenAI, Anthropic, Ollama, etc.)

**Frontend:**
- Alpine.js + TypeScript
- Tailwind CSS + Shoelace components
- PDF.js for document viewing
- Vite build system

## Configuration

Set environment variables with `MINERVA_` prefix:

```bash
# LLM Provider
export MINERVA_LLM__CLIENT__API_KEY=sk-...
export MINERVA_LLM__CLIENT__PROVIDER=openai

# Database
export MINERVA_VECTOR_STORE__COLLECTION_NAME=arxiv_papers
export MINERVA_GRAPH_STORE__HOST=localhost
export MINERVA_GRAPH_STORE__PASSWORD=changeme
```

Or use `config.json` in the project root.

## Key API Endpoints

- `POST /api/documents/arxiv/{arxiv_id}` - Fetch ArXiv paper
- `POST /api/chat/filtered` - Chat with filtered documents
- `POST /api/documents/search` - Hybrid search
- `GET /api/documents/{id}/pdf` - Retrieve PDF
- `GET /api/health` - Service health check

## Development

**Backend:**
```bash
# Run bins
uv run bin/reprocess-all

# Format and lint
uv run black .
uv run ruff check --fix .

# Tests
uv run pytest
```

**Frontend:**
```bash
# Development server
npm run dev

# Production build
npm run build
```

## Project Structure

```
minerva/
├── minerva-api/          # FastAPI backend
│   ├── src/
│   │   ├── api/         # REST endpoints
│   │   ├── chat/        # RAG system
│   │   ├── clients/     # LLM providers
│   │   ├── pipeline/    # Document processing
│   │   ├── search/      # Hybrid search
│   │   ├── storage/     # Vector/graph/PDF storage
│   │   └── tools/       # Agent tools
│   └── data/            # Persistent storage
├── minerva-ui/          # Alpine.js frontend
│   └── src/
├── docker-compose.yml   # Service orchestration
└── nginx.conf          # Production web server
```

## Documentation

Detailed documentation available in `CLAUDE.md` files:

- `/CLAUDE.md` - Project overview
- `/minerva-api/CLAUDE.md` - Backend architecture
- `/minerva-ui/CLAUDE.md` - Frontend architecture
- `/minerva-api/src/*/CLAUDE.md` - Module-specific docs

## Contributing

1. Follow existing code patterns
2. Add tests for new features
3. Run linters before committing
4. Update relevant `CLAUDE.md` documentation

## License

See LICENSE file for details.
