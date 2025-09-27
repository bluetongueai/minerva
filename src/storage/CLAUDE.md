# Storage Module Development Guide

## Overview
The storage module provides a comprehensive document storage and retrieval system optimized for RAG (Retrieval-Augmented Generation) applications. It handles PDF processing, text chunking, embedding generation, and vector storage using ChromaDB.

## Architecture

### Component Hierarchy
```
StorageEngine (orchestrator)
    ├── PDFExtractor (content extraction)
    ├── TextChunker (document splitting)
    ├── DocumentEmbedder (embedding generation)
    └── ChromaDBStore (vector storage)
```

### Data Flow
```
PDF File → PDFExtractor → Document → TextChunker → Chunks →
DocumentEmbedder → Embedded Chunks → ChromaDBStore → Vector DB
```

## Key Components

### 1. StorageEngine (`engine.py`)
**Purpose**: Main orchestrator that combines all storage components

**Key Methods**:
- `process_pdf()`: Single PDF processing pipeline
- `process_pdf_batch()`: Batch PDF processing for efficiency
- `reindex_documents()`: Regenerate embeddings for existing documents
- `search()`: Vector similarity search with metadata filtering

**Usage Example**:
```python
from src.storage.engine import StorageEngine
from src.types.llm.client import LLMClient

# Initialize
engine = StorageEngine(llm_client=client)

# Process PDF
doc_ids = await engine.process_pdf(
    "paper.pdf",
    metadata={"category": "research"},
    chunk_documents=True,
    generate_embeddings=True
)

# Search
results = engine.search(
    query_text="machine learning",
    n_results=10
)
```

### 2. ChromaDBStore (`chromadb_store.py`)
**Purpose**: Vector database interface using ChromaDB

**Key Features**:
- Persistent or in-memory storage
- Multiple distance metrics (cosine, L2, inner product)
- Metadata-based filtering
- Batch operations

**Important Methods**:
- `insert()`: Add documents with optional pre-computed embeddings
- `search()`: Vector similarity search
- `search_by_metadata()`: Filter by metadata fields
- `upsert()`: Insert or update documents

### 3. PDFExtractor (`pdf_extractor.py`)
**Purpose**: Extract structured content from PDF files

**Section Classification**:
- Abstract, Introduction, Conclusion
- References, Appendix
- Body text, Headers, Subsections

**Output Format**: Structured markdown with preserved hierarchy

### 4. TextChunker (`text_chunker.py`)
**Purpose**: Split documents into optimal chunks for embedding

**Strategies**:
- **Recursive** (default): Character-based with semantic separators
- **Semantic**: Embedding-based splitting at meaning boundaries
- **Token**: Model-aware splitting for context limits

**Configuration**:
```python
config = TextChunkingConfig(
    strategy="recursive",
    chunk_size=1000,
    chunk_overlap=200,
    min_chunk_size=100
)
```

### 5. DocumentEmbedder (`embedder.py`)
**Purpose**: Generate embeddings using LLM client

**Key Features**:
- Batch processing for efficiency
- Token usage tracking
- Selective embedding updates

## Configuration

### Key Settings (via `AppConfig`)
```yaml
vector_store:
  collection_name: "documents"
  persist_directory: "./chroma_db"
  embedding_model: "text-embedding-3-small"

text_chunking:
  strategy: "recursive"
  chunk_size: 1000
  chunk_overlap: 200
  min_chunk_size: 100

llm:
  embedding:
    model: "text-embedding-3-small"
    batch_size: 100
    dimensions: 1536
```

## Common Tasks

### Processing Multiple PDFs
```python
# Batch processing for efficiency
results = await engine.process_pdf_batch(
    pdf_paths=["doc1.pdf", "doc2.pdf", "doc3.pdf"],
    chunk_documents=True,
    generate_embeddings=True
)
```

### Updating Embeddings
```python
# Reindex with new embedding model
count = await engine.reindex_documents(
    regenerate_embeddings=True
)
```

### Advanced Search
```python
# Search with metadata filtering
results = engine.search(
    query_text="neural networks",
    n_results=5,
    where={"category": "deep_learning"},
    where_document={"$contains": "transformer"}
)
```

## Error Handling

### Common Issues and Solutions

1. **Missing Embeddings**
   - Check if `generate_embeddings=True` in process_pdf()
   - Verify LLM client is properly configured
   - Use `reindex_documents()` to regenerate

2. **PDF Extraction Failures**
   - Verify PDF is not corrupted
   - Check file permissions
   - Review logs for PyMuPDF errors

3. **Chunking Issues**
   - Adjust chunk_size and overlap for document type
   - Use semantic strategy for better context preservation
   - Check min_chunk_size isn't filtering too aggressively

## Performance Optimization

### Batch Processing
- Always use `process_pdf_batch()` for multiple files
- Embeddings are generated in batches automatically
- ChromaDB operations are batched when possible

### Memory Management
- Use persistent ChromaDB for large datasets
- Process PDFs in reasonable batch sizes (10-50)
- Consider chunking strategy impact on total chunks

### Search Performance
- Use metadata filtering to reduce search space
- Limit n_results to needed amount
- Consider using pre-computed embeddings for queries

## Logging

### Log Levels
- **INFO**: High-level operations (processing complete, search results)
- **DEBUG**: Detailed operations (chunking stats, embedding counts)
- **TRACE**: Fine-grained details (individual chunk processing)
- **WARNING**: Non-critical issues (missing metadata, skipped documents)
- **ERROR**: Failures requiring attention

### Key Log Points
- PDF extraction: src/storage/pdf_extractor.py:37
- Chunking process: src/storage/text_chunker.py:182
- Embedding generation: src/storage/embedder.py:46
- ChromaDB operations: src/storage/chromadb_store.py:80

## Testing Considerations

### Unit Testing
- Mock LLM client for embedder tests
- Use small test PDFs for extractor tests
- Test each chunking strategy separately
- Verify metadata preservation through pipeline

### Integration Testing
- Test full pipeline with real PDFs
- Verify search quality with known queries
- Test batch processing with various file sizes
- Validate reindexing preserves document integrity

## Future Enhancements

### Potential Improvements
1. **Multi-modal Support**: Extract and embed images from PDFs
2. **Incremental Updates**: Update only changed documents
3. **Custom Extractors**: Support for other document formats
4. **Caching**: Cache embeddings for frequently accessed documents
5. **Parallel Processing**: Concurrent PDF extraction and embedding
6. **Smart Chunking**: ML-based optimal chunk boundary detection

### Extension Points
- Custom PDF extraction patterns in `PDFExtractor`
- New chunking strategies in `TextChunker`
- Alternative vector stores (implement `DataRepository`)
- Custom embedding models via LLM client interface

## Debugging Tips

1. **Enable TRACE logging** for detailed operation flow
2. **Check document counts** at each pipeline stage
3. **Verify embeddings** with `document.embedding is not None`
4. **Monitor ChromaDB** collection size with `get_collection_info()`
5. **Test search quality** with known document queries
6. **Review metadata** preservation through pipeline

## Dependencies

### Core Libraries
- `chromadb`: Vector database
- `PyMuPDF (fitz)`: PDF extraction
- `langchain-text-splitters`: Text chunking strategies
- `tiktoken`: Token counting for model limits

### Internal Dependencies
- `src.types.document`: Document data structure
- `src.types.llm.client`: LLM client interface
- `src.config`: Configuration management
- `src.logger`: Logging utilities