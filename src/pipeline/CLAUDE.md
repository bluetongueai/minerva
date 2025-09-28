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
- **IngestStage** (`stages/ingest.py`): Ingests documents into storage with chunking and embeddings
- **ReferenceExtractionStage** (`stages/references.py`): Extracts bibliographic references and citations
- **CodeExtractionStage** (`stages/code.py`): Identifies code repositories and implementations
- **DatasetExtractionStage** (`stages/dataset.py`): Extracts dataset references and links
- **LambdaStage** (`stages/lambda.py`): Flexible stage for custom transformations

## Usage Examples

### Basic Pipeline Construction

```python
from src.pipeline import Pipeline, PipelineBuilder
from src.pipeline.stages import IngestStage

# Using PipelineBuilder
pipeline = (
    PipelineBuilder()
    .named("research-paper-pipeline")
    .add(ReferenceExtractionStage())
    .add(CodeExtractionStage())
    .add(DatasetExtractionStage())
    .add(IngestStage(storage_engine))
    .build()
)

# Direct Pipeline construction
pipeline = Pipeline([
    ReferenceExtractionStage(),
    CodeExtractionStage(),
    DatasetExtractionStage()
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

## Document Types

The pipeline primarily works with **ArxivDocument** which extends the base Document class with research-specific fields:

```python
@dataclass
class ArxivDocument(Document):
    arxiv_id: str
    title: str
    authors: List[str]
    abstract: str
    published_date: str
    categories: List[str]
    code_links: List[CodeLink]
    dataset_links: List[DatasetLink]
    references: List[Reference]
```

Supporting data classes:
- **CodeLink**: Repository URLs and code resources
- **DatasetLink**: Dataset references with platform information
- **Reference**: Bibliographic citations with ArXiv/DOI identifiers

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