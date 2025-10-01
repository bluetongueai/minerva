# Storage Module Documentation

## Overview

The storage module implements a complete RAG (Retrieval-Augmented Generation) pipeline for processing academic PDF documents, particularly from ArXiv. It provides a modular, extensible architecture for extracting, chunking, embedding, and storing document content in a vector database.

## Architecture

```
PDF → PDFExtractor → Document → TextChunker → Chunks → DocumentEmbedder → ChromaDBStore → Vector DB
                                                                             ↓
                                                                    ArangoDBGraphStore → Knowledge Graph
```

## Core Components

### PDFExtractor (`pdf_extractor.py`)

Extracts plain text from PDF files with minimal sanitization.

**Key Features:**
- Simple text extraction from all pages
- Metadata extraction from PDF properties
- Basic text cleaning (whitespace normalization)
- No section classification (plain text output)

**Usage:**
```python
extractor = PDFExtractor()
document = extractor.extract_from_file("paper.pdf")
```

**Important Methods:**
- `extract_from_file()`: Main extraction entry point
- `_extract_metadata()`: Extracts PDF metadata (title, author, etc.)
- `_extract_text()`: Extracts plain text from all pages with sanitization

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
- Organized subdirectories for different sources (arxiv/, uploads/)
- Hash-to-filename mapping for deduplication tracking
- Automatic file versioning for same-name different-content files
- Metadata tracking for stored files

**Usage:**
```python
pdf_storage = PDFStorage(base_path="./data/pdfs")

# Store ArXiv PDF with deduplication
stored_path, file_hash, is_duplicate = pdf_storage.store_arxiv_pdf(
    source_path=Path("/path/to/paper.pdf"),
    arxiv_id="2301.00001"
)

# Store uploaded PDF with deduplication
stored_path, file_hash, is_duplicate = pdf_storage.store_upload_pdf(
    source_path=Path("/path/to/uploaded.pdf"),
    filename="my_paper.pdf"
)

# Find existing file by hash
existing_path = pdf_storage.find_by_hash(file_hash)

# Compute file hash
file_hash = pdf_storage.compute_file_hash(Path("/path/to/file.pdf"))
```

**Storage Structure:**
```
data/pdfs/
├── arxiv/
│   ├── 2301.00001.pdf
│   └── 2301.00002.pdf
├── uploads/
│   ├── my_paper.pdf
│   └── another_paper_v1.pdf
└── .hash_map.json  # Maps content hashes to filenames
```

**Important Methods:**
- `store_arxiv_pdf()`: Store ArXiv PDF with deduplication (returns path, hash, is_duplicate)
- `store_upload_pdf()`: Store uploaded PDF with deduplication (returns path, hash, is_duplicate)
- `compute_file_hash()`: Calculate SHA256 hash for a file
- `find_by_hash()`: Find existing file by content hash
- `_load_hash_map()` / `_save_hash_map()`: Manage deduplication tracking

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
- concepts: Technical concepts with label, description, type, context
- references: Bibliographic citations
- datasets: Research datasets
- source_code: Code repositories and implementations

Edge Collections:
- cites: Citation relationships (paper → paper)
- authored_by: Authorship (paper → author)
- references_concept: Concept associations (paper → concept)
- related_to: General paper-to-paper relationships
- uses_dataset: Paper-to-dataset usage
- provides_code: Paper-to-source code
- concept_related: Concept-to-concept relationships
- contradicts: Paper-to-paper contradictions/refutations
- builds_upon: Paper-to-paper extensions/improvements
- cites_reference: Paper-to-reference citations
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

*Connection & Initialization:*
- `_connect()`: Establish database connection
- `_initialize_graph()`: Create graph schema with all collections and edge definitions

*Node Insertion (all idempotent):*
- `insert_paper()`: Add/update paper node (detects and upgrades placeholders)
- `insert_author()`: Add/get author node
- `insert_concept()`: Add/update concept node with full metadata
- `insert_reference()`: Add/get reference node
- `insert_dataset()`: Add/update dataset node
- `insert_source_code()`: Add/get source code node

*Edge Creation (all idempotent):*
- `create_citation_edge()`: Create paper→paper citation (auto-creates placeholder)
- `create_authorship_edge()`: Create paper→author authorship
- `create_concept_edge()`: Create paper→concept reference
- `create_dataset_edge()`: Create paper→dataset usage
- `create_code_edge()`: Create paper→code provision
- `create_concept_relation_edge()`: Create concept→concept relationship
- `create_paper_relation_edge()`: Create paper→paper relationship (contradicts/builds_upon)
- `create_reference_edge()`: Create paper→reference citation

*Graph Operations:*
- `build_citation_network()`: Build basic network (paper + authors, returns stats)
- `get_paper()` / `get_paper_by_id()`: Retrieve paper by key or ArXiv ID
- `get_citations_for_paper()`: Get citations (inbound or outbound)
- `get_papers_by_title_substring()`: Search papers by title
- `get_papers_by_author()`: Find papers by author
- `get_papers_by_concept()`: Find papers referencing a concept
- `get_papers_by_dataset()`: Find papers using a dataset
- `find_citation_path()`: Find citation paths between papers
- `get_related_papers()`: Find related papers by co-citation/bibliographic coupling
- `get_papers_contradicting()`: Get contradicting/refuting papers
- `get_papers_building_upon()`: Get papers with build-upon relationships
- `get_paper_datasets()`: Get all datasets used by a paper
- `get_paper_code()`: Get all code repositories for a paper
- `get_paper_references()`: Get all bibliographic references
- `get_concept_relationships()`: Get concepts related to a concept
- `get_concept_graph()`: Get full concept graph for a paper
- `search_concepts()`: Search concepts by name (partial match)
- `close()`: Close database connection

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

**Note:** The storage module works with base `Document` objects. For Paper-specific fields, see `src/types/paper.py`. Paper objects are serialized into Document format via `to_dict()` method before storage in ChromaDB.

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
- `dimensions`: Vector dimensions (optional)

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

- **PyMuPDF (fitz)**: PDF processing
- **LangChain**: Text splitting utilities
- **ChromaDB**: Vector database
- **ArangoDB (python-arango)**: Graph database
- **Pydantic**: Configuration and validation
- **tiktoken**: Token counting

## Important Notes

- Always use dependency injection for testability
- Preserve document metadata through pipeline stages
- Log performance metrics for monitoring
- Handle edge cases (empty documents, missing embeddings)
- Configure appropriate chunk sizes for your use case
- Consider memory usage with large batch sizes
- **All graph insert/edge methods are idempotent** - safe to call multiple times
- **PDFExtractor produces plain text** - no section classification or structured output
- **PDFStorage uses subdirectories** - arxiv/ and uploads/ for organization
- **ChromaDB metadata serialization** - Complex types are JSON-encoded with `__json__` prefix
- **ArangoDB placeholder nodes** - Citations can create placeholder nodes that are upgraded later
- **Close connections on shutdown** - Both ChromaDBStore and ArangoDBGraphStore have `close()` methods