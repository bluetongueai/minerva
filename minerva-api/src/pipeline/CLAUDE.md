# Pipeline System Documentation

## Overview

The pipeline system provides a flexible, modular framework for processing documents through sequential, parallel, or conditional stages. It's designed specifically for processing academic papers with support for extracting code references, datasets, bibliographic citations, technical concepts, and other research-related metadata.

**Key Characteristics:**

- **Async-first**: All stages use async/await for optimal I/O performance
- **Composable**: Mix sequential, parallel, fork, and conditional stages
- **Context-driven**: Stages communicate via shared PipelineContext
- **LLM-powered**: Extraction stages use LLM structured output (Pydantic schemas)
- **Idempotent**: IngestStage uses upsert for safe reprocessing
- **Error handling**: Graceful degradation with error tracking in context
- **Graph integration**: Extract entities and build knowledge graphs
- **Multi-path processing**: ForkStage enables parallel document flows

## Architecture

### Core Components

1. **Pipeline** (`pipeline.py`): Main orchestrator that executes stages sequentially
2. **PipelineStage** (`stage.py`): Abstract base class for all processing stages
3. **PipelineBuilder** (`builder.py`): Fluent builder for constructing pipelines
4. **PipelineContext** (`types/pipeline/context.py`): Shared context for passing data between stages

### Stage Types

#### Base Stage Types (in `stage_types/`)
- **PipelineStage**: Abstract base class requiring `process()` implementation
- **ConditionalStage** (`stage_types/conditional.py`): Applies a stage only to documents matching a condition
- **ParallelStage** (`stage_types/parallel.py`): Runs multiple stages in parallel and combines results
- **ForkStage** (`stage_types/fork.py`): Processes documents through multiple parallel pipelines, each fork receives a copy of input documents and all outputs are combined
- **LambdaStage** (`stage_types/lambda_stage.py`): Applies arbitrary functions to documents with support for sync/async, batch processing, and parallel execution

#### Specialized Processing Stages (in `stages/`)
- **ChunkStage** (`stages/chunk.py`): Chunks documents into smaller pieces using TextChunker
- **EmbedStage** (`stages/embed.py`): Generates embeddings for documents using LLM clients
- **IngestStage** (`stages/ingest.py`): Stores documents in vector database using upsert (idempotent operation)
- **SummaryStage** (`stages/summary.py`): Creates Summary documents from Paper documents with LLM-generated summaries for paper-level search
- **ReferenceExtractionStage** (`stages/references.py`): Extracts bibliographic references using LLM structured output
- **CodeExtractionStage** (`stages/code.py`): Identifies code repositories using LLM structured output
- **DatasetExtractionStage** (`stages/dataset.py`): Extracts dataset references using LLM structured output
- **ConceptExtractionStage** (`stages/concepts.py`): Extracts technical concepts using LLM structured output
- **EntityExtractionStage** (`stages/entities.py`): Extracts named entities (authors, concepts, organizations, tools) using LLM structured output
- **GraphIngestStage** (`stages/graph_ingest.py`): Ingests papers, entities, and relationships into ArangoDB knowledge graph

## Usage Examples

### Basic Pipeline Construction

```python
from src.pipeline import Pipeline, PipelineBuilder
from src.pipeline.stages import ChunkStage, EmbedStage, IngestStage

# Using PipelineBuilder with full processing
pipeline = (
    PipelineBuilder()
    .named("research-paper-pipeline")
    .add(ReferenceExtractionStage())
    .add(CodeExtractionStage())
    .add(DatasetExtractionStage())
    .add(ChunkStage())  # Chunk documents
    .add(EmbedStage(llm_client))  # Generate embeddings
    .add(IngestStage(storage_engine))  # Store in vector DB
    .build()
)

# Direct Pipeline construction
pipeline = Pipeline([
    ReferenceExtractionStage(),
    CodeExtractionStage(),
    DatasetExtractionStage(),
    ChunkStage(),
    EmbedStage(llm_client),
    IngestStage(storage_engine)
])
```

### Conditional Processing

```python
from src.pipeline.stage_types import ConditionalStage

# Only process papers with certain categories
ml_papers_only = ConditionalStage(
    condition=lambda doc: "cs.LG" in doc.categories,
    stage=CodeExtractionStage(),
    name="MLPapersCodeExtraction"
)
```

### Pipeline Execution

```python
from src.types.pipeline.context import PipelineContext

# Create pipeline context with LLM client and other dependencies
context = PipelineContext(metadata={
    "llm_client": llm_client,
    "graph_store": graph_store,  # Optional for graph stages
    "fail_fast": False  # Continue on errors (default)
})

# Execute pipeline
documents = [Paper(...), Paper(...)]
result_documents = await pipeline.execute(documents, context)

# Check for errors
if context.errors:
    print(f"Pipeline completed with {len(context.errors)} errors")
    for error in context.errors:
        print(f"  - {error}")

# Access stage outputs
chunk_stats = context.get_stage_output("ChunkStage")
embed_stats = context.get_stage_output("EmbedStage")
```

### Parallel Processing

```python
from src.pipeline.stage_types import ParallelStage

# Extract code and datasets in parallel
parallel_extraction = ParallelStage(
    stages=[
        CodeExtractionStage(),
        DatasetExtractionStage()
    ],
    name="ParallelExtraction"
)
```

### Fork Processing (Multiple Parallel Paths)

```python
from src.pipeline.stage_types import ForkStage

# Process documents through multiple independent pipelines
fork = ForkStage([
    # Path 1: Chunk documents for detailed search
    [
        ChunkStage(),
        EmbedStage(llm_client),
        IngestStage(data_repository)
    ],
    # Path 2: Create summary for paper-level search
    [
        SummaryStage(),
        EmbedStage(llm_client),
        IngestStage(data_repository)
    ],
    # Path 3: Extract entities and build knowledge graph
    [
        EntityExtractionStage(),
        ConceptExtractionStage(),
        ReferenceExtractionStage(),
        DatasetExtractionStage(),
        CodeExtractionStage(),
        GraphIngestStage()
    ]
])
```

### Custom Lambda Transformations

```python
from src.pipeline.stage_types import LambdaStage

# Simple transformation
def add_processing_timestamp(doc, context):
    doc.metadata['processed_at'] = datetime.now().isoformat()
    return doc

timestamp_stage = LambdaStage(add_processing_timestamp)

# Async transformation with parallel processing
async def fetch_external_data(doc):
    # Perform async operations
    data = await fetch_citations(doc.arxiv_id)
    doc.metadata['external_citations'] = data
    return doc

async_stage = LambdaStage(
    fetch_external_data,
    parallel=True,
    batch_size=10
)
```

### SummaryStage for Paper Summaries

The SummaryStage creates Summary documents with LLM-generated structured summaries:

```python
from src.pipeline.stages import SummaryStage

# Create summary stage (gets LLM client from context)
summary_stage = SummaryStage(
    prompt_path="src/prompts/summary_prompt.txt",  # Optional
    model="gpt-4o-mini",  # Optional model override
    temperature=0.3
)

# Use in pipeline - transforms Paper → Summary
pipeline = (
    PipelineBuilder()
    .add(summary_stage)       # Create Summary documents
    .add(EmbedStage(llm_client))  # Generate embeddings
    .add(IngestStage(data_repository))  # Store in vector DB
    .build()
)

# Process papers (LLM client passed in context)
context = PipelineContext(metadata={"llm_client": llm_client})
papers = [Paper(arxiv_id="2301.00001", ...)]
summaries = await pipeline.execute(papers, context)
```

### Default Pipeline

The system provides a default pipeline (`default.py`) that processes papers through multiple parallel paths:

```python
from src.pipeline import create_default_pipeline

# Create default pipeline with three parallel paths
pipeline = create_default_pipeline(
    llm_client=llm_client,
    data_repository=data_repository
)

# Default pipeline structure:
# Fork into 3 paths:
#   1. Chunk → Embed → Ingest (detailed search)
#   2. Summary → Embed → Ingest (paper-level search)
#   3. Entity/Concept/Reference/Dataset/Code Extraction → GraphIngest (knowledge graph)
```

## Document Types

### Paper (`src/types/documents/paper.py`)

The pipeline primarily works with **Paper** which extends the base Document class with research-specific fields:

```python
@dataclass
class Paper(Document):
    arxiv_id: str
    title: str
    authors: List[str]
    abstract: str
    published_date: str
    categories: List[str]
    code_links: List[CodeLink]
    dataset_links: List[DatasetLink]
    references: List[Reference]
    pdf_path: Optional[str]  # Local path to PDF when fetched
```

### Summary (`src/types/summary.py`)

Generated by **SummaryStage** via LLM analysis of Paper documents. Contains paper metadata and structured summary for paper-level search:

```python
@dataclass
class Summary(Document):
    # Paper metadata
    title: str
    authors: List[str]
    categories: List[str]
    arxiv_id: Optional[str]
    url: Optional[str]
    published_date: Optional[str]
    pdf_path: Optional[str]

    # Summary fields (LLM-generated)
    abstract: str
    problem_statement: str
    approach: str
    main_results: str
    limitations: str
```

### Entity Types

Supporting entity types extracted by pipeline stages:

- **Reference** (`src/types/reference.py`): Bibliographic citations with title, authors, year, venue, ArXiv ID, DOI, URL
- **SourceCode** (`src/types/source_code.py`): Code implementation references with URL, language, description, repository type
- **Dataset** (`src/types/dataset.py`): Dataset references with name, description, URL, license, labeled flag
- **Concept** (`src/types/concept.py`): Technical concepts with label, description, type, context, related concepts
- **Entity** (`src/types/entity.py`): Named entities with name, type (author, organization, tool, etc.), description

## Stage Implementation Guide

### Creating a Custom Stage

```python
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from typing import List, Optional

class CustomProcessingStage(PipelineStage):
    def __init__(self, config_param: str, name: Optional[str] = None):
        super().__init__(name or "CustomProcessingStage")
        self.config_param = config_param

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        processed = []

        for doc in documents:
            # Process document
            doc.metadata['custom_field'] = self.config_param
            processed.append(doc)

        # Store output in context for later stages
        if context:
            context.set_stage_output(self.name, {
                'documents_processed': len(documents)
            })

        return processed
```

## Pipeline Context

The **PipelineContext** enables communication between stages:

```python
@dataclass
class PipelineContext:
    pipeline_id: str  # Unique pipeline execution ID
    metadata: Dict[str, Any]  # Shared metadata
    errors: List[str]  # Accumulated errors
    warnings: List[str]  # Accumulated warnings
    stage_outputs: Dict[str, Any]  # Stage-specific outputs
    start_time: datetime  # Pipeline start time
```

### Context Usage

```python
# In a stage's process method
if context:
    # Store data for other stages
    context.set_stage_output('extraction_stats', {
        'references_found': 42,
        'code_links': 3
    })

    # Retrieve data from previous stages
    prev_stats = context.get_stage_output('previous_stage')

    # Add errors/warnings
    context.add_error(self.name, "Failed to parse reference")
    context.add_warning(self.name, "Missing abstract")
```

## Important Implementation Notes

### Error Handling

- Stages can operate in "fail-fast" mode via context: `context.metadata['fail_fast'] = True`
- Each stage should handle exceptions gracefully and log to context
- The pipeline tracks all errors/warnings for debugging

### Performance Considerations

- **ParallelStage** uses `asyncio.gather()` for concurrent execution (note: missing asyncio import in current implementation)
- **ForkStage** executes paths in parallel using `asyncio.gather()`
- **LambdaStage** supports batch processing with configurable batch size and optional parallel execution
- **IngestStage** uses upsert for idempotent operations - documents can be reprocessed without creating duplicates
- All stages are async-first for optimal I/O handling

### Stage Lifecycle

1. **Initialization**: `initialize()` called before first execution
2. **Processing**: `process()` called with documents and context
3. **Cleanup**: `cleanup()` called to release resources

## Common Patterns

### LLM-Based Extraction Stages

All extraction stages (Reference, Code, Dataset, Concept, Entity) use LLM structured output:

1. **Load prompt template** from `src/prompts/`
2. **Format prompt** with paper text
3. **Call LLM** with structured output configuration (Pydantic models)
4. **Extract entities** from structured response
5. **Store in context** for downstream stages (e.g., GraphIngestStage)

**Key features:**
- Uses `complete_structured()` with Pydantic schema models
- Configurable model and temperature
- LLM client passed via pipeline context
- Results stored in context's `stage_outputs`
- Supports retry logic via `StructuredOutputConfig`

### Reference Extraction
- Uses LLM to parse reference sections
- Finds reference sections via regex patterns
- Extracts: title, authors, year, venue, ArXiv ID, DOI, URL
- Associates references with source paper

### Code Repository Detection
- Uses LLM to identify code implementations
- Extracts: URL, language, description, repository type
- Identifies: GitHub, GitLab, HuggingFace, Colab, Papers with Code

### Dataset Identification
- Uses LLM to find dataset mentions
- Extracts: name, description, URL, license, labeled flag
- Identifies known datasets and custom datasets

### Concept Extraction
- Uses LLM to identify technical concepts
- Extracts: label, description, type, context, related concepts
- Creates concept-to-concept relationships

### Entity Extraction
- Uses LLM to extract named entities
- Entity types: author, organization, tool, method, dataset
- Extracts: name, type, description, context

### Knowledge Graph Ingestion

GraphIngestStage reads extraction results from context and builds graph:

1. **Paper nodes** with full metadata
2. **Author nodes** with authorship edges
3. **Concept nodes** with reference edges and concept-to-concept relationships
4. **Reference nodes** with citation edges
5. **Dataset nodes** with usage edges
6. **Source code nodes** with provides_code edges
7. **Organization/tool nodes** as concepts with typed edges

**Features:**
- Automatic entity deduplication
- Placeholder nodes for cited papers not yet in system
- Complex relationship modeling
- Stores extraction method metadata

## Configuration

Stages can accept configuration through:
1. Constructor parameters
2. Config dictionaries
3. Global config via `get_config()`
4. Pipeline context metadata

## Testing Considerations

- Each stage should be independently testable
- Use mock PipelineContext for unit tests
- Test both sync and async lambda functions
- Verify proper error propagation
- Test parallel stage exception handling

## Available Stages Summary

### Stage Types (Base Classes)

Located in `stage_types/`:
- **ConditionalStage**: Apply stage conditionally based on predicate
- **ParallelStage**: Run multiple stages in parallel and combine results
- **ForkStage**: Process through multiple independent pipeline paths in parallel
- **LambdaStage**: Apply arbitrary sync/async functions to documents

### Processing Stages

Located in `stages/`:

**Vector Database Stages:**
- **ChunkStage**: Split documents into chunks using TextChunker
- **EmbedStage**: Generate embeddings using LLM client
- **IngestStage**: Store documents in vector database (idempotent upsert)

**Summary Generation:**
- **SummaryStage**: Create Summary documents with LLM-generated structured summaries

**Extraction Stages (LLM-powered):**
- **ReferenceExtractionStage**: Extract bibliographic references
- **CodeExtractionStage**: Identify code repositories and implementations
- **DatasetExtractionStage**: Extract dataset references
- **ConceptExtractionStage**: Extract technical concepts with relationships
- **EntityExtractionStage**: Extract named entities (authors, orgs, tools)

**Knowledge Graph Stage:**
- **GraphIngestStage**: Build knowledge graph in ArangoDB from extracted entities

### Default Pipeline

The `create_default_pipeline()` function in `default.py` creates a ForkStage with three parallel paths:

1. **Detailed Search Path**: Chunk → Embed → Ingest
2. **Paper-Level Search Path**: Summary → Embed → Ingest
3. **Knowledge Graph Path**: Entity → Concept → Reference → Dataset → Code → GraphIngest

This enables efficient multi-modal search and knowledge graph construction in a single pipeline execution.