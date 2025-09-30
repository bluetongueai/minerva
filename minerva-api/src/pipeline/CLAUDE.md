# Pipeline System Documentation

## Overview

The pipeline system provides a flexible, modular framework for processing documents through sequential, parallel, or conditional stages. It's designed specifically for processing academic papers (ArXiv documents) with support for extracting code references, datasets, bibliographic citations, and other research-related metadata.

## Architecture

### Core Components

1. **Pipeline** (`pipeline.py`): Main orchestrator that executes stages sequentially
2. **PipelineStage** (`stage.py`): Abstract base class for all processing stages
3. **PipelineBuilder** (`builder.py`): Fluent builder for constructing pipelines
4. **PipelineContext** (`types/pipeline/context.py`): Shared context for passing data between stages

### Stage Types

#### Base Stage Types
- **PipelineStage**: Abstract base class requiring `process()` implementation
- **ConditionalStage**: Applies a stage only to documents matching a condition
- **ParallelStage**: Runs multiple stages in parallel and combines results
- **LambdaStage**: Applies arbitrary functions to documents

#### Specialized Processing Stages
- **ChunkStage** (`stages/chunk.py`): Chunks documents into smaller pieces using TextChunker
- **EmbedStage** (`stages/embed.py`): Generates embeddings for documents using LLM clients
- **IngestStage** (`stages/ingest.py`): Stores documents in vector database (assumes documents are already chunked and embedded)
- **AnalyzeStage** (`stages/analyze.py`): Uses LLMs to generate structured PaperOverview from Paper documents via incremental analysis (7 phases)
- **GraphContextEnrichmentStage** (`stages/graph_context_enrichment.py`): Enriches PaperOverview with citation network and concept graph insights using LLM analysis
- **FetchArxivStage** (`stages/fetch_arxiv.py`): Fetches papers from ArXiv API and downloads PDFs
- **ReferenceExtractionStage** (`stages/references.py`): Extracts bibliographic references and citations
- **CodeExtractionStage** (`stages/code.py`): Identifies code repositories and implementations
- **DatasetExtractionStage** (`stages/dataset.py`): Extracts dataset references and links
- **EntityExtractionStage** (`stages/entity_extraction.py`): Extracts named entities (authors, concepts, organizations, tools) for knowledge graph construction
- **GraphIngestStage** (`stages/graph_ingest.py`): Ingests papers and relationships into ArangoDB knowledge graph
- **LambdaStage** (`stages/lambda.py`): Flexible stage for custom transformations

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
from src.pipeline.stage import ConditionalStage

# Only process papers with certain categories
ml_papers_only = ConditionalStage(
    condition=lambda doc: "cs.LG" in doc.categories,
    stage=CodeExtractionStage(),
    name="MLPapersCodeExtraction"
)
```

### Parallel Processing

```python
from src.pipeline.stage import ParallelStage

# Extract code and datasets in parallel
parallel_extraction = ParallelStage(
    stages=[
        CodeExtractionStage(),
        DatasetExtractionStage()
    ],
    name="ParallelExtraction"
)
```

### Custom Lambda Transformations

```python
from src.pipeline.stages.lambda import LambdaStage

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

### AnalyzeStage for Paper Analysis

The AnalyzeStage uses **incremental analysis** by breaking down the monolithic structured output request into 7 smaller, focused phases:

1. **Basic Metadata** - Title, authors, dates, categories
2. **Categorization** - Research area, subdomain, topics, tags
3. **Summary** - Executive summary, problem statement, approach, results, limitations
4. **Concepts & Contributions** - Key concepts and research contributions
5. **Technical Details** - Algorithms, models, frameworks, implementation details
6. **Related Works** - Related papers and relationships
7. **Impact Metrics** - Citation counts, influence scores, reproducibility

This approach:
- Reduces failure rates by using smaller requests
- Enables faster responses (each phase completes quickly)
- Allows independent retry logic per phase
- Makes debugging easier with per-phase timing

```python
from src.pipeline.stages.analyze import AnalyzeStage

# Create analysis stage (gets LLM client from context)
analyze_stage = AnalyzeStage(
    prompt_path="src/prompts/overview_prompt.txt",  # Optional
    model="gpt-4o-mini",  # Optional model override
    temperature=0.3,
    max_tokens=4000,
    name="PaperAnalysis"
)

# Use in pipeline
pipeline = (
    PipelineBuilder()
    .add(FetchArxivStage())  # Fetch Paper documents
    .add(analyze_stage)       # Transform Paper → PaperOverview (incremental)
    .add(ChunkStage())        # Chunk the PaperOverview content
    .add(EmbedStage(llm_client))  # Generate embeddings
    .add(IngestStage(data_repository))  # Store in vector DB
    .build()
)

# Process papers (LLM client passed in context)
context = PipelineContext(metadata={"llm_client": llm_client})
papers = [Paper(arxiv_id="2301.00001", ...)]
overviews = await pipeline.process(papers, context)
```

### GraphContextEnrichmentStage for Citation Network Analysis

The GraphContextEnrichmentStage enriches paper overviews with insights from the citation network and concept graph:

**What it does:**
1. Fetches citation networks from ArangoDB (papers cited, papers citing this work)
2. Retrieves related papers by concepts and authors
3. Uses LLM to analyze graph patterns and extract insights
4. Updates the overview with graph-informed metadata
5. Creates new graph edges based on discovered relationships

**Graph insights extracted:**
- Influential citations and why they matter
- Citation patterns (e.g., converging research lines)
- Research lineage and positioning
- Novel concepts introduced
- Concept relationships and combinations
- Missing important concepts
- Research gaps and potential impact
- Related works that should be connected

```python
from src.pipeline.stages.graph_context_enrichment import GraphContextEnrichmentStage
from src.storage.arangodb_store import ArangoDBGraphStore

# Initialize graph store
graph_store = ArangoDBGraphStore(graph_config)

# Create enrichment stage
enrich_stage = GraphContextEnrichmentStage(
    graph_store=graph_store,  # Optional, can be in context
    model="gpt-4o-mini",
    temperature=0.2,
    max_tokens=2000,
    citation_depth=2,  # How deep to traverse citations
    max_related_papers=20,
    name="GraphEnrichment"
)

# Use in pipeline (after AnalyzeStage, before or after chunking)
pipeline = (
    PipelineBuilder()
    .add(FetchArxivStage())
    .add(AnalyzeStage())  # Create initial overview
    .add(GraphContextEnrichmentStage())  # Enrich with graph context
    .add(ChunkStage())
    .add(EmbedStage(llm_client))
    .add(IngestStage(data_repository))
    .build()
)

# Process with both LLM and graph store in context
context = PipelineContext(metadata={
    "llm_client": llm_client,
    "graph_store": graph_store
})
papers = [Paper(arxiv_id="2301.00001", ...)]
enriched = await pipeline.process(papers, context)
```

### FetchArxivStage for Paper Retrieval

```python
from src.pipeline.stages.fetch_arxiv import FetchArxivStage
from src.fetchers.arxiv_fetcher import ArxivFetcher
from src.storage.pdf_storage import PDFStorage

# Create fetcher and storage
fetcher = ArxivFetcher()
pdf_storage = PDFStorage(base_dir="data/pdfs")

# Create fetch stage
fetch_stage = FetchArxivStage(
    fetcher=fetcher,
    pdf_storage=pdf_storage,
    name="ArxivFetcher"
)

# Use in pipeline to fetch papers by ID
arxiv_ids = ["2301.00001", "2301.00002"]
papers = await fetch_stage.process_ids(arxiv_ids)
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

Supporting data classes:
- **CodeLink**: Repository URLs and code resources
- **DatasetLink**: Dataset references with platform information
- **Reference**: Bibliographic citations with ArXiv/DOI identifiers

### PaperOverview (`src/types/documents/overview.py`)

Generated by **AnalyzeStage** via LLM analysis of Paper documents. Contains structured research metadata:

```python
@dataclass
class PaperOverview(Document):
    # Core metadata
    title: str
    authors: List[str]
    publication_date: Optional[str]
    arxiv_id: Optional[str]
    doi: Optional[str]
    categories: List[str]

    # Content analysis
    abstract: str
    tldr: str
    key_concepts: List[str]
    main_contributions: List[str]

    # Technical details
    methodology: str
    datasets_used: List[str]
    models_architectures: List[str]
    evaluation_metrics: List[str]
    results_summary: str

    # Relationships
    related_works: List[str]
    citations_to: List[str]
    builds_upon: List[str]

    # Resources
    code_repositories: List[str]
    supplementary_materials: List[str]

    # Impact metrics
    novelty_score: Optional[float]
    reproducibility_score: Optional[float]
    practical_applicability: Optional[float]
    confidence_score: Optional[float]
    clarity_score: Optional[float]

    # Metadata
    extraction_timestamp: str
    llm_model_used: str
    prompt_version: str
```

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

- **ParallelStage** uses `asyncio.gather()` for concurrent execution
- **LambdaStage** supports batch processing with configurable batch size
- All stages are async-first for optimal I/O handling

### Stage Lifecycle

1. **Initialization**: `initialize()` called before first execution
2. **Processing**: `process()` called with documents and context
3. **Cleanup**: `cleanup()` called to release resources

## Common Patterns

### Reference Extraction
- Identifies ArXiv IDs (pattern: `\d{4}\.\d{4,5}`)
- Extracts DOIs (pattern: `10.\d{4,}/...`)
- Parses bibliographic citations in multiple formats
- Detects reference sections in papers

### Code Repository Detection
- GitHub/GitLab/Bitbucket repositories
- Google Colab notebooks
- HuggingFace models/spaces
- Papers with Code links
- Framework-specific implementations (PyTorch, TensorFlow, etc.)

### Dataset Identification
- Known ML/AI datasets (ImageNet, COCO, etc.)
- Dataset platforms (Kaggle, HuggingFace, Zenodo)
- Custom dataset mentions in context
- Dataset URLs and download links

### Entity Extraction for Knowledge Graphs
- Authors (from Paper.authors field)
- Technical concepts and methods (transformers, CNNs, etc.)
- Organizations (universities, research labs)
- Software tools (PyTorch, TensorFlow, etc.)
- Pattern-based extraction with known concept dictionaries
- Regex patterns for technical terms

### Knowledge Graph Ingestion
- Paper nodes with full metadata
- Author nodes with authorship edges
- Concept nodes with reference edges
- Citation edges from extracted references
- Organization and tool relationships
- Automatic entity deduplication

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