# Storage Module Documentation

## Overview

The storage module implements a complete RAG (Retrieval-Augmented Generation) pipeline for processing academic PDF documents, particularly from ArXiv. It provides a modular, extensible architecture for extracting, chunking, embedding, and storing document content in a vector database.

## Architecture

```
PDF → PDFExtractor → Document → TextChunker → Chunks → DocumentEmbedder → ChromaDBStore → Vector DB
```

## Core Components

### PDFExtractor (`pdf_extractor.py`)

Extracts structured content from PDF files while preserving semantic structure.

**Key Features:**
- Section classification (abstract, introduction, conclusion, etc.)
- Formatting preservation (font size, bounding boxes)
- Metadata extraction with content-based fallbacks
- Structured markdown-like output

**Usage:**
```python
extractor = PDFExtractor(config)
document = extractor.extract_from_file("paper.pdf")
```

**Important Methods:**
- `extract_from_file()`: Main extraction entry point
- `_classify_section()`: Identifies section types using patterns and formatting
- `_build_structured_content()`: Assembles final structured document

### TextChunker (`text_chunker.py`)

Splits documents into optimally-sized chunks for embedding and retrieval.

**Chunking Strategies:**
- **Recursive**: Hierarchical splitting with configurable separators
- **Semantic**: Uses sentence embeddings to find semantic boundaries
- **Token**: Token-aware splitting for model context limits

**Configuration:**
```python
config = TextChunkingConfig(
    strategy="recursive",
    chunk_size=1000,
    chunk_overlap=200,
    separators=["\n\n", "\n", " ", ""]
)
chunker = TextChunker(config)
chunks = chunker.chunk_document(document)
```

**Key Methods:**
- `chunk_document()`: Single document chunking
- `chunk_documents()`: Batch processing
- `estimate_chunk_count()`: Pre-processing estimation

### DocumentEmbedder (`embedder.py`)

Generates embeddings using injected LLM clients with provider abstraction.

**Design Pattern:** Dependency injection with `LLMClient` interface

**Usage:**
```python
embedder = DocumentEmbedder(llm_client, config)
embedded_docs = await embedder.embed_documents(chunks)
```

**Key Features:**
- Provider-agnostic design
- Batch processing with configurable batch sizes
- Token usage tracking
- Conditional updates with force option

### ChromaDBStore (`chromadb_store.py`)

Vector database implementation using repository pattern.

**Key Features:**
- Implements `DataRepository` abstract interface
- Multiple distance metrics (cosine, L2, inner product)
- Rich search capabilities (text, embedding, metadata)
- Persistent and in-memory storage modes

**Usage:**
```python
store = ChromaDBStore(config)
await store.insert(documents)
results = await store.search(query="quantum computing", k=10)
```

**Important Methods:**
- `insert()`, `update()`, `delete()`: CRUD operations
- `search()`: Vector similarity search
- `search_by_metadata()`: Metadata filtering
- `upsert()`: Insert-or-update convenience

### PDFStorage (`pdf_storage.py`)

Unified PDF storage manager with deduplication and organization.

**Key Features:**
- Content-based deduplication using SHA256 hashing
- Automatic file organization and naming
- Hash-to-filename mapping for retrieval
- Support for both path and bytes input

**Usage:**
```python
pdf_storage = PDFStorage(base_dir="data/pdfs")

# Store PDF from path
stored_path = pdf_storage.store_pdf(
    pdf_path="/path/to/paper.pdf",
    arxiv_id="2301.00001"  # Optional identifier
)

# Store PDF from bytes
stored_path = pdf_storage.store_pdf_bytes(
    pdf_bytes=pdf_data,
    arxiv_id="2301.00001"
)

# Retrieve by hash
pdf_path = pdf_storage.get_pdf_path(content_hash="abc123...")
```

**Storage Structure:**
```
data/pdfs/
├── 2301.00001.pdf
├── 2301.00002.pdf
└── .hash_map.json  # Maps content hashes to filenames
```

**Important Methods:**
- `store_pdf()`: Store PDF from file path with deduplication
- `store_pdf_bytes()`: Store PDF from bytes
- `get_pdf_path()`: Retrieve PDF path by content hash
- `_compute_hash()`: Calculate SHA256 hash for deduplication

### ArangoDBGraphStore (`arangodb_store.py`)

Graph database implementation for knowledge graph management using ArangoDB.

**Key Features:**
- Multi-collection graph structure (papers, authors, concepts)
- Citation network tracking
- Authorship relationships
- Concept/topic associations
- Related paper discovery
- AQL query support for complex graph traversals

**Graph Schema:**
```
Collections (Nodes):
- papers: Paper documents with metadata
- authors: Author entities
- concepts: Technical concepts/topics

Edge Collections:
- cites: Citation relationships (paper → paper)
- authored_by: Authorship (paper → author)
- references_concept: Concept associations (paper → concept)
- related_to: Related papers (paper → paper)
```

**Usage:**
```python
from src.storage.arangodb_store import ArangoDBGraphStore
from src.config import GraphStoreConfig

# Initialize store
config = GraphStoreConfig(
    host="localhost",
    port=8529,
    database="minerva",
    username="root",
    password="changeme"
)
graph_store = ArangoDBGraphStore(config)
graph_store.connect()

# Insert paper with relationships
paper = Paper(arxiv_id="2301.00001", title="...", authors=["Author1"])
graph_store.insert_paper(paper)

# Query citations
citations = graph_store.get_citations("2301.00001", depth=2)

# Find papers by author
papers = graph_store.get_papers_by_author("Author1")

# Discover related papers by concepts
related = graph_store.get_papers_by_concept("transformer", limit=10)

# Find citation paths between papers
path = graph_store.find_citation_path("2301.00001", "2301.00002")
```

**Important Methods:**
- `connect()`: Establish database connection
- `ensure_collections()`: Create graph schema
- `insert_paper()`: Add paper node with all relationships
- `get_citations()`: Retrieve papers cited by a paper
- `get_papers_by_author()`: Find papers by author
- `get_papers_by_concept()`: Find papers by concept/topic
- `find_citation_path()`: Find shortest path between papers
- `get_related_papers()`: Find related papers by multiple criteria

## Data Models

### Document
```python
@dataclass
class Document:
    id: str                          # Unique identifier
    content: str                      # Text content
    metadata: Dict[str, Any]          # Flexible metadata
    embedding: Optional[List[float]]  # Vector representation
```

### PageSection
```python
@dataclass
class PageSection:
    text: str                         # Section text
    page_num: int                     # Page number
    bbox: Optional[Tuple[...]]        # Bounding box
    font_size: Optional[float]        # Font metrics
    section_type: str                 # Classification
```

### SearchResult
```python
@dataclass
class SearchResult:
    document: Document                # Retrieved document
    distance: float                   # Vector distance
    score: Optional[float]            # Similarity score
```

## Configuration

All components use Pydantic-based configuration from `src/config.py`:

### TextChunkingConfig
- `strategy`: "recursive" | "semantic" | "token"
- `chunk_size`: Maximum chunk size
- `chunk_overlap`: Overlap between chunks
- `separators`: Hierarchy of split points

### VectorStoreConfig
- `provider`: Storage backend (chromadb)
- `persist_directory`: Disk persistence location
- `collection_name`: Named collection
- `distance_metric`: Similarity metric

### EmbeddingConfig
- `model`: Embedding model name
- `batch_size`: Processing batch size
- `embedding_dim`: Vector dimensions

## Design Patterns

### 1. Repository Pattern
`ChromaDBStore` implements `DataRepository` interface for data access abstraction.

### 2. Dependency Injection
`DocumentEmbedder` accepts injected `LLMClient` for provider flexibility.

### 3. Pipeline Architecture
Components designed as pipeline stages with clear input/output contracts.

### 4. Configuration-Driven
Extensive use of configuration objects for runtime flexibility.

## Error Handling

- Comprehensive exception handling with structured logging
- Graceful degradation for missing embeddings
- Input validation at component boundaries
- Detailed error messages for debugging

## Logging

Structured logging at multiple levels:
- **TRACE**: Detailed debugging information
- **DEBUG**: Processing flow and statistics
- **INFO**: High-level operations
- **WARNING**: Recoverable issues
- **ERROR**: Operation failures

## Performance Considerations

- Batch processing for embeddings and database operations
- Async/await for concurrent processing
- Configurable chunk sizes and overlaps
- Token counting for context awareness

## Testing Considerations

When testing storage components:
1. Mock `LLMClient` for embedding tests
2. Use in-memory ChromaDB for integration tests
3. Provide sample PDFs for extraction tests
4. Verify chunk boundary preservation
5. Test error handling with malformed inputs

## Common Use Cases

### 1. Process a Single PDF
```python
extractor = PDFExtractor(config)
chunker = TextChunker(chunk_config)
embedder = DocumentEmbedder(llm_client, embed_config)
store = ChromaDBStore(store_config)

document = extractor.extract_from_file("paper.pdf")
chunks = chunker.chunk_document(document)
embedded = await embedder.embed_documents(chunks)
await store.insert(embedded)
```

### 2. Batch Process Multiple PDFs
```python
documents = []
for pdf_path in pdf_files:
    doc = extractor.extract_from_file(pdf_path)
    documents.append(doc)

all_chunks = chunker.chunk_documents(documents)
embedded = await embedder.embed_documents(all_chunks, batch_size=100)
await store.insert(embedded)
```

### 3. Search and Retrieve
```python
results = await store.search(
    query="machine learning optimization",
    k=10,
    metadata_filter={"section_type": "abstract"}
)
for result in results:
    print(f"Score: {result.score}, Content: {result.document.content[:200]}")
```

## Extension Points

1. **Custom Chunking Strategies**: Extend `TextChunker` with new strategies
2. **Alternative Vector Stores**: Implement `DataRepository` interface
3. **Document Processors**: Add pre/post-processing stages
4. **Metadata Extractors**: Enhance PDF metadata extraction
5. **Embedding Models**: Support new providers via `LLMClient`

## Dependencies

- **PyMuPDF**: PDF processing
- **LangChain**: Text splitting utilities
- **ChromaDB**: Vector database
- **Pydantic**: Configuration and validation
- **tiktoken**: Token counting

## Important Notes

- Always use dependency injection for testability
- Preserve document metadata through pipeline stages
- Log performance metrics for monitoring
- Handle edge cases (empty documents, missing embeddings)
- Configure appropriate chunk sizes for your use case
- Consider memory usage with large batch sizes